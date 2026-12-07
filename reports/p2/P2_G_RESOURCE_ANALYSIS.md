# P2-G：硬件资源利用率与性能剖析报告

- 执行日期：2026-12-07
- 执行状态：已完成（G1/G2 微基准、G3 资源测量 24 次运行、G4 监测开销 10 组配对均真实执行）
- 实验脚本：`scripts/p2/run_hardware_microbench.py`、`scripts/p2/run_resource_experiment.py`、`scripts/p2/resource_monitor.py`
- 原始数据：`results/p2/microbench/raw/`、`results/p2/resource/raw/`、各 `run_manifest.json`

## 1. 阶段目标

本阶段只回答“实际硬件资源表现如何”，为 P2-H 的瓶颈判定提供实测依据：

1. CPU 多线程内存有效带宽（Copy/Scale/Add/Triad）。
2. GPU 显存复制/三流带宽与 PCIe 上下行传输带宽。
3. 四种代表性推理模式在 prefill 与 decode 工作负载下的
   CPU/内存/显存/GPU 利用率、功耗与温度。
4. 资源监测本身对性能的影响。
5. 检查可用的硬件性能剖析工具；没有数据就不生成剖析结论。

本报告严格区分：

- **理论/推导值**：DDR4-3200 双通道 51.2 GB/s、GDDR6 8001 MHz × 128 bit 推导 256.032 GB/s。
- **微基准实测有效带宽**：应用层字节数 / 时间，不是 DRAM 硬件计数器。
- **推理阶段估计带宽**：理论访存量 × 实测吞吐，见 P2-H，不是硬件计数器。

## 2. 微基准实现与编译

| 项目 | CPU 微基准 | CUDA 微基准 |
| --- | --- | --- |
| 源码 | `tools/p2/cpu_memory_bandwidth.cpp` | `tools/p2/cuda_memory_bandwidth.cu` |
| 编译器 | MSVC（VS 18 Community），`cl /O2 /openmp /EHsc /std:c++17` | `nvcc -O2 -std=c++17 -arch=sm_89`（CUDA 13.2） |
| 数组/缓冲区 | 3 × 128 MiB（共 384 MiB，超过 24 MB LLC） | 64 / 128 / 256 MiB |
| 并行 | OpenMP `schedule(static)`，线程 1/4/6/10/16 | 单流复制 + 32×256 线程 triad kernel |
| 重复 | 每条件 5 次有效重复（另含 1 次不计入的 warmup） | 每容量 5 次重复 × 3 个独立进程轮次（pass） |
| 正确性 | 每行输出 checksum，全局 sink 防止消除 | 复制结果逐元素校验；triad 用 1e-5 相对容差 |
| 构建目录 | `results/p2/microbench/build/`（不提交二进制） | 同左 |

CPU 字节计数：`copy/scale` 计 2×array，`add/triad` 计 3×array。
GPU 字节计数：`d2d_copy/d2d_kernel` 计 2×buffer，`d2d_triad` 计 3×buffer。
“有效带宽 = 计数字节 / 时间”，该定义落在每一行 CSV 中，不代表硬件计数器总流量。

微基准构建日志：`build_cpu.log`、`build_cuda.log`；OpenMP 元数据：
`openmp_supported=1, openmp_max_threads=16`。

## 3. G1：CPU 内存带宽

`results/p2/microbench/cpu_memory_bandwidth.csv`（100 行 = 4 操作 × 5 线程数 × 5 重复）。

中位数（GB/s，128 MiB 数组）：

| 线程 | Copy | Scale | Add | Triad |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 7.68 | 6.93 | 10.51 | 12.50 |
| 4 | 15.21 | 15.98 | 19.45 | **20.09** |
| 6 | 14.48 | 15.69 | 16.80 | 16.41 |
| 10 | 15.08 | 13.84 | 18.48 | 18.13 |
| 16 | 15.30 | 15.04 | 15.94 | 17.86 |

图：`results/p2/figures/cpu_memory_bandwidth.png`。

