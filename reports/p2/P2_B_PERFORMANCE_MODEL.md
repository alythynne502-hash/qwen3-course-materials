# P2-B 理论性能模型（初版）

- 生成时间：2026-12-07
- 对应阶段：P2-B（理论性能模型初版）
- 输入：真实 GGUF 元数据（P2-B `results/p2/model`）、真实硬件调查（P2-B `results/p2/environment/hardware_actual.json`）、Intel/NVIDIA 官方规格页
- 输出：`configs/p2/hardware_model.json`、`results/p2/theory/*.csv`（5 个）
- 证据分级：A=本机直接测量；B=由测量值按明确公式推导；C=厂商官方规格/模型元数据；D=显式假设（未验证）

本阶段只建立可参数化的理论模型，不产生新的实测数据。所有理论值均标注依据；无法核实的信息保持 `null`，不做虚构。

## 1. 硬件模型

### 1.1 CPU（Intel Core i7-13620H）

| 项目 | 数值 | 证据 | 来源 |
| --- | --- | --- | --- |
| 核心/线程 | 10 物理核（6 P + 4 E）/ 16 逻辑 | A/C | `GetSystemCpuSetInformation`；Intel ARK |
| P 核最大睿频 | 4.90 GHz | C | Intel ARK |
| E 核最大睿频 | 3.60 GHz | C | Intel ARK |
| 内存类型/通道 | DDR4-3200 / 2 通道 | C | Intel ARK（本机 SMBIOS 亦为 DDR4-3200） |
| 已装内存 | 2 × 8 GiB Samsung M471A1G44CB0-CWE | A | SMBIOS（`hardware_actual.json`） |
| 理论内存带宽 | 51.2 GB/s | B | 2 通道 × 3200 MT/s × 8 B；通道交织未单独验证（D） |
| 实测内存带宽 | `null` | — | 留待 P2-G 微基准 |
| FP32 峰值算力 | `null` | — | Intel ARK 不公布 FLOPS，P2-B 不做架构假设 |

实际逻辑核分布（A，`GetSystemCpuSetInformation`）：P 核 LPI 0–11（6 核超线程），E 核 LPI 12–15。ggml 报告的指令集能力为 SSE3/SSSE3/AVX/AVX2/F16C/FMA（来自 P1 日志，A）。注意：这只说明编译后端启用并运行了 AVX2 路径，不能据此断言每个算子都实际使用 AVX2。

### 1.2 GPU（NVIDIA GeForce RTX 4060 Laptop GPU）

| 项目 | 数值 | 证据 | 来源 |
| --- | --- | --- | --- |
| 显存 | 8188 MiB | A | nvidia-smi |
| 计算能力 | 8.9 | A | nvidia-smi |
| CUDA 核心 | 3072 | C | NVIDIA 笔记本规格表 |
| 显存类型/位宽 | GDDR6 / 128-bit | C | NVIDIA 笔记本规格表 |
| 显存时钟 | 8001 MHz | A | nvidia-smi `clocks.mem` |
| 理论显存带宽 | 256.03 GB/s | B | 8001 MHz × 2（GDDR6 DDR）× 128 bit / 8；**推导值，非实测** |
| 实测显存带宽 | `null` | — | 留待 P2-G |
| PCIe 拷贝带宽 | `null` | — | 规格仅列 Gen 4，实际链路与带宽留待 P2-G |
| FP32 峰值算力 | `null` | — | 笔记本规格表未公布，不作推断 |

### 1.3 说明

- `configs/p2/hardware_model.json` 中被 `performance_model.py` 读取的实测字段（`measured_memory_bandwidth_bytes_s`）当前为 `null`，P2-G 完成后回填。
- 理论带宽不是可达带宽；报告与后续分析统一区分“理论值/推导值/实测值”。

## 2. 计算量模型

符号：d=隐藏维，f=FFN 维，h/h_kv=Q/KV 头数，d_k/d_v=头维，L=层数，V=词表。乘加按 2 FLOPs 计。

- 投影：Q `2·d·h·d_k`，K `2·d·h_kv·d_k`，V `2·d·h_kv·d_v`，O `2·h·d_v·d`
- FFN（SwiGLU）：`6·d·f`（gate/up/down 各 2·d·f）
- Prefill 注意力：`h·(d_k+d_v)·S·(S+1)`（因果掩码理想半三角）
- Decode 注意力：`2·h·(d_k+d_v)·C`（C=当前上下文长度）
- 输出层：`2·d·V`（仅最后位置）

参数全部来自真实 GGUF（C）：1.7B 为 d=2048、f=6144、L=28、V=151936、h=16、h_kv=8、d_k=d_v=128；0.6B 为 d=1024、f=3072，其余相同。

