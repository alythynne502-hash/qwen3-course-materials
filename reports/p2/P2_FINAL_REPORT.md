# P2 最终报告：基于 CPU-GPU 异构架构的 Qwen3 推理性能分析与优化

- 执行日期：2026-12-07
- 推理引擎：官方 llama.cpp b12855（commit 9a278b02），未修改源码
- 主模型：Qwen3-1.7B Q4_K_M；辅模型：Qwen3-0.6B Q4_K_M
- 阶段报告：`P2_B_PERFORMANCE_MODEL.md`、`P2_C_MEASUREMENT_TOOLS.md`、
  `P2_D_CPU_EXPERIMENT.md`、`P2_E_OFFLOAD_EXPERIMENT.md`、
  `P2_F_CONTEXT_EXPERIMENT.md`、`P2_G_RESOURCE_ANALYSIS.md`、
  `P2_H_BOTTLENECK_ANALYSIS.md`
- 最终状态：`P2_COMPLETE`（可选 profiler 缺失已明确记录，不影响主要结论）

---

## 1. 研究目标与范围

P2 在 P1 已完成的 Windows CPU/CUDA 部署基础上，回答四个问题：

1. Qwen3 推理在 CPU-only、GPU 全 offload、部分 offload 下的实际性能是多少；
2. CPU 线程数、P/E 核类型与 SMT 如何影响 Prefill（PP）与 Decode（TG）；
3. 上下文长度、KV Cache 与 offload 层数如何改变吞吐；
4. 理论带宽/FLOPs 模型与实测差多少，瓶颈落在哪里，下一阶段应优化什么。

范围边界：

- 只测量，不修改 llama.cpp 任何上游跟踪文件，不重新编译 P1 之外的选项；
- 不做量化算法、kernel 实现或调度器源码改动（留给 P3/P4）；
- 理论值与实测值分开存储：`configs/p2/hardware_model.json` 中
  `theoretical_*` 与 `measured_*` 字段不混用；
- 不可得参数保持 `null`，不以型号名或推测值填充；
- 单机非隔离环境，结论以同批次内比较和多 pass 中位数为主。

---

## 2. 实验环境

| 项目 | 实测配置 |
| --- | --- |
| CPU | Intel Core i7-13620H，6 P-core（SMT）+ 4 E-core，16 逻辑处理器 |
| 内存 | 15.65 GiB 可用，DDR4-3200，2 × 8 GiB Samsung M471A1G44CB0-CWE |
| GPU | NVIDIA GeForce RTX 4060 Laptop GPU，8188 MiB，计算能力 8.9 |
| GPU 驱动 / CUDA | 610.91 / CUDA Toolkit 13.2（nvcc 13.2.78） |
| 系统 | Windows x64 10.0.26300，Visual Studio 18（MSVC 19.51） |
| Python | 3.11（`D:\Program Files\Python311\python.exe`） |
| llama.cpp | b12855，commit 9a278b02，CPU 与 CUDA 两个构建 |

模型（参数全部由本地 GGUF 元数据直读，不采用网络二手规格）：

| 模型 | 文件字节 | GGUF 存储元素 | 逻辑参数（tie 校正） | 层数 | hidden | FFN | Q/KV 头 | head_dim | 上下文上限 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen3-1.7B Q4_K_M | 1,282,439,328 | 2,031,739,904 | 1,720,574,976 | 28 | 2048 | 6144 | 16/8 | 128 | 32768 |
| Qwen3-0.6B Q4_K_M | 484,219,808 | 751,632,384 | 596,049,920 | 28 | 1024 | 3072 | 16/8 | 128 | 40960 |

两个 GGUF 的源配置均为 `tie_word_embeddings=true`，但 GGUF 文件仍分别存储
`token_embd.weight` 与 `output.weight`（量化类型可不同）。因此“逻辑参数”按
`存储元素 − output 权重元素` 计算，不代表两块量化矩阵在物理上共享存储；
旧的 `parameter_count` 字段是 GGUF 存储元素数，不能直接当作原模型参数量。
张量计数 311（Q4_K 169、Q6_K 29、F32 113）。
统一基准参数为 `-p 512 -n 128 -t 6 -b 2048 -ub 512 -r 5 -nopo 1`；
`-nopo 1` 关闭 no-op offload，使 `-ngl` 成为唯一 offload 变量。

