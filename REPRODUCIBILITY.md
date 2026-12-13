# 完整复现指南

本指南使教师可以从提交包出发，独立理解并复现代表性结果。所有路径均为相对路径；历史日志中的原电脑绝对路径属于原始证据，未改写。

配对的性能结论依赖硬件与系统状态。不同电脑可以得到相同方向和数量级，但不承诺完全相同的吞吐量。

## A. 实验平台

### A.1 历史实验环境

| 项目 | 历史值 |
|---|---|
| 操作系统 | Windows 11 10.0.26300 x64 |
| CPU | Intel Core i7-13620H，6 P-core + 4 E-core，16 逻辑线程，24 MB 缓存 |
| 内存 | 15.65 GiB 可见；实验时可用内存常低于 2 GiB |
| GPU | NVIDIA RTX 4060 Laptop，8,188 MiB，CC 8.9，3,072 CUDA 核心 |
| 驱动 | NVIDIA 610.91 |
| CUDA | 13.2 |
| MSVC | 19.51（Visual Studio 18，工具集 14.51） |
| CMake | 4.3.3 |
| Python | 3.11.7 |

以上是历史实验版本。CUDA 13.2、MSVC 19.51、CMake 4.3.3 是实测组合，不建议用差异过大的工具链复现 CUDA 数字。

### A.2 必须保持一致或需记录的条件

- 模型文件、量化档位与 GGUF 工件必须与实验阶段一致；
- CPU/GPU 后端、`-t`/`-tb`、`-ngl`、上下文长度、KV 类型；
- 请求输入、采样参数、并发数与窗口长度；
- 同一配对实验的基线与优化版必须使用相同编译选项和请求脚本。

### A.3 会影响性能复现的差异

- CPU 型号、P/E 核数量、内存通道与带宽；
- GPU 型号、显存、驱动与功耗/温度限制；
- Windows 后台进程、WDDM、频率爬坡与内存压力；
- 构建选项、编译器版本和 llama.cpp Commit。

## B. 环境依赖安装

### B.1 Python

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

`requirements.txt` 声明 `numpy`、`matplotlib`、`psutil`、`scipy`、`pytest` 的最低版本。`gguf` 不从 PyPI 安装，脚本从 `llama.cpp/gguf-py` 导入。

### B.2 C++ 工具链

- Visual Studio Build Tools，含 MSVC C++ 桌面工作负载；
- CMake；
- CUDA Toolkit（仅 CUDA 构建需要）；
- NVIDIA 驱动与可用 GPU。

环境变量由 Visual Studio 开发者环境或 llama.cpp 构建脚本设置。不要凭空设置未经验证的 CUDA 路径。

## C. 模型准备

### C.1 预构建 GGUF 工件链

| 模型 | 来源 | revision | 使用阶段 |
|---|---|---|---|
| Qwen3-1.7B Q4_K_M | `lmstudio-community/Qwen3-1.7B-GGUF` | `6dbdb2e3a34cb53d8da7f5b238643e24b2bb26d4` | P1 / P2 / P6 |
| Qwen3-0.6B Q4_K_M | `lmstudio-community/Qwen3-0.6B-GGUF` | `c95633811d1f8c417cbed52088e96fe687e75f20f` | P1 / P2 / P6 |

### C.2 自量化源模型工件链

| 模型 | 来源 | revision | 使用阶段 |
|---|---|---|---|
| Qwen3-1.7B | `Qwen/Qwen3-1.7B` | `980712f58bdf09497308d37d0e30b535064cde04` | P3 / P5 |
| Qwen3-0.6B | `Qwen/Qwen3-0.6B` | `d033240f3f8bfbda767f6c43ba6d856b6871eaa6` | P3 / P5 |

两条链属于不同仓库和工件族。P5 与 P6 的模型生产者不同，不能视为同一工件的重复测量。

### C.3 下载与放置

```powershell
python scripts\p1\download_models.py
```

