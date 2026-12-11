# P6-D：独立复现与最新上游对比

## 1. 目标与范围

在独立工作树、独立构建目录中重新构建 llama.cpp 基线版与补丁版，执行真实模型推理，验证既有 P5 结论在新环境中的方向与量级，并验证统计与绘图脚本可以直接处理复现产物。本阶段只生成本地证据，不做任何远端发布。

## 2. 代码与构建隔离

| 角色 | 工作树 | Commit | 构建目录 | 构建类型 |
|---|---|---|---|---|
| 最新上游原版 | `llama-p6-base` | `51b2562cd0db941d14dd58b39ccdd84c3ecd1086` | `build-base-cpu-static` | CPU 静态 |
| 最新上游补丁版 | `llama-p6-pr` | `8f85082d29315553268693c570473cdf52484570` | `build-pr-cpu-static` | CPU 静态 |
| 最新上游补丁版 | `llama-p6-pr` | `8f85082d29315553268693c570473cdf52484570` | `build-pr-cuda` | CUDA 共享（仅 batched-bench） |
| 课程原版 | `llama.cpp` | `9a278b02b83d476d7c9758c8c91e32392f896e66` | `build-cpu` / `build-cuda` | 既有 P2-P5 产物 |
| 课程优化版 | `llama.cpp` | `8326f614d1b0c48e64872dface44e1c115128d3a` | `build-p4-cpu` / `build-p4-cuda` | 既有 P4-P5 产物 |

- 最新上游 CPU 构建使用 Visual Studio 18 2026、x64、`BUILD_SHARED_LIBS=OFF`、`GGML_CUDA=OFF`，服务器与测试开启。
- 最新上游 CUDA 构建使用共享库、`GGML_CUDA=ON`、`CUDA_ARCHITECTURES=89`，目标为 `llama-batched-bench`；该配置未产出 `llama-server`，因此最新上游 CUDA 只用于编译与功能推理验证，正式 CUDA 性能窗口沿用课程 CUDA 构建。
- 课程版构建未重建、未覆盖；P2-P5 原始产物与数据保持不变。

构建与测试日志：`results/p6/reproduction/build/`。

原生测试复核：

```text
原版  tests 62  assertions 412  failures 0  exceptions 0  skipped 0
补丁版 tests 63  assertions 456  failures 0  exceptions 0  skipped 0
```

## 3. 功能冒烟

配置：`configs/p6/reproduction.json`；入口 `scripts/p6/reproduce.py --stage smoke`。

固定条件：Qwen3-1.7B/0.6B Q4_K_M，KV F16/F16，flash-attn on，输入 512，生成 64，每服务器先做一组不计入的 warmup（生成 32），每窗口只测量一组；原版/优化版交替顺序，每服务器只测一个窗口。

结果：课程对 5 场景 × 2 版本 = 10 窗口，最新上游对 2 场景 × 2 版本 = 4 窗口，共 14 窗口，全部 `ok == total_requests`，无失败窗口。

| 场景 | 原版聚合吞吐 (tok/s) | 优化版聚合吞吐 (tok/s) | 有效请求 |
|---|---|---|---|
| R1 CPU 0.6B 单请求 | 32.21 | 33.56 | 1/1 |
| R2 CUDA 0.6B 单请求 | 232.29 | 243.08 | 1/1 |
| R3 CPU 1.7B 单请求 | 13.22 | 14.09 | 1/1 |
| R4 CPU 1.7B np4 | 20.63 | 18.53 | 4/4 |
| R5 CUDA 1.7B np4 | 283.26 | 292.61 | 4/4 |
| L1 最新 CPU 1.7B 单请求 | 13.33 | 11.65 | 1/1 |
| L4 最新 CPU 1.7B np4 | 18.53 | 17.98 | 4/4 |

所有请求的 `prompt_tokens=512`、`generated_tokens=64`；同一场景内各请求的 `content_sha1` 数量与并发数一致（np4 为 4 个不同序列，单请求为 1 个），未出现空输出或截断。

冒烟只用于功能与工作量一致性验证，单配对数值不作为性能结论。

## 4. 正式性能窗口

配置：输入 512，生成 128，KV F16/F16，flash-attn on，`-t 8 -tb 16 -b 2048 -ub 512`，`-np` 按场景，CPU `-ngl 0`，CUDA `-ngl 99`，总上下文 16384；每服务器单窗口，窗口前同组 warmup。

| 场景 | 版本对 | 配对数 | 原版中位 (tok/s) | 优化版中位 (tok/s) | 比值中位 | 95% CI | 同向配对 |
|---|---|---|---|---|---|---|---|
| PM1 CPU 1.7B np4 | 最新上游 | 3 | 27.602 | 27.578 | 1.0120 | [0.9763, 1.0435] | 2 正 1 负 |
| PM2 CPU 1.7B np1 | 最新上游 | 1 | 16.641 | 16.181 | 0.9724 | 不适用 | 0 正 1 负 |
| PM3 CUDA 1.7B np4 | 课程 | 1 | 345.072 | 348.275 | 1.0093 | 不适用 | 1 正 0 负 |

