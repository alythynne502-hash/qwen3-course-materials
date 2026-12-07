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
