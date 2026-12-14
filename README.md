# 基于 CPU-GPU 异构架构的 Qwen3 大语言模型推理性能分析与优化

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

本仓库为《计算机组成与体系结构》课程项目资料与实验工程仓库，保存统一复现入口、实验脚本、C++/CUDA 带宽微基准、单元测试、原始实验数据、最终课程报告（PDF）与答辩幻灯片。模型权重、编译产物与虚拟环境不随仓库分发。

核心推理引擎代码位于同级目录的 `llama.cpp` Fork（`alythynne502-hash/llama.cpp`），与本仓库共同组成标准双仓库结构：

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

本仓库所有脚本均通过 [scripts/common/env_paths.py](scripts/common/env_paths.py) 自动发现路径与工具链，**不含任何个人电脑盘符硬编码**。可用环境变量 `QWEN3_WORKSPACE`、`LLAMA_CPP_DIR`、`QWEN3_MODELS_DIR`、`CUDA_PATH`、`VCVARS64` 覆盖默认同级目录布局。

```powershell
# 1. 安装 Python 依赖
python -m pip install -r requirements.txt

# 2. 环境与路径自动诊断
python run.py check-env

# 3. 一次性运行全仓单元测试（含 236 个用例与路径便携性守卫）
python run.py test

# 4. 运行离线演示（5 类 ubatch 谓词边界验证 + 核心实验证据汇总）
python run.py demo

# 5. 运行全链路自动化审计（报告数据 25 项、PDF 版面 16 项、PPT 41 项、来源清单、路径守卫）
python run.py audit

# 6. 重建最终课程报告 PDF 与答辩 PPT/PDF
python run.py build-docs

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
| 候选修复版正式配对（`8326f614d`） | CPU `l512 np4`（`-t 8 -tb 16`）：吞吐中位数 `23.09 → 23.93 t/s`，配对比值 `1.0417`，95% CI `[1.0118, 1.0741]`，`10/10` 同向，Wilcoxon `p=0.001953`，TPOT `−7.2%`，E2E `−4.0%` | 收益仅在特定 CPU 多并发条件成立；CUDA 全部条件中性；`Q5_K_M`/`Q3_K_M` 泛化比值 `<1`（均已保留） |
| 最终语义补丁复现（`8f85082d2`） | 原生 C++ 测试 `63 用例 / 456 断言 / 0 失败`（新增 42 断言）；PM1 独立复现比值 `1.0120`，95% CI `[0.9763, 1.0435]`（`n=3`） | 语义正确性已验证；因样本少且 GGUF 工件不同，与候选版**不合并统计** |

---

## 四、团队成员分工与贡献归属

本项目由两名成员按约 **50% / 50%** 的均衡分工协作完成（完整说明见报告附录 D 与 [docs/ENGINEERING_SPEC.md](docs/ENGINEERING_SPEC.md)）：

| 成员 | 学号 | 主要负责模块与贡献内容 | 贡献份额 |
|---|---|---|---|
| 安玲玉 | 2024141530124 | 实验环境搭建与原生 CPU/CUDA 构建、异构架构性能建模与 C++/CUDA 微基准、`llama.cpp` 源码审计与三阶段谓词补丁、原生单元测试及上游 PR 准备 | 50% |
| 熊可昕 | 2024141530097 | 权重与 KV Cache 量化实验、WikiText-2 困惑度质量评估、并发配对统计分析、课程设计报告撰写与答辩 PPT 制作 | 50% |

---

## 五、仓库结构与交付物导航

| 路径 | 说明 |
|---|---|
| [run.py](run.py) | 跨机器统一 CLI 入口（环境检查 / 构建 / 复现 / 演示 / 测试 / 出稿 / 审计） |
| [report/report.pdf](report/report.pdf) | 最终课程设计报告 PDF（64 页、27 图、25 表、23 参考文献）及源文件 `report/report.md`、`report/meta/` |
| [slides/defense_slides.pptx](slides/defense_slides.pptx) | 答辩幻灯片（20 页：12 主讲 + 8 备用）、[defense_slides.pdf](slides/defense_slides.pdf)、讲稿与 70 问 QA |
| [source/patches/P6_final.patch](source/patches/P6_final.patch) | `llama.cpp` 最终 5 文件语义补丁（`+136/−6`）与说明 |
| [docs/](docs/) | 数据来源清单（`data_sources.csv`）、许可证说明（`LICENSES.md`）、开发日志（`DEVELOPMENT_LOG.md`）、讨论记录（`DISCUSSIONS.md`）、评分证据（`COURSE_GRADING_EVIDENCE.md`）、工程规格书（`ENGINEERING_SPEC.md`）与上游 PR 材料（`docs/p6/pr/`） |
| `tools/p2/` | 自研 OpenMP CPU 内存带宽与 CUDA 显存/PCIe 带宽微基准 |
| `scripts/`、`configs/`、`tests/`、`results/` | 底层实验与验证实现（保留历史分层目录以确保 5,400+ 原始数据溯源稳定，外部复现请优先使用 `run.py`） |

---

## 六、Git 仓库同步、隐私策略与上游 PR 状态

- **资料仓库（本仓库）**：已推送至 `origin/main`（`alythynne502-hash/qwen3-course-materials`）；因包含作者完整学号，设为 **Private** 并向任课教师/助教开放 Collaborator 访问权限。
- **核心仓库 Fork**：`alythynne502-hash/llama.cpp` 保持 **Public**（不含个人学号），已推送课程实验分支 `course/qwen3-inference-optimization`（`8326f614d`）、归档补丁分支 `fix/multi-sequence-decode-threadpool`（`8f85082d2`）以及最新 Rebase PR 分支 `fix/multi-sequence-decode-threadpool-upstream`（`aaa19def6`，基于 `0f8f3d7b9`）。
- **上游 `ggml-org/llama.cpp` PR 状态**：已正式提交可复现 Issue [#34648](https://github.com/ggml-org/llama.cpp/issues/34648) 与关联 Pull Request [#34649](https://github.com/ggml-org/llama.cpp/pull/34649)（`open`，等待上游维护者审批 CI 与审阅）；当前**尚未合并，不申报 `+10%` 合并加分**。

---

## 七、许可证

本仓库原创代码与文档采用 [MIT License](LICENSE)。第三方模型权重（Qwen3，Apache-2.0）、推理引擎（llama.cpp，MIT）与评估数据集（WikiText-2，CC BY-SA 3.0）沿用各自原始许可，详见 [docs/LICENSES.md](docs/LICENSES.md) 与 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
