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

## 2. 仓库交付与可见性策略

按课程要求，全部代码、文档、讨论记录与实验日志均通过 Git 管理（不以 ZIP 或邮件替代正式 Git 提交）：

| 仓库 | 地址 | 关键分支 / 提交 | 可见性策略 |
|---|---|---|---|
| 上游原始仓库 | [ggml-org/llama.cpp](https://github.com/ggml-org/llama.cpp) | 版本见报告实验设置 | **Public** |
| 核心源码 Fork | [alythynne502-hash/llama.cpp](https://github.com/alythynne502-hash/llama.cpp) | [课程实验分支 `8326f614d`](https://github.com/alythynne502-hash/llama.cpp/tree/course/qwen3-inference-optimization)，当前 PR 为 `8c11ad2b9` | **Public** |
| 课程资料主仓库 | [qwen3-course-materials](https://github.com/alythynne502-hash/qwen3-course-materials) | `main` | **Public**（评分期间公开，评分结束后方可转私有） |

## 3. 核心交付物清单

| 类别 | 路径 |
|---|---|
| 学习通答题框 | [答题框文本](report/chaoxing_submission.md) |
| 学习通 PDF 附件 | [官方模板 PDF](report/course_project_report.pdf)，含 [可编辑 Word](report/course_project_report.docx) |
| 扩展技术报告 | [扩展技术报告 PDF](report/report.pdf)、源文件 `report/report.md`、`report/references.bib` |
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

## 5. 团队成员信息

> 按课程最终提交规范，各成员贡献份额不自报，由教师侧 AI 分析三仓库 commit / PR 历史核定。

| 角色 | 姓名 | 学号 |
|---|---|---|
| 组长 | 安玲玉 | 2024141530124 |
| 组员 1 | 熊可昕 | 2024141530097 |

## 6. 上游贡献真实状态

```text
当前 PR 补丁分支：fix/multi-sequence-decode-threadpool-upstream @ 8c11ad2b9，基于 237d04487
上游可复现 Issue：https://github.com/ggml-org/llama.cpp/issues/34648 (#34648, open)
上游 Pull Request：https://github.com/ggml-org/llama.cpp/pull/34649 (#34649, open, Fixes #34648)
上游合并状态：待审阅（未合并），当前不申报 +10% 加分
```
