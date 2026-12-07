# P2-R 理论建模与实验分析修正报告

- 执行日期：2026-12-07
- 阶段：P2-R0 ~ P2-R8
- 范围：只修正理论、统计口径、理论—实测对应与瓶颈表述；不重跑 P2 性能实验，不进入 P3/P4

## 1. 任务背景

P2 已完成 Qwen3-1.7B/0.6B 在 CPU/CUDA 上的参考性能、线程扩展、核心类型、
GPU offload、上下文/KV、微基准与资源监测，并形成阶段报告和最终报告。
独立审查随后指出若干理论语义与证据表述问题，主要涉及：

- TG 上下文深度与实测工作负载对应；
- GPU offload 的层分配与权重分母；
- GGUF 存储元素数与原模型参数量的区别；
- Prefill 有效带宽模型；
- Roofline 坐标是否来自同一工作负载；
- 跨批次波动与执行计数口径；
- 将“比值超过微基准”误读为计算受限或带宽饱和。

P2-R 的目标是逐项核实、做最小必要修正，并重新生成受影响的派生数据、
图表和报告。本阶段**没有重新执行**参考、线程、offload、上下文、微基准或
资源监测实验，也没有新增配对探针；原始测量记录保持不动。

## 2. 实际源码与环境

| 项目 | 实际值 |
| --- | --- |
| 上游 llama.cpp | b12855，commit `9a278b02b83d476d7c9758c8c91e32392f896e66` |
| 上游工作树 | 未修改；`git status` 为空 |
| 资料仓库 | `qwen3-course-materials`，P2 提交 `e6d6d66` |
| Python | 3.11（`D:\Program Files\Python311\python.exe`） |
| 主模型 | Qwen3-1.7B Q4_K_M，GGUF 文件 1,282,439,328 B |
| 辅助模型 | Qwen3-0.6B Q4_K_M，GGUF 文件 484,219,808 B |
| 原始数据 | `results/p2/` 下已有 llama-bench/llama-cli 原始输出、CSV/JSON 与日志 |
| 源配置 | ModelScope 仅下载 726 B 的 `config.json`，不下载高精度权重 |

源配置 provenance 保存在 `results/p2/model/source/sources.json`：
Qwen3-1.7B revision `ba167483...`，Qwen3-0.6B revision `0ce186d9...`。
两份配置均经 `hidden_size`、`vocab_size`、层数、Q/KV 头数、FFN 宽度与 GGUF
元数据逐项核对后才用于 `tie_word_embeddings` 判断。

## 3. 问题逐项核实

| 问题编号 | 原审查问题 | 是否属实 | 实际原因 | 修复方式 | 证据 |
|---|---|---|---|---|---|
| P0-1 | TG 上下文深度错误 | 属实 | 旧分析用 `requested_context - 128` 推断深度，导致独立 TG128 与 depth512 混淆 | 引入 A/B/C 工作负载定义，depth 直接取 `n_depth`；选择/校验均拒绝跨工作负载替代 | `theory_vs_measurement.csv` 的 `n_depth`、`visible_context_start/end`；`test_independent_tg_not_matched_to_depth_512` 等 |
| P0-2 | GPU offload 分配语义 | 部分属实 | 层窗口规则已按源码实现，但旧模型只暴露一个“权重比例”，在 decode-active 与存储分母间混用，且未显式记录输出层/输入层状态 | 新增 `offload_allocation` 与两种显式分母；报告统一标注分母 | `offload_allocation(0/1/8/28/29/99)`；E3 buffer 与理论 0.00% 误差 |
| P0-3 | 模型参数统计语义 | 属实 | 旧 `parameter_count` 实为 GGUF 全部 Tensor 元素数 | 区分存储元素、逻辑参数、存储字节；保留兼容字段并注明含义 | 1.7B 2,031,739,904 → 1,720,574,976；0.6B 751,632,384 → 596,049,920 |
| P1-1 | Prefill 有效带宽模型 | 属实 | 旧逻辑把每 token 字节模型套到 Prefill，权重被 batch 复用，导致虚高或不可比 | Prefill 改为“活跃权重读一次 + prompt KV 写一次”的整负载模型 | 1.7B PP512 估计字节 1,160,177,664；有效带宽 0.3041 GB/s（CPU） |
| P1-2 | Roofline 数据点 | 属实 | 绘图从 `model_compute.csv` 取 FLOPs、从另一行取字节/吞吐，工作负载可能错配 | 横纵坐标均直接取 `theory_vs_measurement.csv` 同一行；缺失即跳过 | `plot_roofline()`；`test_roofline_coordinates_use_matching_workload` |
| P1-3 | 跨批次波动 | 属实 | 原报告只列 pass 值，未系统区分内部重复/进程/批次 | 扩展统计字段并新增 60 对审查表；保留原 `range_pct` 定义 | `repeatability_summary.csv`、`repeatability_audit.csv` |
| P1-4 | 瓶颈过度归因 | 属实 | 多处把 ratio>1 写成“计算受限”，把微基准写成“下限/上界” | 改为四类证据等级；明确 ratio>1 的多种可能原因；删除计算受限结论 | H/Final/B 报告；`ratio_note` |
| P1-5 | P1 日志归档 | 部分属实/已解决 | 早期 `build/` 日志被忽略；后续提交已将关键日志归档到受跟踪路径 | 核实当前 tracked 状态；P2-R 未再修改日志 | `git ls-files` 可见 `results/p1/build/*.log`、`logs/msvc_smoke.log` 等 |

