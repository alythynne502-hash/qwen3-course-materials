# P6-C：上游贡献补丁与原生回归测试

## 1. 目标与范围

准备最小、可独立审查的上游贡献：修正 `llama_context::process_ubatch` 的线程池选择，使纯多序列 decode 使用 decode 线程池。补丁只包含生产源码、必需原生测试和必要初始化修改，不包含课程结果、报告、模型、日志或构建产物。

## 2. 基线与分支隔离

| 项 | 值 |
|---|---|
| 上游仓库 | `ggml-org/llama.cpp` |
| 实际基线 | `51b2562cd0db941d14dd58b39ccdd84c3ecd1086`（本 worktree 的 HEAD 与 `upstream/master` 跟踪引用） |
| 贡献分支 | `fix/multi-sequence-decode-threadpool` |
| 本地 Commit | `8f85082d29315553268693c570473cdf52484570` |
| 远端操作 | 无 push、无 fork、无 PR |
| 任务书允许的分支名 | 与建议名一致 |

课程实验分支和 P4/P5 Commit 未被修改；构建使用独立目录 `build-pr-cpu-static` 与 `build-pr-cuda`，未覆盖既有产物。

P6-B 记录的最新 master 为 `d3178706c44cca43ac5f4c37b60715f9aa254938`（GitHub 网页观察，未本地 fetch）。该版本的对应行仍是 `ubatch.n_tokens > 1`，`llama-batch.h` 无新增字段，因此语义仍适用；正式提交前需 rebase 并重新验证。

## 3. 判据与正确性

旧判据 `n_tokens > 1` 把“ubatch 行数大于 1”当成 prefill。多序列 decode 每序列一行，行数大于 1，于是被错误送入 batch 线程池。P5 判据 `n_tokens > n_seqs_unq` 修复了该场景，但对共享 token 仍假阴性。

新字段与 helper：

```cpp
uint32_t n_seq_tokens_total; // sum of n_seq_id over rows

bool needs_batch_threads() const {
    return n_seq_tokens_total > n_seqs_unq;
}
```

等价性：对每个序列 s 记 m_s 为包含 s 的行数，则 `sum_i n_seq_id[i] = sum_s m_s`，`n_seqs_unq = |{s : m_s >= 1}|`。不等式成立当且仅当存在 s 使 `m_s > 1`，即至少一个序列拥有多于一个 token。这正是 batch 线程池需要的条件。

## 4. 源码修改

| 文件 | 行 | 修改 |
|---|---|---|
| `src/llama-context.cpp` | 1878 | 调用点改为 `ubatch.needs_batch_threads()` |
| `src/llama-batch.h` | 37-40, 50 | 新增 helper 与字段 |
| `src/llama-batch.cpp` | 390-401 | debug 初始化补齐字段，值由输入 batch 求和 |
| `src/llama-batch.cpp` | 629 | `ubatch_reserve` 补齐为 `n_tokens` |
| `src/llama-batch.cpp` | 1028, 1062, 1103 | `ubatch_add` 累计并写入真实和 |
| `src/llama-kv-cache-dsv4.cpp` | 159 | DSV4 raw write ubatch 补齐为 `n_tokens` |

扫描全部 `llama_ubatch` 构造点后确认：

- 生产 compute 路径均由 `ubatch_add` 构造，新字段精确。
- 五个 `llama_ubatch ubatch;` 后接 `ubatch = balloc.split_*()` 的位置被整体赋值覆盖。
- `ubatch_reserve` 与 DSV4 raw ubatch 每行一个 sequence id，`n_tokens` 即精确总和。
- 测试 fixture 的 `{}` 值初始化使新字段为 0。

审计表：`results/p6/upstream_patch/ubatch_construction_audit.csv`。

## 5. 原生测试

位置：`tests/test-batch-alloc.cpp`，新用例 `batch_threads_predicate`，42 条断言。测试直接调用生产 helper，ubatch 由生产切分器 `split_simple` / `split_equal` 构造，未重写布尔表达式，未新增公共 API，未加入调试输出。测试沿用既有 `test-batch-alloc` 注册，无 CMake 改动。

结果：

```text
tests      : 63
assertions : 456
failures   : 0
exceptions : 0
skipped    : 0
```

覆盖任务书全部场景：单序列单 token、单序列多 token、两序列各一个 token、四序列各一个 token、多序列各多个 token、混合 prefill/decode、共享序列关联（两种边界）、`t == tb`。

