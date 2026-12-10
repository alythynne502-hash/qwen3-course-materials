# P4-0 源码审计报告

- 阶段：P4-0（只读审计，未修改 llama.cpp 源码，未执行 P4-A）
- 审计对象：llama.cpp `9a278b02b83d476d7c9758c8c91e32392f896e66`（tag b12855）
- 配套材料：`reports/p4/P4_0_CALL_GRAPH.md`、`results/p4/source_audit/`
- 审计日期：2026-12-08

## 1. 结论摘要

1. b12855 已经原生具备 Prefill/Decode 线程分离：`-t/--threads` 用于生成（Decode），`-tb/--threads-batch` 用于批处理/提示词（Prefill），并对应两个 `ggml_threadpool`。因此“新增 `-tb`”或“按阶段切换线程池”不构成 P4 的源码级创新。
2. b12855 已经具备 Prefill/Decode 各自的亲和性与调度参数：`-C/-Cb`、`-Cr/-Crb`、`--cpu-strict(-batch)`、`--prio(-batch)`、`--poll(-batch)`。P4-A2 可直接复用这些参数，但不能把它们当作新功能。
3. 阶段选择规则是 `ubatch.n_tokens > 1`（`src/llama-context.cpp:1883`），并非“提示词/生成”语义。并发解码（同一解码步内多个序列各 1 个 token，`n_tokens > 1`）会走 batch 线程池与 `n_threads_batch`，这是 P4-B/E5 需要实测确认的候选缺陷（候选 C1）。
4. Windows 构建为 `GGML_OPENMP=ON`。OpenMP 路径下线程池主要承载掩码与参数，计算由每次图执行的 `#pragma omp parallel` 完成，按 OpenMP 线程序号施加亲和性；不能按“持久 worker 线程”模型设计优化。
5. Windows 端没有 P/E 核分类：`common_cpu_get_num_math()` 回退到物理核数（本机 10），P/E 掩码需外部提供。P2 已用 `GetSystemCpuSetInformation` + `EfficiencyClass` 得到并验证了拓扑，可在 P4-A 复用，但 llama.cpp 本身仍无源码级 P/E 调度。
6. llama-bench 会把两个线程池强制为同一个线程数，并只挂一个线程池（`tools/llama-bench/llama-bench.cpp:2153,2175,2381-2397`），因此 E2-A3（PP/TG 不同线程组合、独立 batch 亲和性）不能用 llama-bench 完成，必须使用 llama-server/llama-cli 或自定义测量宿主。
7. E5 方面：P1–P3 没有并发实验数据；P3 只有单请求生成 tokens/s。b12855 的 server 已有 `-np/--parallel`、连续批处理与逐请求 timings（prompt/gen 毫秒、每 token 毫秒、tps），足以无源码改动地获得 TTFT/TPOT/吞吐。但当前两个构建目录只生成了 `llama-server-impl.dll`，没有 `llama-server.exe`，P4-B 前需要构建该目标（构建动作，不改源码）。
8. GPU offload 语义：`-ngl` 是“最后 N 个层单元（含输出层）”而非权重比例；输入层固定 CPU；多 GPU 按可用显存或 `tensor_split` 分配（`src/llama-model.cpp:1923-1930,2594-2596`）。

## 2. 仓库与环境状态

### 2.1 Git 状态

| 仓库 | 分支 | HEAD | 工作区 |
|---|---|---|---|
| `llama.cpp` | `course/qwen3-inference-optimization` | `9a278b02b83d476d7c9758c8c91e32392f896e66`（tag `b12855`） | `git status --porcelain` 为空，未修改源码 |
| `qwen3-course-materials` | `main` | `cd5eb0b2cc4db23b49b05a4bcc9d19f590170702` | 仅新增本阶段 `results/p4/` 与 `reports/p4/` |

证据：`results/p4/source_audit/git_status.txt`。

### 2.2 环境（详见 `environment_snapshot.json`）

