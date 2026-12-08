# P3-H 综合分析与图表

## 1. 数据源

全部表格与图表由 CSV/JSON 自动生成，未手工填数：

- `results/p3/analysis/weight_summary.csv`：D1–D3 的进程轮统计。
- `results/p3/analysis/kv_summary.csv`：E2–E4 的进程轮统计。
- `results/p3/analysis/quality_summary.csv`：F1/F2 PPL 与派生指标。
- `results/p3/analysis/speedup_comparison.csv`：相对 F16 与相对同源 Q4_K_M 的两类加速比。
- `results/p3/analysis/repeatability_summary.csv`：内部重复与独立进程统计。
- `results/p3/analysis/pareto_front.csv`：性能、存储、KV 容量与 PPL 的支配关系。
- `results/p3/analysis/quality_budget_sensitivity.csv`、`recommended_configurations.csv`：描述性质量预算场景与推荐。
- `results/p3/figures/figure_manifest.json`：17 张图的来源文件、字节数与说明。

## 2. 统计口径

- 主性能值 = 3 个独立进程轮的均值之中位数；进程内 5 次 repetition 的 SD 单独给出。
- CV、min/max、relative range 均保留；不以最快批次替代全体。
- 缺失指标保持 null，不绘制为零；理论值与实测值分列、分图。
- 加速比分母只使用同模型、同后端、同工作负载、同 batch/线程/FA 的 F16 或 Q4_K_M；P2 历史值只作背景。

## 3. Pareto 与质量预算

- 目标：最大化 decode/prefill 吞吐、最小化文件字节/KV 容量、最小化 PPL。
- 支配定义：A 在所有目标不差于 B，且至少一项严格更好。
- 只有质量指标齐全的可比行参与“性能—质量”Pareto；缺失 PPL 的配置仅参与性能—存储的单独分析。
- 1%/3%/5% PPL 相对变化是描述性场景，不是合格门禁；每个预算取真实测得的最快配置，若无则如实为空。

## 4. 图表

`results/p3/figures/` 至少包含任务书要求的 14 张图（文件大小、有效 BPW、Tensor 类型分布、CPU/GPU PP/TG、上下文扩展、KV 理论 vs 实测、KV 深度扩展、F1/F2 PPL、联合热图、Pareto），并补充内存对照、重复性与交互比三张。

## 5. 结果

17 张图全部由实测数据生成，`figure_manifest.json` 记录来源文件与字节数；没有空图。关键读数：

1. 文件大小（图 01/02）：1.7B 从 F16 的 3.88 GiB 降到 Q2_K 的 0.82 GiB，0.6B 从 1.41 GiB 降到 Q3_K_M 的 0.39 GiB（按 2^20 字节显示，与 P3-C 的字节表一致）。
2. Tensor 类型分布（图 03）：1.7B Q4_K_M 中 Q4_K 66.76%、Q6_K 33.20%；Q2_K 中 Q2_K 44.75%、Q3_K 25.98%、Q6_K 29.21%，说明“预设名≠单一类型”。
3. 权重量化吞吐（图 04–07）：1.7B CPU PP512 峰值在 Q4_K_M（161.05 t/s），CUDA PP512 峰值在 Q8_0（4,251.08 t/s）；CPU TG 从 F16 8.13 升到 Q2_K 33.15，CUDA TG 从 49.45 升到 126.72；0.6B 的最优点分别出现在 Q4_K_M/CUDA TG（192.52）与 Q8_0/CUDA PP（9,059.55）。
4. 上下文扩展（图 08）：CUDA PP 从 p512 的 3,852.62 升到 p2048 的 4,723.32（短测量时钟效应），CPU TG 从 d512 的 20.45 降到 d4096 的 9.90。
5. KV 理论 vs 实测（图 09/15）：4096 上下文 F16/Q8/Q8-Q4/Q4 分别为 448/238/182/126 MiB，实测与理论完全一致；8192 倍半。padding ratio 全为 0.0。
6. KV 深度扩展（图 10）：CPU 1.7B d8192 量化 KV 6.22–7.08 t/s 对 F16 4.77；CUDA 同深度排序受 CV 限制不可判定。
7. PPL（图 11/12）：1.7B Q8_0 14.7999、Q4_K_M 16.4878、Q3_K_M 19.3372、Q2_K 122.23（F16 14.8069）；KV Q4_0/Q4_0 在 c2048/4096 均约 +30%。
8. 联合热图（图 13）：CUDA d4096 下 Q3_K_M+Q4_0 为 116.4 t/s，Q8_0+Q4_0 97.6，Q4_K_M+Q8_0 46.9；交互比（图 17）CPU 0.97–1.16、GPU 0.71–1.19，只作描述。
9. Pareto（图 14）：28 条可比行中 24 条非支配；质量—性能前沿集中在 Q8_0/Q5_K_M 与 Q4_K_M，Q2_K 因 PPL 122.23 被支配。
10. 重复性（图 16）：D1 轮间 CV 中位数 4.0%、E2 为 14.0%；最高 CV 出现在 CUDA PP512（26.3%/27.4%）与 E2 CUDA（最高 59.4%）。

## 6. 结论

- 存储与质量：Q8_0/Q6_K 的 PPL 与 F16 不可区分；Q4_K_M 是可用性与体积的平衡点（1.7B +11.35% PPL、0.6B +7.86%）；Q3_K_M 及以下质量代价陡增，Q2_K 不可用。
- 性能：Decode 在两端都随权重变轻加速，但 CPU 的最优 Prefill 格式（Q4_K_M）与 GPU 的最优 Prefill 格式（Q8_0）不一致；长上下文 CPU Decode 是 KV 量化的主要受益场景（1.3–1.7×），Prefill 上量化 KV 无收益。
- 联合：CPU 上权重与 KV 量化近似可乘（交互比 0.97–1.16）；质量侧存在负交互，Q4_0 KV 的 PPL 代价从 Q8_0 权重的 +30% 放大到 Q3_K_M 的 +79%，低比特权重应保留 Q8_0 V 缓存。
- 推荐：CPU 长上下文用 Q4_K_M 权重 + Q8_0/Q4_0 KV；GPU 用 Q8_0 或 Q4_K_M 权重 + Q8_0 KV；Q2_K 与 Q4_0 KV + Q3_K_M 组合不推荐。所有推荐均为本机实测条件下的描述性结论，GPU 侧小差异受共享设备波动限制。
