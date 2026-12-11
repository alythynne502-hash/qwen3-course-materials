# P5-A 源码级正确性验证报告

生成时间：2026-12-10
任务书：《P5 正式对比实验、消融实验与优化有效性验证开发任务书》
上游基线：llama.cpp b12855，commit `9a278b02b83d476d7c9758c8c91e32392f896e66`
P4 修复提交：`8326f614d1b0c48e64872dface44e1c115128d3a`

## 1. 目标与范围

P5-A 验证 P4 源码修复的语义正确性：`llama_context::process_ubatch` 中
`graph_compute(res->get_gf(), ubatch.n_tokens > ubatch.n_seqs_unq)` 是否在
各类 ubatch 形态下选择正确的线程池，并给出可复现的 per-ubatch 证据。

覆盖形态：单序列 prefill/decode、多序列纯解码、多序列多 token prefill、
prefill/decode 混合、共享前缀、动态加入/退出、分块 prefill、投机解码验证批、
`t == tb` 默认配置，以及 `t != tb` 的计时锚点。

本阶段未修改任何生产源码；诊断工作树 `llama-p5-diag`（基于 `8326f614d`）
仅增加一条由 `LLAMA_POOL_DIAG` 控制、输出到 stderr 的日志行，不进入性能测量。

## 2. 源码级判定基础

### 2.1 选池谓词

`src/llama-context.cpp` 的 `process_ubatch` 中：

```cpp
const bool opt_batched = ubatch.n_tokens > ubatch.n_seqs_unq;
const auto status = graph_compute(res->get_gf(), opt_batched);
```

原谓词为 `ubatch.n_tokens > 1`。`graph_compute(gf, batched)` 在 `batched`
为真时取 `n_threads_batch`，否则取 `n_threads`。

### 2.2 ubatch 切分语义（b12855 实测确认）

- `llama_kv_cache::init_batch` 在 `n_stream == 1` 时用 `split_simple`（按顺序
  填满 `n_ubatch`），多流时用 `split_equal`（**每个序列在每个 ubatch 中贡献
  相同数量的 token**，受 `n_ubatch` 上限约束）。
- 单流 prefill 时 `split_simple` 的记账 quirk：`n_tokens=512, n_seqs=512,
  n_seqs_unq=1, n_seq_tokens=1`（A2 的 `LLAMA_BATCH_DEBUG=2` 逐 token 记录
  1026 条，`n_seq_id` 均为 1）。因此 **`n_seq_tokens` 不可作为阶段判据**；
  `n_tokens > n_seqs_unq` 对单流 prefill、多序列解码均成立且可区分。
- 混合批次（一个序列 1 个解码 token，另一个序列多 token prefill）在
  `split_equal` 下被等分：先切出 1 token/序列的 ubatch，再切出 prefill 余量。
  1 token/序列的 ubatch 在修复后（`n_tokens == n_seqs_unq`）走解码池，
  这是其实际工作量（每序列 1 个 token）的正确选择；原谓词此时误判为批处理。

## 3. 验证方法

### 3.1 服务器接口场景（A1–A4、A7–A11）

诊断构建启动 llama-server，`LLAMA_POOL_DIAG=1` 记录每个 ubatch 的
`n_tokens / n_seqs_unq / n_seq_tokens / n_seqs / orig_batched / opt_batched /
threads / threads_batch`；A2、A3、A4、A8、A9 另开 `LLAMA_BATCH_DEBUG=2`
记录逐 token 的 `n_seq_id / seq_id`。请求通过 `/completion` 以非流式方式并发
发送，屏障对齐启动。

### 3.2 公共 API 探针（A5、A6）

实测发现 llama-server b12855 不会把某个槽位的 prompt chunk 与另一个槽位的
解码 token 放进同一次 `llama_decode` 调用：三种调度（2048+64 同时、700+64
解码中到达、256/256 错峰）均只产生独立的 prefill 与 decode ubatch，混合批次
无法通过 HTTP 观测（原始记录见 `results/p5/correctness/history/A6_server_attempts.json`
与对应日志）。因此 A5/A6 改用公共 llama API 直接构造批次：

