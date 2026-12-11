# 复现指南

本指南给出两条路径：面向验收的快速路径，以及按 P1-P5 的完整实验复现。所有命令假定资料仓库与核心仓库为同级目录；若目录名不同，修改路径即可。历史日志中的本机绝对路径是原始实验记录，未做改写。

## 0. 公共准备

### 0.1 目录布局

```text
qwen3-course-project/
├── llama.cpp/
├── llama-p6-base/          可选，仅 P6 最新上游对比
├── llama-p6-pr/            可选，仅 P6 最新上游对比
├── models/
└── qwen3-course-materials/
```

### 0.2 获取源码与固定版本

```powershell
git clone https://github.com/ggml-org/llama.cpp
cd llama.cpp
git checkout 9a278b02b83d476d7c9758c8c91e32392f896e66
```

课程优化版由 P4 在核心仓库中提交：

```powershell
git checkout 8326f614d1b0c48e64872dface44e1c115128d3a
```

P6 最新上游对比使用独立工作树：

```powershell
git worktree add ..\llama-p6-base 51b2562cd0db941d14dd58b39ccdd84c3ecd1086
git worktree add ..\llama-p6-pr -b fix/multi-sequence-decode-threadpool 51b2562cd0db941d14dd58b39ccdd84c3ecd1086
cd ..\llama-p6-pr
git am ..\qwen3-course-materials\results\p6\upstream_patch\0001-fix-select-the-decode-threadpool-for-multi-sequence-decode.patch
```

### 0.3 Python 依赖

```powershell
python -m pip install -r qwen3-course-materials\requirements.txt
```

`gguf` 不从 PyPI 安装，脚本从 `llama.cpp\gguf-py` 导入。

### 0.4 模型

P1 下载两个 Q4_K_M GGUF 到 `models/`，供 P6 最小复现使用：

```powershell
python qwen3-course-materials\scripts\p1\download_models.py
```

完整 P3-P5 需要同源 F16 与量化版本：

```powershell
python qwen3-course-materials\scripts\p3\prepare_models.py
python qwen3-course-materials\scripts\p3\quantize_models.py
```

模型权重不随仓库分发，获取来源见 `docs/DATA_SOURCES.md`。

### 0.5 构建

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File qwen3-course-materials\scripts\p1\build_cpu.ps1 -Parallel 1
powershell -NoProfile -ExecutionPolicy Bypass -File qwen3-course-materials\scripts\p1\build_cuda.ps1 -Parallel 1
```

P6 的可移植构建脚本：

```powershell
powershell -File qwen3-course-materials\scripts\p6\build_cpu.ps1 `
  -SourceDir llama.cpp -BuildDir llama.cpp\build-cpu `
  -LogPath qwen3-course-materials\results\p6\reproduction\build\quick-cpu.log `
  -Targets llama-server,test-batch-alloc
powershell -File qwen3-course-materials\scripts\p6\build_cuda.ps1 `
  -SourceDir llama.cpp -BuildDir llama.cpp\build-cuda `
  -LogPath qwen3-course-materials\results\p6\reproduction\build\quick-cuda.log
```

资源要求：本机 15.65 GiB RAM 在实验时可用常低于 2 GiB，因此所有构建固定 `--parallel 1`；建议至少 8 GiB 可用内存。模型与构建合计建议预留 30 GB 磁盘（量化模型约 14.7 GiB，两个构建目录数 GB）。

## 1. 路径一：快速复现

面向教师与验收人员，约 10-20 分钟（不含首次构建）。每一步都有可见输出。

### 1.1 单请求推理

```powershell
llama.cpp\build-cpu\bin\Release\llama-server.exe `
  -m models\Qwen3-1.7B\Qwen3-1.7B-Q4_K_M.gguf `
  -c 4096 -t 8 -tb 16 -ngl 0 --host 127.0.0.1 --port 8080
```

```powershell
Invoke-RestMethod -Uri http://127.0.0.1:8080/completion -Method Post `
  -ContentType application/json `
  -Body '{"prompt":"用两句话解释 KV Cache。","n_predict":64,"temperature":0}'
```

### 1.2 并发推理

另开终端，使用 P6 冒烟入口（课程原版/优化版各 1 窗口，R1-R5 共 10 窗口）：

```powershell
python qwen3-course-materials\scripts\p6\reproduce.py --stage smoke --only R
```

