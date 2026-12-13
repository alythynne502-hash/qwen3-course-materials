# P7-C-R 最终修正报告

生成时间：2026-12-11  
修正对象：`report/report.md`、`report/report.pdf`、派生图件与审计文档  
数据边界：只使用 P1–P6 原始实验结果与既有核验资产；未重跑大规模实验，未修改原始 CSV/JSON、llama.cpp 生产源码、P6 贡献 Commit 或历史 manifest。

## 1. 结论

P7-C-R 的六项要求均已落实：源码贡献的三阶段谓词表述已统一，E10 模型工件溯源已复核并澄清，Fig07/Fig09/Fig12 的模型行覆盖缺陷已同步修复，报告中的内部管理语言已清理，表2/表17跨页拆行、图18留白与英文图号混用已修复，Markdown/HTML/PDF 已用现有工具链重新生成并通过数据与版面审计。

最终 PDF：64 页（封面 1 + 目录 2 + 正文 61），中文正文 21,898 字，27 图、25 表、23 条参考文献。  
数据一致性检查 25/25 通过，PDF 版面检查 16/16 通过。

状态：**P7_C_R_STATUS = COMPLETE_WITH_OPEN_ITEMS**。开放项为封面个人信息占位、上游未合并、全仓 pytest 收集冲突、P6 小样本复现限制等，均已在正文或审计中如实披露。

## 2. R1 核心源码贡献描述修正

原报告在 1.1 与 1.4 把“原始谓词”与“P5 候选谓词”混为一谈。修正后全文统一为三个阶段：

| 阶段 | 位置 | 谓词 |
|---|---|---|
| 原始上游 | `graph_compute(...)` | `ubatch.n_tokens > 1` |
| P5 候选修复 | `8326f614d1b0c48e64872dface44e1c115128d3a` | `n_tokens > n_seqs_unq` |
| P6 最终补丁 | `8f85082d29315553268693c570473cdf52484570` | `n_seq_tokens_total > n_seqs_unq` |

已修改的位置：

- 中文摘要与英文摘要：明确 P5 使用候选判据、P6 使用最终判据，并写明 P6 独立复现“方向为正但样本仅 3 对，未确认 P5 同量级收益”。
- 1.1：按“原始误判—P5 候选—共享 token 漏判—P6 最终修正”的顺序重写。
- 1.4、2.5、6.4、7.1、7.7、7.11、8.2、9.1：统一候选/最终判据的归属，避免把 P5 的 4.2% 写成 P6 最终补丁的收益。
- 2.5 与 6.4 增加共享序列反例：两个序列共享 token 时 `n_tokens=2`、`n_seqs_unq=2`、`n_seq_tokens_total=3`，候选判据为假，最终判据为真。
- 机制图、代码片段与五文件清单保持与 P6 提交一致；未夸大为“算法突破”，仍表述为最小语义修正。
- 明确 P5 与 P6 的模型工件不同，不能把 P6 的未复现单独归因于判据变化。

## 3. R2 E10 模型工件溯源核查

复核 P1 下载记录、P3 转换/量化记录、P5 配置与 P6 模型文件后确认，E10 不是“同一工件的 revision 冲突”，而是两条并行的工件链：

| 工件链 | 使用者 | 1.7B revision | 0.6B revision |
|---|---|---|---|
| Unsloth 预构建 GGUF（Q4_K_M） | P1/P2/P6 | `6dbdb2e3…` | `c9563381…` |
| Qwen 官方源模型 → P3 自量化 GGUF | P3/P5 | `980712f…` | `d033240…` |

结论：

- 两组 revision 属于不同仓库、不同工件族，本身不构成错误。
- 原 P6 材料的错误在于把源模型 revision 标注为实际 GGUF revision；这是标注错误，不是数据冲突。
- P5 与 P6 使用的模型生产者与文件哈希不同，因此不能把两者当作“同一工件上的重复测量”。
- 报告 3.3 节已分别列出两条来源链；7.1、8.6 节把“无法分离判据效应与工件效应”列为限制，不再把 E10 列为待消除的溯源冲突。
- `reports/p7/P7_B0_ERRATA.md` 增加 P7-C-R 复核记录；未编造任何 revision，未修改原始数据。

## 4. R3 派生图表一致性修复

Fig07、Fig09、Fig12 原先在按量化档位建字典时未筛选模型，输出依赖 CSV 行序，当前文件中 1.7B 行恰好位于 0.6B 之后，导致 0.6B 覆盖 1.7B。

修复内容：

- `scripts/p7/generate_paper_figures.py`：三图均显式筛选 `model_id == "qwen3-1.7b"`；Fig07/Fig09 的字典构造、Fig12 的 storage/PPL/perf 容器均只接收 1.7B 行。
- `scripts/p7/build_report_assets.py`：保持同一筛选逻辑，报告专用图与论文图一致。
- 重新生成 27 张 PNG/SVG，更新 `reports/p7/figure_index.csv` 与 `report/figures/`。
- 去除实验图标题中的 `FigNN` 英文前缀，统一以中文“图N”图注编号；Fig12 标题注明质量曲线另见图。
- 未修改任何原始 CSV/JSON 或历史测量值；该问题只影响绘图索引。

