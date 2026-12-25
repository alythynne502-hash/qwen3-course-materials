# 基于 CPU-GPU 异构架构的 Qwen3 大语言模型推理性能分析与优化

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

本仓库保存《计算机组成与体系结构》课程项目的实验脚本、测试、原始数据和报告。学习通提交使用 [答题框文本](report/chaoxing_submission.md) 和 [课程模板 PDF](report/course_project_report.pdf)。完整实验细节见 [扩展技术报告](report/report.pdf)。模型权重、编译产物与虚拟环境不随仓库分发。

核心源码见 [llama.cpp Fork 的课程实验分支](https://github.com/alythynne502-hash/llama.cpp/tree/course/qwen3-inference-optimization)。分级复现所需的本地目录如下。

```text
<WORKSPACE_ROOT>/
├── llama.cpp/                 核心仓库：课程优化分支（8326f614d）
├── llama-p6-pr/               核心仓库：纯净上游贡献分支（8f85082d2，零 force-push 保留）
├── models/                    本地 GGUF 模型权重（不提交至 Git）
└── qwen3-course-materials/    本仓库：统一入口 run.py、脚本、数据、报告与答辩材料
```

---

## 一、项目核心工作

1. **异构架构性能画像与理论建模**：在 Intel Core i7-13620H（6P+4E / 16 线程）与 NVIDIA RTX 4060 Laptop（8 GiB）上，系统测量 CPU/CUDA 后端、线程扩展、P/E 核亲和性、GPU offload 深度与上下文长度对 Prefill/Decode 的影响，并以自研 C++/CUDA 带宽微基准与 Roofline/KV 容量模型解释瓶颈。
2. **权重与 KV Cache 量化权衡**：系统评估 7 档权重量化（F16 → Q2_K）与 4 组 KV Cache 精度（F16/F16、Q8/Q8、Q8/Q4、Q4/Q4）在存储体积、吞吐与 WikiText-2 困惑度（PPL）上的权衡。
3. **自主源码级优化（`llama.cpp` 线程池选择缺陷修复）**：
   - 定位 `llama_context::process_ubatch` 原判据 `ubatch.n_tokens > 1` 会把“多序列、每序列单 token”的纯 Decode 误送入 batch 线程池（`-tb`）。
   - 先用候选修复判据 `n_tokens > n_seqs_unq`（提交 `8326f614d`）完成严格交替配对统计验证；随后针对“多序列共享 token 行”反例升级为统计序列-token 关联总数 `n_seq_tokens_total > n_seqs_unq`（提交 `8f85082d2`，5 文件 `+136/−6`），并补充 42 条原生 C++ 单元测试断言（总计 63 用例 / 456 断言 / 0 失败）。
   - 量化算法、FlashAttention 与 Qwen3 模型权重均来自上游开源生态，本项目不将其冒充为原创算法。

---

## 二、快速开始（跨机器统一入口 `run.py`）

离线分析和测试可以直接在资料仓库执行。真实 GGUF 测试需要本地模型与 `llama.cpp/gguf-py`，可用 `LLAMA_CPP_DIR` 和 `QWEN3_MODELS_DIR` 指定位置。运行一组历史复现实验时，按指南准备配置所列的基线和补丁版二进制。[快速开始](QUICK_START.md)

```powershell
# 1. 安装 Python 依赖
python -m pip install -r requirements.txt

# 2. 环境与路径自动诊断
python run.py check-env

# 3. 运行测试（无模型时 227 通过、9 跳过，有配套模型和源码时 236 通过）
python run.py test

# 4. 运行离线演示（5 类 ubatch 谓词边界验证 + 核心实验证据汇总）
python run.py demo

# 5. 核对正式提交版、扩展报告、文档版面及来源清单
python run.py audit

# 6. 在安装 Microsoft Word 的 Windows 上重建模板 PDF、DOCX 和学习通稿
python run.py build-docs --scope submission

# 7. 本地构建 llama.cpp 与运行复现实验（可选，需准备模型权重）
python run.py build --backend cpu --parallel 1
python run.py reproduce --stage analysis
```

更多分级复现说明见 [QUICK_START.md](QUICK_START.md) 与 [REPRODUCIBILITY.md](REPRODUCIBILITY.md)。

---

## 三、核心实验结论与证据边界

| 实验主题 | 代表性结果 | 统计口径与边界 |
|---|---|---|
| 异构后端对照（1.7B `Q4_K_M`） | Prefill `134.2 → 8058.4 t/s`（≈60×）；Decode `18.3 → 150.9 t/s`（≈8.3×） | 非配对基准 `n=5`，反映双后端算子与带宽差异 |
| 权重量化权衡（1.7B） | `Q4_K_M` 体积 `−68.5%`（1223 MiB），CPU Decode `8.13 → 21.60 t/s`（2.66×），PPL `+11.35%` | `Q3_K_M` PPL `+30.6%`，`Q2_K` `+725%` 不可用 |
| KV Cache 量化（1.7B `c4096`） | `Q4/Q4` 容量 `448 → 126 MiB`（`−72%`），但 PPL `+30.9%`；`Q8/Q8` 质量中性 | 容量下降不等于吞吐同比提升 |
| 候选修复版配对（`8326f614d`） | CPU `l512 np4` 窗口聚合输出吞吐 `23.09 → 23.93 t/s`，配对比值 `1.0417`，校正后 95% CI `[1.0118, 1.0660]`，`10/10` 同向，`p=0.001953` | 每侧 40 个请求。候选矩阵 CPU 和 CUDA 各 6 个条件，6 个 CUDA 条件的区间均跨 1。泛化保留负向结果 |
| 历史最终补丁（`8f85082d2`） | 原生 C++ `63 用例 / 456 断言 / 0 失败`。PM1 `1.0120`，95% CI `[0.9763, 1.0435]`，`n=3` | 采用预构建 GGUF，独立于候选数据 |
| 当前 PR（`8c11ad2b9`） | 同源 GGUF 的 10 对复测比值 `1.0456`（+4.56%，CI `[0.9998, 1.0560]`，`p=0.083984`），原生测试 `64/486/0` | 父提交 `237d04487`。区间跨 1，7 正 3 负，单机后台负载仍有差异。[复测记录](results/p8/PR34649_cpu_l512_np4/) |

---

## 四、团队成员信息

> 按课程最终提交规范，**各成员贡献份额不自报**，将由教师侧 AI 分析三仓库 commit / PR 历史核定。

| 角色 | 姓名 | 学号 |
|---|---|---|
| 组长 | 安玲玉 | 2024141530124 |
| 组员 1 | 熊可昕 | 2024141530097 |

---

## 五、仓库结构与交付物导航

| 路径 | 说明 |
|---|---|
| [run.py](run.py) | 跨机器统一 CLI 入口（环境检查 / 构建 / 复现 / 演示 / 测试 / 出稿 / 审计） |
| [report/course_project_report.pdf](report/course_project_report.pdf) | 官方六节模板。附件源文件为 [Word 版](report/course_project_report.docx) |
| [report/report.pdf](report/report.pdf) | 扩展技术报告，含原始图表、统计细节、参考文献与实验限制 |
| [slides/defense_slides.pptx](slides/defense_slides.pptx) | 答辩幻灯片（20 页：12 主讲 + 8 备用）、[defense_slides.pdf](slides/defense_slides.pdf)、讲稿与 70 问 QA |
| [source/patches/P6_final.patch](source/patches/P6_final.patch) | `llama.cpp` 最终 5 文件语义补丁（`+136/−6`）与说明 |
| [docs/](docs/) | 数据来源清单（`data_sources.csv`）、许可证说明（`LICENSES.md`）、开发日志（`DEVELOPMENT_LOG.md`）、讨论记录（`DISCUSSIONS.md`）、评分证据（`COURSE_GRADING_EVIDENCE.md`）、工程规格书（`ENGINEERING_SPEC.md`）与上游 PR 材料（`docs/p6/pr/`） |
| `tools/p2/` | 自研 OpenMP CPU 内存带宽与 CUDA 显存/PCIe 带宽微基准 |
| `scripts/`、`configs/`、`tests/`、`results/` | 底层实验与验证实现（保留历史分层目录以确保 5,400+ 原始数据溯源稳定，外部复现请优先使用 `run.py`） |

---

## 六、Git 仓库同步、隐私策略与上游 PR 状态

- **资料仓库（本仓库）**：已推送至 `origin/main`（`alythynne502-hash/qwen3-course-materials`）；按课程最终提交要求，**评分期间保持 Public**（评分结束后方可转私有）。
- **核心仓库 Fork**：`alythynne502-hash/llama.cpp` 保持 **Public**，含课程实验分支 `8326f614d`、历史最终补丁分支 `8f85082d2` 和当前 PR 分支 `8c11ad2b9`。
- **上游状态（2026-12-25）**：Issue [#34648](https://github.com/ggml-org/llama.cpp/issues/34648) 和 PR [#34649](https://github.com/ggml-org/llama.cpp/pull/34649) 都开放，代码所有者已收到审阅请求，合并加分为 0。版本沿革见 [上游贡献状态](docs/UPSTREAM_CONTRIBUTION_STATUS.md)。

---

## 七、许可证

本仓库原创代码与文档采用 [MIT License](LICENSE)。第三方模型权重（Qwen3，Apache-2.0）、推理引擎（llama.cpp，MIT）与评估数据集（WikiText-2，CC BY-SA 3.0）沿用各自原始许可，详见 [docs/LICENSES.md](docs/LICENSES.md) 与 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