- CPU：i7-13620H，10 物理核 / 16 逻辑核；6 个 P 核（SMT 成对，逻辑 0–11）+ 4 个 E 核（逻辑 12–15）。
- 内存：15.65 GB；GPU：RTX 4060 Laptop 8 GB，审计时 73 MiB / 0% / 44 ℃ / 2.6 W / 210 MHz。
- OS：Windows 11 专业版；电源计划：平衡（`381b4222-...`）。
- 共享机状态：审计时无 llama.cpp/Python 实验进程；存在 Qoder/Node 后台进程；CPU 总利用率约 15–23%。后续实验需串行并记录该背景负载。
- 构建：`build-cpu`（`GGML_CUDA=OFF`）与 `build-cuda`（`GGML_CUDA=ON`）均为 VS 2026 生成器、共享库、`GGML_OPENMP=ON`、`LLAMA_BUILD_SERVER=ON`；两目录均已有 llama-bench/cli/perplexity/quantize，但无 `llama-server.exe`。

## 3. 已有能力清单

### 3.1 b12855 原生能力（与 P4 相关）

| 能力 | 参数/接口 | 源码证据 | 对 P4 的含义 |
|---|---|---|---|
| Decode 线程数 | `-t/--threads` | `common/arg.cpp:1508`；`src/llama-context.cpp:1391` | 已有，不可作为创新 |
| Prefill/batch 线程数 | `-tb/--threads-batch` | `common/arg.cpp:1515`；`common/common.cpp:1748` | 已有线程分离 |
| 双线程池 | 内部 | `common/common.cpp:1813-1855`；`src/llama-context.cpp:3106-3140` | 阶段由 `n_tokens>1` 选择 |
| 解码/批处理亲和性与调度 | `-C/-Cb`、`-Cr/-Crb`、`--cpu-strict(-batch)`、`--prio(-batch)`、`--poll(-batch)` | `common/arg.cpp:1528-1620`；`ggml/src/ggml-cpu/ggml-cpu.c:2683-2763` | 已有独立 Prefill/Decode 掩码 |
| 逻辑/物理批大小 | `-b/-ub`（默认 2048/512） | `common/common.h:480-481`；`src/llama-context.cpp:351` | A4/E5 调参轴 |
| 多序列 ubatch 切分 | 内部 | `src/llama-batch.cpp:665`；`src/llama-kv-cache.cpp:738-770` | E5 真正的并发路径 |
| Server 并行槽位/连续批处理 | `-np/--parallel` | `common/arg.cpp:2531`；`tools/server/server-context.cpp:3953+` | E5 主测量工具 |
| 逐请求 timings | `timings`、`timings_per_token` | `tools/server/server-common.h:440-537`；`server-task.h:102` | TTFT/TPOT 数据源 |
| GPU 层卸载 | `-ngl` | `common/arg.cpp:2795`；`src/llama-model.cpp:1923,2594` | 含输出层，输入层在 CPU |
| 多设备切分 | `--device/-ts` | `common/common.cpp:1694`；`src/llama-model.cpp:1836` | 单 GPU 主机，非 P4 重点 |

### 3.2 P1–P3 已有资产

| 阶段 | 资产 | 与 P4 的关系 |
|---|---|---|
| P1 | CPU/CUDA 构建、模型下载与冒烟、推理验证 | 提供 b12855 构建与可执行文件；server exe 待构建 |
| P2 | CPU 线程扩展、P/E 核掩码对比、上下文深度、卸载、资源监控 | E2-A1/A2/A4 的参考基线；掩码与拓扑可直接复用 |
| P3 | 量化、KV 缓存、质量、联合实验、单请求生成检查 | 与 E2/E5 基本无关；仅提供模型变体与单请求 tokens/s 参考 |

## 4. 源码审计

### 4.1 Prefill/Decode 线程配置

真实阶段边界：

```cpp
// src/llama-context.cpp:1883
const auto status = graph_compute(res->get_gf(), ubatch.n_tokens > 1);
```

```cpp
// src/llama-context.cpp:3106-3112
ggml_status llama_context::graph_compute(ggml_cgraph * gf, bool batched) {
    int n_threads        = batched ? cparams.n_threads_batch : cparams.n_threads;
    ggml_threadpool_t tp = batched ? threadpool_batch        : threadpool;
```