环境是非隔离单机：桌面程序、WSL 与浏览器持续占用 CPU/GPU，
GPU 基线显存约 3346 MiB、外部利用率 22%–100%。该事实直接影响
重复性，已写入所有阶段报告的已知限制。

---

## 3. llama.cpp 体系结构分析

源码结论来自本机 `D:\Qwen3-course-project\llama.cpp`（9a278b02）。
完整调用链与行号见 `docs/p2/source_execution_path.md`，
计算图与后端分析见 `docs/p2/architecture_analysis.md`。

### 3.1 Qwen3 计算图

单层路径：RMSNorm → QKV 投影 → QK-Norm（Qwen3 特有）→ RoPE →
GQA Attention（16 Q 头 / 8 KV 头）→ 输出投影 → 残差 →
RMSNorm → SwiGLU FFN（gate/up/down）→ 残差。
28 层后接 final norm 与 lm_head。0.6B 与 1.7B 共用同一实现，
仅 hidden/FFN 宽度不同，因此层数、KV 头数与 head_dim 完全一致。

### 3.2 Prefill 与 Decode 的差异

| 维度 | Prefill | Decode |
| --- | --- | --- |
| 输入 | S 个 token（按 `-b/-ub` 分块） | 每步 1 token（llama-bench） |
| 矩阵乘形态 | S × d × W，大矩阵乘 | 1 × d × W，矩阵-向量 |
| Attention | 因果 S×S | 1×C（C 为已有上下文） |
| 量化 kernel | `mmq`（大 batch） | `mmvq`（`mul_mat_vec_q`） |
| 瓶颈倾向 | 计算密集，GPU 并行收益大 | 访存受限，逐层流式读权重/KV |

### 3.3 调度与 offload

- CUDA 后端按量化类型选择 `mmq`/`mmvq` kernel；
- `ggml_backend_sched_split_graph` 按张量所在后端切图，
  各 split 串行执行，跨后端插入拷贝；
- 权重优先留在其所在后端；
- `-ngl` 的分配单元是“输出层 + 28 个重复层”共 29 个：
  `llama-model.cpp:1923–1948` 先计算 `i_gpu_start`，再逐层选择 buffer；
- 日志的 “offloaded N/29 layers” 来自同一逻辑，`token_embd` 始终在 CPU。
  按 GGUF 全部存储字节计，1.7B 最大 GPU 权重占比 86.3%、0.6B 为 81.7%；
  若分母改用 decode-active 权重（不含 token embedding），则为 100%。
  两个比例分母不同，引用时必须写明。

### 3.4 KV Cache

`llama-kv-cache.cpp` 按 `kv_size × n_embd_k_gqa` 预分配 K/V Tensor。
理论字节 = `2 × L × C × h_kv × d_head × bytes`（f16 每元素 2 B）。
1.7B 与 0.6B 的 KV 头配置相同，因此同上下文容量下 KV 字节相同；
实测预分配值与理论值逐项一致（见第 8 章）。

---

## 4. 理论性能模型

`scripts/p2/performance_model.py` 基于 GGUF tensor inventory 计算：

- 每层 projection/FFN/attention FLOPs 与总 FLOPs；
- 权重字节（不含 `token_embd`）与理论 KV 字节；
- 算术强度（FLOP/Byte）；
- 工作负载级估计字节与“估计字节 / 实测时间”的有效带宽（不是硬件计数器）。

关键输入与结果：

| 项目 | 数值 | 性质 |
| --- | ---: | --- |
| CPU 理论带宽 | 51.2 GB/s | 2 × 3200 MT/s × 8 B，推算 |
| GPU 理论带宽 | 256.032 GB/s | 128 bit × 8001 MHz × 2 / 8，推算 |
| CPU 实测 triad（4 线程） | 20.089 GB/s | 实测，应用层有效带宽 |
| GPU 实测 d2d_triad（256 MiB） | 93.19 GB/s | 实测，3 pass 中位数 |
| GPU 实测 d2d_copy | 104.565 GB/s | 实测 |
| CPU/GPU FP32 峰值 | `null` | 未公开，不推断 |

1.7B 算术强度（context 512）：

| 模式 | FLOPs | 假设字节 | FLOP/Byte |
| --- | ---: | ---: | ---: |
| Prefill | 1.474e12 | 1.160e9 | 1270.4 |
| Decode | 3.558e9 | 1.160e9 | 3.07 |