默认放置：

```text
models\Qwen3-1.7B\Qwen3-1.7B-Q4_K_M.gguf
models\Qwen3-0.6B\Qwen3-0.6B-Q4_K_M.gguf
```

完整 P3/P5 需要 F16 与各量化档位：

```powershell
python scripts\p3\prepare_models.py
python scripts\p3\quantize_models.py
```

量化由 llama.cpp 现有工具完成，不使用 imatrix，不做二次量化。模型权重不随提交包分发。

## D. CPU 构建

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\p1\build_cpu.ps1 -Parallel 1
```

- 配置：Release；
- 后端：CPU；
- 产物：`llama.cpp\build-cpu\bin\Release\llama-server.exe`；
- 日志：`results\p1\build\`。

CPU 冒烟：

```powershell
llama.cpp\build-cpu\bin\Release\llama-server.exe `
  -m models\Qwen3-1.7B\Qwen3-1.7B-Q4_K_M.gguf `
  -c 4096 -t 8 -tb 16 -ngl 0 --host 127.0.0.1 --port 8080
```

成功标志：服务启动并监听端口；发送 `/completion` 请求返回文本。

## E. CUDA 构建

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\p1\build_cuda.ps1 -Parallel 1
```

- 后端：CUDA；
- 产物：`llama.cpp\build-cuda\bin\Release\llama-server.exe`；
- 日志：`results\p1\build\`。

设备检查：

```powershell
nvidia-smi
llama.cpp\build-cuda\bin\Release\llama-server.exe --list-devices
```

CUDA 冒烟：

```powershell
llama.cpp\build-cuda\bin\Release\llama-server.exe `
  -m models\Qwen3-1.7B\Qwen3-1.7B-Q4_K_M.gguf `
  -c 4096 -t 8 -tb 16 -ngl 99 --host 127.0.0.1 --port 8081