- 两个线程池在 `common_threadpools::init` 中创建；只有 batch 参数与 decode 参数不同才创建第二个池，否则 batch 池回退为同一个池（`common/common.cpp:1813-1855`；`src/llama-context.cpp:1377-1381`）。
- `llama_set_n_threads` 只更新 `cparams`，不重建线程池（`src/llama-context.cpp:1391-1396`），llama-bench 正是借此把两阶段线程数强制相同。
- `llama_process` 的 ENCODE/DECODE 类型只决定调用 `encode()` 或 `decode()`，不影响线程选择（`src/llama-context.cpp:5161-5170`）。
- 结论：P4 不能把“Prefill/Decode 分线程”作为新优化；真正可研究的是并发解码的阶段归类（C1）与两阶段参数的实际收益边界。

### 4.2 CPU 线程池与 worker 调度

- 参数来源：`-t/-tb` → `common_params.cpuparams(_batch)` → `ggml_threadpool_params_from_cpu_params`（`common/common.cpp:1789-1803`）。
- 创建：`ggml_threadpool_new_impl`（`ggml/src/ggml-cpu/ggml-cpu.c:3471-3552`）。
- 本构建 `GGML_OPENMP=ON`：`ggml_graph_compute` 走 `#pragma omp parallel num_threads(n_threads)`（`ggml-cpu.c:3555+`），每次图执行形成并行区；线程池更接近“参数/掩码载体”。
- 每个 OpenMP 线程在执行图时施加亲和性与优先级（`ggml-cpu.c:3400-3412` 及 OpenMP 分支）。
- 结论：任何“持久 worker 队列/自旋调度”式优化都必须先处理 OpenMP 语义；P4 不应默认走该方向。

### 4.3 Windows CPU 亲和性

- 实现：`ggml_thread_apply_affinity(bool *mask)` 构造 64 位掩码并调用 `SetThreadAffinityMask`，超过 64 个 CPU 仅告警（`ggml-cpu.c:2683-2716`）。
- 严格模式每个 worker 绑定一个 CPU；非严格模式给每个 worker 完整掩码（`ggml-cpu.c:2868-2896`）。
- 掩码长度校验与“掩码位数少于线程数”告警在 `common_cpu_get_num_math`/`postprocess_cpu_params`（`common/common.cpp:206-248,309-329`）。
- 本机 16 个逻辑 CPU、单一处理器组，64 位限制不构成问题；P/E 掩码需要外部拓扑（P2 已有）。

### 4.4 CPU/GPU offload

- `-ngl` 解析为层数/`auto`/`all`（`common/arg.cpp:2795-2805`）→ `mparams.n_gpu_layers`（`common/common.cpp:1698`）。
- `load_tensors`：按可用显存或 `tensor_split` 给设备分配层；`i_gpu_start = max(n_layer_all + 1 - n_gpu_layers, 0)`，`act_gpu_layers` 限制实际卸载数（`src/llama-model.cpp:1840,1923-1930`）。
- 输出层在 `n_gpu_layers >= n_layer_all + 1` 时一并卸载；输入层固定 CPU；日志报告“offloaded N/M layers”（`src/llama-model.cpp:2110-2122,2594-2596`）。
- 图调度：`ggml_backend_sched_compute_splits` 负责跨后端切分、输入拷贝与同步（`ggml/src/ggml-backend.cpp:2283-2360`），CUDA 图计算入口为 `ggml_backend_cuda_graph_compute`（`ggml/src/ggml-cuda/ggml-cuda.cu:3523`）。
- 小 ubatch（`< 32`）或全量卸载时，`graph_get_cb` 会把 `norm/l_last` 钉在层设备上（`src/llama-context.cpp:3247-3259`），属于既有启发式，改动需证据。

### 4.5 并发与批处理（E5 相关）

