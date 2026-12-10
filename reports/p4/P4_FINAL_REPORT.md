# P4 最终报告：CPU-GPU 异构推理性能优化

- 课题：基于 CPU-GPU 异构架构的 Qwen3 大语言模型推理性能优化（P4 阶段）
- 上游版本（固定）：`llama.cpp` commit `9a278b02b83d476d7c9758c8c91e32392f896e66`（b12855）
- 机器：i7-13620H（16 逻辑核：6P+SMT+4E，10 物理核）、RTX 4060 Laptop 8 GB、15.65 GB RAM；Windows 11，共享机
- 工具链：Visual Studio “18 2026” x64、CMake 4.3.3、CUDA 13.2、MSVC 19.51
- 状态：`P4_COMPLETE`（源码 1 处修改经 E7 验证；回归通过；无 P5、未推送远端）

## 第一章：目标与范围

P4 的目标是在**不改变模型/量化/KV 精度/算子/采样/输出语义**的前提下，通过实验定位 llama.cpp 在 CPU-GPU 异构平台上的线程与批处理低效点，并只对**有独立证据**的问题做最小源码修改。

范围：

- P4-0 源码审计与调用链梳理；
- P4-A 线程数/亲和性实验（E2，27 条件）；
- P4-B 并发、批次与上下文实验（E5，20 配置 300 请求）；
- P4-C 优化设计与 C1 判别（配对 A/B）；
- P4-D 源码实现（1 行判据 + 注释）；
- P4-E 二次优化评估（结论：不实施）；
- P4-F offload 扩展研究（复用 P2/P3）；
- P4-G E7 原版/优化版对照（8 场景 × 5 reps）；
- P4-H 原生测试、课程测试与 P1–P3 功能回归。

约束执行情况：未升级上游、未改权重/架构/量化/KV/CUDA kernel/采样/分词；未删除既有同步/内存安全/错误处理/资源释放/测试；未改 P1/P2/P3 原始结果；未新增框架或门禁；重负载串行执行、未杀他人进程、未改 GPU 功耗/BIOS；失败与偏差均保留并记录。

## 第二章：环境与方法

- 构建：CPU `build-cpu`（GGML_NATIVE/OPENMP/SHARED/Server/Tests），CUDA `build-cuda`（+GGML_CUDA、arch 89）；优化版 `build-p4-cpu`/`build-p4-cuda` 由同一源码树、同一选项新建。
- 模型：Qwen3-1.7B Q4_K_M（主）、Q8_0（补充）；0.6B Q4/F16（回归）。
- 服务器：`llama-server`，`temperature=0/top_k=1`、`ignore_eos`、`cache_prompt=false`；计时取 server 逐请求 `timings`（TTFT=prompt_ms、TPOT=predicted_per_token_ms）并同时记录墙钟。
- 每条件 2 warmup + ≥5 测量；交错/随机顺序；记录每核利用率、进程 RSS、GPU util/显存/温度/功耗、CPU 频率（typeperf `% Processor Performance`×2400 MHz）与 thermal zone。
- 共享机限制：桌面常驻 GPU 98–100%、CPU 后台 4.5–90% 波动；长上下文 CPU 条件受噪声显著，结论按同批对照与 CV 解释，不宣称小于噪声的收益。

## 第三章：源码审计（P4-0）

- 唯一选池点：`src/llama-context.cpp:1883` `graph_compute(res->get_gf(), ubatch.n_tokens > 1)`；`graph_compute`（3106–3110）据此选 `n_threads_batch/threadpool_batch` 或 `n_threads/threadpool`。
- 线程池由 `common_threadpools::init` 创建；仅当 `-t ≠ -tb` 时创建第二个池并把生成池置 paused；batch 池为空时回退生成池。
- 推论：连续批处理下 N 条序列各 1 token 的纯解码 ubatch 满足 `n_tokens=N>1` 但 `n_seq_tokens=1`，会被误判为「批处理」而使用 `-tb`，与 `-t` 的生成线程语义不符。
- 调用图与探针：`results/p4/source_audit/`、`reports/p4/P4_0_CALL_GRAPH.md`、`P4_0_SOURCE_AUDIT.md`。

## 第四章：P4-A 线程与亲和性（E2）

数据：`results/p4/e2/`（27 条件 × 5 reps = 135 行）；图：`e2_thread_pp/tg.png`、`e2_core_type.png`、`e2_pp_tg_combo.png`、`e2_depth_decode.png`。

