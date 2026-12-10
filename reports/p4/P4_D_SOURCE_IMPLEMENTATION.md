# P4-D 源码实现记录

- 上游版本：`9a278b02b83d476d7c9758c8c91e32392f896e66`（b12855，未升级）
- 修改文件：`llama.cpp/src/llama-context.cpp`（1 行）
- 实施前置：`P4_C_OPTIMIZATION_DESIGN.md` 已完成并记录 C1 判定 BATCH_POOL_GOVERNS

## 1. 证据链

1. **源码审计**（P4-0，`results/p4/source_audit/source_probe.json`）：
   - 唯一调用点 `src/llama-context.cpp:1883` 以 `ubatch.n_tokens > 1` 选择「batched」；
   - `graph_compute`（`src/llama-context.cpp:3106-3110`）据此选择 `n_threads_batch/threadpool_batch` 或 `n_threads/threadpool`。
2. **语义对照**（E2-A3，`reports/p4/P4_A_THREAD_EXPERIMENT.md`）：单请求解码（ubatch 仅 1 token）确实使用 `-t`（tb 只影响 PP），说明 `-t` 的文档语义是「生成线程」。
3. **独立判别**（E5-C1 配对实验，`results/p4/e5/c1_ab/summary.json`）：
   - 4 序列并发解码，X(t8/tb16)=7.68 t/s ≈ Z(16/16)=7.43；Y(t16/tb8)=10.81 ≈ N(8/8)=10.95；
   - X−Y=−28.9%，3/3 周期一致 → 并发解码实际走 `-tb` 线程池，`-t` 失效。
4. 结论：`n_tokens` 把「一个 ubatch 里有多个序列、每序列 1 token」的纯解码误判为「多 token 批处理」，需要按「每序列 token 数」判断。
5. **判据修正（E7 v1 发现）**：首版判据 `n_seq_tokens > 1` 有副作用——`llama_kv_cache::init_batch`（`src/llama-kv-cache.cpp:747`）在 `n_stream == 1` 时用 `split_simple`，而 `split_simple` 调 `ubatch_add(idxs, idxs.size(), false)`（`src/llama-batch.cpp:662`），使单流预填充 ubatch 的 `n_seq_tokens == 1`。因此首版补丁把单序列 **prefill** 也切到解码线程池：E7 v1 中 `cpu_np1_l512` 的 PP 由 orig 168–182 t/s 降至 opt 148–155 t/s（−10%），探针证实 PP 只随 `-t` 变化、对 `-tb` 不敏感（t16/tb16=168.5，t8/tb16=152.8，t4/tb16=113.3，t8/tb4=145.0）。
6. 最终判据：ubatch 内是否存在「多 token 的序列」，即 `n_tokens > n_seqs_unq`。纯解码 ubatch 每序列恰 1 token，二者相等；预填充（split_simple 或 split_equal）至少一条序列多 token，前者 `n_seq_tokens` 不可依赖。v1 数据归档于 `results/p4/e7/v1_nseq_tokens_*` 与 `V1_PREDICATE_NOTE.json`。

## 2. 修改内容（最小 diff）

```diff
--- a/src/llama-context.cpp
+++ b/src/llama-context.cpp
@@ -1880,7 +1880,8 @@ llm_graph_result * llama_context::process_ubatch(const llama_ubatch & ubatch, ll
-    const auto status = graph_compute(res->get_gf(), ubatch.n_tokens > 1);
+    // prompt-processing ubatches contain at least one sequence with multiple tokens (split_simple reports n_seq_tokens == 1); pure decode ubatches have exactly one token per sequence
+    const auto status = graph_compute(res->get_gf(), ubatch.n_tokens > ubatch.n_seqs_unq);
```

- 不改 API、数据结构、线程池创建/暂停逻辑、后端选择、计算图、算子与精度。
- 无新增配置项、无新增依赖、无格式化改动。

## 3. 语义边界

