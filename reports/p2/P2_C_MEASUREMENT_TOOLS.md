# P2-C 实验执行工具与参考实验

- 生成时间：2026-12-07
- 阶段状态：完成（7 个参考条件全部成功，工具可用，稳定性已量化）
- 主参考批次：`results/p2/reference/repeat1`（GPU 背景空闲，且与独立探针结果一致）
- 说明：本机为非隔离环境，用户其他程序（WSL VM、Qoder、浏览器等）会间歇占用 CPU/GPU；本阶段未终止任何外部进程，全部影响通过记录与重复实验量化。

## 1. 阶段目标与产物

| 产物 | 说明 |
| --- | --- |
| `configs/p2/experiment_config.json` | 二进制、模型、默认参数、7 个参考条件 |
| `scripts/p2/benchmark_runner.py` | 构造命令、调用 llama-bench、解析 JSON、保存原始输出与元数据 |
| `scripts/p2/resource_monitor.py` | 采样 CPU/内存/进程 RSS/GPU 利用率/显存/功耗/温度/时钟 |
| `scripts/p2/run_reference_experiment.py` | 批量执行条件、记录环境快照、背景负载、运行清单 |
| `results/p2/reference/repeat1/reference_results.csv` | 主参考结果（14 行 = 7 条件 × PP/TG） |
| `results/p2/reference/reference_results.csv` | 第一批完整结果（对比用） |
| `results/p2/reference/repeat2/`、`final_pass/` | 复测与污染批次（稳定性证据） |
| `results/p2/reference/repeatability_summary.csv` | 4 个批次的中位数与极差 |
| `results/p2/reference/op_offload_probe/` | `-nopo` 因子探针（6 条件） |
| `results/p2/reference/no_host_probe/` | host buffer 依赖探针（2 条件） |
| `results/p2/reference/raw/` | 每次运行的 stdout JSON、stderr、meta（含命令与 GPU 状态） |

## 2. 运行协议

统一参数：`-p 512 -n 128 -t 6 -b 2048 -ub 512 -r 5 -ctk f16 -ctv f16`，CUDA 条件 `-ngl` 按条件设置，`-fa auto` 保持默认。CPU 条件使用 `build-cpu`，CUDA 条件使用 `build-cuda`。

条件如下（`-ngl` 为请求值；llama.cpp 实际 offload 单元见 P2-B）：

| 条件 | 模型 | 后端 | `-ngl` |
| --- | --- | --- | ---: |
| `ref_17b_cpu` | 1.7B | CPU | 0 |
| `ref_17b_cuda_ngl0` | 1.7B | CUDA | 0 |
| `ref_17b_cuda_ngl8` | 1.7B | CUDA | 8 |
| `ref_17b_cuda_ngl99` | 1.7B | CUDA | 99 |
| `ref_06b_cpu` | 0.6B | CPU | 0 |
| `ref_06b_cuda_ngl0` | 0.6B | CUDA | 0 |
| `ref_06b_cuda_ngl99` | 0.6B | CUDA | 99 |

### 2.1 关键控制变量：`-nopo 1`

在预实验中发现 llama.cpp 默认 `no_op_offload=0`：即使 `-ngl 0`（权重全部留在 CPU），大 batch 的算子仍被调度到 GPU，借助 host buffer 获得数量级加速。该行为会让“CPU vs CUDA ngl=0”的对照失去意义，因此正式参考实验统一设置 `-nopo 1`，把 `-ngl` 作为唯一 offload 变量；同时单独保留该因子的探针实验（见第 4 节），不隐去这一真实现象。

## 3. 主参考结果

批次 `repeat1` 的逐样本 5 次重复均值如下（PP / TG，t/s）：

| 条件 | PP | TG | PP 速度比 vs 同模型 CPU | TG 速度比 vs 同模型 CPU |
| --- | ---: | ---: | ---: | ---: |
| 1.7B CPU | 134.18 | 18.26 | 1.00 | 1.00 |
| 1.7B CUDA ngl=0 | 114.73 | 18.79 | 0.86 | 1.03 |
| 1.7B CUDA ngl=8 | 141.14 | 22.73 | 1.05 | 1.24 |
| 1.7B CUDA ngl=99 | 8058.35 | 150.90 | 60.06 | 8.26 |
| 0.6B CPU | 344.91 | 45.94 | 1.00 | 1.00 |
| 0.6B CUDA ngl=0 | 304.26 | 48.46 | 0.88 | 1.05 |
| 0.6B CUDA ngl=99 | 18722.68 | 316.49 | 54.28 | 6.89 |