- 线程扩展：PP 随线程数单调上升（1→16 线程 33.5→187.5 t/s），TG 在 8 线程峰值 21.58 t/s，16 线程降至 17.53（−18.8%）；默认 10 物理核不绑核最优（PP 188.4 / TG 21.74）。
- 亲和性：P12 较默认 PP −7.9%/TG −11.3%；P6 −15%/−16%；E4（仅 E 核）PP −71%/TG −52%。逐线程 `GetThreadGroupAffinity` 证实掩码落核（`results/p4/e2/affinity_verify/`）。
- PP/TG 拆分：单请求解码由 `-t` 决定、`-tb` 仅影响 PP（如 pp16_tg8：PP 194.8、TG 21.02）；推荐 `-tb 16 -t 8` 或默认。
- 深度：512/2048/4096 的 PP 181.6/170.8/142.2，TG 18.49/16.41/11.48。
- 结论：默认线程/亲和配置已接近最优，绑核与仅用 E 核均有害；问题不在静态线程配置，而在并发解码的**选池判据**。

## 第五章：P4-B 并发、批次与 C1（E5）

数据：`results/p4/e5/`（20 配置、300 请求，0 失败/0 超时）；图：`e5_*.png`。

- CPU 512 输入：c1 10.0、c2 18.3、c4 21.1 t/s，接近内存带宽上限；4096 输入受后台负载影响大（c2 1.9 t/s 已标注不作缩放依据）。
- CUDA 512 输入线性扩展：c1 47.6、c2 70.1、c4 113.2 t/s；4096 输入回落（45.6/31.6/38.2）。
- batch 变体：CPU 默认 2048/512 最佳（大 ub −18%、小 ub −28%）；CUDA 大 ub 1024 总吞吐 +21% 但 TTFT 上升。
- C1 判别：E5 顺序版因时段漂移 INCONCLUSIVE；随后 3 周期 ×3 reps 的 X/Y/N/Z 配对（`results/p4/e5/c1_ab/`）：

| 配置 | t/tb | 解码 TG t/s | 周期一致 |
|---|---|---:|---|
| X | 8/16 | 7.68 | 3/3 匹配 Z |
| Z | 16/16 | 7.43 | — |
| Y | 16/8 | 10.81 | 3/3 匹配 N |
| N | 8/8 | 10.95 | — |

- **结论：BATCH_POOL_GOVERNS**——并发解码实际走 `-tb`，`-t` 在并发解码中失效；`-t 8 -tb 16` 的解码损失约 29%。这是 P4 唯一满足「独立证据 + 最小 diff」的源码问题。

## 第六章：P4-C 优化设计

- 候选方向：线程池判据、亲和性、自动线程启发式、batch 默认值、offload/KV（后四者或负收益或属配置层）。
- 修复设计：把「batched」判据从「ubatch 总 token 数」改为「ubatch 内是否存在多 token 的序列」：`ubatch.n_tokens > ubatch.n_seqs_unq`。
- 判据修正过程：首版使用 `n_seq_tokens > 1`，E7 v1 发现 `split_simple`（`n_stream==1`）把单流 prefill 的 `n_seq_tokens` 也置为 1（`src/llama-batch.cpp:662`），导致单序列 PP 误走解码池（−10%）；据此改用 `n_tokens > n_seqs_unq`，并验证 np1 prefill 仍随 `-tb`。v1 数据归档于 `results/p4/e7/v1_nseq_tokens_*` 与 `V1_PREDICATE_NOTE.json`。
- 语义边界表、风险与回滚见 `reports/p4/P4_C_OPTIMIZATION_DESIGN.md`、`P4_D_SOURCE_IMPLEMENTATION.md`。

## 第七章：P4-D 源码实现

唯一改动文件：`llama.cpp/src/llama-context.cpp`（函数 `llama_context::process_ubatch`）：

```diff
-    const auto status = graph_compute(res->get_gf(), ubatch.n_tokens > 1);
+    // prompt-processing ubatches contain at least one sequence with multiple tokens (split_simple reports n_seq_tokens == 1); pure decode ubatches have exactly one token per sequence
+    const auto status = graph_compute(res->get_gf(), ubatch.n_tokens > ubatch.n_seqs_unq);
```

