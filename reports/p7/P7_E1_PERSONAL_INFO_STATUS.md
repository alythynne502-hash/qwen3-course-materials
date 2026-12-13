# P7-E1 个人信息状态

生成日期：2026-12-13  
核查范围：`report/report.md`、`slides/P7_defense.pptx`、`slides/*.md`、`docs/` 与现有 Git 提交。

## 1. 字段状态

| 字段 | 当前值 | 状态 | 依据 | 处理 |
|---|---|---|---|---|
| 课程名称 | `____________________（按课程要求填写）` / PPT `【待填写】` | 未确认 | 课程 PDF 只显示“课程项目”与学院名，未给出课程全称；不得从其他课程推断 | 保留占位；提交前填写 |
| 学生姓名 | 未确认 | 未确认 | 用户未提供；目录名与 Git 用户名不能作为姓名依据 | 保留占位 |
| 学号 | 未确认 | 未确认 | 用户未提供；禁止编造 | 保留占位 |
| 班级 | `52班` | 已填写，建议复核 | 仅见于现有报告封面；本轮未获得用户再次确认 | 报告与 PPT 统一为 `52班`，并提示用户复核 |
| 指导教师 | 未确认 | 未确认 | 用户未提供；禁止编造 | 保留占位 |
| 完成日期 | `2026年12月` | 已填写 | 按当前交付月份 | 保留；如实际提交日期变化由用户修改 |

## 2. 同步策略

- 报告封面、PPT 封面、`SUBMISSION_README.md` 与候选 ZIP 包名使用同一配置来源。
- 本轮不新增复杂的全局配置系统；在 `scripts/p7/submission_config.py` 中提供单文件常量，供报告与 PPT 生成脚本读取。
- 未确认字段统一显示为 `【待填写】`（PPT）或 `____________________`（报告），不得用推断值覆盖。
- 候选 ZIP 命名为 `Qwen3_Course_Project_Submission_Candidate.zip`，不命名为正式“学号_姓名”包。

## 3. 一次性补全与重新生成方法

1. 编辑 `scripts/p7/submission_config.py`，填写 `COURSE_NAME`、`STUDENT_NAME`、`STUDENT_ID`、`CLASS_NAME`、`ADVISOR`。
2. 重新生成报告与 PPT：

```powershell
python scripts/p7/build_report.py
python scripts/p7/build_defense_ppt.py
python scripts/p7/build_defense_docs.py
```

3. 重新运行审计：

```powershell
python scripts/p7/verify_report_data.py
python scripts/p7/audit_report_pdf.py
python scripts/p7/audit_defense_materials.py
```

4. 重新打包并独立解包验收（见 `REPRODUCIBILITY.md` 和 P7-E6 报告）。

## 4. 当前提交状态

- `COURSE_SUBMISSION_STATUS`：`PENDING_USER_INFO`，且 P7 新增资产尚未完成本地 Git commit。
- 候选 ZIP 可供审阅与归档，但不应被描述为“已可直接提交且信息完整”的最终包。
- 课程原始要求为双 Git 仓库提交，ZIP 不是课程认可的正式提交渠道。