结论：审查中的 P0-1、P0-3、P1-1、P1-2、P1-3、P1-4 是真实缺陷；
P0-2 是实现与文档口径不完整，而非层窗口公式完全错误；
P1-5 已在前序交付中解决，当前无需再改。

## 4. 模型参数统计修正

| 项目 | Qwen3-1.7B | Qwen3-0.6B |
| --- | ---: | ---: |
| 标称规模 | 1.7B | 0.6B |
| GGUF 存储元素 `stored_tensor_elements` | 2,031,739,904 | 751,632,384 |
| Tensor 存储字节 `tensor_storage_bytes` | 1,276,487,680 | 478,268,416 |
| `token_embd.weight` 元素 | 311,164,928 | 155,582,464 |
| `output.weight` 元素 | 311,164,928 | 155,582,464 |
| 逻辑参数 `logical_parameter_count` | 1,720,574,976 | 596,049,920 |
| `tie_word_embeddings` | true | true |
| 权重共享证据 | 源 `config.json` + 架构字段与 GGUF 元数据全部一致 | 同左 |

逻辑参数按 `存储元素 − output 元素` 计算，依据写入
`logical_parameter_count_basis`。这不表示两块量化矩阵物理共享存储：
GGUF 中 `token_embd.weight` 与 `output.weight` 分别存储，且量化类型可不同。
兼容字段 `parameter_count` 仍等于存储元素数，文档与报告已注明其含义。
源配置校验不通过或缺少布尔 `tie_word_embeddings` 时，逻辑参数保持 `null`。

## 5. GPU offload 修正

上游位置：`src/llama-model.cpp:1923-1948`。
规则为 `i_gpu_start = max(L + 1 - ngl, 0)`、
`act_gpu_layers = min(ngl, L + 1)`；层号 `L` 是输出层；
输入 embedding 始终留在 CPU；`ngl > 0` 时输出层位于 GPU 窗口末端。

1.7B 理论行为（MiB 为 GPU model buffer 理论值）：

| 请求 ngl | 实际单元 | Transformer | 输出层 | 起始层 | GPU MiB | 存储占比 | decode-active 占比 |
| ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: |
| 0 | 0 | 0 | 否 | 29 | 0.00 | 0.00% | 0.00% |
| 1 | 1 | 0 | 是 | 28 | 255.22 | 20.00% | 23.17% |
| 8 | 8 | 7 | 是 | 21 | 450.60 | 37.01% | 42.90% |
| 28 | 28 | 27 | 是 | 1 | 1019.81 | 83.77% | 97.08% |
| 29 | 29 | 28 | 是 | 0 | 1050.43 | 86.29% | 100.00% |
| 99 | 29（封顶） | 28 | 是 | 0 | 1050.43 | 86.29% | 100.00% |

0.6B 的存储/decode-active 占比：ngl0 0/0、ngl1 26.69%/32.66%、
ngl8 40.78%/49.91%、ngl28 79.62%/97.46%、ngl29 与 ngl99 均为 81.70%/100%。

E3 实际 buffer：1.7B ngl0/4/8/12/16/20/24/28/99 与 0.6B ngl0/7/14/22/99
全部与理论值相对误差 0.00%；`-ngl 99` 日志显示 27 repeating 是显示口径
（`n_gpu-1`），实际为 28 层 + 输出层，GPU KV 56 MiB 也证明 28 层在 GPU。
修正前的主要问题是“100%”与“86.3%”口径混用；修正后同时报告两种分母，
并明确输入 embedding 不计入 GPU。