```

显存不足时降低 `-ngl` 或上下文。不要把早期失败构建命令当作最终成功命令；本指南只列已验证入口。

## F. P2 架构实验复现

命令：

```powershell
python scripts\p2\run_p2.py --stage all --resume
```

覆盖：

- CPU/CUDA benchmark 与 Prefill/Decode；
- CPU 线程 1/2/4/6/8/10/12/16；
- GPU offload 层数扫描；
- 上下文长度；
- 内存带宽与 PCIe 微基准；
- 资源监测。

| 项目 | 值 |
|---|---|
| 输入 | `configs/p2/`、双模型 Q4_K_M |
| 工作目录 | 资料仓库根目录 |
| 输出 | `results/p2/` |
| 分析 | `python scripts\p2\analyze_results.py` |
| 图 | `python scripts\p2\plot_results.py` → `results/p2/figures/` |
| 成功判断 | 各阶段 CSV/JSON 生成，`reference`、`cpu`、`offload`、`context`、`microbench` 均有记录 |
| 限制 | 非配对测量；不同后端不是同一算子路径；全量扫描数小时 |

## G. P3 量化实验复现

命令：

```powershell
python scripts\p3\run_p3.py
```

覆盖：

- F16 与 Q8_0/Q6_K/Q5_K_M/Q4_K_M/Q3_K_M/Q2_K 权重量化；
- F16/F16、Q8/Q8、Q8/Q4、Q4/Q4 KV；
- 文件体积、CPU/CUDA 吞吐、WikiText-2 PPL、联合量化。

| 项目 | 值 |
|---|---|
| 输入 | 自量化 F16 模型、WikiText-2 测试集 |
| 输出 | `results/p3/{weight,kv,quality,joint,analysis,figures}/` |
| 分析 | `python scripts\p3\run_p3.py --stage analyze` |
| 图 | `python scripts\p3\run_p3.py --stage plot` |
| 成功判断 | 七档权重与四组 KV 的 volume/throughput/PPL CSV 完整 |
| 限制 | PPL 为单次测量，无置信区间；不同后端不可直接横比 |

数据集：WikiText-2 raw test，revision `49eb824fa289f9af1597ce71d505a9c21a1e1a63`，CC BY-SA 3.0。

## H. P4/P5 候选补丁复现

### H.1 源码版本

| 版本 | 恢复方式 |
|---|---|
| 原始 | `9a278b02b83d476d7c9758c8c91e32392f896e66`（b12855） |
| P5 候选 | 在原始版本上应用 `source/patches/P5_candidate_8326f614d_from_9a278b02b.patch` |

```powershell
git clone https://github.com/ggml-org/llama.cpp
cd llama.cpp
git checkout 9a278b02b83d476d7c9758c8c91e32392f896e66
git apply ..\source\patches\P5_candidate_8326f614d_from_9a278b02b.patch
```

P5 候选谓词为 `n_tokens > n_seqs_unq`，不是 P6 最终谓词。

### H.2 构建与服务

使用 `scripts\p1\build_cpu.ps1` / `build_cuda.ps1`，或在独立目录构建原始版与优化版。服务启动参数与 P5 主实验一致：

```text
模型：Qwen3-1.7B Q4_K_M
输入：l512
并发：np4
线程：-t 8 -tb 16
KV：F16
后端：CPU
```

### H.3 正式配对实验

```powershell
python scripts\p5\run_p5.py --stages 0,A,B,C,D,E,F,G,H
```

| 项目 | 值 |
|---|---|
| 输入 | P3 模型、原始/优化构建、P5 配置 |
| 输出 | `results/p5/{main,ablation,generalization,stability,quality,correctness,analysis,figures}/` |
| 分析 | `python scripts\p5\analyze_results.py` |
| 图 | `python scripts\p5\plot_results.py` |
| 成功判断 | 主实验 130 个窗口/320 请求，配对统计可复算 |
| 统计定义 | 配对比值 = 同一条件、同一窗口下优化版/基线吞吐；置信区间按配对样本计算 |
| 限制 | 主实验分两批执行；H2 未定论；P5 结果属于候选判据 |

P5-C 历史失败说明保留在 `reports/p5/P5_C_ABLATION.md`；离线复算入口见 J 节。

## I. P6 最终补丁复现

### I.1 基线恢复与补丁

```powershell
git clone https://github.com/ggml-org/llama.cpp
cd llama.cpp
git checkout 51b2562cd0db941d14dd58b39ccdd84c3ecd1086
git apply ..\source\patches\P6_final.patch
git diff --stat
```

预期：5 文件，+136/−6。

### I.2 CPU 构建与原生测试

```powershell
cmake -S . -B build-cpu -DCMAKE_BUILD_TYPE=Release -DGGML_CUDA=OFF
cmake --build build-cpu --config Release --target test-batch-alloc --parallel 1
.\build-cpu\bin\Release\test-batch-alloc.exe
```

预期：63 用例 / 456 断言 / 0 失败。

### I.3 CUDA 构建

```powershell
powershell -File ..\scripts\p6\build_cuda.ps1 `
  -SourceDir . -BuildDir .\build-cuda `
  -LogPath ..\results\p6\reproduction\build\local-cuda.log
