# P7-E-Final-1 个人信息与最终提交要求复核

生成日期：2026-12-13  
核查对象：`scripts/p7/submission_config.py`、报告/PPT/README 生成链、课程 PDF 第 68–70 页。

## 1. 个人信息配置

`scripts/p7/submission_config.py` 当前实际字段：

| 字段 | 值 | 状态 |
|---|---|---|
| `COURSE_NAME` | 计算机组成和体系结构 | 已填写 |
| `STUDENT_NAME` | 安玲玉 熊可昕 | 已填写 |
| `STUDENT_ID` | 2024141530124 2024141530097 | 已填写 |
| `COMPLETION_DATE` | 2026年12月 | 已填写 |
| 班级 | 无对应字段 | 用户明确删除 |
| 指导教师 | 无对应字段 | 用户明确删除 |

结论：

```text
PERSONAL_INFO_STATUS = COMPLETE
CLASS_FIELD = INTENTIONALLY_OMITTED
ADVISOR_FIELD = INTENTIONALLY_OMITTED
```

未用旧配置或旧报告覆盖用户本次填写内容；未推断班级或指导教师。

## 2. 生成链对已删除字段的处理

复核前存在两处硬引用，会在字段删除后触发 `ImportError`：

- `scripts/p7/build_report.py` 导入 `ADVISOR, CLASS_NAME`，并在封面字段表中列出班级、指导教师。
- `scripts/p7/build_defense_ppt.py` 导入 `ADVISOR, CLASS_NAME`，并在封面信息表中列出班级、指导教师。

已做最小修正：

- 两脚本移除 `ADVISOR, CLASS_NAME` 导入；
- 报告封面字段表仅保留课程名称、学生姓名、学号、完成日期；
- PPT 封面信息表仅保留同样四行；
- 未恢复“52班”，未保留空白班级/指导教师行。

## 3. 残留占位符检查

### 3.1 正式交付材料

| 材料 | 检查结果 |
|---|---|
| `report/report.md` | 封面已无`待填写`、`52班`、`指导教师` |
| `report/report.pdf` | 全文`待填写`=0、`52班`=0、`指导教师`=0；封面含真实课程名称、姓名、学号、日期 |
| `report/report.html` | 由同一构建脚本重新生成，封面同步 |
| `slides/P7_defense.pptx` | 封面含真实信息，无班级/指导教师行 |
| `slides/P7_defense.pdf` | 20 页；封面文本含真实信息，无`待填写` |
| `SUBMISSION_README.md` | 个人信息表已填真实值，已移除班级/指导教师行 |
| `docs/COURSE_GRADING_EVIDENCE.md` | 报告项状态改为“已满足”，不再把个人信息列为待补 |
| `report/README.md` | 已知限制改为“班级与指导教师未提供，不显示” |

### 3.2 保留的历史记录

以下旧文件属于历史审计事实，未修改：

- `reports/p7/P7_E1_PERSONAL_INFO_STATUS.md`
- `reports/p7/P7_E1_REQUIREMENTS_AUDIT.md`
- `reports/p7/P7_E_FINAL_REPORT.md`
- 其他 P7-A 至 P7-E 阶段报告中对当时占位符状态的记录

历史报告中“当时未填写”的陈述不作为当前提交材料缺陷。

## 4. 课程原始 Git 要求复核

来源：`D:\Qwen3-course-project\第8讲-最终版.pdf` 第 68–70 页，实际提取文本核对。

| 核查项 | 课程原始要求 |
|---|---|
| 是否要求两个 Git 仓库 | 是：核心仓库 + 资料仓库 |
| 核心仓库内容 | fork 上游项目；代码、实验与复现脚本；所有改动以 commit 提交；最终向上游提 PR |
| 资料仓库内容 | 文档、资料收集、PPT、讨论记录、数据来源、实验日志 |
| 平台 | 课程文档未明确规定 |
| 仓库名称 | 课程文档未明确规定 |
| 分支 | 课程文档未明确规定 |
| 是否要求公开仓库 | 课程文档未明确规定 |
| 是否需提交仓库链接 | 课程文档未明确规定具体提交入口；但要求所有工作走 Git |
| 教师访问权限 | 课程文档未明确规定 |
| 报告/PPT 存放位置 | 课程文档未明确规定目录结构；报告以 PDF 作为提交物之一 |
| 是否接收 ZIP/邮件 | 明确“不接收 zip / 邮件” |
| 文件大小限制 | 课程文档未明确规定 |
| 上游 PR 加分条件 | PR 被上游合并为 +10% 加分项，需附上游链接与 review 记录 |
| 其他必做操作 | commit / PR 历史作为参与度证据；报告含背景、方法、数据、结果、分析 |

由此确认：

1. 正式提交必须走两个 Git 仓库；本地 ZIP 仅用于归档、备份和独立复现，不替代课程提交。
2. 本项目核心仓库为 `llama.cpp` 课程分支与 P6 贡献分支；资料仓库为 `qwen3-course-materials`。
3. 远程 fork、推送、PR 与合并均未发生；上游贡献状态保持 `LOCAL_PATCH_NOT_SUBMITTED`。
4. 课程未规定班级/指导教师字段，故删除这两个展示字段不构成课程要求缺失。

## 5. 阶段结论

```text
P7_E_FINAL_1_STATUS = COMPLETE
PERSONAL_INFO_STATUS = COMPLETE
CLASS_ADVISOR_STATUS = INTENTIONALLY_OMITTED
COURSE_SUBMISSION_CHANNEL = TWO_GIT_REPOSITORIES
LOCAL_ZIP_ROLE = ARCHIVE_AND_REPRODUCTION_ONLY
```

后续阶段按任务书继续：重建报告/PPT、重建最终归档包、整理两个 Git 仓库并创建本地提交、准备远程提交说明。
