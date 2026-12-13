# P7-E-Final-3 最终归档包独立验收

生成日期：2026-12-13  
归档包：`D:\Qwen3-course-project\submission\Qwen3_Course_Project_Final_Archive.zip`  
独立解包目录：`D:\Qwen3-course-project\submission_verify_final\`

## 1. 归档包生成

执行命令：

```text
python scripts/p7/build_submission.py
python scripts/p7/verify_submission.py --root D:\Qwen3-course-project\submission\Qwen3_Course_Project
```

生成结果：

| 项目 | 数值 |
|---|---:|
| 压缩前 staging 文件数 | 5,939 |
| 压缩前 staging 大小 | 202,400,570 B（193.03 MiB） |
| 清单行数 | 5,938 |
| ZIP 文件数（条目） | 5,939 |
| ZIP 大小 | 96,889,602 B（92.40 MiB） |
| 旧候选包 | `Qwen3_Course_Project_Submission_Candidate.zip`，保留，不再标记为最新 |

`verify_submission.py` 在 staging 目录执行结果：`VERIFY_OK: 29/29`。

## 2. 独立解包检查

从实际最终 ZIP 解包到独立目录，不复用 staging。检查结果：

| 检查项 | 结果 |
|---|---|
| ZIP CRC（`testzip`） | `None`，无损坏 |
| 条目数 | 5,939 |
| 重复条目 | 0 |
| 不安全路径（绝对路径/盘符/`..`） | 0 |
| 反斜杠路径 | 0 |
| 最长路径长度 | 112 字符 |
| 清单缺失条目 | 0 |
| 清单外条目 | 0 |
| 清单大小不一致 | 0 |
| 编译产物（`.pyc/.exe/.obj/.o/.lib/.pdb/.dll/.a`） | 0 |
| 缓存目录（`__pycache__/.pytest_cache/.build`） | 0 |
| 模型权重（`.gguf/.safetensors`） | 0 |
| 敏感模式命中 | 0 |
| 独立副本与 `report/report.pdf` 哈希一致 | 是 |
| 独立副本与 `slides/P7_defense.pptx` 哈希一致 | 是 |
| 独立副本与 `slides/P7_defense.pdf` 哈希一致 | 是 |
| 实际解包文件数 | 5,939 |

必需文件：

```text
experiments/p1/prompts.json                 存在
experiments/p3/quality_prompts.json         存在
report/report.pdf                           存在
slides/P7_defense.pptx                      存在
slides/P7_defense.pdf                       存在
source/patches/P6_final.patch               存在
source/patches/P6_patch_summary.md          存在
releases/p6/p6-source-8f85082.zip           存在
```

原始实验数据：

```text
results/p1–p6 文件数 = 5,469
results/p1–p6 字节数 = 116,510,943
```

上一阶段修复的 `experiments/p1/prompts.json` 与 `experiments/p3/quality_prompts.json` 均已包含，未回退。

P6 源码归档内层检查：

```text
条目数 = 5,393
含 LICENSE = True
含 CMakeLists.txt = True
含 tests/ = True
```

## 3. 独立解包回归

从 `submission_verify_final` 目录实际执行：

| 命令 | 结果 |
|---|---|
| `python scripts/p7/verify_submission.py` | `VERIFY_OK: 29/29` |
| `python -m pytest tests/p6 -q` | `12 passed` |
| `python scripts/p7/verify_report_data.py` | `25/25 checks passed` |
| `python scripts/p7/audit_report_pdf.py` | `16/16 checks passed` |
| `python scripts/p7/audit_defense_materials.py` | `41 checks, 0 failures` |
| `python scripts/p7/recompute_p5_ablation.py` | `rows=80 cells=16 tests=20 point_mismatches=0` |
| `python scripts/p7/build_experiment_summary.py` | `rows=402`，字段 25 |
| `python scripts/p7/demo_ubatch_predicate.py` | `cases: 5 failures: 0`，`PASS` |

补充说明：

- `demo_ubatch_predicate.py` 的“P6 source check”读取同级工作树 `D:\Qwen3-course-project\llama-p6-pr\src\llama-batch.h`，不是包内文件；该检查结果只证明当前机器上的 P6 工作树谓词正确。包内 P6 证据由 `source/patches/P6_final.patch` 与 `releases/p6/p6-source-8f85082.zip` 提供，二者已在归档中核验存在。
- 回归过程会在解包目录生成 `__pycache__`、审计 CSV 与 `contact_sheet.png`；这些属于验证副作用，ZIP 本身未被修改。

## 4. 个人信息与交付状态

- 最终 ZIP 内 `report/report.pdf` 与 `slides/P7_defense.pdf` 已含真实课程名称、姓名、学号、完成日期；
- 不含班级、指导教师字段；
- `SUBMISSION_README.md` 已不再把个人信息列为待补全项；
- ZIP 仅用于本地归档、备份与独立复现，不替代课程 Git 提交。

## 5. 结论

```text
P7_E_FINAL_3_STATUS = COMPLETE
FINAL_ARCHIVE = D:\Qwen3-course-project\submission\Qwen3_Course_Project_Final_Archive.zip
FINAL_ARCHIVE_VALIDATION = PASS
INDEPENDENT_UNPACK = PASS
P6_PYTHON_TESTS = 12/12 PASS
P5_RECOMPUTE = 80/16/20/0
EXPERIMENT_SUMMARY = 402 x 25
PREDICATE_DEMO = 5 cases, 0 failures
PERSONAL_INFO_STATUS = COMPLETE
COURSE_SUBMISSION_STATUS = PENDING_GIT_COMMIT_AND_PUSH
```
