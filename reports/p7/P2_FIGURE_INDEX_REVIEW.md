# P7-B3-4：P2 图表索引核查

## 1. 核查范围与方法

核查对象：

```text
results/p2/figures/*.png
results/p2/figures/figure_manifest.json
scripts/p2/plot_results.py
reports/p2/P2_R_CORRECTION_REPORT.md
```

核查方法：

- 统计 `results/p2/figures/` 下全部 PNG 的数量、文件大小、修改时间与 SHA256 前缀。
- 与 `figure_manifest.json` 的 `figures` 列表逐项比对。
- 检查组内是否存在字节完全相同的重复图。
- 按文件名、修改时间和生成脚本判断“历史阶段图”与“P2-R 修正后终版图”。
- 只把适合论文使用、来源可追溯的图表纳入 P7 图表索引；历史阶段图保留但不作为论文图号。

核查时点：2026-12-11。以下文件时间来自文件系统 mtime，仅用于区分批次，不作为实验时间证据。

## 2. 总体结论

`results/p2/figures/` 实际存在 **34 张 PNG**：

| 类别 | 数量 | 时间范围 | 是否在 manifest | 结论 |
|---|---:|---|---|---|
| P2-R 修正后终版图 | 17 | 17:31 | 是 | 论文可用，作为 P2 权威图版 |
| 较早阶段图 | 17 | 14:30–16:04 | 否 | 历史阶段版本，不纳入 P7 图号 |

34 张图的 SHA256 前缀两两不同，**没有字节完全相同的重复图**。因此“34 = 17 + 17”是两批不同版本，而不是 17 张图被重复计数两次。

`figure_manifest.json` 记录 `count = 17`，与 17 张终版图一致。manifest 内部使用绝对本地路径（`D:\Qwen3-course-project\...`）；该历史 manifest 保持原样，不修改、不复制进 P7 索引。P7 索引统一使用资料仓库相对路径。

## 3. 17 张终版图（manifest 内）

这 17 张由 `scripts/p2/plot_results.py` 当前版本生成，修改时间均为 17:31。终端图版清单如下（SHA256 仅列前 12 位）：

| # | 文件名 | 字节 | SHA256 前缀 | 适合论文用途 |
|---:|---|---:|---|---|
| 1 | `reference_pp_comparison.png` | 33,172 | `beebb504a0d0` | CPU/CUDA Prefill 基线；P7 Fig01 数据来源 |
| 2 | `reference_tg_comparison.png` | 38,865 | `c0d38cf8527d` | CPU/CUDA Decode 基线；P7 Fig01 数据来源 |
| 3 | `cpu_thread_scaling.png` | 54,451 | `400e527503dd` | CPU 线程—Prefill；P7 Fig02 数据来源 |
| 4 | `cpu_thread_scaling_tg.png` | 58,004 | `ba0b58bedfb8` | CPU 线程—Decode；P7 Fig02 数据来源 |
| 5 | `cpu_parallel_efficiency.png` | 90,124 | `b47b37024875` | 并行效率；P7 Fig02 的补充证据 |
| 6 | `pcore_ecore_comparison.png` | 42,036 | `3fbff620faef` | P-core/E-core/mixed；P7 Fig03 数据来源 |
| 7 | `offload_pp_curve.png` | 65,316 | `f47c9bcd37e5` | GPU offload—Prefill；P7 Fig04 数据来源 |
| 8 | `offload_tg_curve.png` | 57,157 | `e564603a52c6` | GPU offload—Decode；P7 Fig04 数据来源 |
| 9 | `prefill_length_curve.png` | 48,960 | `753ed60c835b` | Prompt 长度—Prefill；论文附录/支撑材料 |
| 10 | `decode_depth_curve.png` | 62,326 | `55e74d735e41` | 上下文深度—Decode；P7 Fig05 数据来源 |
| 11 | `kv_cache_comparison.png` | 68,930 | `38ad35d86156` | P2 KV 容量对照；支撑材料；P3 Fig10 使用 P3 自己的 KV 数据 |
| 12 | `cpu_memory_bandwidth.png` | 83,105 | `b100ade4c2eb` | CPU 内存带宽微基准；P7 Fig06 数据来源 |
| 13 | `gpu_memory_bandwidth.png` | 74,605 | `63bbc41cd9c1` | GPU 显存带宽微基准；P7 Fig06 数据来源 |
| 14 | `pcie_bandwidth.png` | 37,048 | `3de25a4260da` | PCIe H2D/D2H；P7 Fig06 数据来源 |
| 15 | `resource_comparison.png` | 44,042 | `02b4842c553d` | 资源占用对照；论文附录/支撑材料 |
| 16 | `roofline_cpu.png` | 75,241 | `f7ee3798a895` | P2-R 重绘 CPU Roofline；支撑材料，不单独作为论文主图 |
| 17 | `roofline_gpu.png` | 76,222 | `ee771690bca9` | P2-R 重绘 GPU Roofline；支撑材料，不单独作为论文主图 |

说明：

- `roofline_cpu.png`、`roofline_gpu.png` 是 P2-R 修正后重绘版本。修正报告明确记录：横纵坐标均来自 `theory_vs_measurement.csv` 同一行，缺失工作负载不绘制，计算峰值保持 `null`（[reports/p2/P2_R_CORRECTION_REPORT.md:157](../../reports/p2/P2_R_CORRECTION_REPORT.md)）。P2-R 测试数为 118，不是历史 78。
- P7 的 Fig01–Fig06 不是直接嵌入这 6 组 PNG，而是从相同 CSV 数据重新绘制统一学术风格。因此 P2 终版图是“数据来源与核对图”，P7 图是“论文采用图”，两者不重复编号。

