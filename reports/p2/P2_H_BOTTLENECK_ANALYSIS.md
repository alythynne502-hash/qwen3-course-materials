# P2-H：理论与实测性能对照及瓶颈定位

- 执行日期：2026-12-07
- 输入：P2-C（参考性能）、P2-D（CPU 并行）、P2-E（offload）、P2-F（上下文/KV）、P2-G（资源）
- 分析脚本：`scripts/p2/analyze_results.py`、`scripts/p2/plot_results.py`
- 数据产物：`results/p2/analysis/{performance_comparison,theory_vs_measurement,bottleneck_analysis,optimization_candidates,context_kv_summary}.csv`
- 图表产物：`results/p2/figures/`（17 张，`figure_manifest.json`）

本阶段不新增性能测量，只对已有真实数据做对照。所有结论按
“已直接测量 / 有间接证据 / 理论推测 / 无法确认”分级；
不得把模型估计的有效带宽当成硬件计数器。

## 1. H1：Prefill 与 Decode 对比

主参考批次 `results/p2/reference/repeat1/`（`-p 512 -n 128 -t 6 -nopo 1 -r 5`）：

| 模型 | 模式 | PP (t/s) | TG (t/s) |
| --- | --- | ---: | ---: |
| 1.7B | CPU 构建 ngl0 | 134.18 | 18.26 |
| 1.7B | CUDA 构建 ngl0 | 114.73 | 18.79 |
| 1.7B | CUDA 构建 ngl8 | 141.14 | 22.73 |
| 1.7B | CUDA 构建 ngl99 | 8058.35 | 150.90 |
| 0.6B | CPU 构建 ngl0 | 344.91 | 45.94 |
| 0.6B | CUDA 构建 ngl0 | 304.26 | 48.46 |
| 0.6B | CUDA 构建 ngl99 | 18722.68 | 316.49 |

图：`reference_pp_comparison.png`、`reference_tg_comparison.png`。

计算（同模型、同构建内的比值）：

| 对比 | 1.7B PP | 1.7B TG | 0.6B PP | 0.6B TG |
| --- | ---: | ---: | ---: | ---: |
| CUDA ngl0 / CPU | 0.855× | 1.029× | 0.882× | 1.055× |
| CUDA ngl99 / CUDA ngl0 | **70.24×** | **8.03×** | **61.54×** | **6.53×** |

结论：

- `-nopo 1` 下，CUDA 构建在 ngl0 时与 CPU 构建几乎等价（PP 甚至略低），
  说明 “后端可执行” 本身不等于 GPU 加速；真正的加速来自权重卸载。
- 最大 offload 的 **PP 加速远大于 TG**（1.7B：70.2× vs 8.0×；
  0.6B：61.5× vs 6.5×），复现了 P1 报告的方向性现象，
  但具体倍数（P1 为 13.64×/2.18×）与实验长度、批次、后台负载有关，
  本阶段不要求复现固定数字。
- PP 可在 batch 内复用权重、并行度大；TG 每 token 串行且每步都要
  读权重/KV，因此 GPU 收益小得多。这是后续两个阶段的核心事实。

## 2. H2：CPU 并行效率

### 2.1 默认线程调度（D1，`-p 512 -n 128`，5 重复）

| 线程 | PP (t/s) | PP 加速 | PP 效率 | TG (t/s) | TG 加速 | TG 效率 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 38.56 | 1.00 | 1.00 | 8.50 | 1.00 | 1.00 |
| 2 | 76.14 | 1.97 | 0.99 | 12.96 | 1.52 | 0.76 |
| 4 | 111.71 | 2.90 | 0.72 | 18.33 | 2.16 | 0.54 |
| 6 | 133.79 | 3.47 | 0.58 | 18.81 | 2.21 | 0.37 |
| 8 | 142.43 | 3.69 | 0.46 | **19.60** | **2.30** | 0.29 |
| 10 | 143.34 | 3.72 | 0.37 | 16.89 | 1.99 | 0.20 |
| 12 | 139.17 | 3.61 | 0.30 | 13.91 | 1.64 | 0.14 |
| 16 | **159.04** | **4.12** | 0.26 | 15.02 | 1.77 | 0.11 |