context 4096 时，Prefill 强度升至 8573 FLOP/Byte，Decode 降至 2.79 FLOP/Byte：
上下文越长，Decode 每 token 读入的 KV 越多，理论上更偏向访存侧；
但在缺少计算峰值与 DRAM 计数器时，不能确认实际受限类型。

由于算力峰值不可得，Roofline 只画 `y = AI × 微基准带宽` 的经验参考线，
并显式标注 “compute peak unavailable”。`results/p2/theory/roofline_estimates.csv`
中 `cpu/gpu_compute_peak_flops` 为空，没有用 0 或猜测值代替；
参考线不是硬件上界或下界。

---

## 5. 参考性能

主参考批次 `results/p2/reference/repeat1/`（5 次重复）：

| 模型 | 条件 | PP (t/s) | TG (t/s) |
| --- | --- | ---: | ---: |
| 1.7B | CPU 构建，ngl0 | 134.18 | 18.26 |
| 1.7B | CUDA 构建，ngl0 | 114.73 | 18.79 |
| 1.7B | CUDA 构建，ngl8 | 141.14 | 22.73 |
| 1.7B | CUDA 构建，ngl99 | 8058.35 | 150.90 |
| 0.6B | CPU 构建，ngl0 | 344.91 | 45.94 |
| 0.6B | CUDA 构建，ngl0 | 304.26 | 48.46 |
| 0.6B | CUDA 构建，ngl99 | 18722.68 | 316.49 |

同模型、同构建内比值：

| 对比 | 1.7B PP | 1.7B TG | 0.6B PP | 0.6B TG |
| --- | ---: | ---: | ---: | ---: |
| CUDA ngl0 / CPU | 0.855× | 1.029× | 0.882× | 1.055× |
| CUDA ngl99 / CUDA ngl0 | 70.24× | 8.03× | 61.54× | 6.53× |

结论：

- CUDA 构建在 ngl0 时与 CPU 构建几乎等价，PP 甚至略低；
  “后端可执行”不等于加速，收益来自权重 offload；
- 全 offload 的 PP 加速（70.2×/61.5×）远大于 TG（8.0×/6.5×），
  与 P1 的方向一致；具体倍数受实验长度与后台负载影响，P2 不复现固定数字；
- 跨 pass 重复性显示共享机器噪声不可忽略：1.7B ngl99 PP 的四次
  pass 为 6145、8058、2851、2764 t/s（range 117.7%），TG 为
  104.4、150.9、76.4、83.7 t/s（range 79.2%）。因此只使用同批次内比值，
  绝对吞吐不作跨日比较。

重复性明细见 `results/p2/reference/repeatability_summary.csv`，
失败记录为 0（`failures.json` 为空数组）。

---

## 6. CPU 并行性能

### 6.1 线程扩展（1.7B，`-p 512 -n 128`，5 重复）

| 线程 | PP (t/s) | PP 加速 | PP 效率 | TG (t/s) | TG 加速 | TG 效率 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 38.56 | 1.00 | 1.00 | 8.50 | 1.00 | 1.00 |
| 2 | 76.14 | 1.97 | 0.99 | 12.96 | 1.52 | 0.76 |
| 4 | 111.71 | 2.90 | 0.72 | 18.33 | 2.16 | 0.54 |
| 6 | 133.79 | 3.47 | 0.58 | 18.81 | 2.21 | 0.37 |
| 8 | 142.43 | 3.69 | 0.46 | **19.60** | **2.30** | 0.29 |
| 10 | 143.34 | 3.72 | 0.37 | 16.89 | 1.99 | 0.20 |
| 12 | 139.17 | 3.61 | 0.30 | 13.91 | 1.64 | 0.14 |
| 16 | **159.04** | 4.12 | 0.26 | 15.02 | 1.77 | 0.11 |

- PP 在 6 线程后进入平台，6→16 线程仅 +19%，效率从 0.58 降到 0.26；
- TG 在 8 线程达到峰值 19.60 t/s，之后因同步与调度开销下降；
- “16 线程 PP 最高”来自 E-core 与 SMT 的额外吞吐，不是线性扩展。

### 6.2 核心类型与亲和性（1.7B，6 线程基准）

