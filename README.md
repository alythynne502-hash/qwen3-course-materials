# Qwen3 course materials

本仓库是课程项目《基于 CPU-GPU 异构架构的 Qwen3 大语言模型推理性能分析与优化》的资料仓库：保存配置、脚本、测试、实验记录与报告，不包含模型权重、构建产物、虚拟环境或凭据。核心源码位于同级目录 `..\llama.cpp`。

## 目录结构

```text
configs/p1/           模型清单与冒烟基准配置
docs/environment/     硬件、软件、CUDA 环境记录
docs/models/          模型来源与许可证记录
experiments/p1/       P1 提示词
scripts/p1/           构建、下载、推理、基准、汇总脚本
tests/p1/             标准库 unittest 测试
results/p1/
  environment/        环境快照、模型来源清单、下载日志
  build/              CPU/CUDA 构建日志与选项
  inference/          推理冒烟原始输出、结果 JSON、GPU 采样、CSV
  benchmark/          基准原始 JSON、stdout/stderr、执行记录、CSV
  summary/            汇总 JSON/CSV 与测试结果
reports/p1/           P1-D ~ P1-I 报告
logs/                 早期环境检查日志
tools/                辅助脚本
```

## 环境要求（本机实测）

- Windows x64，Visual Studio 18 Community（MSVC 19.51，工具集 14.51）
- CMake 4.3.3，生成器 `Visual Studio 18 2026`
- CUDA Toolkit 13.2（`nvcc` V13.2.78），NVIDIA 驱动 610.91
- Python 3.11（脚本显式使用 `D:\Program Files\Python311\python.exe`）
- GPU：NVIDIA GeForce RTX 4060 Laptop GPU，8 GB，计算能力 8.9
- 本机内存紧张（构建时约 1 GB 可用），构建固定 `--parallel 1`