- 不改 API、数据结构、线程池创建/暂停、后端选择、图、算子与精度。
- 默认 `-t == -tb` 行为完全不变；仅显式 `-tb ≠ -t` 且并发解码时选池变化。
- 构建：`logs/p4_build_p4.log`（`BUILD_ALL_DONE`）与判据修正后增量重编 `logs/p4_rebuild_cpu.log`/`p4_rebuild_cuda.log`（退出码 0）。
- 回滚：恢复 `ubatch.n_tokens > 1` 重编译即可，单行、无状态迁移。

## 第八章：P4-E 二次优化评估

**结论：不实施第二次源码优化。** 依据（详见 `P4_E_SECOND_OPTIMIZATION.md`）：

- 亲和性：E2 显示 P12/P6/E4 均劣于默认，负收益；
- 自动线程启发式：最优值随后端/负载变化，`-t/-tb` 已显式可控，改默认会扩大语义边界；
- batch 默认值：E5 显示 CPU 默认最优、CUDA 大 ub 有条件收益，属调参；
- offload/KV：P2/P3 已由参数覆盖（见第九章）；
- pause/resume 与调度改动：E7 未见对应损失，无独立证据。

## 第九章：P4-F offload 扩展研究

数据：P2 `results/p2/offload/`、P3 `results/p3/joint/`；本阶段未新增运行（理由见报告）。

- 1.7B Q4：ngl 0→99，PP 146.8→2825.6 t/s（19.3×），TG 23.0→94.0（ngl≈24 饱和 95.3）；GPU 权重 0→1050 MiB。
- 0.6B Q4：PP 418.5→6515.8（15.6×），TG 65.7→210.7。
- 量化×offload（P3）：F16/Q8_0/Q4_K_M/Q3_K_M 的 GPU TG 55.4/94.6/47.2*/116.4，均显著高于 CPU。
- 结论：`-ngl` 已完整覆盖 offload 调优面，P4 不为此改源码。

## 第十章：P4-G E7 对照验证

设计：orig（`build-*`）vs opt（`build-p4-*`）；`-t 8 -tb 16`、ctx 16384、prompt 512/4096、生成 128；8 场景 = CPU/CUDA ×（np1_l512、np4_l512、np1_l4096、np1_l512_q8）；场景级 2 warmup + 5 交错 reps。因显存/内存限制，采用**顺序驻留**（每 rep 每侧单独启停），两侧对称。

| 场景 | total_tps orig→opt | Δ | TG 总和 orig→opt | Δ | TPOT ms | Δ |
|---|---|---|---|---|---|---|
| cpu_np1_l512 | 12.05 → 12.08 | +0.2% | 17.52 → 17.66 | +0.8% | 57.33 → 56.65 | −1.2% |
| cpu_np1_l4096 | 2.85 → 2.85 | 0.0% | 9.43 → 9.37 | −0.6% | 106.20 → 106.70 | +0.5% |
| cpu_np1_l512_q8 | 8.08 → 8.08 | 0.0% | 14.13 → 14.16 | +0.3% | 70.79 → 70.61 | −0.2% |
| **cpu_np4_l512** | **16.79 → 21.47** | **+27.9%** | **26.74 → 42.07** | **+57.3%** | **152.23 → 97.35** | **−36.1%** |
| cuda_np1_l512 | 101.83 → 104.59 | +2.7% | 111.02 → 113.41 | +2.2% | 9.04 → 8.83 | −2.3% |
| cuda_np1_l4096 | 44.53 → 44.81 | +0.6% | 58.48 → 58.86 | +0.6% | 17.24 → 17.09 | −0.9% |
| cuda_np1_l512_q8 | 52.37 → 51.12 | −2.4% | 54.00 → 52.49 | −2.8% | 18.63 → 19.08 | +2.4% |
| cuda_np4_l512 | 233.30 → 230.96 | −1.0% | 268.49 → 266.42 | −0.8% | 15.01 → 15.04 | +0.2% |

