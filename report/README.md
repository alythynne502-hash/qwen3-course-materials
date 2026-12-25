# 课程报告构建说明

学习通使用课程模板 PDF 和答题框文本。扩展技术报告保存完整实验表、图与附录。

## 文件

| 文件 | 说明 |
| --- | --- |
| `course_project_report.pdf` | 学习通的正式 PDF 附件，按课程模板包含六节 |
| `course_project_report.docx` | 模板报告的可编辑 Word 版本 |
| `chaoxing_submission.md` | 学习通答题框文本 |
| `report.md` | 扩展技术报告正文源文件（封面、摘要、目录占位、9章、参考文献、附录） |
| `report.css` | A4 学术排版样式（宋体正文、黑体标题、页边距、图表分页规则） |
| `report.pdf` | 扩展技术报告 PDF |
| `report.html` | 未分页预览版，便于全文检索 |
| `figures/` | 27张正文图表的 PDF 用 300 dpi PNG 与矢量 SVG 源 |
| `references.bib` | 23条参考文献的 BibTeX 记录（GB/T 7714 风格） |

## 构建环境

构建在 Windows 11 上完成，依赖均已安装：

- Python 3.11.7
- `markdown` 3.11.3
- `playwright`（使用系统 Edge 或 Chrome）
- `PyMuPDF`（`pymupdf` 2.x）
- 字体：SimSun（宋体）、SimHei（黑体）、Times New Roman

PDF 不依赖 pandoc、LaTeX 或 wkhtmltopdf。目录页码由脚本扫描已渲染正文 PDF 的标题生成，正文页脚从 1 开始编号。

## 构建命令

在仓库根目录执行：

```bash
python run.py build-docs --scope submission  # Microsoft Word 导出正式附件，同时生成 DOCX 和答题框稿
python scripts/p7/verify_submission_report.py  # 直接核对 DOCX、PDF 和答题框，读取原始配对数据
python scripts/p7/build_report_assets.py   # 复制/重绘图表，生成 report_figure_mapping.csv
python run.py build-docs --scope archive   # 生成 report/report.pdf 与 report/report.html
python scripts/p7/audit_report_pdf.py      # 版面程序化审计，输出 reports/p7/pdf_layout_checks.csv
python scripts/p7/verify_report_data.py    # 正文数值与数据源核对，输出 reports/p7/report_data_verification.csv
```

`build_report_assets.py` 不覆盖 P7-A/B 已生成的 `figures/p7/` 资产，只在 `report/figures/` 下生成报告副本；P7-B 的 Fig07/Fig09/Fig12 存在模型行覆盖缺陷，报告版按 `qwen3-1.7b` 过滤重绘，缺陷记录在 `reports/p7/P7_C_CONTENT_AUDIT.md`。

## 构建流程

1. 从 `report.md` 中拆出封面、目录占位与正文。
2. 正文 Markdown 转为 HTML，由 Playwright 调 Edge/Chrome 打印为 A4 PDF，页脚写入页码。
3. 扫描正文 PDF 的标题所在页，生成两页目录。
4. 封面、目录、正文合并，写入 PDF 元数据与书签。
5. 输出 `report.pdf`、`report.html` 和 `reports/p7/report_build_meta.json`。

## 已知限制

- 封面课程名称、学生姓名、学号已由 `scripts/p7/submission_config.py` 填入；班级与指导教师未提供，不显示。
- Chromium 在 `file://` 下无法稳定加载本地 SVG，PDF 使用同内容的 300 dpi PNG；矢量源保留在 `figures/`。
- 曲线图中的内部标题保留 P7-B 英文图号（如 `Fig02`），中文图号以图注为准；这是复用既有实验图的取舍。
- 表格跨页时表头会重复，个别表格在页底拆行；不影响内容完整性。