## 构建

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File qwen3-course-materials\scripts\p1\build_cpu.ps1 -Parallel 1
powershell -NoProfile -ExecutionPolicy Bypass -File qwen3-course-materials\scripts\p1\build_cuda.ps1 -Parallel 1
```

产物分别输出到 `llama.cpp\build-cpu` 与 `llama.cpp\build-cuda` 的 `bin\Release`。脚本不会修改上游跟踪文件；开始前会检查 `git status` 并拒绝在脏工作区构建。

## 模型下载

```powershell
"D:\Program Files\Python311\python.exe" qwen3-course-materials\scripts\p1\download_models.py
```

从 ModelScope 拉取两个 Q4_K_M GGUF（修订号固定），校验字节数与 `GGUF` 魔数，来源写入 `results/p1/environment/model_sources.json`。权重位于 `models/`，已被 `.gitignore` 排除。

## 推理冒烟

```powershell
"D:\Program Files\Python311\python.exe" qwen3-course-materials\scripts\p1\run_inference_smoke.py
"D:\Program Files\Python311\python.exe" qwen3-course-materials\scripts\p1\run_inference_smoke.py --only G3 --n-predict 32
```

运行 G1–G6 及中英文对照共 8 个用例（CPU、CUDA + 不同 `-ngl`），记录真实 llama.cpp 日志、请求层数与实际 offload 层数、GPU 采样，输出 `results/p1/inference/`。

## 基准冒烟

```powershell
"D:\Program Files\Python311\python.exe" qwen3-course-materials\scripts\p1\run_benchmark_smoke.py
```

运行 H1–H6 共 6 个 llama-bench 用例（`-p 128 -n 32 -r 3 -t 6`），保留原始 JSON 与执行记录，输出 `results/p1/benchmark/`。GPU 与桌面应用共享，结果是冒烟级数据，不作为正式基线。

## 测试

```powershell
cd qwen3-course-materials
"D:\Program Files\Python311\python.exe" -m unittest discover -s tests/p1 -v
```

测试全部使用标准库 `unittest`，不访问网络、不启动真实模型。

## 汇总

```powershell
"D:\Program Files\Python311\python.exe" qwen3-course-materials\scripts\p1\summarize_p1.py
```

生成 `results/p1/summary/` 下的 `p1_summary.json`、推理与基准 CSV。

## P1 状态

`P1_PARTIAL_COMPLETE`：CPU/CUDA 构建、双模型部署、8 例推理、12 条基准记录、27 个测试均完成；Git 提交与推送待用户配置身份并授权。详见 `reports/p1/P1_FINAL_REPORT.md`。

## P2 体系结构性能分析

P2 使用 P1 构建的未修改官方 llama.cpp（b12855，commit 9a278b02），
对 Qwen3-1.7B（主）与 Qwen3-0.6B（辅）做 CPU/CUDA 推理性能测量，
覆盖参考性能、线程扩展、核心类型、offload、上下文/KV、硬件微基准与资源监测。
理论模型与实测值严格分开存储：理论峰值在 `configs/p2/hardware_model.json`
的 `theoretical_*` 字段，实测值在 `measured_*` 字段。

报告：`reports/p2/P2_C_MEASUREMENT_TOOLS.md`、`P2_D_CPU_EXPERIMENT.md`、
`P2_E_OFFLOAD_EXPERIMENT.md`、`P2_F_CONTEXT_EXPERIMENT.md`、
`P2_G_RESOURCE_ANALYSIS.md`、`P2_H_BOTTLENECK_ANALYSIS.md`、
`P2_FINAL_REPORT.md`。

## P2 实验配置

- 环境：i7-13620H（6 P-core + SMT + 4 E-core，16 逻辑处理器）、
  RTX 4060 Laptop 8 GB（驱动 610.91）、15.65 GiB DDR4、Windows x64。
- 模型：两个 Q4_K_M GGUF，来源与修订号见 `results/p1/environment/model_sources.json`。
- 统一基准参数：`-p 512 -n 128 -t 6 -b 2048 -ub 512 -r 5 -nopo 1`
  （`-nopo 1` 关闭默认的 no-op offload，使 `-ngl` 成为唯一 offload 变量）。
- 配置文件：`configs/p2/experiment_config.json`、`configs/p2/hardware_model.json`。

## P2 理论性能模型

`scripts/p2/performance_model.py` 从 GGUF tensor inventory 计算
Transformer projection/FFN/attention FLOPs、GQA、KV Cache 字节、
权重字节、算术强度与工作负载级有效带宽估计。计算峰值不可得，因此 Roofline
只画微基准带宽经验参考线并标注 “compute peak unavailable”；该线不是严格上界或下界。
理论推导值（CPU 51.2 GB/s、GPU 256.032 GB/s）与微基准实测值
（triad 20.09 GB/s、d2d_triad 93.19 GB/s）在配置与报告中分开记录。

## P2 实验运行方法

```powershell
# 分阶段
"D:\Program Files\Python311\python.exe" scripts\p2\inspect_model.py
"D:\Program Files\Python311\python.exe" scripts\p2\inspect_hardware.py
"D:\Program Files\Python311\python.exe" scripts\p2\performance_model.py
"D:\Program Files\Python311\python.exe" scripts\p2\run_reference_experiment.py
"D:\Program Files\Python311\python.exe" scripts\p2\run_cpu_experiment.py
"D:\Program Files\Python311\python.exe" scripts\p2\run_offload_experiment.py
"D:\Program Files\Python311\python.exe" scripts\p2\run_context_experiment.py
"D:\Program Files\Python311\python.exe" scripts\p2\run_hardware_microbench.py --gpu-passes 3
"D:\Program Files\Python311\python.exe" scripts\p2\run_resource_experiment.py --suite g3
"D:\Program Files\Python311\python.exe" scripts\p2\run_resource_experiment.py --suite g4
"D:\Program Files\Python311\python.exe" scripts\p2\analyze_results.py
"D:\Program Files\Python311\python.exe" scripts\p2\plot_results.py