图：`cpu_thread_scaling.png`、`cpu_thread_scaling_tg.png`、`cpu_parallel_efficiency.png`。

- PP 的吞吐在 6–16 线程间进入平台（133.8 → 159.0，仅 +19%），
  并行效率从 0.58 降到 0.26；16 线程的“总量更高”来自 E-core 与
  SMT 的额外吞吐，不是线性扩展。
- TG 在 8 线程达到 19.60 t/s 后下降；10/12/16 线程分别回落到
  16.89/13.91/15.02。decode 是延迟敏感、同步频繁的阶段，
  多线程的调度与同步开销超过了额外并行度。
- TG 的最好值不是 6 线程；G3 因此使用 8 线程作为 `g3_2_cpuopt`。

### 2.2 核心类型与 SMT（D3，经 `-C` 掩码并验证生效）

| 条件 | 物理核/逻辑 | PP (t/s) | TG (t/s) |
| --- | --- | ---: | ---: |
| 1 个 P-core | 1/1 | 38.74 | 8.83 |
| 1 个 E-core | 1/1 | 13.30 | 4.75 |
| 4 个 P-core | 4/4 | 141.29 | 20.67 |
| 4 个 E-core | 4/4 | 57.84 | 15.09 |
| 6 个 P-core | 6/6 | 190.51 | 21.43 |
| 6 个 P-core + SMT | 6/12 | 200.00 | 23.48 |
| 10 物理核 | 10/10 | 178.43 | 19.81 |
| 全部 16 逻辑处理器 | 10/16 | 195.58 | 23.67 |

图：`pcore_ecore_comparison.png`。

- 单线程 P-core 是 E-core 的 2.91×（PP）与 1.86×（TG）；
  4 核对 4 核时差距缩小到 2.44×（PP）与 1.37×（TG）。
- 6 个 P-core 的 PP = 190.51 t/s，明显高于 D1 默认 6 线程的 133.79；
  12 逻辑（6 P + SMT）TG = 23.48 t/s，也高于 D1 默认 6 线程 18.81。
  这说明 **默认线程放置并未稳定落在 P-core**；亲和性本身就能带来
  约 25–42% 的阶段收益。这是“已直接测量”的调度现象，但“为什么默认
  放置不佳”受 Windows 调度器控制，本阶段不能进一步归因。
- SMT 相对 6 P 物理核：PP +5.0%，TG +9.6%——收益存在但有限，
  与共享执行单元的预期一致。

### 2.3 与微基准的关系

- CPU triad 最优 20.09 GB/s（4 线程），6 线程为 16.41 GB/s；
  decode 有效带宽估计（H4）为 21.18 GB/s，超过 triad 的 6 线程值。
  原因是 triad 是 3 流混合读写，而 decode 权重访问以读为主，
  且线程数与放置不同；因此 triad 不是 decode 的硬上限。
- 不能仅凭线程曲线下降断言“带宽饱和”：没有 DRAM 计数器，
  也没有证明性能拐点与带宽拐点重合。当前只能说：**线程扩展在
  PP 6–16、TG 8 之后收益递减，且核心类型/放置影响显著**。

## 3. H3：异构 offload 效率

### 3.1 请求层数与实际存储（E3，llama-cli `-v` 日志）

| 模型 | 请求 ngl | 实际卸载单元 | 实际 repeating 层 | CPU model buffer (MiB) | GPU model buffer (MiB) | GPU 权重存储占比 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1.7B | 0 | 0 | 0 | 1217.35 | 0 | 0% |
| 1.7B | 8 | 8 | 7 | 766.75 | 450.60 | 37.0% |
| 1.7B | 24 | 24 | 23 | 312.83 | 904.52 | 74.3% |
| 1.7B | 28 | 28 | 27 | 197.55 | 1019.81 | 83.8% |
| 1.7B | 99 | **29** | 27 | 166.92 | 1050.43 | **86.3%** |
| 0.6B | 0 | 0 | 0 | 456.11 | 0 | 0% |
| 0.6B | 14 | 14 | 13 | 217.37 | 238.74 | 52.3% |
| 0.6B | 99 | **29** | 27 | 83.46 | 372.65 | **81.7%** |