合计 10 个正式测量窗口，全部有效：PM1 24/24 请求，PM2 2/2，PM3 8/8；所有请求均为 `prompt_tokens=512`、`generated_tokens=128`，无计数不一致、无 HTTP 错误、无窗口错误。

### 4.1 实际性能方向

- PM1（最新上游 CPU np4，3 配对）：中位比值 1.0120，即优化版快约 1.2%，但三配对分别为 1.0435、0.9763、1.0120，95% bootstrap 区间跨过 1。方向为正但不显著，不能据此声称已复现 P5 课程对的约 4.2% 增益。
- PM2（最新上游 CPU np1）：比值 0.9724，优化版低约 2.8%。该场景每序列单 token，原版与补丁版都选择生成线程池，行为本应一致，观测差应视为单配对噪声与背景负载波动。
- PM3（课程 CUDA np4）：比值 1.0093，优化版高约 0.9%；CUDA 下线程池选择对吞吐影响很小，方向为正但只有单配对。
- 单请求回归未出现结构性退化：PM2 与 L1 的差异均在同类波动范围，np4 的 P5 正增益在最新上游上弱化为中性。

本阶段不把 P5 课程对历史数据与 P6 最新上游数据合并统计；两者按版本对分别记录。P5 的正式结果与未定论项保持原样。

## 5. 分析复现

入口：`python scripts/p6/reproduce.py --stage analysis`。为避免 `scripts/p4/analyze_results.py` 在 `sys.path` 中遮蔽 P5 同名模块，P6 入口按文件路径显式加载 `scripts/p5/analyze_results.py` 与 `plot_results.py`。

复算输入为 P5 正式主实验原始窗口表 `results/p5/main/window_metrics.csv`，参考输出为 `results/p5/analysis/main_summary.csv`。复算覆盖 12 个场景的 `ratio_median`、`ci95_low`、`ci95_high`、`n_pairs`、`orig_median`、`opt_median`，逐字段最大绝对差 0.0，状态 `match`。

产物：

| 文件 | 内容 |
|---|---|
| `derived/main_paired_windows.csv` | P5 主实验逐配对窗口复算 |
| `derived/main_summary.csv` | P5 主实验 12 场景汇总复算 |
| `derived/main_latency_pairs.csv` | 延迟配对复算 |
| `derived/p5_recompute_comparison.csv` / `.json` | 与 P5 既有分析的逐字段比较 |
| `derived/p6_performance_pairs.csv` | P6 正式性能逐配对表 |
| `derived/p6_performance_summary.csv` | P6 正式性能统计汇总 |
| `derived/figures/Fig-P5-01` 至 `03` | 重新生成的 CPU/CUDA 吞吐图与配对比值图 |

绘图脚本对 P5 复算数据成功生成 3 张图（PNG/SVG 与 manifest）；P6 新窗口的统计复用同一 `paired_rows` / `block_from_rows` 函数并成功输出汇总表。P6 场景 ID（`PM1_...`）不在 P5 绘图函数的固定命名模式内，因此未强行套用 P5 图函数，避免改动既有绘图逻辑。

## 6. 与任务书要求对照

| 要求 | 结果 |
|---|---|
| 独立工作树、独立构建目录 | 满足；`llama-p6-base` 与 `llama-p6-pr` 及其专用构建目录 |
| 真实 CPU 与 CUDA 构建 | 满足；CPU 服务器可执行文件 + CUDA 库与 batched-bench |
| 真实模型推理 | 满足；冒烟 14 窗口、正式 10 窗口均为真实 server 推理 |
| 5 个冒烟场景 × 两版本 | 满足；课程 R1-R5，另加最新上游 L1/L4 |
| 10 个正式性能窗口 | 满足；PM1 6 + PM2 2 + PM3 2 |
| 输入输出工作量一致 | 满足；全部请求 prompt/generated 计数一致 |
| 统计与图表脚本处理新数据 | 满足；P5 复算 12/12 匹配，P6 汇总生成，3 张论文图重生成 |
| 记录实际方向 | 满足；PM1 中性，PM2 负向噪声，PM3 弱正向 |
| 不一致即记录 | 已记录最新上游未复现 P5 正增益 |

## 7. 限制与未完成项

- PM2 与 PM3 只有 1 个配对，无法给出区间与显著性判断，只能作为方向记录。
- 最新上游 CUDA 构建不含 `llama-server`，因此最新上游 CUDA 无正式性能窗口；该项在任务书中属可补充项，CUDA 正式窗口使用课程对。
- 冒烟单配对数值受后台负载、GPU 时钟爬坡与进程占用影响，不可当作性能结论。
- 所有测量均为本机单次会话，未做跨日重复；P5 已记录的跨批次漂移风险同样适用于本阶段。

## 8. 状态

```text
P6_D_COMPLETE
```