## 4. 17 张较早阶段图（manifest 外）

以下图生成于 14:30–16:04，属于 P2 中途版本或专题诊断图。它们与终版图使用相同或相近的数据族，但命名、口径或版式已被终版替代。保留原文件，不删除、不改写。

| # | 文件名 | 时间 | 字节 | SHA256 前缀 | 与终版的关系 |
|---:|---|---:|---:|---|---|
| 1 | `cpu_speedup.png` | 14:30 | 78,544 | `d2f1ed6301c1` | 被 `cpu_thread_scaling*.png` 替代 |
| 2 | `cpu_threads_pp.png` | 14:30 | 46,094 | `54a0ab6f6e41` | 被 `cpu_thread_scaling.png` 替代 |
| 3 | `cpu_threads_tg.png` | 14:30 | 48,465 | `8cab0dfd83bb` | 被 `cpu_thread_scaling_tg.png` 替代 |
| 4 | `offload_pp_throughput.png` | 14:49 | 50,685 | `a76d9cf415d7` | 被 `offload_pp_curve.png` 替代 |
| 5 | `offload_speedup.png` | 14:49 | 68,165 | `529c76060110` | 被 `offload_*_curve.png` 替代 |
| 6 | `offload_tg_throughput.png` | 14:49 | 49,511 | `713fe6188080` | 被 `offload_tg_curve.png` 替代 |
| 7 | `offload_weight_distribution.png` | 14:49 | 49,062 | `ef974a5d0652` | 专题诊断，终版未保留同类图 |
| 8 | `decode_context_depth.png` | 15:36 | 58,836 | `ed2256f14835` | 被 `decode_depth_curve.png` 替代 |
| 9 | `generation_length_throughput.png` | 15:36 | 45,046 | `c8222a17c8c9` | 专题诊断，终版未保留 |
| 10 | `kv_cache_theory_vs_actual.png` | 15:36 | 52,481 | `41e9022e0940` | 被 `kv_cache_comparison.png` 替代 |
| 11 | `prefill_length_latency.png` | 15:36 | 64,821 | `6606bc9343e1` | 被 `prefill_length_curve.png` 替代 |
| 12 | `prefill_length_throughput.png` | 15:36 | 52,514 | `54110717f38a` | 被 `prefill_length_curve.png` 替代 |
| 13 | `pcie_transfer_bandwidth.png` | 15:42 | 84,389 | `175b99b026d2` | 被 `pcie_bandwidth.png` 替代 |
| 14 | `cpu_utilization_timeline.png` | 16:04 | 98,574 | `508ef099597b` | 时间序列诊断，终版未保留 |
| 15 | `gpu_memory_usage_comparison.png` | 16:04 | 30,757 | `5c266b4a1663` | 被 `resource_comparison.png` 的部分资源对照吸收 |
| 16 | `gpu_utilization_timeline.png` | 16:04 | 147,016 | `648ac539961c` | 时间序列诊断，终版未保留 |
| 17 | `memory_usage_comparison.png` | 16:04 | 35,012 | `b139cf9f457e` | 被 `resource_comparison.png` 替代 |

这些文件不进入 P7 `figure_index.csv`，但保留在 `results/p2/figures/` 作为历史资产。P7 不删除、不覆盖、不改名。

## 5. 是否为不同版本、重复图或 P2-R 前后图

| 判断 | 结论 |
|---|---|
| 是否重复图 | 不是。34 个 SHA256 前缀均不同 |
| 是否不同版本 | 是。17 张 17:31 终版 vs 17 张 14:30–16:04 阶段版 |
| 是否 P2-R 前后图 | 主要是版本迭代；Roofline 两张明确为 P2-R 修正后重绘 |
| 是否相同数据 | 多数同数据族；部分阶段图使用旧版式或旧口径，不能与终版逐点混用 |
| 是否可用同一索引 | 否。只索引论文实际采用图；历史阶段图单独记录在本报告 |

## 6. 最终论文采用建议

**采用 P7 统一重绘图**：Fig01–Fig06 使用 P2 CSV 数据重新绘制，保证与 P3–P6 图风格一致。这样不会把 P2 历史 PNG 与 P7 图混成两套图号。

**P2 终版图作为来源与核对材料**：

- `reference_pp_comparison.png`、`reference_tg_comparison.png` → Fig01。
- `cpu_thread_scaling.png`、`cpu_thread_scaling_tg.png`、`cpu_parallel_efficiency.png` → Fig02。
- `pcore_ecore_comparison.png` → Fig03。
- `offload_pp_curve.png`、`offload_tg_curve.png` → Fig04。
- `decode_depth_curve.png` → Fig05。
- `cpu_memory_bandwidth.png`、`gpu_memory_bandwidth.png`、`pcie_bandwidth.png` → Fig06。
- `prefill_length_curve.png`、`kv_cache_comparison.png`、`resource_comparison.png`、`roofline_cpu.png`、`roofline_gpu.png` → 论文支撑材料/附录，不单列为正文图号。

**不采用**：17 张较早阶段图。它们不是错误数据，但版式或口径已被终版替代；论文正文若需要，只引用终版或 P7 重绘版。

## 7. 对 P7 图表索引的影响

- `reports/p7/figure_index.csv` 只登记 P7 实际采用的 21 张实验图和 6 张机制图。
- P2 终版 17 张图不重复登记为 P7 图号，但在本报告第 3 节保留完整文件名、哈希前缀与用途映射，满足来源追溯。
- 不把 manifest 中的绝对本地路径写入 P7 索引；P7 索引路径全部相对资料仓库根目录。
- P2 历史测试计数统一采用 P2-R 的 118；旧计数 78 只在勘误 B0-E1 中说明。