| 条件 | 掩码 | PP (t/s) | TG (t/s) | 相对 P1 PP | 相对 P1 TG |
| --- | --- | ---: | ---: | ---: | ---: |
| P1（单 P-core） | 0x1 | 38.74 | 8.83 | 1.00 | 1.00 |
| E1（单 E-core） | 0x1000 | 13.30 | 4.75 | 0.34 | 0.54 |
| P4 | 0x55 | 141.29 | 20.67 | 3.65 | 2.34 |
| E4 | 0xF000 | 57.84 | 15.09 | 1.49 | 1.71 |
| P6 | 0x555 | 190.51 | 21.43 | 4.92 | 2.43 |
| P12（含 SMT） | 0xFFF | 200.00 | 23.48 | 5.16 | 2.66 |
| M10（混合） | 0xF555 | 178.43 | 19.81 | 4.61 | 2.24 |
| M16（全部） | 0xFFFF | 195.58 | 23.67 | 5.05 | 2.68 |

- 单线程 P-core 对 E-core：PP 2.91×，TG 1.86×；
- 固定 6 个物理 P-core 时，开启 SMT（P12 vs P6）PP +5.0%、TG +9.6%；
- 所有掩码的线程实际绑定均通过采样验证（`verified=True`），
  不是仅按枚举顺序假设 P/E 编号。

---

## 7. CPU-GPU 异构与 offload

### 7.1 1.7B offload 扫描（E1）

| `-ngl` | PP (t/s) | TG (t/s) |
| ---: | ---: | ---: |
| 0 | 146.79 | 23.04 |
| 4 | 168.77 | 30.02 |
| 8 | 180.84 | 35.03 |
| 12 | 243.88 | 41.42 |
| 16 | 301.60 | 47.93 |
| 20 | 421.51 | 75.51 |
| 24 | 772.43 | **95.29** |
| 28 | 1863.15 | 91.81 |
| 99 | **2825.61** | 94.03 |

### 7.2 0.6B offload 扫描（E2）

| `-ngl` | PP (t/s) | TG (t/s) |
| ---: | ---: | ---: |
| 0 | 418.47 | 65.72 |
| 7 | 470.96 | 87.91 |
| 14 | 637.28 | 96.43 |
| 22 | 1386.16 | 125.87 |
| 99 | **6515.77** | **210.66** |

解释与证据：

- offload 证据日志确认请求层数与实际放置层数一致：
  1.7B ngl8 实际 8 单元，ngl99 实际 29 单元，GPU 占 GGUF 存储字节 86.3%；
  0.6B ngl22 实际 22 单元，ngl99 实际 29 单元，占存储字节 81.7%；
- 1.7B 在 ngl28 时 28 个重复层已上 GPU，但输出层仍在 CPU；
  ngl99 额外 offload 输出层，使 PP 从 1863 跃升到 2826 t/s，
  TG 基本持平（91.81 → 94.03），说明输出层对 PP 的矩阵乘更关键；
- 1.7B TG 在 ngl24（95.29）后不再随层数上升，ngl28 反而略降（91.81），
  提示部分 offload 的跨后端同步/拷贝成本已接近收益上限；
- PCIe 微基准（256 MiB，墙钟）：H2D pageable 8.37 GB/s、pinned 12.18 GB/s；
  D2H pageable 8.01 GB/s、pinned 12.39 GB/s。pinned 拷贝约为 pageable 的 1.5 倍，
  但推理时的实际传输字节未被 tracing，因此只能作为间接证据。

---

## 8. 上下文与 KV Cache

### 8.1 Prefill 长度（1.7B）

| prompt | CPU ngl0 | CUDA ngl8 | CUDA ngl99 |
| ---: | ---: | ---: | ---: |
| 128 | 83.44 | 205.71 | 2345.17 |
| 512 | 145.31 | 207.23 | 2868.65 |
| 1024 | 137.75 | 186.37 | 2846.59 |
| 2048 | 124.77 | 155.15 | 6576.95 |
| 4096 | 102.97 | 142.21 | 7223.66 |

CPU-only 在 512 处最高，之后随长度下降；全 offload 随长度上升，
因为 GPU 并行度随 batch 增大而提高。ngl8 介于两者之间，受跨后端切换影响。
2048/4096 的 GPU 跳变与共享 GPU 的后台负载及分块调度有关，
报告只记录实测，不将其解释为单一因素。

### 8.2 Decode 深度（1.7B）