`t == tb` 无法在无模型的单元测试中观察：两个分支取相同线程数，且单线程池挂接时 `threadpool_batch == threadpool`，不存在可观察差异。该行以代码路径分析覆盖，并在 P6-D 功能烟测中以相同线程数配置运行。

## 6. 修复前后证据

旧判据行为由 P6-A 的独立诊断构建记录（P5 工作树 `8326f614d`，`LLAMA_POOL_DIAG=1`）：

```text
LLAMA_POOL_DIAG n_tokens=4 n_seqs_unq=2 n_seq_tokens=1 n_seqs=4 orig_batched=1 opt_batched=1
LLAMA_POOL_DIAG n_tokens=2 n_seqs_unq=2 n_seq_tokens=1 n_seqs=2 orig_batched=1 opt_batched=0
```

第二行即共享 token 边界：原始判据为真（batch），P5 判据为假（decode），但序列 0 实际有两个 token。纯两序列 decode 在原始判据下同样为真，P5-A 日志记录了这一错误选择。

新测试引用补丁新增的字段与 helper，无法在原版基线上编译，因此“修复前失败”以独立诊断构建记录呈现；本补丁行为由原生测试断言。未使用固定性能百分比、绝对 tokens/s 或时间阈值。

## 7. 质量检查

| 检查 | 结果 |
|---|---|
| `git diff --check` | 空输出，无空白错误（`pre-commit-git-diff-check.txt`） |
| `git diff --stat` | 5 files changed, 136 insertions(+), 6 deletions(-)（`pre-commit-git-diff-stat.txt`） |
| `git status --short` | 仅 5 个预期文件；提交后为空 |
| 编译（CPU 静态） | `test-batch-alloc` 构建成功 |
| 编译（CUDA） | `llama-batched-bench` 构建成功，`rc=0` |
| 原生测试 | 63/63 通过 |
| 格式 | 手工核对现有风格（4 空格、`void * ptr`、垂直对齐、ASCII）；环境未安装 clang-format v15+，未做自动格式化，未改动无关文件 |
| CPU 功能验证 | 原生断言通过；CUDA 构建上 `-ngl 0` 多序列烟测 rc=0（仅功能） |
| CUDA 功能验证 | `-ngl 99 -v` 确认全部 28 层加载到 CUDA0，np4 多序列 decode rc=0 |

## 8. CUDA 功能验证

独立构建 `build-pr-cuda`：`GGML_CUDA=ON`，`CMAKE_CUDA_ARCHITECTURES=89`，Release，目标 `llama-batched-bench`。配置记录：`results/p6/upstream_patch/build-cuda-config.txt`；构建日志：`build-cuda-batched-bench.log`。

烟测参数：Qwen3-1.7B Q4_K_M，`-c 512 -b 128 -ub 64 -npp 32 -ntg 8 -npl 4 -t 8 -tb 16 -v --output-format jsonl`。

| 后端 | 关键日志 | 结果 |
|---|---|---|
| CUDA `-ngl 99` | `using device CUDA0 (NVIDIA GeForce RTX 4060 Laptop GPU)`；`layer 0..27 assigned to device CUDA0` | rc=0，`n_kv=160`，完成 4 序列各 8 token decode |
| CPU `-ngl 0` | 同一二进制、同一输入 | rc=0，完成相同工作量 |

日志：`cuda-build-gpu-ngl99-batched-bench.log`、`cuda-build-cpu-ngl0-batched-bench.log`。该烟测只确认编译与功能，不作为性能结论。首次 CUDA 构建调用因后台默认 10 分钟时限中止，随后增量续建成功，最终退出码 0。

## 9. 结论与交付物

状态：`P6_C_COMPLETE`。补丁、原生回归测试、CPU/CUDA 功能验证与质量检查均已完成；未执行 push、fork 或 PR。

资料仓库：

- `docs/p6/pr/patch_summary.md`
- `docs/p6/pr/reproduction.md`
- `docs/p6/pr/test_evidence.md`
- `results/p6/upstream_patch/`：提交补丁、提交前 diff/stat/status、构造点审计、CPU 构建日志、原生测试日志
- `reports/p6/P6_C_PATCH_AND_TESTS.md`

核心仓库：

- 分支 `fix/multi-sequence-decode-threadpool`
- 5 个文件的最小修改
- 本地 Commit `8f85082d2`
