# 课程项目提交说明

## 1. 基本信息

| 项目 | 内容 |
|---|---|
| 项目名称 | 基于 CPU-GPU 异构架构的 Qwen3 大语言模型推理性能分析与优化 |
| 课程名称 | 计算机组成与体系结构 |
| 学生姓名 | 安玲玉 熊可昕 |
| 学号 | 2024141530124 2024141530097 |
| 完成日期 | 2026年12月 |
| 仓库许可 | MIT（见根目录 `LICENSE`，第三方资产见 `THIRD_PARTY_NOTICES.md`） |

## 2. 双仓库交付与可见性策略

按课程要求，全部代码、文档、讨论记录与实验日志均通过 Git 管理（不以 ZIP 或邮件替代正式 Git 提交）：

| 仓库 | 地址 | 关键分支 / 提交 | 可见性策略 |
|---|---|---|---|
| 核心源码 Fork | `https://github.com/alythynne502-hash/llama.cpp` | `course/qwen3-inference-optimization`（`8326f614d`）；`fix/multi-sequence-decode-threadpool-upstream`（`aaa19def6`） | **Public**（无学号，满足上游 PR 要求） |
| 课程资料主仓库 | `https://github.com/alythynne502-hash/qwen3-course-materials` | `main`（已同步远端 `origin/main`） | **Private**（含完整姓名学号，邀请任课教师/助教为 Collaborator） |

## 3. 核心交付物清单

| 类别 | 路径 |
|---|---|
| 最终课程报告 | `report/report.pdf`（64 页）、源文件 `report/report.md`、`report/references.bib` |
| 报告结构化索引与审计 | `report/meta/`（8 个 CSV/JSON：汇总表、图索引、主张证据、数据/版面/答辩核验） |
| 答辩幻灯片与讲稿 | `slides/defense_slides.pptx`、`slides/defense_slides.pdf`、`slides/defense_script.md`、`slides/defense_QA.md` |
| 自主源码补丁 | `source/patches/P6_final.patch`、`source/patches/P6_patch_summary.md` |
| 跨机器统一复现入口 | `run.py`、`QUICK_START.md`、`REPRODUCIBILITY.md`、`docs/ENGINEERING_SPEC.md` |
| 原始实验数据 | `results/p1/`–`results/p6/`（保留全部负向与中性结果） |
| 规范记录与上游 PR 材料 | `docs/DATA_SOURCES.md`、`docs/data_sources.csv`、`docs/LICENSES.md`、`docs/DEVELOPMENT_LOG.md`、`docs/DISCUSSIONS.md`、`docs/p6/pr/` |

## 4. 一键离线验收命令（无需 GPU 与模型权重）

```powershell
python run.py check-env
python run.py test
python run.py audit
python run.py demo
```

## 5. 团队成员分工

| 成员 | 学号 | 主要负责内容 | 贡献份额 |
|---|---|---|---|
| 安玲玉 | 2024141530124 | 环境搭建与构建、异构架构性能建模与微基准、`llama.cpp` 源码审计与谓词补丁、原生测试与上游 PR 准备 | 50% |
| 熊可昕 | 2024141530097 | 权重与 KV Cache 量化实验、PPL 质量评估、并发配对统计分析、报告撰写与答辩 PPT 制作 | 50% |

## 6. 上游贡献真实状态

```text
个人 Fork 补丁分支：已推送（fix/multi-sequence-decode-threadpool-upstream @ aaa19def6，基于 0f8f3d7b9）
上游可复现 Issue：https://github.com/ggml-org/llama.cpp/issues/34648 (#34648, open)
上游 Pull Request：https://github.com/ggml-org/llama.cpp/pull/34649 (#34649, open, Fixes #34648)
上游合并状态：待审阅（未合并），当前不申报 +10% 加分
```