- 服务器通过 `common_init_from_params` 初始化，继承 `-t/-tb/-C/-Cb` 等参数（`tools/server/server-context.cpp:1326`）。
- `-np/--parallel` 定义并行槽位（`common/arg.cpp:2531`）；`update_slots` 按 `n_batch` 上限聚合多个槽位的 token（`server-context.cpp:3953+`）。
- KV/ubatch 切分：单序列 `split_simple`，多序列 `split_equal`（`src/llama-kv-cache.cpp:738-770`；`src/llama-batch.cpp:631,665`）。
- 逐请求统计：`server_slot_stats` 记录 prompt/gen 起止时间、处理 token 数、生成步数，并给出 `t_prompt_ms/t_gen_ms/t_prompt_per_token_ms/t_gen_per_token_ms/n_prompt_tps/n_gen_tps`（`tools/server/server-common.h:440-537`）；`timings_per_token` 可开启逐 token 计时（`server-task.h:102`）。
- 现有工具差异：`llama-bench` 不支持 `-tb/-Cb`；`batched-bench` 支持多序列但自行创建 context，不挂接 common 线程池，因此无独立亲和性控制（`tools/batched-bench/batched-bench.cpp:40-96`）。

## 5. 已知限制

1. b12855 的 Prefill/Decode 线程分离与独立亲和性已经存在，P4 的“源码级优化”必须避开重复实现。
2. 阶段选择只看 token 数，不看“提示词/生成”语义；并发解码会被归入 batch 路径（C1）。
3. Windows 无 P/E 核识别，默认线程数只取物理核数（10），不会自动使用 16 逻辑核。
4. Windows 亲和性上限 64 CPU、单处理器组；本机不受影响。
5. OpenMP 开启，线程池不是持久 pthread 模型；线程数变化只改 cparams。
6. llama-bench 强制两阶段同线程数、单掩码，无法覆盖 A3。
7. 当前构建目录没有 `llama-server.exe`，E5 前必须构建该目标；`llama-cli` 在 b12855 是嵌入 server 的 HTTP 客户端（`tools/cli/cli-context.cpp:122`），不适合作为并发压测入口。
8. P2 资源监控缺少每核利用率与 CPU 温度/频率，P4-A 的指标要求不能完全由旧数据满足。
9. E5 的 P50/P95 在少量重复下只能作描述性统计（任务书亦如此要求）。

## 6. 候选优化点（只登记，不实现）

详细表见 `results/p4/source_audit/optimization_candidates.csv`。

| ID | 候选 | 证据 | 分类 | 优先级 |
|---|---|---|---|---|
| C1 | 并发解码被归入 batch 线程池 | `src/llama-context.cpp:1883,3106-3110`；多序列 decode 每步 `n_tokens=N>1` | 真实源码行为，需 E5 实测确认影响 | 高（P4-B 范围内） |
| C2 | Windows 默认线程数忽略 SMT/P-E | `common/common.cpp:206-248` | 平台限制，自动 P/E 调度属于新功能 | 低（仅记录） |
| C3 | Windows 64 CPU 亲和性上限 | `ggml-cpu.c:2683-2716` | 平台限制 | 无（本机不受影响） |
| C4 | llama-bench 无法测 A3 | `tools/llama-bench/llama-bench.cpp:2139-2195,2381-2397` | 工具限制，非源码优化 | 测量问题 |
| C5 | 每 ubatch 切换线程池/暂停开销 | `src/llama-context.cpp:3106-3140`；`ggml-cpu.cpp:260-270` | 可能的小开销 | 低（有异常再测） |
| C6 | 小 ubatch/全卸载的算子钉层 | `src/llama-context.cpp:3247-3259` | 既有启发式 | 低/中（需 A4/E5 证据） |
| C7 | `-ub` 上限影响长提示词 PP | `src/llama-context.cpp:351`；默认 512 | 配置项；结构性限制需证据 | 中（A4） |

P4-C 选择源码优化点前，C1 必须先用 E5 数据证明“并发解码使用 batch 线程/掩码”造成可复现的性能或行为差异；否则不得修改该逻辑。

## 7. 风险

1. **重复实现风险**：把已有 `-tb`/`-Cb` 包装成新优化会被判定为无效创新。
2. **并发语义风险**：修改 `n_tokens>1` 判定可能影响多序列 prefill、speculative decoding、embedding 等路径，必须限定条件并保留原有行为。
3. **测量有效性风险**：共享机后台负载（Node/Qoder）与 Balanced 电源计划会引入噪声；需串行、预热、交错、保留原始输出，并记录环境。
4. **OpenMP 语义风险**：按持久线程池假设优化可能无效果或反而劣化。
5. **Windows 监控缺口**：CPU 温度/频率、每核利用率采集方式需在 P4-A 验证，不得伪造数据。
6. **server 构建风险**：构建 `llama-server` 目标可能触发额外依赖或较长编译；只构建、不改源码，失败需保留日志。
7. **显存风险**：E5 并发 + 最大卸载可能触发 OOM；需保留失败记录，不静默重试。
8. **结果复用风险**：P2 数据由 llama-bench 在“两阶段同线程数”下产生，不能直接当作 P4-A 的 A3 结果。

