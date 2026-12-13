# P7-E5 提交包组织与打包报告

生成时间：2026-12-13  
执行范围：P7-E5（提交目录、清单与候选 ZIP）  
状态：**完成**（E6 独立解压验证尚未执行）

## 1. 交付目标

将 P7-E1–E4 已审计的报告、答辩、源码、数据、脚本、测试与文档组织为可独立分发的课程提交包，同时：

- 不复制模型权重，不复制 Qwen3 实验权重；
- 不删除任何 P1–P6 原始数据、失败实验或负向结果；
- 不把 P5 候选补丁收益归给 P6；
- 不编造个人信息；
- 保持脚本在包内的相对路径可运行；
- 生成可核对的文件清单与候选 ZIP。

## 2. 包身份与体积

| 项目 | 值 |
|---|---|
| 目录名 | `submission/Qwen3_Course_Project/` |
| ZIP | `submission/Qwen3_Course_Project_Submission_Candidate.zip` |
| 暂存文件数 | 5,939（含清单） |
| 暂存字节 | 202,403,041 B（193.03 MiB） |
| 清单行数 | 5,938（不含清单自身） |
| ZIP 条目数 | 5,939 |
| ZIP 字节 | 96,892,146 B（92.40 MiB） |
| ZIP 压缩节省 | 105,510,895 B（52.13%） |
| ZIP CRC | `testzip()` 返回 `None`，全部通过 |

参考：源工作区 6,429 文件 / 248.93 MiB（含 `.git` 308 文件 / 55.03 MiB）。打包后体积下降主要来自不复制 `.git`、缓存、编译产物与根目录重复图件，同时新增根目录独立 PDF/PPTX 副本（约 12.18 MiB）。

## 3. 包根结构

```
Qwen3_Course_Project/
├─ README.md / QUICK_START.md / REPRODUCIBILITY.md
├─ THIRD_PARTY_NOTICES.md / SUBMISSION_README.md / requirements.txt
├─ report.pdf / P7_defense.pptx / P7_defense.pdf
├─ FILE_MANIFEST.csv
├─ 01_Report/ … 08_Documentation/      # 导航与索引
├─ report/                             # 报告源文件与 27 张图（SVG+PNG）
├─ slides/                             # 20 页 PPTX/PDF、讲稿、Q&A、图件
├─ results/                            # P1–P6 原始/派生数据与 P7 演示日志
├─ scripts/                            # P1–P7 脚本
├─ experiments/                        # P1/P3 固定提示词集
├─ configs/ · tests/ · docs/
├─ reports/                            # 分阶段审计与报告
├─ source/                             # P5/P6 补丁与提交信息
└─ releases/p6/p6-source-8f85082.zip   # P6 上游源码归档（40.60 MiB）
```

`report/`、`slides/`、`results/`、`scripts/` 等保持工作区相对路径，脚本中的 `Path(__file__).parents[...]` 与相对输出目录无需改写。

## 4. 导航目录映射

| 目录 | 内容 | 文件数 |
|---|---|---:|
| `01_Report` | 报告入口说明，指向 `report/` 与根 `report.pdf` | 1 |
| `02_Defense` | 答辩入口说明，指向 `slides/` 与根副本 | 1 |
| `03_Source_Code` | P6/P5 补丁副本、源码归档说明 | 8 |
| `04_Experiment_Data` | 数据入口、2 个派生摘要、4 个统计摘要 | 7 |
| `05_Figures` | 图件入口、图索引与报告/答辩映射 | 4 |
| `06_Validation` | 报告/版面/答辩审计与 E2 审计报告 | 6 |
| `07_Contribution` | PR 描述、评审问答、复现与性能摘要、贡献状态 | 6 |
| `08_Documentation` | 评分证据、开发记录、来源审计、局限、交付摘要等 | 11 |

导航目录仅放索引/副本，不重复整棵报告、数据或图件目录；唯一的整树重复是 `03_Source_Code/patches` 的 6 个小补丁文件（0.02 MiB 量级）。

## 5. 顶层体量

| 路径 | 文件数 | 大小 |
|---|---:|---:|
| `results/` | 5,487 | 111.15 MiB |
| `releases/` | 1 | 40.60 MiB |
| `report/` | 60 | 13.13 MiB |
| `slides/` | 57 | 12.30 MiB |
| 根目录独立 PDF/PPTX | 3 | 12.18 MiB |
| `scripts/` | 97 | 1.10 MiB |
| `reports/` | 107 | 1.03 MiB |
| `docs/` | 33 | 0.17 MiB |
| `experiments/` | 2 | <0.01 MiB |
| 其余（configs/tests/source/导航/根文档） | 约 91 | 约 0.55 MiB |

`results/` 的 5,487 = 历史原始数据 5,476 + `results/p7/` 11 个演示/复算文件。P1–P6 计数与 P7-E1/E3 审计一致。

> E6 复核（最终 ZIP 实际条目）：`results/` 5,487 = P1–P6 5,469 + `results/p7/` 18；P2/P5/P6 分别因排除 3/2/2 个编译探针二进制而较历史计数少 7。原句的 5,476 + 11 是 E5 时点口径，最终包以本注为准。