- 源码：`scripts/p5/probe_mixed_ubatch.cpp`
- 构建：MSVC（VS 18 2026 x64 Release），链接诊断构建的 `llama.lib`，
  运行期加载诊断 DLL；环境变量 `LLAMA_POOL_DIAG=1`
- 构建脚本由 `verify_ubatch_semantics.py:build_probe()` 生成并执行
- 四个阶段（`n_threads=8, n_threads_batch=16, n_ubatch=512`）：
  1. `prime`：序列 0 prefill 8 token
  2. `mixed_multi`：序列 0 续写 2 token + 序列 1 prefill 2 token
  3. `decode_with_prefill`：序列 0 解码 1 token + 序列 1 prefill 8 token
  4. `decode`：序列 0 纯解码 1 token

探针不属于性能测量路径；诊断构建不作为正式实验二进制。

## 4. 结果（11/11 场景通过）

| 场景 | 形态 | 观测 ubatch 数 | 关键观测 | ORIG 路由 | OPT 路由 | 判定 |
|---|---|---|---|---|---|---|
| A1 | 单序列单 token 解码 | 4（1 prefill + 3 decode） | decode 均 `n_tokens == n_seqs_unq == 1` | decode | decode | PASS |
| A2 | 单序列多 token prefill | 2 | prefill `n_tokens=512, n_seqs_unq=1, n_seq_tokens=1` | batch | batch | PASS |
| A3 | 2 序列各 1 token | 8（1 prefill + 7 decode） | 7 个 2-seq decode ubatch | **batch（7/7 误路由）** | decode（7/7） | PASS |
| A4 | 4 序列各 1 token | 10（2 prefill + 8 decode） | 8 个 4-seq decode ubatch | **batch（7/8 与 1 个 prefill）** | decode（8/8） | PASS |
| A5 | 多序列多 token（探针） | 5 | `mixed_multi` 4 token / 2 序列 | batch | batch | PASS |
| A6 | prefill/decode 混合（探针） | 5 | 2+2 → 4 token 批处理池；1+8 → 2 token 解码池 + 7 token prefill 池 | 2 token ubatch 误入 batch | 2 token ubatch 入 decode | PASS |
| A7 | 分块 prefill（`-ub 64`） | 9（8×64 + 1 decode） | 8 个 64 token 块均 `n_seq_tokens=1` | batch | batch | PASS |
| A8 | 共享前缀 + `-kvu` | 9（2 prefill + 7 decode） | 6 个 2-seq decode ubatch | **batch（6/7）** | decode（7/7） | PASS |
| A9 | 动态加入/退出（np4） | 39（6 prefill + 33 decode） | 33 个纯解码 ubatch，最多 4 序列 | **batch（32/33）** | decode（33/33） | PASS |
| A10 | 投机解码验证批 | 42 | 验证批 `n_tokens=4, n_seqs=4, n_seqs_unq=1`；接受率 0.958（23/24，平均长 3.88） | batch | batch | PASS |
| A11 | `t == tb == 8` | 10（2 prefill + 8 decode） | 两池宽度相同；8 个 decode ubatch 判据分歧 | batch | decode | PASS |

说明：

- A3/A4/A8/A9/A11 直接复现 P4 修复前的缺陷：多序列纯解码在 ORIG 中被判为
  batch（`n_tokens > 1`），在 OPT 中按序列数正确判为 decode。
- A1 单序列解码 `n_tokens == 1`，两种谓词均为 decode，无回退。
- A2/A7 单流 prefill 的 `n_seq_tokens` 均为 1，验证了“不能用 `n_seq_tokens`
  判阶段”；`n_tokens > n_seqs_unq` 对 9 个 64-token 分块全部判为 batch。
- A5/A6 探针的 `LLAMA_POOL_DIAG` 原始行：