| 深度 | CPU ngl0 | CUDA ngl8 | CUDA ngl99 |
| ---: | ---: | ---: | ---: |
| 128 | 24.77 | 36.09 | 85.48 |
| 512 | 20.73 | 32.64 | 86.11 |
| 1024 | 18.26 | 27.86 | 60.16 |
| 2048 | 15.05 | 14.34 | 71.97 |
| 4096 | 9.36 | 11.70 | 56.73 |

CPU decode 从 128 到 4096 深度保留 0.378（9.36/24.77），
与“每步读取的 KV 随深度线性增长”一致；全 offload 保留 0.664，
因为权重读取仍占主导，KV 增量被更大的 GPU 带宽部分吸收。
ngl8 在 2048 深度出现低于 CPU 的情况，属于部分 offload 的拷贝/同步成本，
不是稳定最优配置。

### 8.3 生成长度（1.7B，深度 512）

| n_gen | CPU ngl0 | CUDA ngl99 |
| ---: | ---: | ---: |
| 32 | 13.98 | 54.49 |
| 64 | 19.80 | 67.09 |
| 128 | 19.94 | 61.85 |
| 256 | 20.01 | 81.75 |

短生成（32）包含固定启动/预热摊薄不足，吞吐偏低；128 以上趋于稳定。

### 8.4 0.6B 上下文对照

| 条件 | CPU ngl0 | CUDA ngl99 |
| --- | ---: | ---: |
| PP 128 | 492.46 | 8816.68 |
| TG depth 128 | 55.28 | 136.07 |
| PP 1024 | 290.61 | 6207.77 |
| TG depth 1024 | 36.52 | 111.00 |
| PP 4096 | 194.38 | 10406.20 |
| TG depth 4096 | 12.76 | 107.72 |

### 8.5 KV Cache 实测与理论

| 容量 | 理论 KV | 日志预分配 | 相对误差 |
| ---: | ---: | ---: | ---: |
| 1024 | 112 MiB | 112 MiB | 0% |
| 4096 | 448 MiB | 448 MiB | 0% |

两个模型、CPU/CUDA/部分 offload 条件下预分配字节均与理论一致
（f16 K/V）。这里比较的是“预分配容量”，不是当前 token 的实际使用量。

---

## 9. 硬件资源分析

### 9.1 CPU 内存带宽微基准

| 线程 | triad (GB/s) |
| ---: | ---: |
| 1 | 12.498 |
| 2 | — |
| 4 | **20.089** |
| 6 | 16.414 |
| 10 | 18.130 |
| 16 | 17.865 |

4 线程达到最高 20.09 GB/s，仅为理论 51.2 GB/s 的 39.2%；
6/10/16 线程的非单调性在共享机器上可重复出现，未做平滑或删点。
该值是应用层有效带宽（3 流），不是 DRAM 计数器总量。

### 9.2 GPU 带宽与 PCIe

| 测试 | 结果 | 说明 |
| --- | ---: | --- |
| d2d_triad 256 MiB，3 pass 中位 | 93.19 GB/s | 单 pass 中位 63.74/97.57/94.53 |
| d2d_copy | 104.565 GB/s | 设备内拷贝 |
| H2D pinned | 12.182 GB/s（墙钟） | 256 MiB，含驱动开销 |
| H2D pageable | 8.369 GB/s（墙钟） | 需驱动暂存 |
| D2H pinned | 12.385 GB/s（墙钟） | — |
| D2H pageable | 8.005 GB/s（墙钟） | — |

单 pass 分散度（63.7–97.6 GB/s）直接证明 GPU 与桌面/WSL 共享；
因此采用 3 pass 全部样本的中位数，并保留每 pass 中位数。

### 9.3 资源占用（G3，每条件 3 次，采样窗口含加载）

| 条件 | 工作负载 | 吞吐 (t/s) | 进程 CPU(%) | GPU 利用率(%) | GPU 显存(MiB) | 功耗(W) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| CPU 6 线程 | decode | 16.99 | 35.6 | 24.0 | 3347 | 8.1 |
| CPU 6 线程 | prefill | 117.68 | 36.4 | 51.0 | 3346 | 13.1 |
| CPU 8 线程 | decode | 15.85 | 47.6 | 22.0 | 3347 | 10.7 |
| CPU 8 线程 | prefill | 126.02 | 48.5 | 25.0 | 3347 | 15.8 |
| CUDA ngl8 | decode | 26.20 | 36.4 | 36.5 | 4228 | 20.5 |
| CUDA ngl8 | prefill | 139.39 | 36.2 | 19.0 | 4256 | 19.1 |
| CUDA ngl99 | decode | 57.03 | 5.3 | 97.0 | 4926 | 50.9 |
| CUDA ngl99 | prefill | 6060.36 | 25.8 | 100.0 | 5046 | 58.4 |