观察与限制：

- 最好有效带宽出现在 **4 线程 triad = 20.09 GB/s**，为推导理论值 51.2 GB/s 的 39.2%。
  它被写入 `configs/p2/hardware_model.json` 的 `measured_memory_bandwidth_bytes_s`。
- 曲线**非单调**：6 线程低于 4 线程，10/16 线程也未超过 4 线程的最好值。
  这是实际测量结果，按任务书要求保留。可能原因包括 SMT 线程放置、
  `schedule(static)` 的跨核分布、共享机器上的其他进程干扰；本阶段没有
  硬件计数器能够区分这些原因，因此只记录现象，不解释为已确认的“带宽饱和”。
- 同条件重复样本仍有明显波动（triad t4：16.44–20.86 GB/s），
  与 P2-D/P2-F 相同：本机是非隔离环境。
- 各操作的单线程差异（copy 7.68 vs triad 12.50）主要来自字节计数定义不同，
  copy 只计 2 流，triad 计 3 流；不能直接把两者当作同一“物理带宽”比较。

## 4. G2：GPU 显存与 PCIe 传输

`results/p2/microbench/gpu_memory_bandwidth.csv`（135 行 = 3 测试 × 3 容量 × 5 重复 × 3 pass）
与 `results/p2/microbench/pcie_bandwidth.csv`（180 行 = 4 传输 × 3 容量 × 5 重复 × 3 pass）。

### 4.1 Device-to-Device（CUDA event 时间，3 pass 合并中位数）

| 测试 | 64 MiB | 128 MiB | 256 MiB |
| --- | ---: | ---: | ---: |
| `d2d_copy`（cudaMemcpy D2D） | 57.39 | 70.87 | **104.56** |
| `d2d_kernel`（自定义复制 kernel） | 56.96 | 58.20 | 95.52 |
| `d2d_triad`（A=B+qC，3 流） | 55.32 | 65.11 | **93.19** |

图：`results/p2/figures/gpu_memory_bandwidth.png`。

`d2d_triad` 256 MiB 的 93.19 GB/s 被写入硬件模型的
`measured_memory_bandwidth_bytes_s`；`d2d_copy` 104.56 GB/s 单独记录。
GDDR6 推导峰值 256.032 GB/s 保持不变，只作为理论上限，**不与实测混淆**。

3 个 pass 的单轮中位数（256 MiB，event）：

| Pass | d2d_copy | d2d_triad |
| --- | ---: | ---: |
| 1 | 62.15 | 63.74 |
| 2 | 114.50 | 97.57 |
| 3 | 104.56 | 94.53 |

第一轮明显偏低：进程刚启动、桌面/WSL 后台 GPU 负载未稳定。
因此正式值取三轮全部 15 个样本的中位数，并把单轮中位数保存在
`gpu_measured_gbps.per_pass_median_gbps`。这也是加入多 pass 聚合的直接原因：
单轮结果曾在 62–113 GB/s 间跳动，不能用单轮值作为“实测带宽”。

限制：

- 该 GPU 为笔记本 8 GB 型号，测量期间有外部进程占用（G3 中观察到
  3346 MiB 基础显存占用与 20–100% 不等的 GPU utilization），
  实测值是**共享环境下的有效下限**，不是芯片峰值。
- `d2d_copy` 的有效带宽不等于 GDDR6 物理总线带宽；读写方向、缓存与
  复制引擎行为都可能限制它。

### 4.2 PCIe 传输（256 MiB，3 pass 合并中位数）

| 测试 | CUDA event (GB/s) | host wall (GB/s) |
| --- | ---: | ---: |
| `h2d_pageable` | 8.38 | 8.37 |
| `h2d_pinned` | 12.22 | **12.18** |
| `d2h_pageable` | 8.00 | 8.01 |
| `d2h_pinned` | 12.37 | **12.38** |

图：`results/p2/figures/pcie_transfer_bandwidth.png`。