## 6. 理论与实测对应修正

| 工作负载 | 实际测量语义 | 理论与字节 | token 数 |
|---|---|---|---|
| PP512 | `-p 512 -n 0`，prompt 处理 | 活跃权重读一次 + prompt KV 写一次 | 512 |
| 独立 TG128 | `-p 0 -n 128 -d 0`，空上下文 decode | 每 token 读活跃权重 + 可见 KV + 写 1 KV | 128 |
| TG128@depth512 | 先不计时 prefill 到 512，再生成 128 | 首个计时 token 可见 513，末 token 640，均值 576.5 | 128 |
| TG128@depth4096 | 先不计时 prefill 到 4096，再生成 128 | 首个计时 token 可见 4097，末 token 4224，均值 4160.5 | 128 |

修正点：

- 删除按 `requested_context - 128` 反推深度的逻辑；
- PP/TG 的行必须同时匹配 model、backend、ngl、prompt、generation、depth；
- `cuda_ngl0` 的 depth 实验没有数据时保持 `measurement_unavailable`，
  不用独立 TG128 或 depth512 代替；
- 0.6B 的 depth512 在 CPU/ngl0/ngl99 均无行，`cuda_ngl8` 的 PP/TG 全缺，
  `cuda_ngl0` depth4096 也缺，均保留 `null`；
- 1.7B `cuda_ngl0` depth512/4096 无行，保持不可用。

当前 `theory_vs_measurement.csv` 共 32 行，22 行有真实测量，10 行不可用。
每行保留 `measurement_source`、`measurement_condition_id` 与原始
`measurement_provenance`（avg_ts、avg_ns、stddev、repetitions 等）。

## 7. 带宽及 Roofline 修正

模型：

- Prefill：`active_weights + KV(prompt)`，权重在 batch 内只读一次；
- Decode 序列：`n_gen × active_weights + Σ KV(visible) + n_gen × KV(1)`；
- 算术强度：同一工作负载的估计 FLOPs / 估计字节；
- 有效带宽：同一工作负载估计字节 / 实测工作负载时间。

1.7B 关键结果：

| 工作负载 | 估计字节 | AI (FLOP/B) | 有效带宽 | 微基准 | 比值 |
| --- | ---: | ---: | ---: | ---: | ---: |
| CPU PP512 | 1.160e9 | 1270.37 | 0.3041 GB/s | 20.089 | 0.015 |
| CPU TG128 depth0 | 1.419e11（序列） | 3.116 | 20.2463 GB/s | 20.089 | 1.008 |
| CPU TG128 depth4096 | 2.021e11（序列） | 2.784 | 14.7846 GB/s | 20.089 | 0.736 |
| CUDA ngl99 PP512 | 1.160e9 | 1270.37 | 6.5003 GB/s | 93.19 | 0.070 |
| CUDA ngl99 TG128 depth0 | 1.419e11（序列） | 3.116 | 167.3397 GB/s | 93.19 | 1.796 |
| CUDA ngl99 TG128 depth4096 | 2.021e11（序列） | 2.784 | 89.5602 GB/s | 93.19 | 0.961 |

解释与限制：

- Prefill 的权重被复用，“每 token 读一遍权重”不成立，所以 PP 的
  有效带宽不能与微基准直接比较；它既不证明带宽受限，也不证明计算受限。
- 比值 >1 的可能原因写入 `ratio_note`：模型字节低估、cache 复用、
  访问模式不同、字节定义不同、运行状态不同；不据此判定 compute-bound。
- 微基准是特定条件下的经验参考，不是严格上/下界；GPU d2d 结果来自共享 GPU。
- 计算峰值保持 `null`；Roofline 只画 `y = AI × B_microbenchmark` 参考线。
- 图已重绘：`results/p2/figures/roofline_cpu.png`、`roofline_gpu.png`，
  横纵坐标均来自同一行 `theory_vs_measurement.csv`，缺失工作负载不绘制。
- 剩余理论假设：忽略激活、attention 中间量、反量化、batch 切分与 kernel 效率；
  KV 按 f16 理论容量计算；所有字节均为模型估计，不是 DRAM 计数器。

## 8. 实验重复性

- 配置核实：参考、offload、上下文批次的关键命令行字段已逐批对照；
  主参考条件命令行一致，GPU 资源状态由已有 G3 采样记录，不用推断补空。