速度比在同一批次内计算，避免跨时间漂移。观察：

- CUDA 后端加载但 `-ngl 0` 时，性能与 CPU 构建基本持平（PP 略低，TG 略高），说明“有 GPU”本身不带来收益。
- `-ngl 8` 只把最后 7 层 + 输出层放 GPU（占 decode-active 权重 42.9%，见 P2-B），TG 提升 24%，PP 提升 5%。
- 全量 offload 时 PP 提升约 60×，TG 提升约 8×（1.7B）与 7×（0.6B）。

由实测反推的有效吞吐（B 推导，仅作量级参考）：

| 条件 | 有效 decode 带宽 | 占推导峰值（参考） | 有效 prefill 算力 |
| --- | ---: | ---: | ---: |
| 1.7B CPU | ≈20.2 GB/s | ≈39% | ≈0.39 TFLOP/s |
| 1.7B ngl=99 | ≈167.3 GB/s | ≈65% | ≈23.2 TFLOP/s |
| 0.6B CPU | ≈18.3 GB/s | ≈36% | ≈0.32 TFLOP/s |
| 0.6B ngl=99 | ≈126.0 GB/s | ≈49% | ≈17.6 TFLOP/s |

decode 字节按“权重（不含 token_embd）+ 64 token KV”估算；prefill 按每 token 2.879 GFLOP（1.7B）/0.940 GFLOP（0.6B）乘以实测吞吐估算。理论带宽本身是推导值（P2-B），此处只用于定位差距，不作为硬件规格结论。

## 4. Op offload 因子探针

固定 1.7B、`-p 512 -n 128 -t 6 -r 3`，只改变 `-nopo`：

| `-ngl` | `-nopo 0` PP | `-nopo 1` PP | PP 比值 | `-nopo 0` TG | `-nopo 1` TG |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 1971.37 | 118.40 | 16.65× | 19.21 | 19.27 |
| 8 | 2560.22 | 152.21 | 16.82× | 26.10 | 22.48 |
| 99 | 8174.33 | 8150.72 | 1.003× | 153.42 | 150.31 |

host buffer 依赖探针（1.7B，`-ngl 0 -nopo 0 -p 512`）：

| `--no-host` | PP | 说明 |
| --- | ---: | --- |
| 0（默认） | 1139.84 | host buffer 可用 |
| 1 | 133.65 | 加速消失（8.5×） |

结论与边界：

- op offload 只显著影响 prefill；对 decode 基本无影响（ngl=0/99 时差异在噪声内）。
- 加速依赖 host buffer；禁用后回落到 CPU 水平。可推断其执行路径涉及 GPU 读取 host 驻留权重，但本阶段未进一步追踪 CUDA 拷贝细节，机制表述保持为“host buffer 依赖”，不虚构实现细节。
- 正式 P2 曲线关闭该因子以隔离 `-ngl`；它作为“优化候选”保留到 P2-H 评估。

## 5. 稳定性与数据质量

4 个批次（`reference`、`repeat1`、`repeat2`、`final_pass`）的中位数与极差见 `repeatability_summary.csv`。主要问题：

| 现象 | 证据 | 处理 |
| --- | --- | --- |
| GPU 性能批次间漂移大 | 1.7B ngl=99 TG 在 4 批中 83.7–150.9 t/s；PP 2764–8058 t/s | 用同批次内比值；主参考取 `repeat1`（背景空闲且与探针 3% 内一致） |
| 外部程序占用 GPU | `final_pass` 中 CPU-only 条件期间 GPU 利用率仍 90–100%，显存 3302 MiB 常驻；Windows GPU 计数器显示 `vmwp`（WSL VM）约 60%、Qoder 约 13% | 记录并标记该批为污染批次；未终止外部进程 |
| CPU 背景负载波动 | 空闲采样 CPU 28.5%–31%；`repeat2` CPU 条件明显更快（1.7B PP 170.9 vs 134.2） | 每批记录背景；后续阶段采用批次内对照 + 多批中位数 |
| 内存压力 | 系统内存占用 78%–88%；WSL vmmem 约 2.6 GB | 记录，不修改用户环境 |