### 2.1 理论 FLOPs（GFLOP）

| 模型 | 上下文 | Prefill 总量 | Decode 单 token |
| --- | ---: | ---: | ---: |
| 1.7B | 128 | 363.3 | 3.470 |
| 1.7B | 512 | 1473.9 | 3.558 |
| 1.7B | 1024 | 3007.2 | 3.676 |
| 1.7B | 2048 | 6254.3 | 3.911 |
| 1.7B | 4096 | 13470.1 | 4.380 |
| 0.6B | 128 | 114.9 | 1.221 |
| 0.6B | 512 | 481.4 | 1.309 |
| 0.6B | 1024 | 1022.6 | 1.427 |
| 0.6B | 2048 | 2285.5 | 1.662 |
| 0.6B | 4096 | 5532.7 | 2.131 |

明细见 `results/p2/theory/model_compute.csv`（投影/FFN/注意力/输出分项）。

## 3. KV Cache

`bytes = L · C · h_kv · (d_k·b_k + d_v·b_v)`，默认 b_k=b_v=2（F16 KV）。

| 上下文 | 1.7B KV | 0.6B KV |
| ---: | ---: | ---: |
| 128 | 14.0 MiB | 14.0 MiB |
| 512 | 56.0 MiB | 56.0 MiB |
| 1024 | 112.0 MiB | 112.0 MiB |
| 2048 | 224.0 MiB | 224.0 MiB |
| 4096 | 448.0 MiB | 448.0 MiB |

两个模型 KV 相同，因为层数（28）、KV 头数（8）、头维（128）一致；差异只在权重与计算量。512 上下文下 KV 仅占 1.7B 解码每步读取字节的约 5%，4096 时约 29%。实际 KV 分配受 `n_ctx` 与 `-ctk/-ctv` 影响，P2-F 将区分“理论容量”与“实际占用”。

## 4. 算术强度与 Roofline

定义：`AI = FLOPs / 读取字节`；字节 = 权重存储字节（排除 `token_embd.weight`，因其按行读取）+ 当前上下文理论 KV 字节。

| 模型 | 上下文 | Prefill AI (FLOP/B) | Decode AI (FLOP/B) |
| --- | ---: | ---: | ---: |
| 1.7B | 512 | 1270.4 | 3.07 |
| 1.7B | 4096 | 8573.0 | 2.79 |
| 0.6B | 512 | 1071.0 | 2.91 |
| 0.6B | 4096 | 6429.5 | 2.48 |

结论（模型层面）：

- Decode 的 AI 约 2.5–3.1 FLOP/B，远低于本机 CPU/GPU 的机器平衡点（FP32 算力/带宽通常 > 10），因此 decode 属于**访存受限**，上限由可达到的有效带宽决定。
- Prefill 的 AI 随 S 线性增长（512 时已 > 1000 FLOP/B），理论上更可能落在计算侧；但本机 FP32 峰值未核实，**不能确认为计算受限**，P2-B 也不给出计算时间上界。

Roofline 推导的 CPU/GPU 传输时间下界（仅内存项，使用推导带宽）：

| 场景（1.7B，C=512） | 读取字节 | CPU 时间下界 | CPU token/s 上界 | GPU 时间下界 | GPU token/s 上界 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Decode 单 token | 1.160 GB | 22.7 ms | 44.1 | 4.53 ms | 220.7 |

这是理想上界，不含算力、启动开销、WDDM 拷贝与调度损失。`roofline_estimates.csv` 中算力峰值列全为 `null`，下界仅由带宽项给出。

## 5. 异构 Offload 权重分布

按 llama.cpp 实际语义（`src/llama-model.cpp:1923-1948`）：offload 单元 = 重复层 + 输出层，共 29 个；请求 `-ngl n` 时最后 `min(n,29)` 个单元放 GPU，输入层始终在 CPU。输出层含 Q6_K 的 `output.weight`（约 255 MiB）与 `output_norm`，因此**层数占比 ≠ 权重占比**。

下表统一使用 **decode-active 权重** 作分母（全部张量减去始终留在 CPU 的 `token_embd.weight`），表示真实参与每 token 计算的权重中有多少字节在 GPU：

| `-ngl` | 1.7B GPU 占 decode-active 权重 | 0.6B GPU 占 decode-active 权重 |
| ---: | ---: | ---: |
| 0 | 0.00% | 0.00% |
| 4 | 31.92% | 40.29% |
| 8 | 42.90% | 49.91% |
| 12 | 53.87% | 59.53% |
| 16 | 64.50% | 68.87% |
| 20 | 75.13% | 78.22% |
| 24 | 86.11% | 87.84% |
| 28 | 97.08% | 97.46% |
| 29 | 100.00% | 100.00% |