- 统计扩展：`repeatability_summary.csv` 原有列和 `range_pct` 定义保留，
  新增 `n_batches/minimum/maximum/median/mean/standard_deviation/
  coefficient_of_variation/max_min_ratio/relative_range`；
  `relative_range=(max-min)/mean`，并注明原口径 `range_pct=(max-min)/median×100`。
- 审查表：`repeatability_audit.csv` 共 60 对批次比较，记录已知配置差异、
  已知资源差异、未知因素与说明；不做因果归因。

示例（0.6B ngl99，同命令行、不同批次）：

| 工作负载 | pass1 | repeat1 | final | 均值 | CV | relative_range |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| PP | 18477.79 | 18722.68 | 6869.75 | 14690.07 | 0.4611 | 0.8069 |
| TG | 309.60 | 316.49 | 135.86 | 253.98 | 0.4030 | 0.7112 |

可确认因素：final 批次 GPU 利用率均值 65.2%、显存 3465 MiB，
repeat1 为 5.5%、3305 MiB；命令行相同。无法确认因素：外部负载的瞬时构成、
热/频率状态、进程放置与内存压力。不能把全部差异武断归因于后台负载。
同批次加速比仍在同一批次内计算；跨批次只做描述性比值，不作为基线或 gate。

未执行补充配对实验：已有 `offload_evidence.csv`、各批 raw 输出、G3/G4 资源
记录与审查表足以说明比较关系；重跑会引入新的时间变量，不符合“最小修正”。

## 9. 实验执行统计

| 项目 | 结果 | 说明 |
| --- | ---: | --- |
| 最终逻辑条件 | 176 | 由 13 个最终数据集组件精确求和 |
| 成功进程 | 195 | manifest 122 + G3 24 + G4 20 + KV 8 + evidence 14 + microbench 4 + env 3 |
| 内部重复测量 | 1329 | 最终数据集 720 + 附加参考 170 + G3 单样本 24 + 微基准 415 |
| 作废运行 | 14 | G3 首轮 8（4 条件 × 2 负载，由报告推断）+ G4 首版 6 |
| 超时尝试 | 2 | context 首次 30 分钟、offload 首次 10 分钟 |
| 复用条件 | 38 | context F1 15 + F2 15 + F3 8 |
| 最终未完成条件 | 0 | 指最终数据集没有未处理缺口，不等于全程无失败 |

与 P2 原报告的差异：原报 183 个成功进程和 1327 次内部重复。
183 混用了“进程”和“G4 条件组”粒度；按保留 raw 的一致口径复算为 195。
1327 与 1329 差 2，与 2 个被丢弃的 G3 样本一致，但仅凭保留文件不能完全证明。
两项均同时保留原报告值与复算值，未改写旧报告数字。
`failures.json=[]` 只表示 runner 无未处理异常；作废与超时记录在阶段报告/manifest。

## 10. 瓶颈分析修正

| 候选 | 证据等级 | 关键观测 | 不能确认 |
| --- | --- | --- | --- |
| CPU Decode | 间接证据支持 | TG depth0 20.25 GB/s ≈ triad 20.09（101%） | 真实 DRAM 饱和；归因依赖模型估算 |
| GPU Decode | 间接证据支持 | 167.34 GB/s ≈ 推导峰值 65.4%；G3 util 97% | DRAM 计数器、kernel occupancy |
| Prefill | 间接证据支持 | PP 高 AI、权重复用、GPU util 100% | 计算峰值缺失，不能确认计算受限 |
| CPU 异构核心 | 直接测量支持 | P1/E1 单线程 PP 38.74/13.30、TG 8.83/4.75；默认 t6 未落在 P-core | 默认线程具体核心放置；其他机器可迁移性 |
| GPU offload | 间接证据支持 | 同批 PP 1.23×→19.25×；TG 24→28 非单调 | 同步/传输的具体占比 |
| KV Cache | 间接证据支持 | depth4096 保留 0.378；KV 容量≠流量 | KV 读取在深度效应中的占比 |
| PCIe 传输 | 间接证据支持 | pinned H2D 12.2 GB/s；部分 offload 曲线 | 每 token 传输字节与停顿时间 |
| Kernel 启动 | 当前无法确认（仅理论推测） | 无 launch 数/时间线 | 是否存在 launch 瓶颈 |

优化候选已补齐为六项：模型权重量化、KV Cache 量化、PP/TG 分阶段线程配置、
P-core/E-core 调度、CPU-GPU 自适应 offload、Kernel 级优化。每项写入
`optimization_candidates.csv` 的 observed_problem、supporting_evidence、
proposed_direction、expected_metric、required_future_validation、limitations，
并保留 `do_not_claim`。本阶段不实施这些优化。

