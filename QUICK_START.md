# 快速开始（跨机器三级复现指南）

本文件给出三级复现路径。所有命令均在仓库根目录执行，**不依赖原开发机的盘符或安装目录**。如需自定义同级路径，可设置环境变量：`QWEN3_WORKSPACE`、`LLAMA_CPP_DIR`、`QWEN3_MODELS_DIR`、`CUDA_PATH`、`VCVARS64`。

---

## Level 1：离线结果、测试与文档复核（无需 GPU 与模型权重，约 1–2 分钟）

```powershell
# 1. 检查本地 Python、工具链与工作区路径
python run.py check-env

# 2. 一次性运行全仓单元测试（含路径便携性守卫，期望 236 passed）
python run.py test

# 3. 运行离线演示（5 类 ubatch 谓词边界 + 核心实验证据摘要）
python run.py demo

# 4. 一键审计（报告数据 25/25、PDF 版面 16/16、答辩 PPT 41/41、来源 0 错 0 警、路径守卫）
python run.py audit
```

如需单独复算消融统计与统一汇总表：

```powershell
python scripts\p7\recompute_p5_ablation.py
python scripts\p7\build_experiment_summary.py
```

输出分别写入 `results/p7/reconciliation/` 与 `report/meta/final_experiment_summary.csv`。

---

## Level 2：C++ 核心源码补丁正确性复现（需要 CMake + C++ 编译器，约 10–20 分钟）

```powershell
# 1. 检出基线并应用最终 5 文件补丁
git clone https://github.com/ggml-org/llama.cpp
cd llama.cpp
git checkout 51b2562cd0db941d14dd58b39ccdd84c3ecd1086
git apply ..\qwen3-course-materials\source\patches\P6_final.patch
git diff --stat
# 期望：5 files changed, 136 insertions(+), 6 deletions(-)

# 2. 编译并运行原生单元测试
cmake -S . -B build-cpu -DGGML_CUDA=OFF -DLLAMA_BUILD_TESTS=ON -DLLAMA_BUILD_SERVER=OFF
cmake --build build-cpu --config Release --target test-batch-alloc --parallel 4
.\build-cpu\bin\Release\test-batch-alloc.exe
# 期望：63 tests, 456 assertions, 0 failures
```

---

## Level 3：端到端推理与性能复现（需要准备模型权重，约 20–60 分钟）

```powershell
# 1. 下载固定 revision 的参考模型到 <WORKSPACE_ROOT>/models/
python scripts\p1\download_models.py

# 2. 编译 CPU / CUDA 推理工具
python run.py build --backend cpu --parallel 1
python run.py build --backend cuda --parallel 1

# 3. 运行端到端冒烟与性能对比
python run.py reproduce --stage smoke --only R
python run.py reproduce --stage analysis
```

详细环境依赖、统计协议与已知边界见 [REPRODUCIBILITY.md](REPRODUCIBILITY.md) 与 [docs/ENGINEERING_SPEC.md](docs/ENGINEERING_SPEC.md)。