## 5. R4 学术化精简

已从正文移除或改写以下内部管理语言：

- 删除“P7-C_STATUS”“rebase”“Codex 任务边界”“教师课程 PDF”“文件管理记录”等开发过程表述。
- 1.1、6.4、6.8、8.6、8.7、9.3 改为研究叙事：保留实验协议、数据来源、复现命令、分析器异常、统计不确定性、负结果与上游未合并状态。
- 8.6 重写为研究开放项：工件双轨、H2 未成立、pytest 收集冲突、P6 样本有限、RSS 增长未定位、上游未合并。
- 8.7 由“课程项目目标回应”改为“研究贡献与可复现性”。
- 9.3 由“提交与复现说明”改为“复现说明”，只保留数据/协议/日志与构建命令。
- 封面说明改为“来自本地实验与已核验资产”。

## 6. R5 排版优化

| 问题 | 处置 |
|---|---|
| 表2 跨页拆行 | 合并两个 PDF 工具行，整表落在正文第11页，无拆行 |
| 表17 跨页拆行 | 整表移至正文第30页，无拆行；前页底部保留约四分之一页空白 |
| 图18 上下大留白 | 调整机制图画布坐标范围，使内容充满画布，数据未裁切、未拉伸 |
| 图内英文图号与中文图注不一致 | 去除 `FigNN` 前缀，统一中文编号 |
| 表格行跨页断开 | CSS 对 `table`、`tr`、`th/td` 增加 `break-inside: avoid` |
| 重复结论、多余分页 | 未强行压缩页数；仅清理内部管理语言造成的冗余段落 |

未删除任何关键实验结果；封面个人信息仍保留占位符。

## 7. R6 重新生成与验证

使用现有工具链重新生成 Markdown、HTML、PDF：

- `python scripts/p7/build_report_assets.py`
- `python scripts/p7/build_report.py`
- `python scripts/p7/verify_report_data.py`
- `python scripts/p7/audit_report_pdf.py`

结果：

| 项 | 结果 |
|---|---|
| 总页数 | 64（封面 1 + 目录 2 + 正文 61） |
| 正文中文字数 | 21,898 |
| 图/表/参考文献 | 27 图 / 25 表 / 23 条 |
| 目录条目 | 86，全部命中，页码一致 |
| 数据一致性 | 25/25 PASS |
| PDF 版面 | 16/16 PASS |
| PDF 大小 | 7,547,612 B |

关键实验数字未变：P5 主条件 1.0417468，CI [1.0118483, 1.0741285]，10/10，p=0.001953125，TPOT −7.2039556%，E2E −4.0019908%；P6 PM1 1.0119662，CI [0.9763464, 1.0434618]，n=3；PM2 0.9723606；PM3 1.0092811。15 条主张的结论与限制仍与 `paper_claims_evidence.csv` 一致。

## 8. 修改文件

- `report/report.md`、`report/report.pdf`、`report/report.html`
- `report/report.css`
- `report/figures/*`（27 组 PNG/SVG 重新生成）
- `scripts/p7/generate_paper_figures.py`
- `scripts/p7/build_report_assets.py`
- `scripts/p7/generate_mechanism_figures.py`
- `scripts/p7/build_figure_index.py`
- `scripts/p7/verify_report_data.py`
- `scripts/p7/audit_report_pdf.py`
- `reports/p7/figure_index.csv`
- `reports/p7/P7_B0_ERRATA.md`
- `reports/p7/P7_C_PDF_LAYOUT_AUDIT.md`
- `reports/p7/P7_C_CONTENT_AUDIT.md`
- `docs/COURSE_GRADING_EVIDENCE.md`

未修改：llama.cpp 核心源码、P6 贡献 Commit、P1–P6 原始实验数据、历史 manifest、历史失败日志、统计协议。

## 9. 未关闭事项

1. 封面课程名称、姓名、学号、指导教师仍为占位符，需提交前手工填写。
2. P6 补丁仍为本地贡献，未 push、未创建 PR、未合并。
3. P6 独立复现仅 3 对，且使用不同 GGUF 工件，不能确认 P5 同量级收益，也不能单独归因于判据变化。
4. `pytest tests` 因 P2/P3 同名测试文件存在收集冲突，仍只能分阶段运行。
5. RSS 每轮约 +280 MB 的增长未定位到具体分配来源。
6. H2（量化与线程池交互）在本数据上仍无法判定。
7. 表17 前页底部有约四分之一页空白，是保持表格完整的排版取舍。

## 10. 状态

**P7_C_R_STATUS = COMPLETE_WITH_OPEN_ITEMS**

P7-C-R 的写作与派生图表修正已完成并通过验证；剩余事项属于研究限制或提交前人工填写，不影响本轮修正结论。按任务要求在此停止，不进入 P7-D/E。