| 场景 | n_tokens | n_seqs_unq | n_seq_tokens | 修改前 | 修改后 |
|---|---|---|---|---|---|
| 单序列预填充（split_simple） | 512 | 1 | 1（quirk） | batch 池 | batch 池（不变） |
| 多流预填充（split_equal） | 4×512 | 4 | 512 | batch 池 | batch 池（不变） |
| 分块预填充 | u | 1 | 1（quirk） | batch 池 | batch 池（不变） |
| 单序列解码 | 1 | 1 | 1 | decode 池 | decode 池（不变） |
| N 序列并发解码 | N | N | 1 | **batch 池（误）** | **decode 池（修复）** |
| 混合批（某序列多 token） | ≥2 | <n_tokens | — | batch 池 | batch 池（不变） |
| 投机解码验证 | ≥2 | <n_tokens | >1 | batch 池 | batch 池（不变） |

- 默认配置 `-t == -tb` 时两个池参数一致，修改前后行为等价；只有显式区分 `-tb ≠ -t` 且存在并发解码时，线程池选择才变化。
- 编码器（`encode()`，`src/llama-context.cpp:1975`）的 `split_simple` ubatch 满足 `n_tokens > n_seqs_unq`，仍走 batch 池。

## 4. 构建（P4-G 前置）

为 A/B 对照，在**同一源码树、同一工具链、同一编译选项**下新建两个构建目录（E7 的 opt 侧）：

```
cmake -S llama.cpp -B llama.cpp/build-p4-cpu -G "Visual Studio 18 2026" -A x64 \
  -DBUILD_SHARED_LIBS=ON -DGGML_NATIVE=ON -DGGML_OPENMP=ON \
  -DLLAMA_BUILD_SERVER=ON -DLLAMA_BUILD_TESTS=ON
cmake --build llama.cpp/build-p4-cpu --config Release --parallel

cmake -S llama.cpp -B llama.cpp/build-p4-cuda -G "Visual Studio 18 2026" -A x64 \
  -DBUILD_SHARED_LIBS=ON -DGGML_NATIVE=ON -DGGML_OPENMP=ON \
  -DLLAMA_BUILD_SERVER=ON -DLLAMA_BUILD_TESTS=ON \
  -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=89
cmake --build llama.cpp/build-p4-cuda --config Release --parallel
```

- 与原 `build-cpu/build-cuda` 的选项逐项一致（对照 P2/P3 构建）；
- 未复制原构建目录（vcxproj 内 OutDir 为绝对路径，复制会导致产物错位）；
- 构建日志：`logs/p4_build_p4.log`；产物路径 `build-p4-*/bin/Release/llama-server.exe`。

## 5. 验证状态

| 项目 | 状态 |
|---|---|
| 修改可达性（编译通过、产物存在） | 已完成（`logs/p4_build_p4.log` 含 `BUILD_ALL_DONE`；判据修正后增量重编 `logs/p4_rebuild_cpu.log` / `p4_rebuild_cuda.log`，均退出码 0） |
| E7 原版 vs 优化版交错 A/B（CPU/CUDA、np1/np4、l512/l4096、Q4/Q8） | v1（首版判据）已完成并归档；判据修正后 v2 重跑，见 P4-G |
| 输出一致性（content sha1） | np1 逐字节一致；np4 并发批处理存在固有非确定性（同构建同提示的 warmup 与 run 亦分歧），见 P4-G |
| 上游 ctest（thread-safety / llama-context / llama-context-model 等） | 已通过（见 P4-H；test-download-model 因 HF 不可达失败，依赖项以本地 0.6B 手动通过） |
| 课程 P1–P3 回归 | 已通过（见 P4-H；16 组条件 orig/opt 输出逐字节一致） |

预期（由 C1 数据推导）：CPU np4 l512 且 `-t 8 -tb 16` 时，解码改走 8 线程池，单请求 TG 约 +40%（7.68→10.8 t/s）；np1 与默认 t==tb 配置应无变化，且修正判据后 np1 预填充仍走 `-tb`；CUDA 侧线程池并非瓶颈，预计无显著差异，E7 用于确认无回退。

## 6. 风险与回滚

- 风险：依赖「tb 与 t 分离」的非常规调优行为发生变化（语义修正）；混合批次仍保守走 batch 池；默认配置无变化。
- 已规避的风险：以 `n_seq_tokens > 1` 为判据会把单流 prefill 误送入解码池（E7 v1 实测 PP −10%）；最终判据 `n_tokens > n_seqs_unq` 已由探针与 v2 E7 验证（np1 PP 随 `-tb`）。
- 回滚：恢复为 `ubatch.n_tokens > 1` 并重编译即可，单行、无状态迁移。
- 不涉及模型权重、量化、KV 精度、采样、分词与输出语义。