```

P6 CUDA 配置主要构建 `llama-batched-bench`；正式 CUDA 窗口使用课程 `build-cuda`。

### I.4 共享 Token 反例

```powershell
python ..\scripts\p7\demo_ubatch_predicate.py
```

```text
row A -> {0,1}, row B -> {0}
n_tokens=2, n_seqs_unq=2, n_seq_tokens_total=3
Original: Batch
P5:       Decode（假阴性）
P6:       Batch
```

### I.5 P6 复现实验

```powershell
python ..\scripts\p6\reproduce.py --stage smoke
python ..\scripts\p6\reproduce.py --stage performance
python ..\scripts\p6\reproduce.py --stage analysis
```

| 场景 | 条件 | 结果 |
|---|---|---|
| PM1 | CPU np4 | 1.0120，95% CI [0.9763, 1.0435]，n=3 |
| PM2 | CPU np1 | 0.9724，单配对，无 CI |
| PM3 | CUDA np4 | 1.0093，单配对，无 CI |

P5 与 P6 使用不同基线、构建与 GGUF 工件，**不得合并统计**。P6 的 CI 跨 1，不能确认稳定性能收益；“不显著”不等于“已证明没有效果”。

## J. P7 离线复算与文档生成

无需重跑性能实验。

### J.1 P5-C 80 行复算

```powershell
python scripts\p7\recompute_p5_ablation.py
```

输入：P5 消融原始 CSV。输出：`results/p7/reconciliation/`。成功：`point_mismatches=0`。

### J.2 402 行汇总

```powershell
python scripts\p7\build_experiment_summary.py
```

输入：`results/p1`–`results/p6`。输出：`reports/p7/final_experiment_summary.csv`。成功：402 行、25 字段。

### J.3 关键统计量

```powershell
python scripts\p7\verify_report_data.py
```

成功：25/25 PASS。

### J.4 27 组论文图件

```powershell
python scripts\p7\generate_paper_figures.py
python scripts\p7\generate_mechanism_figures.py
python scripts\p7\build_report_assets.py
```

输出：`report/figures/` 27 SVG + 27 PNG。

### J.5 报告与答辩生成

```powershell
python scripts\p7\build_report.py
python scripts\p7\build_defense_ppt.py
python scripts\p7\build_defense_docs.py
```

输出：`report/report.pdf`、`report/report.html`、`slides/P7_defense.pptx`、DOCX 讲稿与问答。

### J.6 文档审计

```powershell
python scripts\p7\audit_report_pdf.py
python scripts\p7\audit_defense_materials.py
```

成功：16/16 与 41/41。

## K. 预期输出与成功判断

| 环节 | 输入 | 命令 | 输出 | 成功判断 | 环境限制 |
|---|---|---|---|---|---|
| 轻量验收 | 包内关键文件 | `python scripts\p7\verify_submission.py` | 终端报告 | `VERIFY_OK` | 无 |
| P5-C 复算 | P5 消融数据 | `recompute_p5_ablation.py` | reconciliation CSV | 80 行、16 单元、20 检验、0 点误差 | 无 |
| 402 行摘要 | P1–P6 结果 | `build_experiment_summary.py` | 汇总 CSV | 402 行 × 25 字段 | 无 |
| 数据审计 | 报告与数据 | `verify_report_data.py` | 核对 CSV | 25/25 | 无 |
| 报告版面 | 报告 PDF | `audit_report_pdf.py` | 版面 CSV | 16/16 | 无 |
| 答辩审计 | PPTX/PDF | `audit_defense_materials.py` | 审计 CSV | 41/41 | Office/PowerPoint |
| P6 原生测试 | 补丁源码 | CMake + 测试 | 测试日志 | 63/456/0 | MSVC/CMake |
| P6 性能复现 | 模型 + 构建 | `reproduce.py` | 窗口 CSV | 方向与 PM 表一致 | CPU/CUDA、模型 |
| P2/P3/P5 全量 | 模型 + 构建 | 各阶段入口 | 原始数据 | 完整条件记录 | 数小时至一天 |

## 常见问题

- 找不到 `gguf`：确认 `llama.cpp/gguf-py` 存在；脚本会加入 `sys.path`。
- 构建被内存杀死：保持 `-Parallel 1`，关闭占用内存的程序。
- 端口冲突：P6 使用 19300 起的端口，可用 `--port-base` 覆盖。
- 全仓 `pytest` 可能有历史收集冲突：按 `tests/p1`–`tests/p6` 分阶段执行，材料未声称全仓一次性通过。
- 无法获得相同吞吐：先检查模型工件、Commit、构建选项、线程与并发条件；性能结论是带条件的工程证据。