输出：`results/p6/reproduction/smoke/course/{window_metrics.csv,request_metrics.csv,raw/,logs/}`。

### 1.3 最小性能对比

```powershell
python qwen3-course-materials\scripts\p6\reproduce.py --stage performance --only PM3
```

PM3 是课程 CUDA np4，原版/优化版各 1 窗口。需要 CUDA 构建；只用 CPU 时跳过。

### 1.4 测试

```powershell
python -m unittest discover -s qwen3-course-materials\tests\p1 -v
python -m pytest qwen3-course-materials\tests\p2 qwen3-course-materials\tests\p3 qwen3-course-materials\tests\p4 qwen3-course-materials\tests\p5 -q
```

### 1.5 查看关键结果

- `results/p5/analysis/main_summary.csv`：P5 正式配对统计。
- `results/p5/figures/`：论文图。
- `results/p6/reproduction/derived/p6_performance_summary.csv`：P6 最新上游与课程 CUDA 复现方向。
- `reports/p6/P6_FINAL_REPORT.md`：项目结论与限制。

## 2. 路径二：完整实验复现

P1-P5 的实际执行分散在多天，以下耗时为估计或来自 manifest，不把分段执行写成单次墙钟。

### P1 Windows 原生构建与部署

- 目标：验证 CPU/CUDA 工具链、下载固定 revision 模型、完成推理与基准冒烟。
- 输入：`configs/p1/`、`scripts/p1/download_models.py`。
- 命令：见 0.4、0.5；推理与基准：

```powershell
python qwen3-course-materials\scripts\p1\run_inference_smoke.py
python qwen3-course-materials\scripts\p1\run_benchmark_smoke.py
python qwen3-course-materials\scripts\p1\summarize_p1.py
```

- 输出：`results/p1/{environment,build,inference,benchmark,summary}/`。
- 资源：CPU 构建数十分钟，CUDA 构建约 1-2 小时（估计）；推理冒烟分钟级。
- 分析：`scripts/p1/summarize_p1.py`；报告 `reports/p1/P1_FINAL_REPORT.md`。

### P2 体系结构与性能建模

- 目标：参考性能、线程扩展、核心类型、offload、上下文/KV、微基准与资源监测。
- 命令：

```powershell
python qwen3-course-materials\scripts\p2\run_p2.py --stage all --resume
```

- 输出：`results/p2/{model,theory,reference,cpu,offload,context,microbench,resource,analysis,figures}/`。
- 资源：全量扫描数小时，跨批次执行（估计）；单条件秒级到分钟级。
- 分析与图：`scripts/p2/analyze_results.py`、`scripts/p2/plot_results.py`。
- 报告：`reports/p2/P2_FINAL_REPORT.md` 与 P2-R 修正报告。

### P3 权重量化与 KV Cache

- 目标：同源 F16、6 种权重量化、4 类 KV、PPL、联合量化。
- 前置：`prepare_models.py` 下载 BF16 并转 F16；`quantize_models.py` 从 F16 一步量化，无 imatrix、无二次量化。
- 命令：

```powershell
python qwen3-course-materials\scripts\p3\run_p3.py
```

- 输出：`results/p3/{weight,kv,quality,joint,analysis,figures}/`。
- 资源：转换/量化约 10-30 分钟（实测单文件 26-200 s，估计合计）；全量性能与 PPL 数小时（估计）。
- 分析/图：P3 的 `run_p3.py` 末段或 `scripts/p3/analyze_results.py`、`plot_results.py`。
- 报告：`reports/p3/P3_FINAL_REPORT.md`。

### P4 并发 Decode 与源码优化

- 目标：E2 分阶段线程、E5 batch/并发、E7 首版优化复判、C1 A/B、回归。
- 前置：核心仓库切到课程优化 Commit 并构建 `build-p4-cpu`、`build-p4-cuda`；P5 提供该构建。
- 命令：

```powershell
python qwen3-course-materials\scripts\p4\run_e2.py --suite all
python qwen3-course-materials\scripts\p4\run_e5.py --suite all
python qwen3-course-materials\scripts\p4\run_e7.py
python qwen3-course-materials\scripts\p4\run_c1_ab.py
python qwen3-course-materials\scripts\p4\run_p4h_regression.py
```

