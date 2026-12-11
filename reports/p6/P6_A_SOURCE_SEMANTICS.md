# P6-A 源码语义与共享序列边界审计

日期：2026-12-11

## 1. 结论摘要

1. `llama_context::process_ubatch` 的布尔参数只决定使用 `n_threads_batch/threadpool_batch`
   还是 `n_threads/threadpool`，不改变图结构或计算结果。
2. 上游 b12855 的 `ubatch.n_tokens > 1` 对纯多序列解码是过近似：只要一个 ubatch
   有多行就进入 batch 池，即使每个序列只有 1 个 token。
3. P5 修复 `ubatch.n_tokens > ubatch.n_seqs_unq` 修好了纯多序列解码，但在共享
   token 形态下是欠近似：可以构造 `n_tokens <= n_seqs_unq` 而某个序列实际有
   2 个及以上 token 的 ubatch，该 ubatch 会被错误地送入 decode 池。
4. 正确的判据是“序列-token 关联总数 > 唯一序列数”，即
   `n_seq_tokens_total > n_seqs_unq`。它与 `llama_ubatch` 中“至少一个序列有
   多于一个 token”的注释语义严格等价。
5. 共享序列反例可通过公共 `llama_batch` / `llama_decode` API 在
   `kv_unified=true` 下构造并成功执行；诊断构建显示它确实到达
   `process_ubatch`。P5 修复在该反例上判为 decode，新判据判为 batch。
6. P5 已记录的 650 个诊断 ubatch 中没有出现 `n_tokens < n_seqs_unq` 的形态，
   因此新判据不会改变已验证的 P5 纯解码窗口的线程池选择；原有 P5 性能结论
   不需要因本修正而改写。P6-D 仍会独立构建复核。

## 2. 审计范围与基线

- 上游基线：`upstream/master` `51b2562cd`。
- P5 修复提交：`8326f614d1b0c48e64872dface44e1c115128d3a`
  (`graph_compute(..., ubatch.n_tokens > ubatch.n_seqs_unq)`)。
- P6 贡献分支：`fix/multi-sequence-decode-threadpool`，从 `51b2562cd` 建立，
  只包含本报告描述的谓词修正和原生测试。
- 审计对象：`llama_ubatch` 的字段定义、`llama_batch_allocr` 的切分路径、
  `llama_kv_cache::init_batch` 的路径选择、`process_ubatch` 的线程池选择、
  `graph_compute` 的线程池切换。

源码位置以 P6 贡献工作树
`D:\Qwen3-course-project\llama-p6-pr` 为准；上游基线中谓词位于
`src/llama-context.cpp:1878`。

## 3. `llama_ubatch` 字段语义

| 字段 | 定义 | 关键点 |
| --- | --- | --- |
| `n_tokens` | ubatch 中的 token/embedding 行数 | 共享 token 只计一行 |
| `n_seq_tokens` | 每个 sequence set 的 token 数 | `split_simple` 下恒为 1 |
| `n_seqs` | sequence set 数 | `split_simple` 下等于 `n_tokens` |
| `n_seqs_unq` | ubatch 中唯一 `llama_seq_id` 数 | 不是行数，也不是关联总数 |
| `n_seq_id[i]` | 第 i 行挂载的序列 id 数 | 一行可被多个序列共享 |
| `seq_id[i][s]` | 第 i 行的第 s 个序列 id | 同一行只计算一次，结果对多个序列可见 |
| `n_seq_tokens_total` | `sum_i n_seq_id[i]` | 序列-token 关联总数；共享时大于 `n_tokens` |

`n_seq_tokens_total` 是 P6 新增的只读元数据字段，定义在
`src/llama-batch.h:50`。它不是计算结果，也不进入图输入。

### 3.1 两个恒等式

设 `U = n_seqs_unq`，`I = n_seq_tokens_total`，`N = n_tokens`。