- CPU-only 时 GPU 利用率仍有 22%–51%，显存保持 3346 MiB，
  这是桌面环境基线，不是推理占用；
- 全 offload decode 的进程 CPU 降至 5.3%，GPU 利用率 97%，
  瓶颈明确转移到 GPU；
- 部分 offload（ngl8）两边都不饱和，CPU 36%、GPU 36.5% 左右，
  与跨后端串行执行和拷贝等待相符；
- GPU 显存在 ngl99 时约 4.9–5.0 GiB，扣除 3.35 GiB 基线后
  模型相关占用约 1.6 GiB，与 1.7B Q4_K_M 权重规模一致。

### 9.4 监测开销（G4）

5 组 OFF/ON 交替配对，off 与 on 各 1 进程，比较 TG 中位吞吐：

| 后端 | OFF (t/s) | ON (t/s) | 差异 |
| --- | ---: | ---: | ---: |
| CPU | — | — | −5.65% |
| CUDA | — | — | +0.20% |

交替配对后差异落在噪声范围，说明 `ResourceMonitor`（0.5 s 间隔，
psutil + nvidia-smi）未对吞吐造成可测的系统性影响。首版 3 次分组
测量曾得到 CPU +34% 的伪“开销”，已作废并以本表替代。

### 9.5 Profiler 缺口（G5）

本机未安装 NVIDIA Nsight Systems/Compute，缺少 kernel 时间线、
launch gap 与 DRAM 计数器。因此：

- 不生成 profiler CSV，不用推测数据填空；
- kernel 启动开销、实际 PCIe 流量只能标为“无法确认”或“间接证据”；
- 该缺口不阻塞 P2 的吞吐级结论，但限制 P4 的 kernel 级优化。

---

## 10. 理论与实测对比

`results/p2/analysis/theory_vs_measurement.csv` 用“整个工作负载的估计字节
（权重 + KV）除以实测工作负载时间”得到有效带宽，再与同设备微基准比较：

| 模型 | 模式 | 上下文深度 | 实测 (t/s) | 有效带宽 | 微基准参考 | 比值 | 评价 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| 1.7B | CPU TG | 0 | 18.26 | 20.25 GB/s | 20.09 | 101% | 参考行 |
| 1.7B | CPU TG | 512 | 20.73 | 24.21 GB/s | 20.09 | 121% | 比值 >1，不能证明计算受限 |
| 1.7B | CPU TG | 4096 | 9.36 | 14.78 GB/s | 20.09 | 74% | KV 增大后下降 |
| 1.7B | CUDA ngl99 TG | 0 | 150.90 | 167.34 GB/s | 93.19 | 180% | 微基准为经验参考 |
| 1.7B | CUDA ngl99 TG | 512 | 86.11 | 100.55 GB/s | 93.19 | 108% | 比值 >1 |
| 1.7B | CUDA ngl99 TG | 4096 | 56.73 | 89.56 GB/s | 93.19 | 96% | 接近参考值 |
| 1.7B | CPU PP | 512 | 134.18 | 0.304 GB/s | 20.09 | 1.5% | 模型不适用微基准比较 |
| 1.7B | CUDA ngl99 PP | 512 | 2868.65 | 6.50 GB/s | 93.19 | 7.0% | 模型不适用微基准比较 |

解释：

- Prefill 在 batch 内复用同一份权重，耗时主要来自并行矩阵乘；
  “逐 token 流式读权重”的模型不适用，有效带宽低于微基准并不代表
  PP 是带宽受限，也不能据此判定为计算受限（计算峰值仍为 `null`）。
- TG 的比值 >1 可能来自模型字节低估、缓存复用、访问模式/字节定义差异
  或运行状态差异；它只说明微基准不是严格上/下界。
- GPU TG depth0 的 167.34 GB/s 是推导峰值 256.032 GB/s 的 65.4%，
  且随深度增加降至 89.56 GB/s；这是“GPU decode 受显存带宽约束”的
  间接证据，但缺少 DRAM 计数器，不能确认其余损失构成。