- 正确性：np1 全部场景 content sha1 逐字节一致；np4 的 sha1 不同，但同构建同提示的 warmup/run 亦在 18–73 字符内分歧，属并发批处理固有非确定性（ubatch 组成/归约顺序随时序），非补丁引入；np1 一致证明图与采样未变。
- np4 的 TTFT 受准入顺序影响（同 rep 先启动侧 PP≈80 t/s、后启动侧≈41 t/s，与构建无关），故 np4 延迟结论以 TPOT/E2E 为准（CPU E2E −22.1%）。
- 资源：CPU RSS 3.63–3.67 GB、CUDA 显存峰值 7.13 GB（Q4）/7.83 GB（Q8），两侧相同；CPU thermal 71–84 °C；140 请求 0 失败。
- 图：`results/p4/figures/e7_throughput.png`、`e7_ttft.png`；数据：`results/p4/e7/`。

## 第十一章：P4-H 回归

- 原生 ctest（CPU 构建相关项）：test-llama-context、test-backend-sched、test-barrier、test-quantize-fns、test-rope 通过；test-download-model 因 HuggingFace 不可达失败（环境限制），其依赖的 test-llama-context-model 与 test-thread-safety 改用本地 0.6B 手动执行：13 passed/6 skipped/0 failed（CPU、CUDA 构建各一）、线程安全 “All threads finished without errors”（`-ngl 99 -np 4`，覆盖并发解码路径）。
- 课程测试：P1 27 OK；P2 118；P3 53；P4 19；共 217 项通过。
- 功能回归（`scripts/p4/run_p4h_regression.py`，`results/p4/p4h/`）：1.7B Q4/Q8、0.6B Q4/F16 × CPU/CUDA × 默认/`-t 8 -tb 16`，共 16 组 48 次运行；剔除计时行后 orig 两次运行与 opt 输出**逐字节一致**（16/16，0 失败），覆盖 KV 默认与 `-ngl 0/99`。
- 详见 `reports/p4/P4_H_REGRESSION.md`。

## 第十二章：总结、交付与限制

### 12.1 主要结论

1. 默认线程配置（物理核、不绑核）在单请求下已接近最优；绑核与 E 核专用有害（E2）。
2. 并发解码存在真实源码缺陷：纯解码 ubatch 因 `n_tokens>1` 误用 `-tb`，`-t` 失效（C1 配对 3/3 周期一致，X−Y=−28.9%）。
3. 一行判据修复（`n_tokens > n_seqs_unq`）在 CPU 4 序列并发下 TG +57.3%、TPOT −36.1%、E2E −22.1%，np1 与 CUDA 无回归，默认 `t==tb` 零影响（E7）。
4. 修复过程自身暴露并修正了首版判据的单流 prefill 误路由（v1 归档，v2 验证重建）。
5. offload 方向由 `-ngl` 参数完全覆盖，无需源码改动（P2/P3 复用）。
6. 未发现需要通过第二次源码优化解决的问题（P4-E）。

### 12.2 交付物

- 报告：`reports/p4/P4_0_*`、`P4_A`～`P4_H`、`P4_E_SECOND_OPTIMIZATION.md`、本报告。
- 源码修改：`llama.cpp/src/llama-context.cpp`（1 处，见第七章）；构建产物 `llama.cpp/build-p4-cpu`、`build-p4-cuda`。
- 脚本：`scripts/p4/`（E2/E5/C1/E7 运行、分析与绘图、亲和性核验、P4-H 回归）。
- 数据：`results/p4/e2/`、`e5/`、`e7/`（含 v1 归档）、`p4h/`、`source_audit/`；图 `results/p4/figures/`（11 张）。
- 日志：`logs/p4_*.log`。

### 12.3 已知限制

- 共享机后台 GPU 98–100%、CPU 4.5–90% 波动；CUDA 短测量 CV 较大，长上下文 CPU 条件仅作方向性/无回退判断。
- E7 顺序驻留替代双常驻（显存/内存限制），np4 TTFT 受准入顺序混杂；已用 TPOT/E2E 与 np1 做延迟结论。
- HuggingFace 不可达导致 ctest 模型下载 fixture 失败，已用本地模型替代并通过依赖测试。
- np4 并发输出对 ubatch 组成敏感（greedy 近并列翻转），非 np1 的逐字节一致性可保证。

### 12.4 Git 状态

- `llama.cpp`：HEAD `9a278b02b83d476d7c9758c8c91e32392f896e66`；工作树仅 ` M src/llama-context.cpp`（+2/−1）；构建目录为未跟踪产物。
- `qwen3-course-materials`：HEAD `cd5eb0b`；P4 的报告/结果/脚本/测试/日志均为未提交新增（`??`），P4-0 既有未提交文件原样保留；未推送远端、未创建 PR。