- Pinned 主机内存的端到端 wall 带宽约 12.2 GB/s（单向），
  pageable 约 8.0–8.4 GB/s（1.46–1.55× 差距）。
- 每个容量的 event 与 wall 接近，说明大块同步复制中 GPU event 时间
  已能覆盖主要传输区间；仍同时记录 wall，避免把 pageable 的驱动
  分段成本误读为纯 GPU 时间。
- 三个 pass 的 pinned h2d wall 中位数分别为 10.62 / 12.40 / 12.19 GB/s，
  同样存在首轮偏低。
- `nvidia-smi` 无法读出实际 PCIe link width；本报告**不主张**具体的
  Gen/宽度结论，只报告实测带宽。硬件模型中的 `width` 保持 `null`。

## 5. G3：代表性推理资源测量

条件（Qwen3-1.7B，CUDA 构建，`-nopo 1`，与 P2-C 参考协议一致）：

| 条件 | 模式 | 线程 | 依据 |
| --- | --- | ---: | --- |
| `g3_1_cpu6` | CPU-only | 6 | 固定参考 |
| `g3_2_cpuopt` | CPU-only | 8 | P2-D 实测 TG 最大吞吐线程数 |
| `g3_3_cuda8` | 部分 offload（ngl=8） | 6 | 固定参考 |
| `g3_4_cuda99` | 最大 offload（ngl=99） | 6 | 固定参考 |

工作负载：prefill 固定 2048 token（`-p 2048 -n 0`）；
decode 固定从 depth=512 生成 512 token（`-p 0 -n 512 -d 512`）。
每条件重复 3 次独立进程。监测器 1 Hz，覆盖整个进程（含模型加载），
因此指标是“进程窗口”统计量，而不是仅计时段的瞬时值。

### 5.1 汇总（中位数）

| 条件 | 负载 | 吞吐 (t/s) | 进程 CPU（%整机） | 进程 RSS (MiB) | GPU util (%) | GPU 显存 (MiB) | GPU 功耗 (W) | 样本数 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| g3_1_cpu6 | prefill | 117.68 | 36.42 | 2088.9 | 51.0 | 3346 | 13.13 | 117 |
| g3_1_cpu6 | decode | 16.99 | 35.57 | 2019.9 | 24.0 | 3347 | 8.11 | 85 |
| g3_2_cpuopt | prefill | 126.02 | 48.46 | 2086.9 | 25.0 | 3347 | 15.78 | 116 |
| g3_2_cpuopt | decode | 15.85 | 47.58 | 2015.9 | 22.0 | 3347 | 10.67 | 69 |
| g3_3_cuda8 | prefill | 139.39 | 36.24 | 1723.1 | 19.0 | 4256 | 19.07 | 120 |
| g3_3_cuda8 | decode | 26.20 | 36.38 | 1716.4 | 36.5 | 4228 | 20.54 | 57 |
| g3_4_cuda99 | prefill | 6060.36 | 25.83 | 1567.9 | 100.0 | 5046 | 58.42 | 49 |
| g3_4_cuda99 | decode | 57.03 | 5.32 | 1588.7 | 97.0 | 4926 | 50.90 | 139 |

图：`cpu_utilization_timeline.png`、`gpu_utilization_timeline.png`、
`memory_usage_comparison.png`、`gpu_memory_usage_comparison.png`。

说明：

- 进程 CPU 已换算为“整机百分比”（原始 `cpu_percent_process_raw` 为
  单核 100% 基准，例如 6 线程原始值约 583%，整机 16 逻辑处理器下为 36.4%）。
- RSS 为 llama-bench 子进程树的常驻内存，包含模型、KV 预分配与运行时缓冲。
- **GPU utilization / 显存 / 功耗是设备级读数**。CPU-only 条件也显示
  22–51% GPU util 与 3346 MiB 显存占用，这些来自其他常驻程序，不是
  本实验进程产生，不能据此说“CPU-only 推理在用 GPU”。