- 无共享时，每个 token 恰好属于一个序列，故 `I = N`。
- 有共享时，`I > N` 且 `I > U` 都可能出现；`N` 可以小于、等于或大于 `U`。
- 每个出现在 ubatch 中的唯一序列至少拥有一个 token，所以 `I >= U`。
- “某个序列拥有至少 2 个 token”等价于 `I > U`：
  - 若所有序列都只有 0 或 1 个 token，则 `I <= U`；
  - 若某个序列有至少 2 个 token，则 `I >= (U - 1) + 2 = U + 1`。

这就是新谓词的语义依据。

## 4. 切分路径与可达性

### 4.1 `split_simple`

`llama_batch_allocr::split_simple` (`src/llama-batch.cpp:697-729`) 按顺序取未使用
的行，最多 `n_ubatch` 行，然后调用：

```cpp
return ubatch_add(idxs, idxs.size(), false);
```

因此：

```text
n_seqs     = idxs.size()
n_tokens   = idxs.size()
n_seq_tokens = 1
```

`n_seqs` 是“行数”，不是唯一序列数。如果多行共享同一组序列 id，`n_seqs` 和
`n_tokens` 都可能大于 `n_seqs_unq`。

### 4.2 `split_equal`

`split_equal` (`src/llama-batch.cpp:731`) 先确定互不重叠的 sequence set，再让每个
参与的 sequence set 贡献相同数量的 token。`sequential == true` 且输入含耦合序列时
直接报错并返回空 ubatch：

```text
sequential split is not supported when there are coupled sequences in the input batch
(you may need to use the -kvu flag)
```

这说明耦合序列是设计内场景，而不是非法输入；`-kvu` 正是让它走 `split_simple`
的开关。

### 4.3 `split_seq`

`split_seq` (`src/llama-batch.cpp:902`) 每个 ubatch 只放一个 sequence set，主要
用于 embeddings/多流路径，不是本反例的入口。

### 4.4 `init_batch` 路径选择

`src/llama-kv-cache.cpp:747`：

```cpp
auto ubatch = n_stream == 1
    ? balloc.split_simple(n_ubatch)
    : embd_all ? balloc.split_seq(n_ubatch)
               : balloc.split_equal(n_ubatch, true, 0);
```

统一 KV (`kv_unified = true`，`n_stream == 1`) 使用 `split_simple`，所以共享
token 的多序列批次不会被 `split_equal` 的 sequential 检查拒绝，可以直接进入
`process_ubatch`。

## 5. 线程池选择

`src/llama-context.cpp:3145-3164`：

```cpp
ggml_status llama_context::graph_compute(ggml_cgraph * gf, bool batched) {
    int n_threads        = batched ? cparams.n_threads_batch : cparams.n_threads;
    ggml_threadpool_t tp = batched ? threadpool_batch        : threadpool;
    ...
}
```

`batched` 只切换线程池和线程数。图结构、KV 写入、输出位置都不因该布尔值改变。
因此错误选择的后果是“用错线程池/线程数”，不是数值错误；对纯解码是把短工作
放到宽线程池，对共享 prefill 是把多 token 工作放到窄解码池。

## 6. 三种判据

### 6.1 上游原判据

```cpp
ubatch.n_tokens > 1
```

- 单 token 解码：false。
- 2 序列各 1 token：`2 > 1`，true，错误地进入 batch 池。
- 4 序列各 1 token：true，错误。
- 共享 token 多 token prefill：true，碰巧正确。

P5-A 的 A3/A4/A8/A9/A11 已在真实服务器窗口复现该过近似。

### 6.2 P5 判据

```cpp
ubatch.n_tokens > ubatch.n_seqs_unq
```

- 2 序列各 1 token：`2 > 2`，false，正确。
- 4 序列各 1 token：`4 > 4`，false，正确。
- 共享 token + 一个额外 token：`2 > 2`，false，错误；序列 0 实际有 2 个 token。
- 4 行共享前缀：`4 > 2`，true，碰巧正确。

失效条件是 `n_tokens <= n_seqs_unq` 且 `n_seq_tokens_total > n_seqs_unq`。
共享 token 使行数不再等于关联数，这是 P5 单行修复没有覆盖的边界。

### 6.3 P6 判据

`src/llama-batch.h:37-40`：