关键事实：

- 可卸载单元 = 28 个 repeating 层 + 1 个 output 层 = **29**；
  `-ngl 99` 实际只卸载 29 个，token embedding 始终留在 CPU。
  因此 GPU 权重存储占比最大 86.3%（1.7B）/81.7%（0.6B），
  不可能达到“凭空 100%”。
- 日志中的 “27 repeating layers” 是 llama.cpp 的打印口径
  （`n_repeating = n_gpu − 1`），不是少了一层；GPU KV 56 MiB
  = 28 层 × 2 MiB 与 buffer 字节数逐项吻合（P2-E）。
- 每个请求点的 CPU/GPU model buffer 字节和与理论逐项一致
  （P2-E 记录误差 0.00%）。

### 3.2 吞吐曲线（E1，t=6，p512/n128）

| ngl | PP (t/s) | PP/ngl0 | TG (t/s) | TG/ngl0 |
| ---: | ---: | ---: | ---: | ---: |
| 0 | 146.79 | 1.00 | 23.04 | 1.00 |
| 8 | 180.84 | 1.23 | 35.03 | 1.52 |
| 12 | 243.88 | 1.66 | 41.42 | 1.80 |
| 16 | 301.60 | 2.05 | 47.93 | 2.08 |
| 20 | 421.51 | 2.87 | 75.51 | 3.28 |
| 24 | 772.43 | 5.26 | 95.29 | 4.14 |
| 28 | 1863.15 | 12.69 | **91.81** | 3.98 |
| 99 | **2825.61** | **19.25** | 94.03 | 4.08 |

图：`offload_pp_curve.png`、`offload_tg_curve.png`、`offload_speedup.png`。

- PP 随 offload 单调上升（24→28 出现大幅跳变，12.7×），
  符合“更多层在 GPU 上做矩阵乘”的预期。
- TG 在 24→28 出现**非单调下降**（95.29 → 91.81），28→99 基本持平。
  该点真实且保留：最后几层（含 output）转移到 GPU 后，
  每 token 仍需 CPU 端 embedding/采样与 GPU 同步，收益被固定开销抵消；
  没有 profiler 证据，不能进一步断言具体是 launch 还是同步。
- E1 与 C 参考的绝对吞吐不同（如 ngl99 PP 2825 vs 8058），
  因为两个批次的后台 GPU 负载不同；跨阶段只用“同一批次内的趋势”。

### 3.3 资源证据（G3）

- 部分 offload（ngl8）decode：进程 CPU 占 5.8 核、GPU util 36.5%、
  GPU 功耗 20.5 W；最大 offload decode：CPU 0.85 核、GPU util 97%、
  功耗 50.9 W。说明 TG 的瓶颈从 CPU 计算逐步转向 GPU 侧串行执行。
- 最大 offload prefill：GPU util 100%、功耗 58.4 W、吞吐 6060 t/s；
  进程 CPU 仍占 4.1 核，来自非卸载路径与调度。
- PCIe 实测（G2）：pinned 单向约 12.2 GB/s，pageable 约 8.0–8.4 GB/s；
  这是**链路能力**，不是模型推理的实际传输量。本阶段没有传输计数器，
  不能据此计算“每 token 传输多少 GB”或断言传输是瓶颈。

## 4. H4：理论性能与实测性能

理论字节 = 权重（不含 token_embd）+ 上下文长度的理论 f16 KV。
有效带宽 = 理论字节/ token × 实测 t/s。**这是模型估计，不是 DRAM 计数器。**

1.7B 关键行（`theory_vs_measurement.csv`）：