- 所有有效带宽均为“模型估计”，不是 DRAM 计数器读数。

### 10.1 证据分级

| 结论 | 证据 | 等级 |
| --- | --- | --- |
| CPU 线程扩展与 TG 峰值在 8 线程 | 直接测量，5 重复 | 直接测量支持 |
| P-core 单线程显著快于 E-core（PP 2.91×） | 直接测量，掩码验证 | 直接测量支持 |
| 全 offload PP 加速远大于 TG | 直接测量，同批次比值 | 直接测量支持 |
| 部分 offload 受传输/同步限制 | 吞吐曲线 + PCIe 微基准，无 tracing | 间接证据支持 |
| CPU decode 受带宽约束 | 吞吐 + triad，归因为间接 | 间接证据支持 |
| GPU decode 受带宽约束 | 吞吐 + d2d 经验参考 | 间接证据支持 |
| KV 随深度增长拖慢 decode | 深度扫描 + KV 分配日志 | 直接测量支持（归因间接） |
| kernel 启动是瓶颈 | 无 profiler | 当前无法确认 |

---

## 11. 优化方向

`results/p2/analysis/optimization_candidates.csv` 给出六个候选，
每项包含观察问题、支持证据、方向、预期指标、后续验证与限制。

| 候选 | 目标 | 主要证据 | 验证指标 |
| --- | --- | --- | --- |
| 模型权重量化（P3） | 降低 decode 权重字节 | CPU 20.25、GPU 167.34 GB/s（模型估计） | tokens/s、模型大小、质量差 |
| KV Cache 量化（P3） | 降低长上下文 KV 与 attention 成本 | F2 深度保留 0.378、KV 理论与实测一致 | depth 2048/4096 的 tokens/s、KV MiB |
| PP/TG 分阶段线程配置（P4） | 阶段化选择线程数 | D1 线程曲线（PP/TG 最优不同） | 同设置下 PP/TG t/s |
| P-core/E-core 调度（P4） | 改善核心放置 | D3 经掩码验证的 P/E 差异 | 固定负载下 PP/TG 与功耗 |
| CPU-GPU 自适应 offload（P4） | 降低部分 offload 停顿 | E1/E2 曲线、PCIe 微基准 | ngl 4–24 的 PP/TG、GPU 利用率 |
| Kernel 级优化（后续） | 提升小矩阵 GPU 效率 | G3 资源时间线，无 kernel 计数 | GPU decode t/s、launch gap |

优先级建议：P3 先做量化格式与 KV 量化（收益路径清晰、可独立验证）；
P4 先做线程/亲和性策略（已有 A 级证据），再做 offload 调度；
kernel 级结论需先安装 Nsight 并补齐时间线，否则不宣称因果。

---

## 12. 测试结果

### 12.1 测试套件

| 套件 | 文件 | 结果 |
| --- | --- | ---: |
| P2 | `tests/p2/test_analysis.py` | 通过 |
| P2 | `tests/p2/test_benchmark_runner.py` | 通过 |
| P2 | `tests/p2/test_model_metadata.py` | 通过 |
| P2 | `tests/p2/test_performance_model.py` | 通过 |
| P2 | `tests/p2/test_resource_monitor.py` | 通过 |
| P1 回归 | `tests/p1/`（5 个 test 文件） | 27 通过 |

命令：

```powershell
"D:\Program Files\Python311\python.exe" -m pytest tests/p2 -q
"D:\Program Files\Python311\python.exe" -m pytest tests/p1 -q
```

P2 测试覆盖：GGUF 元数据解析、理论模型计算、llama-bench JSON 解析与
条件构造、结果分析表生成、资源监视器（含子进程 CPU 时间差、
GPU 解析失败降级、CSV 字段）。测试不访问网络、不启动真实模型。
P1 的 27 个测试全部保持通过，P1 产物未被覆盖。

### 12.2 产物完整性

- 17 张 H 阶段分析图由 CSV/JSON 经 `plot_results.py` 生成，
  `figure_manifest.json` 记录 17 条路径；另有 P2-D~G 脚本直接生成的
  17 张阶段图（如线程扩展、offload 曲线、资源时间线）；