- 与 P2-E/F 的绝对吞吐存在差距（如 cuda99 decode 在此为 57 t/s，
  F2 depth512 为 86 t/s），主要来自共享 GPU/CPU 的外部负载与单次
  decode 窗口较短的组合。跨阶段绝对数不可直接相减；本阶段用途是
  同一窗口内的资源分布证据。
- 同条件 3 次运行的吞吐范围：cpu6 decode 12.92–17.04，cuda99 decode
  46.81–69.11 t/s；异常点保留，不删改。

### 5.2 资源变化解读（仅基于测量）

- **prefill**：g3_4 的 GPU util 100%、功耗 58.4 W、吞吐 6060 t/s，
  说明长 prompt 把计算密集部分真正压到 GPU；此时进程 CPU 仍占
  4.1 核（25.8%），来自 tokenization/采样/未卸载路径与主线程调度。
- **decode**：g3_4 的进程 CPU 降至 0.85 核（5.3%），GPU util 97%，
  但吞吐只有 57 t/s；g3_3（ngl=8）CPU 仍占 5.8 核，吞吐 26.2 t/s。
  两种模式差异与“decode 每 token 串行、部分 offload 仍需 CPU 计算
  剩余层”一致，但具体瓶颈归属需结合 P2-H 的证据分级，不能仅凭
  利用率断言。
- **CPU-only**：6/8 线程进程 CPU 分别为 5.7/7.6 核，prefill 吞吐
  117.7/126.0 t/s，decode 17.0/15.9 t/s。8 线程提升 prefill，
  但 decode 在此窗口未提升（与 P2-D 的 8 线程 TG 最好值 19.6 t/s
  不同批次，受外部负载影响）。

## 6. G4：监测开销

条件：Qwen3-1.7B，decode 256 token（depth 512），
`g3_1_cpu6`（CPU-only）与 `g3_4_cuda99`（最大 offload）各 5 对
OFF/ON 运行，交替顺序执行，间隔 1 s 采样。

定义：`overhead = (T_on − T_off) / T_off`，T 为同一 256-token 计时段的
llama-bench `avg_ns` 中位数（不是整个进程时间）。

| 条件 | OFF 中位数 (ms) | ON 中位数 (ms) | 开销 |
| --- | ---: | ---: | ---: |
| CPU-only t6 | 15154.4 | 14297.6 | **−5.65%** |
| CUDA ngl99 | 3882.4 | 3890.2 | **+0.20%** |

逐次值（ms）保存在 `results/p2/resource/monitor_overhead.csv`。

结论：

- GPU 条件下的监测开销 +0.2%，可忽略。
- CPU 条件的 −5.7% 说明**开销被外部负载波动淹没**：OFF 组 13.19–15.41 s，
  ON 组 12.43–14.31 s，组内波动约 ±10%，大于监测器本身的影响。
  因此不能声称 1 Hz 监测有 5.7% 的“加速”，也不能声称存在可测的
  显著减速；可支持的结论是“1 Hz 采样下未观察到超过噪声水平的开销”。
- 该结论支持将资源剖析与主要吞吐量测量分开执行（本阶段正是这样做的），
  不需要新增性能门禁。

## 7. G5：硬件性能剖析工具可用性

检查结果：

- `nsys`、`ncu` 不在 PATH；
- `C:\Program Files\NVIDIA Corporation\Nsight Systems` 与
  `Nsight Compute` 目录不存在；
- CUDA 13.2 的 `bin` 下没有 `nsys/ncu`。

因此**没有** NVIDIA Nsight Systems/Compute 数据，
不生成 `results/p2/resource/profiler_summary.csv`。
这意味着 kernel 级时间线、launch 数量、DRAM 计数器、occupancy 等
证据当前不可得；P2-H 中相关结论必须标注“当前无法确认”，
而不是用吞吐量反推为已确认事实。本阶段未安装任何大型额外工具，
也未修改系统安全设置。

## 8. 硬件模型更新

`configs/p2/hardware_model.json` 中：

