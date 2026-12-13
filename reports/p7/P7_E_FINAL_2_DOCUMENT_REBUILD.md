# P7-E-Final-2 正式报告与答辩材料重建记录

生成日期：2026-12-13  
执行范围：仅同步个人信息与封面字段，不重写研究内容，不改实验数据，不改 P5/P6 统计归属。

## 1. 修改内容

| 文件 | 修改 |
|---|---|
| `scripts/p7/build_report.py` | 移除 `ADVISOR, CLASS_NAME` 导入；封面字段表删除班级、指导教师行 |
| `scripts/p7/build_defense_ppt.py` | 移除 `ADVISOR, CLASS_NAME` 导入；封面信息表删除班级、指导教师行 |
| `report/report.md` | 删除封面班级、指导教师行；封面说明改为“封面个人信息由作者提供” |
| `scripts/p7/build_submission.py` | 使用 `ZIP_STEM`；更新个人信息与待办措辞；报告页数/大小改为读取构建元数据 |

未修改：

- 报告正文、摘要、章节、图表、参考文献；
- P5/P6 实验数据、比值、置信区间与归属表述；
- 答辩页序、讲稿、问答与备注内容；
- 任何历史审计报告。

## 2. 报告重建

执行命令：

```text
python scripts/p7/build_report_assets.py
python scripts/p7/build_report.py
```

构建输出：

```text
figures=27
body_pages = 61
toc_pages = 2
total_pages = 64
body_chinese_chars = 22121
body_figure_captions = 27
body_table_captions = 25
headings = 86
toc_missing_headings = []
pdf_bytes = 7,547,074
```

封面实检：

- 课程名称：计算机组成和体系结构；
- 学生姓名：安玲玉 熊可昕；
- 学号：已填入；
- 完成日期：2026年12月；
- 全文 `待填写` = 0、`52班` = 0、`指导教师` = 0；
- 封面无大面积空白，四行信息与横线对齐正常；
- 封面说明保留“数据来自本地实验与已核验资产”。

数据与版面审计：

```text
verify_report_data.py: 25/25 PASS
audit_report_pdf.py:   16/16 PASS
```

关键研究数据复核仍为：

- P5 主条件比值 `1.041747`，95% CI `[1.011848, 1.074129]`，n=10，p=`0.001953125`；
- P6 PM1 比值 `1.011966`，n=3；PM2 `0.972361`、PM3 `1.009281`；
- 报告仍声明 P5 收益属于 P5 候选判据，未归给 P6。

## 3. 答辩材料重建

执行命令：

```text
python scripts/p7/build_defense_ppt.py
```

构建输出：

```text
saved slides/P7_defense.pptx; slides = 20
speaker notes = 20/20
```

PDF 导出：

- 使用本机 PowerPoint COM 打开 `slides/P7_defense.pptx`；
- 以 `ppSaveAsPDF` 导出 `slides/P7_defense.pdf`；
- 导出后页数 = 20，文件大小 = 1,838,335 B。

封面实检：

- 含课程名称、学生姓名、学号、完成日期；
- 不再显示班级、指导教师；
- 两列布局自然，无占位符或空行。

答辩审计：

```text
audit_defense_materials.py: 41 checks, 0 failures
fonts: Consolas, Microsoft YaHei
QA questions: 70
mapping rows: 18
P5 ratio 1.0417468; P6 PM1 1.0119662
```

## 4. 相关说明同步

- `SUBMISSION_README.md`：个人信息表填入真实值；删除班级、指导教师行；最终归档包名改为 `Qwen3_Course_Project_Final_Archive.zip`；已知限制改为“班级与指导教师未提供，不显示”。
- `docs/COURSE_GRADING_EVIDENCE.md`：报告项状态改为“已满足”，正文中文计数更新为 22,121。
- `report/README.md`：删除“封面字段为占位符”的旧限制，改为真实信息已填入。
- `scripts/p7/submission_config.py`：仅将 `ZIP_STEM` 改为最终归档名，个人信息字段保持不变。

## 5. 结论

```text
P7_E_FINAL_2_STATUS = COMPLETE
REPORT_STATUS = REBUILT_WITH_REAL_INFO
REPORT_AUDIT = 25/25 + 16/16 PASS
DEFENSE_STATUS = REBUILT_WITH_REAL_INFO
DEFENSE_PDF_STATUS = EXPORTED_FROM_PPTX
DEFENSE_AUDIT = 41/41 PASS
RESEARCH_CONTENT_STATUS = UNCHANGED
```
