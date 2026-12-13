# P7-C 最终报告

> 后续说明：P7-C-R 对报告做了最终修正（谓词表述、E10 溯源、派生图表与版面），页数与字数已变化。最终数据以 `reports/p7/P7_C_R_FINAL_REPORT.md` 为准；本文件保留 P7-C 阶段当时的记录。

生成时间：2026-12-11  
阶段：P7-C（正式课程报告与 PDF、内容审计、版面审计、评分证据更新）  
**P7_C_STATUS = COMPLETE_WITH_OPEN_ITEMS**

## 1. 结论摘要

P7-C 已完成正式中文课程报告与 PDF，共 9 章、62 页（封面 1 + 目录 2 + 正文 59），中文正文 20,897 字（9 章正文 20,003 字，全文 21,001 字），27 张图（正文图1–图26 + 附图A-1）、25 张表、23 条参考文献。

报告使用 P1–P6 真实实验数据与 P7-A/B 核验资产，未重新做大规模性能实验，未修改 llama.cpp 生产源码，未修改 P6 贡献 Commit，未 push/rebase/创建 PR 或 Issue。负结果、本地贡献、未合并状态均保留。因存在封面占位符、E10 溯源差异、测试目录冲突与上游未合并等开放项，状态定为 **COMPLETE_WITH_OPEN_ITEMS**，不是“完美完成”。

## 2. 交付物

| 文件 | 大小 | 说明 |
|---|---:|---|
| `report/report.pdf` | 7,578,887 B（7.23 MiB） | 最终 PDF，62页 |
| `report/report.md` | 110,125 B | 正式报告源文件 |
| `report/report.html` | 154,364 B | 未分页预览 |
| `report/report.css` | — | A4 学术排版样式 |
| `report/references.bib` | 9,202 B | 23 条 BibTeX |
| `report/README.md` | 2,717 B | 构建环境与命令说明 |
| `report/figures/` | 54 文件 | 27 PNG（PDF 使用）+ 27 SVG（矢量源） |
| `reports/p7/report_figure_mapping.csv` | 9,582 B | 27 行图表映射，含 PNG 与 SVG 源 |
| `reports/p7/report_build_meta.json` | 277 B | 页数、字数、图注、书签统计 |
| `reports/p7/P7_C_CONTENT_AUDIT.md` | — | 内容与数据一致性审计 |
| `reports/p7/P7_C_PDF_LAYOUT_AUDIT.md` | — | 逐页版面审计 |
| `reports/p7/report_data_verification.csv` | 3,519 B | 25 项数值/结构核对 |
| `reports/p7/pdf_layout_checks.csv` | 1,228 B | 16 项版面程序化检查 |
| `docs/COURSE_GRADING_EVIDENCE.md` | — | 项目报告项已更新；PR 加分仍未获得 |

## 3. 报告结构

| 章节 | 标题 | 主要内容 |
|---|---|---|
| 封面 | — | 中英文题目、课程/姓名/学号/班级/教师/日期 |
| 摘要 | — | 中文摘要、关键词；英文摘要、Keywords |
| 目录 | — | 86 个一、二级标题，正文页码 |
| 第1章 | 绪论 | 背景、国内外现状、RQ1–RQ4、平台与术语、研究流程 |
| 第2章 | 理论基础与性能模型 | Qwen3 结构、Prefill/Decode、GGUF 量化、Roofline、ubatch 语义、统计协议 |
| 第3章 | 实验系统与实验设计 | 硬件、软件栈、模型与数据、系统架构、指标、证据等级、效度控制 |
| 第4章 | 架构层面的性能分析（RQ1） | CPU/CUDA、线程扩展、P/E 核、offload、上下文深度、带宽 |
| 第5章 | 配置层面的性能优化：权重量化与KV Cache（RQ2） | 七档权重、四种 KV 组合、PPL、容量、推荐配置 |
| 第6章 | 源码级优化：ubatch线程池选择（RQ3） | 缺陷定位、根因、P4 验证、最小补丁、并发安全、测试、替代方案 |
| 第7章 | 优化效果、稳定性与可复现性（RQ4） | P5 正式配对、12 条件 CI、消融、机制、泛化/负结果、P6 复现、稳定性 |
| 第8章 | 讨论 | 三层贡献、适用边界、相关工作、工程启示、效度威胁、开放项 |
| 第9章 | 结论与展望 | RQ1–RQ4 结论、五个展望、提交与复现说明 |
| 参考文献 | — | [1]–[23] |
| 附录A | 补充图表 | 附图A-1 P5 持续并发稳定性 |
| 附录B | 复现命令与文件清单 | 四条命令、输入输出清单 |
| 附录C | 15条论文主张核对摘要 | C01–C15 |