## 11. P3/P4 后续研究依据

已有证据支持：

- P3：Decode 权重读取规模与低 AI 是量化/KV 量化的直接动机；CPU/GPU
  有效带宽估计与 GGUF 实际字节已量化。
- P4：线程扩展、P/E 差异是直接测量；offload 曲线与资源证据支持
  自适应放置/重叠研究，但必须先补 transfer tracing。
- P4：PP/TG 分阶段线程配置有直接测量依据；需先确认上游是否已支持分开设置。

仍需补充测量：

- DRAM/GDDR 硬件计数器与 kernel profiler（Nsight Compute/Systems）；
- 推理期 PCIe 传输字节与停顿；
- 量化变体的真实吞吐与质量；
- 更多 prompt 长度与重复批次，验证线程最优值稳定性。

## 12. 测试与回归

| 命令 | 结果 |
| --- | --- |
| `python -m compileall -q scripts/p2 tests/p2` | 通过 |
| `python -m pytest tests/p2 -q` | 118 passed，0 failed，0 skipped（7.94 s） |
| `python -m unittest discover -s tests/p1 -v` | 27 passed（0.018 s） |

测试记录：`results/p2/review/test_results.json`。
新增测试覆盖：存储元素/逻辑参数、tie 未知不猜测、相同形状不证明共享、
offload 部分字节归属、独立 TG 不匹配 depth512、缺失深度保持 null、
Roofline 同行坐标、ratio>1 不判 compute-bound、重复性批次保留、
relative_range 定义、资源缺失不推断。没有删除原有有效测试，
失败断言未改成无意义断言，也未增加无条件跳过。

## 13. 文件修改清单

| 文件 | 修改位置 | 修改内容 | 修改原因 | 验证方式 |
|---|---|---|---|---|
| `scripts/p2/inspect_model.py` | `parameter_statistics`、`load_source_config`、`inspect_model`、`main` | 新增存储元素/逻辑参数/字节/源配置字段 | P0-3 | 元数据测试、实际 JSON |
| `scripts/p2/performance_model.py` | offload、prefill/decode 访存、roofline | 显式分配规则、两种权重分母、工作负载字节模型 | P0-2、P1-1 | 单元测试、theory CSV |
| `scripts/p2/analyze_results.py` | 数据校验、工作负载选择、理论对照、重复性、瓶颈、候选 | 重写映射与统计；32 行理论对照；8 瓶颈；6 候选 | P0-1、P1-1~4、R5/R6 | 118 项测试、CSV |
| `scripts/p2/plot_results.py` | `plot_roofline` | 同行取 AI/FLOPs，缺失跳过 | P1-2 | 重绘 PNG、人工核对 |
| `tests/p2/test_model_metadata.py` | 参数统计类 | 存储/逻辑/tie/字节测试 | P0-3 | pytest |
| `tests/p2/test_performance_model.py` | decode 序列、访存、roofline、offload | 新语义预期 | P0-1/P0-2/P1-1 | pytest |
| `tests/p2/test_analysis.py` | 选择、对照、重复性 | 工作负载与统计测试 | P0-1/P1-2/P1-3 | pytest |
| `README.md` | P2 理论、限制、新增 P2-R 小节 | 修正口径，记录命令与限制 | R8 | 人工核对 |
| `docs/p2/metric_definitions.md` | 计算量与带宽 | 工作负载级有效带宽、比值限制、参数口径 | R6 | 人工核对 |
| `reports/p2/P2_B_PERFORMANCE_MODEL.md` | offload 权重表、AI 段 | 双分母、去掉计算受限断言 | R2/R6 | 与 CSV 对照 |
| `reports/p2/P2_C_MEASUREMENT_TOOLS.md` | offload 比例、参数表述 | 标注 decode-active；存储元素措辞 | R2/R1 | 人工核对 |
| `reports/p2/P2_D_CPU_EXPERIMENT.md` | 带宽归因段 | 改为方向性证据 | R6 | 人工核对 |
| `reports/p2/P2_E_OFFLOAD_EXPERIMENT.md` | 证据表、结论 | 存储/decode-active 分母 | R2 | 与 evidence 对照 |
| `reports/p2/P2_G_RESOURCE_ANALYSIS.md` | Roofline 注 | 经验参考线 | R5 | 人工核对 |
| `reports/p2/P2_H_BOTTLENECK_ANALYSIS.md` | H4/H5/H6/产物表 | 新数值、四类证据、六候选 | R5/R6 | 与 analysis CSV 对照 |
| `reports/p2/P2_FINAL_REPORT.md` | 参数表、offload、带宽、证据等级、优化 | 全面口径修正 | R1/R2/R5/R6 | 人工核对 |
| `reports/p2/P2_R_CORRECTION_REPORT.md` | 全文 | 本报告 | R8 | — |
| `results/p2/model/*_metadata.json`、`model_summary.json` | 新增字段 | 参数统计修正 | P0-3 | 测试与复算 |
| `results/p2/model/source/` | 新文件 | 两份 config.json + provenance | P0-3 | 字段校验 |
| `results/p2/theory/*.csv`（5 个） | 重新生成 | offload 双分母、工作负载字节 | P0-2/P1-1 | 复算 AI |
| `results/p2/analysis/*.csv`（5 个）、`run_manifest.json` | 重新生成 | 32 行对照、8 瓶颈、6 候选 | P0-1~P1-4 | 测试与计数 |
| `results/p2/reference/repeatability_summary.csv` | 扩展列 | 批次统计 | P1-3 | 定义测试 |
| `results/p2/figures/roofline_*.png`、`figure_manifest.json` | 重绘 | 同行坐标、参考线 | P1-2 | 人工查看 |
| `results/p2/review/repeatability_audit.csv` | 新文件 | 60 对批次审查 | R5 | 行数核对 |
| `results/p2/review/execution_accounting.json` | 新文件 | 176/195/1329 复算 | R5 | 组件求和 |
| `results/p2/review/test_results.json` | 新文件 | 测试记录 | R7 | 实际输出 |