```cpp
// true when at least one sequence has more than one token
bool needs_batch_threads() const {
    return n_seq_tokens_total > n_seqs_unq;
}
```

`src/llama-context.cpp:1878`：

```cpp
const auto status = graph_compute(res->get_gf(), ubatch.needs_batch_threads());
```

等价性证明见 3.1。无共享时 `n_seq_tokens_total == n_tokens`，所以新判据在
单序列 token 的普通批次上退化为 P5 判据；有共享时它按关联总数判断，恢复
“至少一个序列有多个 token”的原注释语义。

## 7. 反例与公共 API 可达性

### 7.1 抽象反例

两行 token，序列布局：

```text
row 0: seq ids {0, 1}
row 1: seq ids {0}
```

则：

```text
n_tokens            = 2
n_seqs              = 2     (split_simple)
n_seqs_unq          = 2
n_seq_tokens_total  = 3
```

序列 0 拥有两个 token，应使用 batch 池；P5 判据 `2 > 2` 为 false，会使用
decode 池。

### 7.2 探针

源码：`scripts/p6/probe_shared_seq.cpp`。

- 模型：`Qwen3-1.7B-Q4_K_M.gguf`，CPU 后端。
- 上下文：`n_ctx=2048`，`n_batch=2048`，`n_ubatch=512`，`n_seq_max=4`，
  `n_threads=8`，`n_threads_batch=16`，`kv_unified=true`。
- 批次 1 `shared_prefix`：4 行，每行 `{0,1}`。
- 批次 2 `shared_token_plus_one`：2 行，布局 `{0,1}`、`{0}`。
- 使用诊断构建 `llama-p5-diag/build-diag` 和 `LLAMA_POOL_DIAG=1`；
  该诊断构建只用于观察路由，不用于性能测量。

原始日志：`results/p6/source_audit/probe_shared_seq.log`。关键行：

```text
LLAMA_POOL_DIAG n_tokens=4 n_seqs_unq=2 n_seq_tokens=1 n_seqs=4 orig_batched=1 opt_batched=1 threads=8 threads_batch=16
PROBE_CALL shared_prefix n_tokens=4 rc=0
LLAMA_POOL_DIAG n_tokens=2 n_seqs_unq=2 n_seq_tokens=1 n_seqs=2 orig_batched=1 opt_batched=0 threads=8 threads_batch=16
PROBE_CALL shared_token_plus_one n_tokens=2 rc=0
```

`opt_batched` 是诊断构建中 P5 判据的值。对 `shared_token_plus_one`：

- 两个调用 `rc=0`，说明公共 API 接受该布局并完成计算；
- `LLAMA_POOL_DIAG` 行由 `process_ubatch` 打印，说明 ubatch 实际到达该函数；
- `opt_batched=0`，P5 判据选择 decode 池；
- 新判据 `3 > 2` 为 true，选择 batch 池。

### 7.3 为什么不是抽象但不可达

1. `llama_batch` 公共结构允许 `n_seq_id[i] > 1` 和重复序列 id。
2. `kv_unified=true` 使 `init_batch` 走 `split_simple`，不做 sequential 耦合拒绝。
3. 探针已用公共 API 构造、提交并得到 `rc=0`。
4. 诊断行证明实际到达 `process_ubatch`，不是在预处理阶段被吞掉。

因此这是库使用者可触发的真实线程池选择边界。HTTP 服务器层不会自然产生
“同一 token 同时属于多个请求序列”的布局，所以 P5 服务器场景没有覆盖它；
这不影响该边界对直接使用 `llama_batch` 的库调用者的可达性。

## 8. 修复与测试

### 8.1 源码修改

1. `src/llama-batch.h`：新增 `n_seq_tokens_total` 和
   `needs_batch_threads()`。
2. `src/llama-context.cpp`：`graph_compute` 改用 `ubatch.needs_batch_threads()`。
3. `src/llama-batch.cpp`：
   - `ubatch_add` 在已有 `n_seq_id` 遍历中累加关联数（`src/llama-batch.cpp:1062`），
     没有新增热循环；
   - `ubatch_reserve` 设置 `n_seq_tokens_total = n_tokens`；
   - 调试用临时 ubatch 初始化也用实际 `n_seq_id` 求和。