## 4. 实际执行命令

在 `D:\Qwen3-course-project\qwen3-course-materials` 执行：

```bash
PYTHONIOENCODING=utf-8 python scripts/p7/build_report_assets.py
PYTHONIOENCODING=utf-8 python scripts/p7/build_report.py
PYTHONIOENCODING=utf-8 python scripts/p7/audit_report_pdf.py
PYTHONIOENCODING=utf-8 python scripts/p7/verify_report_data.py
```

为逐页查看，另用 PyMuPDF 将 62 页导出为 120 dpi PNG；审计完成后已删除临时页面目录与教师课程页截图。

最终构建统计：

```text
body_pages 59
toc_pages 2
total_pages 62
body_chinese_chars 20897
body_figure_captions 27
body_table_captions 25
headings 86
toc_missing_headings []
pdf_bytes 7578887
```

## 5. 审计结果

### 5.1 内容与数据

`python scripts/p7/verify_report_data.py`：**25/25 通过**。包括：

- 9 章顺序、27 图连续编号、25 表连续编号、表头/分隔线一致；
- 23 条参考文献且正文引用 1–23 全部出现；
- 27 行图表映射及 PNG 文件全部存在；
- P5 CPU l512 np4：1.0417468，CI [1.0118483, 1.0741285]，10/10，p=0.001953125；
- P5 CPU l512 np2：1.0571047，CI [1.0040112, 1.0982450]，p=0.0625；
- P5 CPU l4096 np2：1.0519119，CI [0.9964906, 1.1207798]；
- P6 PM1：1.0119662，CI [0.9763464, 1.0434618]，n=3，2/1；PM2 0.9723606；PM3 1.0092811；
- P3 七档文件大小与 PPL 全部与原始 CSV 一致；
- Q5_K_M 0.953、Q3_K_M 0.926、KV Q8/Q4 0.981 等负结果保留；
- 无“上游已合并/PR 已合并”等虚假表述；H2/H3 使用修正定义。

### 5.2 PDF 版面

`python scripts/p7/audit_report_pdf.py`：**16/16 通过**。逐页实际查看 62 页，结论：

- 封面、两页目录、正文 59 页结构完整；正文页脚 1–59 连续；
- 27 张图全部正常渲染，无破图；25 张表完整，无裁切；
- 目录 86 项与书签页码一致；第8章 48、参考文献 54、附录A 57；
- SimSun、SimHei、Times New Roman 已嵌入；
- 无字面 Markdown、无空白正文页、无文字/图片越界。

### 5.3 修复记录

| 问题 | 修复 |
|---|---|
| 图2/图5/图6 破图 | `<base href>` 补尾斜杠；SVG 改用 300 dpi PNG |
| 表9 字面管道符 | 分隔线由 5 列改为 4 列 |
| 目录第8章=6、参考文献=51 | 标题改为整行精确匹配 |
| 书签整体早1页 | 合并页码公式修正为 `1 + toc_pages + no` |
| P7-B Fig07/09/12 模型行覆盖 | 报告副本按 `qwen3-1.7b` 重绘；P7-B 原资产未改 |
| H2/H3 标签互换 | 按 C4/C3=(8/16)、C6/C5=(16/8) 修正并披露 |

## 6. 15 条论文主张最终复核

