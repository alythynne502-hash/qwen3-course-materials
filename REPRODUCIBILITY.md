# 完整可复现性手册

从 [三级复现指南](QUICK_START.md) 选择所需验证范围。历史实验留存原始日志与原始路径。统一入口的 GGUF 元数据读取和 P5/P6 压测可用文中的环境变量调整配套源码、模型与工作区位置。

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
| 当前 PR | 基线 `237d04487aef89b40e1b564bda5843308ac71b48` → 补丁提交 `8c11ad2b9076d3aabd292462369905e6c68f1b74` |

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

# 1. 资料库单独运行测试，预期 227 通过、9 个模型相关用例跳过
# 同时提供源码 gguf-py 和模型时，预期 236 通过
python run.py test

# 2. 离线谓词演示与核心数据摘要
python run.py demo

# 3. 重建正式提交的 Word、PDF 和答题框稿（Windows + Microsoft Word）
python run.py build-docs --scope submission

# 4. 审计正式附件与扩展技术档案
python run.py audit

# 5. 离线复算已归档的 P5 主条件
python run.py reproduce --stage analysis
```

端到端阶段 `smoke`、`performance` 需要按 [快速开始](QUICK_START.md#level-3端到端推理与性能复现需要准备模型权重约-2060-分钟) 的版本表准备成对二进制和模型。新测量进入独立运行目录。若只重建扩展报告，使用 `--scope archive`，需要安装 Edge 或 Chrome。PowerPoint 仅用于 `--scope slides`。

---

## 4. 模型工件双轨与数据溯源

外部来源登记于 [docs/data_sources.csv](docs/data_sources.csv)，资产的署名及许可见 [第三方声明](THIRD_PARTY_NOTICES.md)。24 条台账通过格式与文件存在性检查。模型工件存在两条来源链。

| 工件链 | 使用范围 | Qwen3-1.7B revision | Qwen3-0.6B revision |
|---|---|---|---|
| 预构建 GGUF（`Q4_K_M`） | 架构基线与最终补丁独立复现 | `6dbdb2e3…` | `c9563381…` |
| 官方源模型 → 自量化 GGUF | 量化权衡与候选修复正式配对验证 | `980712f…` | `d033240…` |

由于两条链的量化生产者与上游源码基线均不同，**候选修复版（`8326f614d`）与最终语义补丁（`8f85082d2`）的性能结果严格分开报告，禁止合并统计**。

---

## 5. 上游 PR 验证

若要验证已提交的版本，检出固定的 `8c11ad2b9`，按照 [Level 2](QUICK_START.md) 的静态编译步骤执行 `test-batch-alloc`，该版本已记录 64 个用例、486 条断言、0 失败。需要试验后续 `upstream/master` 时，可单独用历史 Rebase 脚本建立新工作树。

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\p6\prepare_upstream_pr.ps1
```

该脚本自动拉取 `upstream/master`、在不修改旧分支的前提下新建独立 worktree 与分支、移植 5 文件补丁、全仓审计 `llama_ubatch` 构造点并重新编译跑通 `test-batch-alloc`。

---

## 6. 已知复现限制

1. **硬件平台特异性**：绝对吞吐数值强依赖具体 CPU 大小核拓扑、内存通道与笔记本散热策略；不同机器上应重点核对方向性趋势与相对比值。
2. **共享机 GPU 波动**：CUDA 条件下存在驱动时钟爬坡与后台干扰，因此配对验证以交替窗口中位数比值与 95% Bootstrap CI 为准。
3. **权重不随仓库分发**：模型文件体积较大且遵循 Apache-2.0 原始来源，需按 `docs/DATA_SOURCES.md` 自行下载。