4. `src/llama-kv-cache-dsv4.cpp`：原始 ubatch 初始化设置
   `n_seq_tokens_total = n_tokens`。

### 8.2 原生测试

`tests/test-batch-alloc.cpp` 新增 `batch_threads_predicate`，并扩展
`ubatch_reserve`：

- 单 token 解码：decode；
- 单序列 3 token prefill：batch；
- 2/3/4 序列各 1 token：decode；
- 2 序列各 2 token prefill：batch；
- `split_equal` 的等分 1-token ubatch：decode；剩余 prefill：batch；
- 4 行共享前缀：batch；
- 共享 token + 一个额外 token（`n_tokens=2`, `n_seqs_unq=2`,
  `n_seq_tokens_total=3`）：batch；
- `ubatch_reserve(3,2)`：`n_seq_tokens_total=6`，batch。

测试直接调用生产方法 `llama_ubatch::needs_batch_threads()`，没有在测试中复制
谓词表达式。运行结果：

```text
tests      : 63
assertions : 456
failures   : 0
exceptions : 0
skipped    : 0
```

日志：`results/p6/source_audit/test-batch-alloc-p6.log`；其中
`batch_threads_predicate` 为 42 个断言。

### 8.3 原版失败与修正后通过

- 上游原版：P5-A A3/A4/A8/A9/A11 直接复现纯多序列解码被 `n_tokens > 1`
  送入 batch 池；这是原版失败证据。
- P5 修复：公共 API 探针 `shared_token_plus_one` 显示 `opt_batched=0`，
  即共享 token 的多 token prefill 被判为 decode；这是 P5 修复的残余失败。
- P6 修正：同一元数据下新谓词为 true；原生测试覆盖并全部通过。

P5-A 的证据属于既有冻结结果，P6 没有改写它；探针和原生测试是 P6 新增证据。

## 9. 对 P5 结果的影响

P5 日志中可解析的 `LLAMA_POOL_DIAG` 行共 650 条，未出现
`n_tokens < n_seqs_unq` 的形态。P5 的性能窗口主要是：

- 单序列 prefill/decode；
- 多序列纯解码（每序列 1 token）；
- 投机验证批（`n_seq_tokens_total == n_tokens`）。

这些形态下 `n_seq_tokens_total == n_tokens`，新判据与 P5 判据取值相同。
因此：

1. P5 的吞吐、TTFT、线程池归因不需要改写；
2. P5 的“原判据误路由纯多序列解码”结论仍然成立；
3. P5 未覆盖的共享 token 边界由 P6-A 补齐；
4. P6-D 仍会在独立构建中复核 CPU/CUDA 的关键窗口，避免只依赖源码推理。

## 10. 交付物

- `results/p6/source_audit/ubatch_semantics.csv`
- `results/p6/source_audit/reachable_cases.csv`
- `results/p6/source_audit/regression_evidence.csv`
- `results/p6/source_audit/probe_shared_seq.log`
- `results/p6/source_audit/test-batch-alloc-p6.log`
- `scripts/p6/probe_shared_seq.cpp`
- 贡献分支 `D:\Qwen3-course-project\llama-p6-pr`：
  `src/llama-batch.h`、`src/llama-batch.cpp`、`src/llama-context.cpp`、
  `src/llama-kv-cache-dsv4.cpp`、`tests/test-batch-alloc.cpp`

## 11. 限制

1. 探针使用诊断构建观察 P5 判据；新判据的线程池选择由生产方法原生测试
   覆盖，未在诊断构建中重复打印。
2. 本报告不声称所有上游模型/后端都使用同一线程池配置；结论限定在
   `llama_context::graph_compute` 的 CPU 线程池选择路径。
3. 共享 token 的 HTTP 服务器自然触发方式未被证明；可达性证据是公共
   `llama_batch` API，而不是服务器请求格式。
4. 性能影响未在本阶段单独测量；新字段只增加 ubatch 构造时的一次累加，
   不进入计算图。P6-D 的独立运行用于确认没有引入可观测回退。