| 模式 | 负载 | 上下文 | 实测 t/s | 估计有效带宽 (GB/s) | 对照带宽 (GB/s) | 比值 | 内存上界 t/s |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| CPU | TG | 512 | 18.26 | 21.18 | 20.09（triad t4） | 105% | 17.3 |
| CPU | TG | 4096 | 9.37 | 14.71 | 20.09 | 73% | 12.8 |
| CUDA ngl99 | TG | 512 | 150.90 | 175.07 | 93.19（d2d_triad） | 188% | 80.3 |
| CUDA ngl99 | TG | 4096 | 56.73 | 89.13 | 93.19 | 96% | 59.3 |
| CPU | PP | 512 | 134.18 | 155.68 | 20.09 | 775% | — |
| CUDA ngl99 | PP | 512 | 8058.35 | 9349.12 | 93.19 | 10032% | — |

解释：

- **PP 行不适用**：prefill 的同一组权重在 batch 内被复用，
  “每 token 读一遍权重”的假设不成立；这些 >100% 的数字只说明
  PP 是计算受限（或受 kernel 效率限制），不是带宽受限。
  分析 CSV 的 `workload_note` 已逐行标注。
- **CPU TG 105%**：decode 以权重读取为主，triad 是混合读写；
  triad 的 t4/t6 差异与外部负载也影响对照值。105% 表示微基准
  不是 decode 的硬上限，不能据此宣称“已达带宽极限”。
- **GPU TG 188%（512）/96%（4096）**：175 GB/s 相对推导峰值
  256.032 GB/s 为 68%，这个比例是自洽的；而 d2d_triad 93.19 GB/s
  是在共享 GPU 上测得的**有效下限**，低于 decode 实际可用的读带宽。
  因此“GPU decode 受显存带宽约束”只有**间接支持**：
  有效带宽已达推导峰值的约 2/3，且随着上下文/KV 增长而下降；
  但缺少 DRAM 计数器，无法确认剩余 32% 的损失构成。
- 内存上界列（bytes / 实测带宽）只在“带宽是唯一约束”时成立；
  CPU 512 的 17.3 t/s 略低于实测 18.26，进一步说明微基准值偏低，
  该列只能作为数量级参考。

Roofline（`roofline_cpu.png`、`roofline_gpu.png`）：

- 计算峰值不可得（`compute_peak_flops = null`），因此只画带宽约束线，
  标题明确写出 “compute peak unavailable”。
- GPU 图上 PP 点远在带宽线之上（计算受限）；TG 点也在 93.2 GB/s
  带宽线之上，原因同上：微基准低估了读带宽。该图用于展示量级关系，
  不作为“距离峰值多少”的精确结论。
- 算术强度由估计 FLOPs / 估计字节得到，不是硬件测量。

理论模型误差来源：只计 Transformer 主导 FLOPs、忽略激活/KV 读写细节、
权重字节按实际 GGUF tensor 统计（不含 token_embd）、KV 按理论 f16 计算、
未计入反量化与 kernel 效率损失。方向性结论可靠，绝对百分比有误差。

## 5. H5：瓶颈证据分级