- 每个阶段目录含 `run_manifest.json`、原始输出与 stdout/stderr；
- 参考实验 `failures.json` 为空；
- `run_p2.py` 提供统一入口，默认拒绝覆盖已有主输出，
  `--resume` 跳过、`--force` 才允许重跑。

---

## 13. 文件修改清单

本阶段只在 `qwen3-course-materials` 内新增/修改文件，
`D:\Qwen3-course-project\llama.cpp` 没有任何未提交修改，未重新编译。

新增：

```text
configs/p2/                  experiment_config.json, hardware_model.json,
                             no_host_probe.json, op_offload_probe.json
docs/p2/                     architecture_analysis.md, metric_definitions.md,
                             references.md, source_execution_path.md
scripts/p2/                  13 个脚本（inspect/performance_model/benchmark_runner/
                             thread_affinity/resource_monitor/run_* /analyze/plot/run_p2）
tests/p2/                    5 个 pytest 文件
tools/p2/                    cpu_memory_bandwidth.cpp, cuda_memory_bandwidth.cu
results/p2/                  model, theory, reference, cpu, offload, context,
                             microbench, resource, analysis, figures
reports/p2/                  P2_B ~ P2_H 与 P2_FINAL_REPORT.md
logs/                        p2_analyze.log, p2_g3_resource.log,
                             p2_g4_overhead.log, p2_microbench_3pass.log
```

修改：

- `README.md`：在保留全部 P1 内容的前提下，追加 P2 体系结构分析、
  实验配置、理论模型、运行方法、数据与图表、已知限制、后续方向七节；
- `docs/p2/references.md`：修正 CPU 带宽依据为 DDR4-3200 双通道
  （2 × 3200 MT/s × 8 B = 51.2 GB/s），并统一 i7-13620H 官方链接。

未修改：`.gitignore` 与既有忽略规则、P1 脚本与结果、llama.cpp 上游文件；
未写入凭据；未推送远程仓库。

---

## 14. 已知限制

1. **非隔离单机**：桌面、WSL、浏览器占用 CPU/GPU，跨批次绝对吞吐差异大
   （参考条件 range 8%–118%）；报告只用同批次比值与多 pass 中位数。
2. **GPU 共享**：微基准是有效下限，不是 GDDR6 峰值；单 pass 中位
   63.7–97.6 GB/s 的分散度已如实保留。
3. **无 profiler**：未安装 Nsight Systems/Compute，无 kernel 时间线、
   launch gap 与 DRAM 计数器；kernel 级瓶颈不可确认。
4. **PCIe 链路宽度不可读**：`nvidia-smi` 不给出实际宽度，
   只报告实测 pinned/pageable 带宽，不宣称 Gen4 ×N。
5. **理论模型简化**：忽略激活读写、反量化、padding、kernel 效率与
   内存控制器行为；有效带宽是估计值，绝对百分比有误差。
6. **范围限制**：只测两个 Qwen3 Q4_K_M 模型、f16 KV、Windows x64、
   上下文至 4096；未覆盖其他量化、KV 量化、多 batch/并发服务。
7. **功耗与频率**：WDDM 下 GPU 功耗/显存读数受驱动管理影响；
   未修改电源计划、BIOS、核心配置或 GPU 功耗上限。

---

## 15. 最终状态

**`P2_COMPLETE`**

已完成的验收项：

- P2-B 理论模型：FLOPs、字节、算术强度、KV、带宽参考，理论/实测分离；
- P2-C 参考性能：两个模型 × CPU/CUDA × ngl0/8/99，含重复性与失败记录；
- P2-D CPU：线程扩展、P/E 核、SMT、混合亲和性，掩码全部验证；
- P2-E offload：1.7B 9 档 + 0.6B 5 档扫描，offload 证据日志；
- P2-F 上下文/KV：prefill 长度、decode 深度、生成长度、0.6B 对照、
  KV 理论与预分配一致；
- P2-G 资源：CPU/GPU/PCIe 微基准、8 条件资源采样、监测开销、profiler 缺口；
- P2-H 分析：H1–H6 对照、证据分级、五个优化候选；
- P2-I 交付：17 张分析图（另有 17 张阶段图）、78 个 P2 测试 + 27 个 P1 回归通过、
  README 七节、本报告、本地提交（不推送）。

残留项均为已记录的可选增强：Nsight 时间线、传输 tracing、
更多量化/上下文条件。它们不改变 P2 的吞吐级结论，已作为 P3/P4 输入。