| 字段 | 值 | 定义 |
| --- | ---: | --- |
| `cpu.measured_memory_bandwidth_bytes_s` | 20 089 000 000 | triad、4 线程、128 MiB、5 重复中位数 |
| `gpu.measured_memory_bandwidth_bytes_s` | 93 190 000 000 | d2d_triad、256 MiB、CUDA event、3 pass 合并中位数 |
| `gpu.pcie.measured_d2d_bytes_s` | 104 565 000 000 | d2d_copy、256 MiB |
| `gpu.pcie.measured_h2d_bytes_s` | 12 182 000 000 | h2d pinned、256 MiB、host wall |
| `gpu.pcie.measured_d2h_bytes_s` | 12 385 000 000 | d2h pinned、256 MiB、host wall |

同时保留：

- `theoretical_memory_bandwidth_bytes_s`（CPU 51.2、GPU 256.032）；
- `measured_memory_bandwidth_details`（操作/线程/容量/定义/pass 中位数）；
- `pcie.measured_details`（四种传输的 event 与 wall）；
- `measured_note`（共享 GPU、pageable 驱动开销、PCIe 宽度未读出）；
- `compute_peak_flops = null`（没有可靠的理论计算峰值，Roofline 只画微基准带宽经验参考线）。

## 9. 数据质量与修正记录

1. **监测器最初只测到 Python 父进程**：`psutil.Process.cpu_percent` 对
   动态获取的子进程对象在本机返回 0，导致首轮 G3 样本的进程 CPU≈0.1%。
   改为对进程树 `cpu_times()` 做差分（并归一化到整机百分比），
   用 busy-loop 子进程自检确认（约 100% 单核）。首轮 2 个无效
   monitor CSV 与对应运行被丢弃，G3 全量重跑。
2. **G4 首次单进程 3 次重复**：CPU 条件出现 +34% 的“开销”，
   逐次值显示首轮 OFF 为冷启动 11.2 t/s，且 OFF/ON 分组顺序受
   外部负载漂移影响。改为 5 对交替顺序后得到 −5.7% / +0.2%，
   报告按噪声解释，不采用首轮结论。
3. **`--suite g4` 曾会覆盖 G3 的 `resource_samples.csv` 与图**：
   已在写文件前按 suite 分流；G3 的 752 个样本保持完整。
4. **GPU 微基准单轮噪声**：新增 3 pass × 5 重复聚合，原始 3 个 pass
   文件全部保留；正式值取合并中位数并记录每轮中位数。
5. **triad 校验**：GPU FMA 收缩导致逐位比较失败，改为 1e-5 相对容差；
   同时发现 `d2h_pinned` 会改写 `h_pin` 参考数据，已在 triad 前恢复
   主机参考并重新上传 `d_c`。修正后 135 条设备结果与 180 条 PCIe 结果
   `verified=1`。

## 10. 验收

| 要求 | 状态 |
| --- | --- |
| CPU Copy/Scale/Add/Triad 微基准，≥5 重复 | 完成（100 行） |
| GPU D2D/PCIe/pageable/pinned，≥5 重复、校验、释放 | 完成（315+ 行，3 pass，verified） |
| 中位数、均值、极差 | CSV 逐样本 + 报告表格 + manifest |
| 更新 P2-B 实测带宽且区分理论值 | 完成 |
| G3 四种模式 × 两种负载 × ≥3 重复 | 完成（24 次运行，752 样本） |
| G4 监测开销 | 完成（5 对 × 2 条件） |
| 不把有效带宽说成 DRAM 计数器 | 全报告遵守 |
| Nsight 缺失记录，不生成伪数据 | 完成（无 profiler CSV） |
| 不修改上游、不重编 llama.cpp | 完成 |

结论：G1–G4 均获得可复核的真实数据；G5 因工具缺失不产出数据。
本阶段结果支持 P2-H 进行资源约束分析，但 GPU/CPU 的硬件计数器级
瓶颈仍需后续阶段补充证据。