| 瓶颈候选 | 实际证据 | 理论依据 | 证据强度 | 后续验证 |
| --- | --- | --- | --- | --- |
| CPU decode 访存 | TG 18.26 t/s，估计 21.2 GB/s；triad 20.1 GB/s | 每 token 读权重+KV | **有间接证据支持**（吞吐与微基准均为直接测量，归因是间接） | P3 量化权重对比；可用时 DRAM 计数器 |
| GPU decode 访存 | TG 150.9 t/s，估计 175 GB/s ≈ 推导峰值 68%；G3 中 GPU util 97% | 每 token 读权重+KV | **有间接证据支持**（微基准为共享环境下限） | P3 量化；Nsight Compute DRAM 计数器 |
| CPU 线程调度 / SMT | 默认 t6 PP 133.8 / TG 18.8；P-core 6 线程 PP 190.5；12 LP TG 23.5；E-core 单线程 4.75 | 核心异构 + 同步开销 | **已直接测量**（掩码验证生效） | P4 调度/亲和性方案 |
| P-core / E-core 差异 | P1 8.83 vs E1 4.75 t/s（1.86×） | IPC/频率差异 | **已直接测量** | P4 混合调度 |
| CPU-GPU 传输 | PCIe pinned 12.2 GB/s；同批次 PP 从 ngl8 的 1.23× 升到 ngl99 的 19.25× | 激活跨链路 | **有间接证据支持**（无传输计数器） | P4 调度器 + 传输计数 |
| Kernel launch / 同步 | 无 profiler 数据 | 小 batch decode 多短 kernel | **当前无法确认** | P4 安装 Nsight Systems 后验证 |
| KV Cache 增长 | depth 4096 相对 128 保留 37.8%（ngl0）；KV 预分配 448 MiB@4096（1.7B） | attention 随深度增长 | **已直接测量**（吞吐+buffer 日志） | P3 KV 量化 / P4 attention |
| 系统内存容量 | G3 系统内存占用 92.7–94.7%；进程 RSS 1.57–2.09 GiB | 模型+KV+系统常驻 | **已直接测量**（单机环境） | P3 量化后复测 |

`bottleneck_analysis.csv` 输出 7 行（含 “Kernel launch: no profiler data”），
本表补充了系统内存容量。任何一行都不写成“已确认的唯一瓶颈”。

## 6. H6：后续优化候选方案

### 候选一：量化与权重存储（P3）

- 目标：降低每 token 权重读取字节，提高 TG t/s。
- 证据：CPU TG 估计 21.2 GB/s（triad 105%）、GPU TG 175 GB/s
  （推导峰值 68%），两者都指向权重读取量是第一约束之一。
- 候选源码位置：`ggml/src/ggml-quants.c`、`ggml/src/ggml-quants.cuh`、
  `src/llama-model.cpp`（权重加载与类型选择）。
- 可能方式：比较 Q4_K_M / Q5_K_M / Q8_0 / Q4_0 等；记录模型字节、
  TG、PP 与精度。
- 预期指标：TG t/s、模型字节数、有效带宽估计；不预设提升百分比。
- 风险：低比特反量化开销上升、质量下降；部分 GPU kernel 对小类型
  支持不完整。
- 验证：同模型同参数，仅改量化文件；5 重复；PP/TG 分开；
  精度用固定任务集评估（P3 设计）。

### 候选二：CPU 异构核心调度（P4）

- 目标：让不同阶段使用合适的线程数与亲和性。
- 证据：P-core 6 线程 PP 190.5 vs 默认 t6 133.8；12 LP TG 23.5 vs
  默认 t6 18.8；E-core 单线程仅为 P-core 的 0.54×（TG）。
- 候选源码位置：`ggml/src/ggml-cpu/ggml-cpu.c`（线程池）、
  `src/llama-context.cpp` / `tools/llama-bench/llama-bench.cpp`（线程参数），
  以及项目侧 `scripts/p2/thread_affinity.py`（实验工具，不是上游改动）。
- 可能方式：PP 用全部逻辑处理器、TG 用 8 线程或 P-core 12 LP；
  显式亲和性；按阶段切换线程数。
- 预期指标：PP/TG t/s、并行效率、阶段延迟。
- 风险：亲和性在不同机器不可移植；过度占用 P-core 可能影响系统响应。
- 验证：与 D1/D3 同协议，新增调度策略作为唯一变量。

### 候选三：CPU-GPU 异构调度（P4）

- 目标：减少部分 offload 的同步/传输损失，提高 TG。
- 证据：TG 在 ngl24→28 非单调（95.29→91.81）；ngl8 时 CPU 仍占 5.8 核；
  PCIe pinned 12.2 GB/s 为实测链路能力。
- 候选源码位置：`ggml/src/ggml-backend.cpp`（scheduler）、
  `src/llama-model.cpp`（层分配）、`ggml/src/ggml-cuda/`。