# 统一入口（默认拒绝覆盖已有原始结果）
"D:\Program Files\Python311\python.exe" scripts\p2\run_p2.py --stage all --resume

# 测试
"D:\Program Files\Python311\python.exe" -m pytest tests/p2 -q
"D:\Program Files\Python311\python.exe" -m pytest tests/p1 -q
```

`run_p2.py --resume` 跳过已有主输出的阶段；`--force` 才允许覆盖原始数据。

## P2 原始数据与图表

```text
results/p2/model/          GGUF 元数据、tensor inventory、模型摘要
results/p2/theory/         FLOPs、KV、算术强度、roofline 估计
results/p2/reference/      7 个参考条件（含 repeat1/repeat2/final_pass）
results/p2/cpu/            线程扩展、核心类型比较与拓扑
results/p2/offload/        E1/E2 扫描、E3 offload 证据日志
results/p2/context/        prefill/decode/generation/0.6B/KV
results/p2/microbench/     CPU/GPU/PCIe 微基准原始与 CSV
results/p2/resource/       G3 资源样本/汇总、G4 监测开销
results/p2/analysis/       H1–H6 对照表
results/p2/figures/        17 张分析图、figure_manifest.json 与各阶段脚本图
```

表图为 CSV/JSON 驱动（`plot_results.py`），未手工填写数据。

## P2 已知限制

- 本机为非隔离单机环境：WSL、浏览器、桌面程序会占用 CPU/GPU，
  同条件跨批次绝对吞吐存在差异；报告采用同批次内比较与多 pass 中位数。
- Windows WDDM 下 GPU 显存与功耗读数受驱动管理影响；
  GPU 微基准是共享负载下的经验参考，不是 GDDR6 峰值，也不是严格下界。
- 未安装 NVIDIA Nsight Systems/Compute，缺少 kernel 级时间线与
  DRAM 计数器；相关瓶颈只能标为“无法确认”或“间接证据”。
- `nvidia-smi` 读不出实际 PCIe 链路宽度，报告只给实测带宽。
- 理论模型忽略激活读写细节、反量化与 kernel 效率，绝对百分比有误差。

## 后续优化方向

- P3：量化与权重存储（Q4_K_M 对比其他格式）、KV Cache 量化/容量。
- P4：CPU 异构核心调度（P/E 核、SMT、亲和性）、CPU-GPU 层分配与
  传输重叠、batch/kernel 执行；Kernel 级结论需先补 Nsight 数据。
- 优化目标、候选源码位置、预期指标与验证设计见
  `reports/p2/P2_H_BOTTLENECK_ANALYSIS.md` 第 6 节。

P2 状态：`P2_COMPLETE`（主要实验、理论建模、分析、测试与报告均完成；
可选 profiler 缺失已记录）。

## P2-R 理论修正与复核

P2-R 针对独立审查发现的理论与统计口径问题做最小修正，不重跑 P2 性能实验：

- 参数量：区分 GGUF 存储元素、Tensor 存储字节与经 `tie_word_embeddings`
  校正的逻辑参数量；旧 `parameter_count` 仅作存储元素兼容字段。
- Offload：按 `llama-model.cpp` 的 29 个卸载单元（28 层 + 输出层）计算，
  输入 embedding 始终在 CPU；同时报告 decode-active 与存储两种权重分母。
- 工作负载：区分 PP512、独立 TG128、TG128@depth512、TG128@depth4096，
  不再用 `requested_context - 128` 推断深度。
- 带宽/Roofline：有效带宽按整个工作负载估计字节 / 实测时间计算；
  微基准只作经验参考，比值 >1 不作为计算受限证据，计算峰值保持 `null`。
- 重复性与统计：区分内部重复、独立进程与批次；补充跨批次统计与审查表。
- 瓶颈/优化：按四类证据等级重述，优化候选补齐为六项及后续验证要求。

修正报告：`reports/p2/P2_R_CORRECTION_REPORT.md`。
派生数据与图表可重新生成：

```powershell
"D:\Program Files\Python311\python.exe" scripts\p2\inspect_model.py
"D:\Program Files\Python311\python.exe" scripts\p2\performance_model.py
"D:\Program Files\Python311\python.exe" scripts\p2\analyze_results.py
"D:\Program Files\Python311\python.exe" scripts\p2\plot_results.py
```

测试：

```powershell
"D:\Program Files\Python311\python.exe" -m compileall -q scripts\p2 tests\p2
"D:\Program Files\Python311\python.exe" -m pytest tests\p2 -q
"D:\Program Files\Python311\python.exe" -m unittest discover -s tests\p1 -v
```

原始 llama-bench/llama-cli 输出、资源样本、微基准 CSV 与失败记录均未修改或覆盖；
P2-R 未重新执行性能实验，也未修改 llama.cpp 上游文件。

剩余限制：无 DRAM 计数器与 kernel profiler；理论模型忽略激活细节与 kernel 效率；
跨批次绝对吞吐仍受共享 GPU/后台负载影响。P3 可先做量化与 KV，P4 再做调度与
offload；具体依据见 `reports/p2/P2_H_BOTTLENECK_ANALYSIS.md` 第 6 节。

## P3 权重量化与 KV Cache 量化

P3 使用同一 F16 GGUF 生成全部量化版本（无二次量化、无 imatrix），并在 CPU/CUDA
两个后端上测量 Prefill/Decode、长上下文、KV 类型、PPL 与联合量化效果。

```powershell
# 模型来源与 F16 转换（已缓存的下载/转换会复用）
"D:\Program Files\Python311\python.exe" scripts\p3\prepare_models.py
# 从 F16 生成全部量化并冒烟加载
"D:\Program Files\Python311\python.exe" scripts\p3\quantize_models.py
# 存储、Tensor 分布与工具能力
"D:\Program Files\Python311\python.exe" scripts\p3\inspect_quantized_models.py
"D:\Program Files\Python311\python.exe" scripts\p3\inspect_quantization_support.py
# 实验；--stages 可只跑子集
"D:\Program Files\Python311\python.exe" scripts\p3\run_p3.py --stages weight,kv,theory,quality,joint,generation,aux,analyze,plot
# 或单阶段
"D:\Program Files\Python311\python.exe" scripts\p3\run_p3.py --stage weight
```

- 配置：`configs/p3/experiment_config.json`、`model_variants.json`、`quality_config.json`。
- 原始输出：`results/p3/{weight,kv,quality,joint}/raw/`；容量日志在 `results/p3/kv/capacity_raw/`。
- 分析结果：`results/p3/analysis/`；图表：`results/p3/figures/`。
- 报告：`reports/p3/P3_A_…` 至 `P3_H_…` 与 `P3_FINAL_REPORT.md`。

测试：

```powershell
"D:\Program Files\Python311\python.exe" -m compileall -q scripts\p3 tests\p3
"D:\Program Files\Python311\python.exe" -m pytest tests\p3 -q
"D:\Program Files\Python311\python.exe" -m pytest tests\p2 -q
"D:\Program Files\Python311\python.exe" -m unittest discover -s tests\p1 -v
```

P3 不修改 `llama.cpp` 上游文件，不覆盖 P1/P2 原始结果；失败与不支持条件保留为失败行。

P3 状态：`P3_COMPLETE`。11 个同源 GGUF、4 种 KV 类型、CPU/CUDA 双后端、
权重/KV/质量/联合四组实验、17 张图与 P3_A–P3_H 及最终报告均完成；
`pytest tests/p3` 53 项、`tests/p2` 118 项、`tests/p1` 27 项测试通过。
主要限制：共享 GPU 轮间波动（CV 最高 59.4%）、无 kernel profiler、
PPL 未开 `-v`（KV/FA 字段以 E1 日志为证据）。详见
`reports/p3/P3_FINAL_REPORT.md`。