说明：`-ngl 8` 并不代表 8/29 的权重在 GPU（按 decode-active 分母为 42.9%/49.9%）。`-ngl 29` 的 100% 只表示所有 **decode-active** 张量已上 GPU；若以 GGUF 全部存储字节为分母（含始终在 CPU 的 token embedding），上限是 86.3%（1.7B）/81.7%（0.6B）。两种分母都存在于 `heterogeneous_estimates.csv`（`estimated_gpu_decode_active_fraction` 与 `estimated_gpu_storage_fraction`），引用时必须写明。该表未计入激活与 KV 的传输，串行 CPU+GPU 时间估计的传输项在 `heterogeneous_estimates.csv` 中保持空。

## 6. 与 P1 实测的初步对照（合理性检查，非 P2 正式基线）

P1 冒烟配置为 `-p 128 -n 32 -r 3`，TG 从空上下文开始，平均上下文很短；此处只用于验证理论模型的数量级，不作为 P2 结论。以 C≈32 计算：

| 用例（P1） | 实测 TG (tok/s) | 带宽上界 (tok/s) | 实测/上界 |
| --- | ---: | ---: | ---: |
| 1.7B CPU | 27.08 | 46.3 | 58.5% |
| 1.7B CUDA ngl=99 | 59.13 | 231.7 | 25.5% |
| 0.6B CPU | 68.90 | 129.8 | 53.1% |
| 0.6B CUDA ngl=99 | 121.05 | 649.2 | 18.6% |

由 P1 prefill 吞吐反推的有效算力（`实测 tok/s × 每 token FLOPs`，A 测量 + B 推导）：1.7B CPU ≈ 0.53 TFLOP/s，1.7B GPU ngl=99 ≈ 7.2 TFLOP/s，0.6B CPU ≈ 0.68 TFLOP/s，0.6B GPU ngl=99 ≈ 6.6 TFLOP/s。

解释与待验证假设（不作为结论）：

1. Decode 远低于带宽上界，尤其 GPU（约为上界的 1/4–1/5）。可能原因包括小 batch GEMV 无法充分占满显存带宽、Q4_K 反量化开销、WDDM 环境、桌面共享 GPU、逐层 kernel 启动开销。
2. CPU 实测约为上界的 53%–59%，符合“有效带宽低于理论带宽”的预期，需 P2-G 实测 STREAM/Triad 后量化差距。
3. P1 冒烟时 GPU 与桌面共享，标准差偏大；P2-C 起的正式实验需记录背景负载与重复次数。

## 7. 局限与待测项

| 项目 | 当前状态 | 计划 |
| --- | --- | --- |
| CPU/GPU 实测带宽 | `null` | P2-G Copy/Scale/Add/Triad 与 CUDA D2D/H2D/D2H |
| PCIe 实际链路与拷贝带宽 | `null` | P2-G CUDA 拷贝微基准 |
| FP32 峰值算力 | `null` | 不做推断；如需，P2-G 可加计算微基准，否则保持参数化 |
| 激活传输字节 | 未建模 | P2-E 用 TPS/B 与 offload 证据间接分析 |
| KV 实际占用 | 仅理论容量 | P2-F 记录实际分配与使用 |
| 理论带宽可达比例 | 未知 | P2-G/P2-H 用实测有效带宽修正 |

## 8. 产物清单

| 文件 | 内容 |
| --- | --- |
| `scripts/p2/performance_model.py` | 计算量/KV/AI/offload 模型 |
| `configs/p2/hardware_model.json` | 硬件模型（实测/推导/未知分离） |
| `results/p2/theory/model_compute.csv` | Prefill/Decode FLOPs 分项，2 模型 × 5 上下文 |
| `results/p2/theory/kv_cache_estimates.csv` | KV 理论容量 |
| `results/p2/theory/arithmetic_intensity.csv` | 算术强度 |
| `results/p2/theory/roofline_estimates.csv` | Roofline 参数化结果（算力峰值 null） |
| `results/p2/theory/heterogeneous_estimates.csv` | `-ngl` 的 decode-active/存储两种权重占比与 CPU/GPU 权重字节 |

## 9. 本阶段状态

P2-B 完成：硬件模型、计算量模型、KV、算术强度、Roofline 参数化、offload 权重分布均已生成并与 P1 实测做了数量级对照。未知硬件参数未被填充为确定值；实测带宽与 PCIe 指标留待 P2-G。下一步进入 P2-C（实验执行工具与参考实验）。