- 可能方式：调整层分配（前后段放置）、减少每 token 的跨链路同步、
  计算/传输重叠。
- 预期指标：TG t/s、每 token 同步次数（需 profiler）、传输字节（需计数器）。
- 风险：改动上游调度逻辑复杂、回归面大；无 profiler 时难以验证。
- 验证：固定 offload 层数，只改调度策略；先用 Nsight Systems 建立基线。

### 候选四：KV Cache 与 Attention（P3/P4）

- 目标：降低长上下文 decode 的 KV 读取与显存占用。
- 证据：depth 4096 保留 37.8%（ngl0）/32.4%（ngl8）/66.4%（ngl99）；
  KV 预分配 1.7B@4096 为 448 MiB；G3 中 ngl99 显存比基线多约 1.6–1.7 GiB。
- 候选源码位置：`src/llama-kv-cache.cpp`、`ggml/src/ggml-cuda/fattn-*.cu`。
- 可能方式：KV 量化（q8_0/q4_0）、GQA 感知的 attention kernel、
  按上下文长度分配。
- 预期指标：长上下文 TG、KV MiB、显存峰值。
- 风险：精度损失、kernel 支持限制；短上下文收益可能为负。
- 验证：F2/F5 协议复测 depth 128–4096，比较 KV 字节与 TG。

### 候选五：Batch / Kernel 执行（P4）

- 目标：提高小 batch decode 的 GPU 执行效率。
- 证据：**当前无法确认**（无 launch 数量/时间线）；PP 对长 prompt
  明显更高效（F1 ngl99：2048/4096 的 PP 远高于 128），提示固定开销存在。
- 候选源码位置：`tools/llama-bench/llama-bench.cpp`（batch 参数）、
  `ggml/src/ggml-cuda/`（kernel launch）。
- 可能方式：调整 batch/ubatch、融合小 kernel、CUDA Graph（若上游支持）。
- 预期指标：TG t/s、launch 数、GPU 空闲间隙。
- 风险：需要 profiler；盲目调参可能只对特定长度有效。
- 验证：先安装 Nsight Systems 获取 launch/时间线，再做 A/B。

以上候选在 P2 中**不实现**；P2 只给出证据、源码位置与验证设计。
不承诺任何未经实验验证的百分比提升。

## 7. 分析产物核对

| 文件 | 内容 |
| --- | --- |
| `performance_comparison.csv` | 178 行：参考加速比、CPU/offload/上下文、微基准、资源、KV |
| `theory_vs_measurement.csv` | 14 行（2 模型 × 2 模式 × 2 上下文 × PP/TG），含 `workload_note` |
| `bottleneck_analysis.csv` | 7 个候选及证据强度 |
| `optimization_candidates.csv` | 5 个候选及目标/风险/验证 |
| `context_kv_summary.csv` | depth 128 vs 4096 的吞吐保留率 |

图表 17 张全部由 CSV 生成，未手工填数；PP/TG 分开；误差条使用
实测 stddev；Roofline 明确标注 “compute peak unavailable”。

## 8. 结论

1. 本机 Qwen3 推理呈现清晰的阶段差异：PP 可从 GPU 获得数量级加速
   （最大 offload 70×/62×），TG 只有 8.0×/6.5×。
2. CPU 侧的调度与核心类型是可直接测量的强因素：默认 6 线程未落在
   P-core，亲和性可带来 25–42% 的阶段提升。
3. 部分 offload 存在真实非单调点；不能删除，也不能在无 profiler 时
   把它归因为单一机制。
4. 有效带宽估计支持“decode 受权重/KV 读取约束”的方向性判断，
   但微基准在共享 GPU 下是下限，且没有 DRAM 计数器；
   因此该结论标为“有间接证据支持”，不是“已确认”。
5. 后续 P3 优先量化与 KV，P4 优先调度与传输；Kernel 级结论需先补
   Nsight 数据。