| ID | 主张 | 最终结论 | 关键边界 |
|---|---|---|---|
| C01 | CUDA 吞吐显著高于 CPU | 支持（全量 offload） | ngl0/部分 offload 差距小，非配对 |
| C02 | 增加 CPU 线程总能提高性能 | 不支持 | 8线程后 Decode 回退 |
| C03 | Decode 受访存限制 | 有条件支持 | 无硬件计数器，理论估算 |
| C04 | 权重量化减少存储 | 支持 | 文件大小≠峰值内存 |
| C05 | Q4_K_M 性能质量折中较好 | 有条件支持 | PPL +11.35%，非所有任务最优 |
| C06 | 比特越低速度越快 | 不支持 | 非单调，Q2_K 不可用 |
| C07 | KV 量化减少容量 | 支持 | 容量≠吞吐 |
| C08 | KV 量化不损害质量 | 不支持 | Q4/Q4 PPL +30.9% |
| C09 | P5 候选谓词有共享序列缺陷 | 支持（源码/测试） | 构造 ubatch，非端到端 trace |
| C10 | P6 谓词修复序列计数问题 | 支持（源码/测试） | 仅改线程池；非上游合并 |
| C11 | P5 CPU np4 改善约 4.2% | 支持（限定条件） | 单模型/单机/单负载 |
| C12 | P5 在所有 CPU 场景有效 | 不支持 | np1 中性；np2 未达显著 |
| C13 | P5 显著提升 CUDA | 不支持（中性） | CI 跨1 |
| C14 | P6 复现确认 4.2% | 不支持 | PM1 CI 跨1；PM2/3 单配对 |
| C15 | P6 已被上游合并 | 不成立 | 本地提交；无 PR/合并证据 |

## 7. 开放项

1. 封面课程名称、学生姓名、学号、指导教师为占位符，提交前需手工填写。
2. E10：P3 GGUF revision 记录与早期材料不一致，报告保留两个来源，未伪造统一。
3. 全仓 `pytest tests` 因 P2/P3 同名 `test_analysis.py` 收集冲突；分阶段 235 项通过，未擅自调整目录。
4. P6 补丁仅在本地分支 `fix/multi-sequence-decode-threadpool`（8f85082d2），未 push、未创建 PR、未合并；上游 +10% 不得声明为已获得。
5. CPU 多并发下 RSS 每轮约 +280 MB 的增长未定位到具体分配来源。
6. P7-B 原始 Fig07/Fig09/Fig12 仍有模型行覆盖缺陷；本次只修正报告副本，P7-B 文件未改。
7. P7-D/E 的 PPT、最终提交与答辩材料未开始；本阶段按要求停在 P7-C。

## 8. 仓库/工作树状态

| 位置 | 分支/HEAD | 状态 |
|---|---|---|
| `D:\Qwen3-course-project\qwen3-course-materials` | `main` / 89c9c3f | 有未跟踪的 `figures/`、`report/`、`reports/p7/`、`results/p7/`、`scripts/p7/`；`docs/COURSE_GRADING_EVIDENCE.md` 已修改；未提交 |
| `D:\Qwen3-course-project\llama.cpp` | `course/qwen3-inference-optimization` / 8326f614d | 工作区干净 |
| `D:\Qwen3-course-project\llama-p6-pr` | `fix/multi-sequence-decode-threadpool` / 8f85082d2 | 工作区干净；P6 贡献提交未合并 |
| `D:\Qwen3-course-project\llama-p6-base` | detached / 51b2562cd | 工作区干净；P6 基线 |
| `D:\Qwen3-course-project\llama-p5-diag`（额外） | detached / 8326f614d | `src/llama-context.cpp` 有既存修改，属 P5 诊断态，未动 |

## 9. 禁止项确认

- 未修改 llama.cpp 核心生产源码；
- 未修改 P6 贡献 Commit；
- 未修改 P1–P6 原始实验数据；
- 未修改历史 manifest；
- 未删除历史失败日志；
- 未隐藏负结果；
- 未改变统计协议；
- 未重新进行大规模性能实验；
- 未擅自修复全仓测试目录布局；
- 未擅自添加许可证；
- 未复制教师课程 PDF 进入仓库；
- 未执行 push、rebase、PR 或 Issue 创建；
- 未提前进入 P7-D/E。

## 10. 最终状态

**P7_C_STATUS = COMPLETE_WITH_OPEN_ITEMS**

报告与 PDF 已真实生成并审计，数据和负结果可追溯；因封面个人信息待填、E10 溯源差异、测试目录冲突、P6 未合并及 P7-D/E 未开始，不能标记为无保留的“完全完成”。等待审阅后再决定是否进入 P7-D/E。