```text
prime               n_tokens=8 n_seqs_unq=1 n_seq_tokens=8  orig=1 opt=1   (batch)
mixed_multi         n_tokens=4 n_seqs_unq=2 n_seq_tokens=2  orig=1 opt=1   (batch)
decode_with_prefill n_tokens=2 n_seqs_unq=2 n_seq_tokens=1  orig=1 opt=0   (等分后解码池)
decode_with_prefill n_tokens=7 n_seqs_unq=1 n_seq_tokens=7  orig=1 opt=1   (prefill 余量)
decode              n_tokens=1 n_seqs_unq=1 n_seq_tokens=1  orig=0 opt=0   (decode)
```

  `decode_with_prefill` 的 2-token ubatch 是 `split_equal` 的等分结果：修复后
  视为解码（等于每序列 1 token），原谓词将其误判为批处理。严格意义上的
  “1 token 解码 + 多 token prefill” 多 token 混合 ubatch 在 b12855 的
  `split_equal` 下不会出现；多 token 混合形态由 `mixed_multi` 阶段覆盖。

## 5. 计时锚点 A12（`t != tb` 的可观测签名）

np4、32-token prompt、每请求生成 64 token，ORIG/OPT 各两套线程配置，
每套 3 次独立冷启动窗口（独立 warmup，种子轮换避免 slot cache 命中）。
聚合吞吐（t/s，窗口均值）：

| 实现 | `-t 8 -tb 16` | `-t 8 -tb 8` | `tb16 / tb8` |
|---|---|---|---|
| ORIG | 45.01（43.94 / 46.32 / 44.77） | 49.43（48.60 / 49.51 / 50.18） | 0.911（-8.9%） |
| OPT | 51.73（52.30 / 52.12 / 50.76） | 50.33（48.98 / 50.91 / 51.09） | 1.028（+2.8%） |

- ORIG 对 `-tb` 敏感 8.9%（≥8%）：其 np4 纯解码被路由到 batch 池，吞吐随
  `threads_batch` 变化。
- OPT 对 `-tb` 仅 2.8%（≤5%）：解码走 `-t` 池，`-tb` 只影响 prefill。
- 相同配置下 OPT/ORIG = 51.73 / 45.01 = **1.149**（+14.9%）。
- 判定：**CONFIRMED**（计时签名与直接路由证据一致）。

计时为补充证据，主证据是第 4 节的 per-ubatch 路由；本机存在后台负载与 GPU
时钟爬坡，短窗口绝对值仅用于同批对照。锚点日志见
`results/p5/correctness/logs/a12_*.log`，记录见
`results/p5/correctness/raw/A12_anchors.json`。

## 6. 结论

1. P4 补丁在所有测试形态下按工作负载语义选池：单序列 prefill/decode 无回退，
   多序列纯解码由 batch 池改入 decode 池，多 token prefill/验证批留在 batch 池。
2. 原谓词 `n_tokens > 1` 的缺陷在 A3/A4/A8/A9/A11 中直接复现；A6 探针显示
   混合批次的等分 ubatch 同样被原谓词误路由。
3. `n_seq_tokens` 在一些路径恒为 1，不能作为选池判据；`n_tokens >
   n_seqs_unq` 在全部场景成立。
4. 未发现需要修改生产源码的新缺陷；P5-A 未改动 `src/`。
5. P1–P4 原始结果未覆盖、未删除；被取代的 A5/A6 服务器端尝试移入
   `results/p5/correctness/history/`，`failures.jsonl` 中无本阶段记录。

## 7. 交付文件

```text
scripts/p5/verify_ubatch_semantics.py     # A1–A12 驱动 + 探针构建/解析
scripts/p5/probe_mixed_ubatch.cpp         # 公共 API 混合 ubatch 探针
tests/p5/test_ubatch_semantics.py         # 日志解析、判据不变量、锚点判定测试
results/p5/correctness/raw/A*.json        # 逐场景原始记录
results/p5/correctness/logs/A*_diag_*.log # 诊断日志
results/p5/correctness/logs/A5_probe.log  # 探针日志（A6 同）
results/p5/correctness/summary.json       # 汇总（含 anchors）
results/p5/correctness/history/           # 被取代的服务器端混合批次尝试
reports/p5/P5_A_CORRECTNESS.md            # 本报告
```

复现：

```powershell
cd scripts/p5
python verify_ubatch_semantics.py --anchors --anchor-reps 3
```