## 6. 排除项

| 排除类 | 文件数 | 大小 | 理由 |
|---|---:|---:|---|
| `.git/` | 308 | 55.03 MiB | 版本库元数据，非课程交付内容；提交历史保留在工作区 |
| 缓存目录 `__pycache__`/`.pytest_cache`/`.build` | 119 | 1.84 MiB | 可再生成 |
| 缓存外编译探针 `.exe/.obj` | 7 | 0.67 MiB | 可再生成；源码与日志保留 |
| 根目录 `figures/` | 54 | 5.65 MiB | 与 `report/figures/` 重复 |
| 模型权重 | 0 | 0 | 未打包；体积大且许可需单独确认 |
| 凭据/密钥 | 0 | 0 | 未发现 |

编译探针源码、编译日志与运行结果仍保留在 `results/p5/correctness/probe_build/`、`results/p6/tmp/probe_build/`、`results/p2/microbench/`，仅删除二进制。

## 7. FILE_MANIFEST.csv

字段：`relative_path, category, size_bytes, source_location, description`。

| 检查 | 结果 |
|---|---|
| 行数 | 5,938 |
| 路径唯一 | 5,938/5,938 |
| 清单目标存在 | 5,938/5,938 |
| 未列入文件 | 0（清单自身除外） |
| 最大相对路径长度 | 112 字符 |
| 非 ASCII 路径 | 1（`reports/P1_…建模部署报告.md`，历史文件名） |
| `source_location` | 副本回指规范路径；导航 README 标记为生成 |

清单不记录哈希，避免引入不必要的冻结契约；ZIP 完整性由 `zipfile.testzip()` 与文件数/路径逐项比对确认。

## 8. ZIP 结构与安全抽查

| 检查 | 值 |
|---|---|
| 绝对路径/盘符条目 | 0 |
| `..` 路径穿越 | 0 |
| 反斜杠路径 | 0 |
| 重复条目 | 0 |
| ZIP 与暂存目录差异 | 0 / 0 |
| CRC 失败 | 0 |
| ZIP 注释 | 空 |

## 9. 包内交付物抽查

| 项目 | 结果 |
|---|---|
| `report/report.pdf` | 64 页，7,548,072 B |
| 根 `report.pdf` | 64 页，与报告一致 |
| `slides/P7_defense.pptx` | 20 页，3,379,635 B |
| 备注页 | 20/20 |
| `slides/P7_defense.pdf` | 20 页 |
| 包内 `verify_submission.py` | `VERIFY_OK: 29/29` |
| 报告数据核对 | 25/25 |
| PDF 版面检查 | 16/16 |
| 答辩审计 | 41/41 |

包内运行验证器命令：

```bash
python scripts/p7/verify_submission.py
```

## 10. 个人信息与边界

`SUBMISSION_README.md`、报告封面与 PPT 封面保留占位：

| 字段 | 状态 |
|---|---|
| 课程名称 | `【待填写】` / `____________________` |
| 学生姓名 | `【待填写】` |
| 学号 | `【待填写】` |
| 班级 | `52班`（E1 记录，建议复核） |
| 指导教师 | `【待填写】` |

未从 Git 用户名、目录名或其他课程推断个人信息。提交前需人工填写并重新导出报告/PPT；封面占位不进入正文，答辩 PDF 第 2–20 页无占位符。

## 11. 已知限制

- 包外 `reports/p7/` 保存 E1–E5 过程报告；包内 `08_Documentation/final_delivery_report.md` 是 E5 时点摘要。
- 原始日志保留构建机绝对路径（`D:\Qwen3-course-project\...`）。这是 P1–P6 原始证据的一部分，未改写；包内文档与脚本使用相对路径。
- 未选择课程资料仓库顶层许可证；许可证边界见 `THIRD_PARTY_NOTICES.md`。
- P6 性能结论仍受 n=3 与 PM2/PM3 单配对限制；不得与 P5 合并统计。
- 远程 PR 未创建、上游未合并。

## 12. 复现打包

```bash
python scripts/p7/build_submission.py
```

脚本执行：清空暂存目录 → 复制规范目录（排除 `.git`/缓存/编译产物）→ 复制根文档与独立交付副本 → 生成 01–08 导航 → 写入 `FILE_MANIFEST.csv` → 生成候选 ZIP。

## 13. 下一步（E6）

对候选 ZIP 做独立解压到 `submission_verify/`，校验 CRC、路径、清单、敏感文件、报告/PPT、补丁适用性、P5/P6 离线和谓词演示，再决定是否重新打包。

E6 实际执行时发现 `tests/p6/test_source_inventory.py` 引用的 `experiments/p1/prompts.json` 与 `experiments/p3/quality_prompts.json` 未进入首版包，导致 1 个测试失败。已把 `experiments/`（2 文件）补入打包规则并重新生成 ZIP；本报告第 2、3、5、7 节数字已是重打包后的最终值。E6 对最终 ZIP 重新解包验收。