- 输出：`results/p4/{e2,e5,e7,p4h,figures}/`。
- 资源：每套件数十分钟到数小时（估计），窗口间需等待机器空闲。
- 报告：`reports/p4/P4_FINAL_REPORT.md`；首版判据错误保留在 `results/p4/e7/V1_PREDICATE_NOTE.json`。

### P5 正式性能、消融、泛化与质量

- 目标：配对主实验、消融、泛化、稳定性、质量与统计。
- 前置：P3 模型、课程原版/优化版构建。
- 命令：

```powershell
python qwen3-course-materials\scripts\p5\run_p5.py --stages 0,A,B,C,D,E,F,G,H
```

- 输出：`results/p5/{main,ablation,generalization,stability,quality,correctness,analysis,figures}/`。
- 资源：主实验 130 个正式窗口，实际分两批（12-10 晚间与 12-11 早晨）执行；全量 P5 为半天到一天量级（估计）。
- 分析/图：

```powershell
python qwen3-course-materials\scripts\p5\analyze_results.py
python qwen3-course-materials\scripts\p5\plot_results.py
```

- 报告：`reports/p5/P5_FINAL_REPORT.md`；H2 未定论记录在 P5-C 与 P6-0。

### P6 工程复现与上游贡献

- 目标：独立构建、功能冒烟、10 个正式窗口、分析复算、补丁与测试。
- 最新上游构建：

```powershell
powershell -File qwen3-course-materials\scripts\p6\build_cpu.ps1 `
  -SourceDir llama-p6-base -BuildDir llama-p6-base\build-base-cpu-static `
  -LogPath qwen3-course-materials\results\p6\reproduction\build\build-base-cpu-static.log
powershell -File qwen3-course-materials\scripts\p6\build_cpu.ps1 `
  -SourceDir llama-p6-pr -BuildDir llama-p6-pr\build-pr-cpu-static `
  -LogPath qwen3-course-materials\results\p6\reproduction\build\build-pr-cpu-static-server.log
```

- CUDA 补丁版构建（仅 batched-bench）：

```powershell
powershell -File qwen3-course-materials\scripts\p6\build_cuda.ps1 `
  -SourceDir llama-p6-pr -BuildDir llama-p6-pr\build-pr-cuda `
  -LogPath qwen3-course-materials\results\p6\reproduction\build\build-pr-cuda.log
```

- 运行：

```powershell
python qwen3-course-materials\scripts\p6\reproduce.py --stage smoke
python qwen3-course-materials\scripts\p6\reproduce.py --stage performance
python qwen3-course-materials\scripts\p6\reproduce.py --stage analysis
```

- 实测耗时：冒烟课程 129 s、最新 86 s；性能 PM1 209 s、PM2 29 s、PM3 8 s；分析数秒（不含构建）。
- 输出：`results/p6/reproduction/{build,smoke,performance,derived}/`。
- 报告：`reports/p6/P6_D_REPRODUCIBILITY.md`、`reports/p6/P6_FINAL_REPORT.md`。

## 3. 结果分析与图表

| 阶段 | 分析命令 | 图表命令 | 图表目录 |
|---|---|---|---|
| P2 | `scripts/p2/analyze_results.py` | `scripts/p2/plot_results.py` | `results/p2/figures/` |
| P3 | `scripts/p3/run_p3.py --stage analyze` | `scripts/p3/run_p3.py --stage plot` | `results/p3/figures/` |
| P4 | `scripts/p4/analyze_results.py` | `scripts/p4/plot_results.py` | `results/p4/figures/` |
| P5 | `scripts/p5/analyze_results.py` | `scripts/p5/plot_results.py` | `results/p5/figures/` |
| P6 | `scripts/p6/reproduce.py --stage analysis` | 同上，输出到 `derived/figures/` | `results/p6/reproduction/derived/figures/` |

## 4. 常见问题

- 找不到 `gguf`：确认 `llama.cpp/gguf-py` 存在；脚本会把它加入 `sys.path`。
- 构建被内存杀死：关闭占用内存的程序，保持 `-Parallel 1`；本机实验时可用内存常低于 2 GiB。
- CUDA 构建没有 `llama-server`：P6 的 CUDA 配置只构建 `llama-batched-bench`；正式 CUDA 窗口使用课程 `build-cuda`。
- 端口冲突：P6 配置从 19300 起分配端口，可用 `--port-base` 覆盖。
- 分析阶段导入到 P4 的同名 `analyze_results`：P6 入口已按文件路径显式加载 P5 模块。