## 8. E2/E5 已有数据复用范围

详见 `results/p4/source_audit/reuse_scope.csv`。

| P4 项 | 可复用 | 结论 |
|---|---|---|
| E2-A1 线程扩展 | P2 `thread_scaling.csv`（2 模型 × 1/2/4/6/8/10/12/16，PP+TG，5 次重复） | 仅作参考基线与合理性锚点；P4-A1 需补齐阶段分离与资源指标 |
| E2-A2 P/E 核 | P2 `core_type_comparison.csv`、`cpu_topology.json`（掩码经 `GetThreadGroupAffinity` 验证） | 掩码与拓扑可直接复用；吞吐仅作参考 |
| E2-A3 PP/TG 组合 | 无 | 必须新测；llama-bench 不支持 |
| E2-A4 深度 | P2 `decode_depth_results.csv`（128–4096，t=6，ngl 0/8/99） | 仅作固定 t=6 的深度参考；P4-A4 需在选定配置下重测 512/2048/4096 |
| E5 并发 | 无；P3 仅单请求 tokens/s | 必须新测；使用 llama-server `-np` + timings |
| 基础设施 | P2 资源监控、拓扑/掩码脚本、benchmark runner | 可复用，但监控需补每核/温度/频率，runner 需面向 server |
| 构建 | `build-cpu`/`build-cuda` | 可复用；需构建 `llama-server` 可执行目标 |

## 9. 仍需实测的内容

1. E2-A1：1/2/4/6/8/12/16 线程下的 PP/TG/TTFT/TPOT/总时长/CPU 利用率/每核利用率/温度/频率/RSS。
2. E2-A2：P-only、E-only、P+E、default 四种真实掩码对比。
3. E2-A3：6/6、8/8、16/8、16/6、8/6 的 `-t/-tb` 组合（PP 与 TG 分别观察）。
4. E2-A4：512/2048/4096 深度在选定线程/亲和性配置下的表现。
5. E5：并发 1/2/4 × CPU-only/CUDA 最大卸载 × 512/4096 输入 × 128 生成；总吞吐、tokens/s、TTFT、TPOT、端到端时延、P50/P95、GPU 峰值显存、RSS、GPU 利用率、失败/超时。
6. C1 专项：使 `n_threads != n_threads_batch` 且两阶段掩码不同，对比并发解码走 batch 路径与强制 decode 路径的差异（仅在 P4-C/D 得到批准后考虑改码）。

## 10. P4-0 交付物与下一步

本阶段交付：

- `reports/p4/P4_0_SOURCE_AUDIT.md`（本文件）
- `reports/p4/P4_0_CALL_GRAPH.md`（四条真实调用链）
- `results/p4/source_audit/source_inventory.csv`（源码文件清单）
- `results/p4/source_audit/existing_features.csv`（已有能力矩阵）
- `results/p4/source_audit/p1_p3_assets.csv`（P1–P3 现有资产清单）
- `results/p4/source_audit/reuse_scope.csv`（E2/E5 复用范围）
- `results/p4/source_audit/optimization_candidates.csv`（候选优化点）
- `results/p4/source_audit/measurement_gaps.csv`（待测清单）
- `results/p4/source_audit/call_chains.csv`（调用链明细）
- `results/p4/source_audit/environment_snapshot.json`（共享机状态）
- `results/p4/source_audit/git_status.txt`（双仓库 Git 状态）

未做：未修改 llama.cpp 源码；未执行 P4-A；未运行新的性能实验；未改动 P1–P3 原始结果。

下一步（待项目负责人确认后）：进入 P4-A，先构建 `llama-server` 可执行目标并搭建 E2 测量，优先完成 A1/A2 的复现与 A3 的新测量。
