# 快速开始

本文件给出三级复现路径。命令均在资料仓库根目录执行；Windows PowerShell 示例。路径不依赖原电脑的盘符。

## Level 1：离线结果复核（无需 GPU 与模型权重）

约 1–3 分钟。

### 1.1 轻量验收

```powershell
python scripts\p7\verify_submission.py
```

成功标志：最后一行输出 `VERIFY_OK`，退出码为 0。

### 1.2 P5-C 80 行数据复算

```powershell
python scripts\p7\recompute_p5_ablation.py
```

预期首行：

```text
rows=80 cells=16 tests=20 point_mismatches=0
```

结果写入 `results/p7/reconciliation/`。

### 1.3 402 行统一摘要

```powershell
python scripts\p7\build_experiment_summary.py
```

预期：

```text
rows=402
by_phase={"P1": 6, "P2": 101, "P3": 119, "P4": 32, "P5": 135, "P6": 9}
```

输出：`reports/p7/final_experiment_summary.csv`。

### 1.4 图表与文档复核

```powershell
python scripts\p7\generate_paper_figures.py
python scripts\p7\generate_mechanism_figures.py
python scripts\p7\verify_report_data.py
python scripts\p7\audit_report_pdf.py
python scripts\p7\audit_defense_materials.py
```

预期：

```text
25/25 checks passed
16/16 checks passed
checks: 41  failures: 0
```

## Level 2：源码正确性复现（需要 C++ 构建环境）

约 10–30 分钟，取决于编译速度。

### 2.1 恢复 P6 基线

```powershell
git clone https://github.com/ggml-org/llama.cpp
cd llama.cpp
git checkout 51b2562cd0db941d14dd58b39ccdd84c3ecd1086
```

### 2.2 应用 P6 补丁

```powershell
git apply ..\source\patches\P6_final.patch
git diff --stat
```

预期：

```text
5 files changed, 136 insertions(+), 6 deletions(-)
```

### 2.3 构建并运行原生测试

```powershell
cmake -S . -B build-cpu -DCMAKE_BUILD_TYPE=Release -DGGML_CUDA=OFF
cmake --build build-cpu --config Release --target test-batch-alloc --parallel 1
.\build-cpu\bin\Release\test-batch-alloc.exe
```

预期：63 用例 / 456 断言 / 0 失败。谓词相关新增断言 42 条。

### 2.4 共享 Token 反例

```powershell
python ..\scripts\p7\demo_ubatch_predicate.py
```

预期：Original 选 Batch，P5 候选选 Decode（假阴性），P6 选 Batch。

## Level 3：实际性能复现（需要模型与对应硬件）

不承诺不同电脑得到完全相同的吞吐量；配对方向和结论边界比绝对值更重要。

### 3.1 模型

```powershell
python scripts\p1\download_models.py
```

模型写入同级 `models/`。来源与 revision 见 `docs/DATA_SOURCES.md`。

### 3.2 CPU 构建

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\p1\build_cpu.ps1 -Parallel 1
```

产物：`llama.cpp\build-cpu\bin\Release\llama-server.exe`。

### 3.3 单请求冒烟

```powershell
llama.cpp\build-cpu\bin\Release\llama-server.exe `
  -m models\Qwen3-1.7B\Qwen3-1.7B-Q4_K_M.gguf `
  -c 4096 -t 8 -tb 16 -ngl 0 --host 127.0.0.1 --port 8080
```

另开终端：

```powershell
Invoke-RestMethod -Uri http://127.0.0.1:8080/completion -Method Post `
  -ContentType application/json `
  -Body '{"prompt":"用两句话解释 KV Cache。","n_predict":64,"temperature":0}'
```

### 3.4 代表性 P6 性能窗口

```powershell
python scripts\p6\reproduce.py --stage performance --only PM3
```

PM3 为课程 CUDA np4 单配对。只用 CPU 时可跳过。

### 3.5 P5 主实验（可选，耗时较长）

```powershell
python scripts\p5\run_p5.py --stages 0,A,B,C,D,E,F,G,H
```

该路径会重跑大规模配对实验，不作为教师验收的必需步骤。

## 推荐验收顺序

```text
1. README.md
2. report/report.pdf
3. slides/P7_defense.pptx
4. source/patches/P6_patch_summary.md
5. 本文件 Level 1
6. Level 2 原生测试
7. results/p5/ 与 results/p6/ 中对应原始数据
```

## 常见问题

- `pytest` 全仓一次收集可能存在历史冲突，分阶段测试需按 `tests/p1`–`tests/p6` 分别执行；材料未伪称全仓一次性通过。
- 历史日志含原电脑绝对路径，属于原始实验记录，未改写；本文件与 `REPRODUCIBILITY.md` 使用相对路径。
- 模型权重不随包分发；`releases/p6/p6-source-8f85082.zip` 中的 `models/ggml-vocab-*.gguf` 是上游 tokenizer 词表测试文件，不是 Qwen3 权重。