数据校验（主参考批次）：

- 7 条件 × 2 记录 = 14 行，全部成功；每条件 5 个重复样本。
- `n_threads=6`、`type_k/type_v=f16`、`no_op_offload=1`、`n_batch=2048`、`n_ubatch=512` 全部符合协议。
- 模型大小与 GGUF 元数据一致：1.7B 1,276,487,680 B / 2,031,739,904 个存储张量元素；0.6B 478,268,416 B / 751,632,384 个存储张量元素。两者均开启 `tie_word_embeddings`，逻辑参数量需扣除独立存储的 output 权重（见 P2-R）。
- 原始 stdout/stderr/meta 逐条件留存；命令、开始/结束时间、退出码可追溯。
- 自 `final_pass` 起，meta 记录每个条件前后的 GPU 利用率、显存、功耗、温度、SM/显存时钟。

### 5.1 后续阶段的稳定性规则

1. 每个正式批次包含同一条件的批次内对照（如 1.7B ngl=99 TG）作为漂移标尺；前后漂移 >25% 时标记该批为污染并复测。
2. GPU 条件前后记录 GPU 状态；CPU-only 条件期间若背景 GPU 利用率持续 >50%，GPU 结论降级为“仅批次内可比”。
3. 统计分析使用批次内比值与多批中位数；报告中同时给出极差，不把单次值当作精确绝对性能。
4. 不终止、不挂起用户其他进程；不修改电源计划或 GPU 功耗限制。

## 6. 工具接口摘要

`benchmark_runner.py`：

- `BenchmarkRunner(config, output_dir).run(condition)` → 原始 JSON + stderr + meta；失败抛出 `BenchmarkError` 并保留证据。
- `result_rows()` 输出统一字段（含 `no_op_offload`、`no_host`、`repetitions`、`samples_ts`）。
- CLI 可单独运行任意条件；`--tag-suffix` 区分复测文件。

`resource_monitor.py`：

- `ResourceMonitor(csv, interval_s, gpu_index).start()/stop()`，线程采样，字段见 `FIELDS`。
- nvidia-smi 失败时记录 `gpu_error`，不中断实验。
- CLI 支持 `--duration/--interval/--no-gpu`，已用于背景负载采样。

`run_reference_experiment.py`：

- 读取任意同结构配置（参考配置、op-offload 探针、no-host 探针均可复用）。
- 生成 `environment_snapshot.json`（llama.cpp commit、二进制版本、硬件快照、3 秒背景采样）、`run_manifest.json`（每条件耗时、GPU 前后状态）、`failures.json`。

## 7. 本阶段结论与进入 P2-D 的条件

- 执行工具已完成并经过真实运行验证；7 个参考条件全部产出可追溯数据。
- 已确认并量化 op offload 这一默认行为，正式实验将其固定为关闭以保证 `-ngl` 单变量可比。
- 已建立“批次内对照 + 多批复测 + 背景记录”的稳定性规则，后续 CPU/offload/context 实验沿用。
- 进入 P2-D（CPU 线程与亲和性实验）；GPU 背景占用不阻塞 CPU 主线实验，但 GPU 批次需按上述规则标记与复测。

## 8. 文件清单

```
configs/p2/experiment_config.json
configs/p2/op_offload_probe.json
configs/p2/no_host_probe.json
scripts/p2/benchmark_runner.py
scripts/p2/resource_monitor.py
scripts/p2/run_reference_experiment.py
results/p2/reference/reference_results.csv
results/p2/reference/repeat1/reference_results.csv
results/p2/reference/repeat1/monitor.csv
results/p2/reference/repeat2/reference_results.csv
results/p2/reference/final_pass/reference_results.csv
results/p2/reference/final_pass/monitor.csv
results/p2/reference/repeatability_summary.csv
results/p2/reference/op_offload_probe/reference_results.csv
results/p2/reference/no_host_probe/reference_results.csv
results/p2/reference/raw/*.json|*.stderr.txt|*.meta.json
reports/p2/P2_C_MEASUREMENT_TOOLS.md
```