`performance_comparison.csv`、`context_kv_summary.csv` 也因重新生成而更新，
变化来自工作负载映射和新增列，不是原始测量值变化。

## 14. 原始实验保护

- 未修改任何 llama-bench/llama-cli 原始 JSON/日志、资源采样 CSV、
  微基准原始 CSV 或 KV 日志；
- 未重新执行原有 P2 性能实验；
- 未新增配对探针；
- 未修改 llama.cpp 上游任何受跟踪文件，工作树保持干净；
- 未删除或覆盖异常批次、失败记录、超时记录；
- 保留路径/模型检查、子进程超时、失败记录、参数校验与 Git 忽略保护；
- 未修改电源计划、BIOS、CPU 核心配置或 GPU 功耗限制；
- 未终止其他研究或系统进程。

`git status --short` 中只有脚本、测试、报告、派生 CSV/JSON 与两张重绘
Roofline 图；`results/p2/**/raw/`、`offload_results.csv`、`offload_evidence.csv`
等原始文件均未出现在修改列表。

## 15. 工程原则遵守情况

| 问题 | 回答 |
| --- | --- |
| 是否新增 hash 系统 | 否；源配置 SHA-256 只是单文件 provenance 字段，不构成 hash 管理框架 |
| 是否新增冻结 contract | 否 |
| 是否新增 baseline 管理框架 | 否 |
| 是否新增 gate | 否；测试结果文件只是记录 |
| 是否新增状态机 | 否 |
| 是否删除已有安全措施 | 否 |
| 是否覆盖原始数据 | 否 |
| 是否修改上游源码 | 否 |
| 是否提前实施 P3/P4 | 否 |

## 16. 最终结论与剩余限制

已确认的问题均已修正：

- 工作负载深度与理论—实测对应已统一；
- 参数统计已区分存储元素、存储字节与逻辑参数；
- offload 层分配与两种权重分母已明确；
- Prefill/Decode 访存模型与有效带宽已按整负载计算；
- Roofline 坐标来自同一工作负载，计算峰值保持 `null`；
- 跨批次统计、执行计数与证据等级已补齐；
- 瓶颈与优化表述不再超出证据。

未解决的真实代码缺陷：当前未发现。剩余问题属于测量能力与理论假设：

- 没有 DRAM 计数器与 kernel profiler，无法确认带宽饱和或 launch 瓶颈；
- 微基准与推理访问模式不同，只能作经验参考；
- 理论模型忽略激活、反量化、batch 切分与 kernel 效率；
- 跨批次绝对吞吐仍受共享 GPU/后台负载影响。

这些问题留待 P3（量化、KV）与 P4（调度、offload、profiler）验证。
当前分析代码、派生数据、测试与报告已自洽，具备进入 P3 的技术条件。
