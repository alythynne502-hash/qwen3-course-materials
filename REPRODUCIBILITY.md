# 完整可复现性手册

本手册面向外部复现者与评审教师，完整说明软件依赖、路径配置、核心源码版本、数据溯源、文档重建与边界限制。所有脚本均通过 [scripts/common/env_paths.py](scripts/common/env_paths.py) 解析路径，不含任何本机绝对路径硬编码。

---

## 1. 参考实验环境与版本基线

| 类别 | 实测配置 |
|---|---|
| 操作系统 | Windows 11 x64（`10.0.26300`） |
| CPU | Intel Core i7-13620H（6 P-core + 4 E-core，16 逻辑处理器） |
| 内存 | 15.65 GiB |
| GPU | NVIDIA GeForce RTX 4060 Laptop（8,188 MiB，Compute Capability 8.9） |
| 驱动与工具链 | NVIDIA 610.91、CUDA Toolkit 13.2、MSVC 19.51、CMake 4.3.3、Python 3.11.7 |
| 架构基线源码 | `llama.cpp` `b12855`（`9a278b02b83d476d7c9758c8c91e32392f896e66`） |
| 候选修复源码 | 课程优化分支 `course/qwen3-inference-optimization`（`8326f614d1b0c48e64872dface44e1c115128d3a`） |
| 最终语义补丁 | 基线 `51b2562cd0db941d14dd58b39ccdd84c3ecd1086` → 补丁提交 `8f85082d29315553268693c570473cdf52484570` |

---

## 2. 跨机器路径约定与环境变量覆盖

默认推荐同级目录布局：

```text
<WORKSPACE_ROOT>/
├── llama.cpp/
├── llama-p6-pr/               # 或新 rebase 的 llama-p8-pr/
├── models/
└── qwen3-course-materials/
```

若本机目录或编译器安装位置不同，设置以下环境变量即可无改动运行：

- `QWEN3_WORKSPACE`：工作区根目录
- `LLAMA_CPP_DIR`：`llama.cpp` 目录路径
- `LLAMA_PR_DIR`：纯净上游补丁 worktree 路径
- `QWEN3_MODELS_DIR`：本地 GGUF 模型权重目录
- `CUDA_PATH` / `CUDA_HOME`：CUDA Toolkit 根目录（未设置时自动从 `nvcc` 所在路径反推）
- `VCVARS64` / `VSINSTALLDIR`：Windows MSVC `vcvars64.bat` 路径（未设置时自动通过 `vswhere.exe` 探测）

运行 `python run.py check-env` 可立即核验自动发现结果。

---

## 3. 统一复现与验证命令

```powershell
# 安装 Python 依赖
python -m pip install -r requirements.txt

# 1. 全仓单元测试（含路径便携性守卫，236 passed）
python run.py test

# 2. 离线谓词演示与核心数据摘要
python run.py demo

# 3. 重建 64 页报告 PDF 与 20 页答辩 PPT/PDF
python run.py build-docs

# 4. 全链路自动化审计（报告数据 25/25、PDF 版面 16/16、PPT 41/41、来源 0 错 0 警、路径守卫）
python run.py audit

# 5. 端到端推理构建与复现（需下载模型权重）
python scripts\p1\download_models.py
python run.py build --backend all --parallel 1
python run.py reproduce --stage all
```

---

## 4. 模型工件双轨与数据溯源

本项目所有外部来源均登记于 [docs/data_sources.csv](docs/data_sources.csv)（24 条资产，0 错 0 警）。需特别注意模型工件存在两条独立来源链：

| 工件链 | 使用范围 | Qwen3-1.7B revision | Qwen3-0.6B revision |
|---|---|---|---|
| 预构建 GGUF（`Q4_K_M`） | 架构基线与最终补丁独立复现 | `6dbdb2e3…` | `c9563381…` |
| 官方源模型 → 自量化 GGUF | 量化权衡与候选修复正式配对验证 | `980712f…` | `d033240…` |

由于两条链的量化生产者与上游源码基线均不同，**候选修复版（`8326f614d`）与最终语义补丁（`8f85082d2`）的性能结果严格分开报告，禁止合并统计**。

---

## 5. 上游 Rebase 与 PR 提交复现

如需基于最新 `ggml-org/llama.cpp` `master` 复现纯净补丁并提交上游 PR，可使用一键脚本：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\p6\prepare_upstream_pr.ps1
```

该脚本自动拉取 `upstream/master`、在不修改旧分支的前提下新建独立 worktree 与分支、移植 5 文件补丁、全仓审计 `llama_ubatch` 构造点并重新编译跑通 `test-batch-alloc`。

---

## 6. 已知复现限制

1. **硬件平台特异性**：绝对吞吐数值强依赖具体 CPU 大小核拓扑、内存通道与笔记本散热策略；不同机器上应重点核对方向性趋势与相对比值。
2. **共享机 GPU 波动**：CUDA 条件下存在驱动时钟爬坡与后台干扰，因此配对验证以交替窗口中位数比值与 95% Bootstrap CI 为准。
3. **权重不随仓库分发**：模型文件体积较大且遵循 Apache-2.0 原始来源，需按 `docs/DATA_SOURCES.md` 自行下载。
