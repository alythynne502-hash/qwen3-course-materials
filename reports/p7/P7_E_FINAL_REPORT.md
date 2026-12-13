# P7-E 项目最终交付报告

生成时间：2026-12-13  
项目：基于 CPU-GPU 异构架构的 Qwen3 大语言模型推理性能分析与优化  
范围：P1–P7 全部课程工作  
最终结论：**本地交付完成，独立验收通过；正式提交待补全个人信息并按课程要求走 Git**

## 第一章：最终状态

### 1.1 阶段状态

```text
P7_E1_STATUS = COMPLETE
P7_E2_STATUS = COMPLETE
P7_E3_STATUS = COMPLETE
P7_E4_STATUS = COMPLETE
P7_E5_STATUS = COMPLETE
P7_E6_STATUS = COMPLETE
P7_E7_STATUS = COMPLETE
```

### 1.2 总体状态

```text
P7_E_STATUS = COMPLETE_WITH_OPEN_ITEMS
COURSE_SUBMISSION_STATUS = PENDING_USER_INFO
UPSTREAM_CONTRIBUTION_STATUS = LOCAL_PATCH_NOT_SUBMITTED
PROJECT_LOCAL_DELIVERY_STATUS = COMPLETE_WITH_OPEN_ITEMS
```

### 1.3 状态说明

- 报告、答辩、源码快照、P6 补丁、原始数据、派生数据、图件、复现文档与候选 ZIP 均已生成；
- 最终 ZIP 已独立解包并通过完整性、安全、报告、答辩、补丁、离线复算、图表与原生测试验收；
- 未发现需要重新打包的阻断缺陷；
- 仍开放的是个人信息、课程要求的 Git 提交、上游 PR 状态与若干研究边界，不影响本地资产完整性；
- 未执行任何远程 push、fork、PR、Release 或课程平台上传；
- 未把本地补丁写成已合并，未把 P5 收益归给 P6，未删除失败或负向结果。

## 第二章：课程要求完成情况

课程要求来源：`D:\Qwen3-course-project\第8讲-最终版.pdf` 第 68–70 页，P7-E1 已逐页核查。课程文档没有规定报告页数、字数模板、PPT 页数、ZIP 命名或课程平台上传方式。

| 课程要求 | 实际交付证据 | 完成情况 | 剩余问题 |
|---|---|---|---|
| 优化效果（35%）：相对各自基线、统一测法 | P2 架构测量、P3 七档权重与四组 KV、P5 正式配对、P6 小样本复现；负向/中性结果保留 | PASS | P5 收益仅限 CPU l512 np4；P6 PM1 CI 跨 1；不外推 |
| 代码质量与可复现（30%）：构建/运行脚本、测试、README | `scripts/p1`–`scripts/p7`、`tests/`、P6 原生测试 63/456/0、`README.md`、`REPRODUCIBILITY.md`、`QUICK_START.md` | PASS | 全仓 `pytest tests` 仍有 P2/P3 同名文件收集冲突，需分阶段执行 |
| 项目报告（25%）：背景、方法、数据、结果、分析 | 64 页报告，27 图、25 表、23 条参考文献、9 章；数据核对 25/25、版面 16/16 | PASS | 封面个人信息仍为占位；班级 52 班待复核 |
| 提交规范（10%）：commit / PR、数据来源、许可 | 本地 Git 工作树、P6 本地提交、24 条数据来源、第三方许可记录、5,938 行清单 | NOT_VERIFIED | P7 资产未 commit/push；远程 PR 未创建；顶层许可证未决定 |
| PR 被上游合并（+10%） | 无远程 PR、无 review、无合并记录 | NOT_APPLICABLE | 加分项未获得，不得申报 |
| 参与系数 | 材料未记录团队成员与份额 | PENDING_USER_INFO | 需用户/教师确认，不得自行填写 |
| 提交方式：所有工作走 Git，不接收 ZIP/邮件 | 候选 ZIP 与完整本地资产 | NOT_VERIFIED | ZIP 仅为候选交付包；正式提交须由用户按课程要求通过 Git 完成 |

逐项证据见 `reports/p7/P7_E6_REQUIREMENTS_CHECKLIST.csv`。本报告不填写预计分数、预计等级或未发生的合并结果。

## 第三章：最终交付文件

项目根目录：`D:\Qwen3-course-project\qwen3-course-materials`  
候选包目录：`D:\Qwen3-course-project\submission`

| 文件 | 绝对路径 | 相对路径 | 大小 | 用途 | 验收结果 |
|---|---|---|---|---:|---|---|
| 最终课程候选 ZIP | `D:\Qwen3-course-project\submission\Qwen3_Course_Project_Submission_Candidate.zip` | `submission/...zip` | 96,892,146 B | 课程提交候选/审阅归档 | PASS；5,939 条目，CRC 通过，独立解包通过 |
| 正式报告 PDF | `D:\Qwen3-course-project\qwen3-course-materials\report\report.pdf` | `report/report.pdf` | 7,548,072 B | 报告提交 | PASS；64 页，25/25、16/16 |
| 正式报告 Markdown | `D:\Qwen3-course-project\qwen3-course-materials\report\report.md` | `report/report.md` | 115,901 B | 报告源文件 | PASS；9 章、27 图、25 表、23 条文献 |
| 答辩 PPTX | `D:\Qwen3-course-project\qwen3-course-materials\slides\P7_defense.pptx` | `slides/P7_defense.pptx` | 3,379,635 B | 现场答辩 | PASS；20 页，备注 20/20 |
| 答辩 PDF | `D:\Qwen3-course-project\qwen3-course-materials\slides\P7_defense.pdf` | `slides/P7_defense.pdf` | 1,838,820 B | 备用放映 | PASS；20 页，41/41 |
| 10 分钟讲稿 | `D:\Qwen3-course-project\qwen3-course-materials\slides\P7_defense_script.md` | `slides/P7_defense_script.md` | 9,945 B | 答辩准备 | PASS |
| 5 分钟讲稿 | `D:\Qwen3-course-project\qwen3-course-materials\slides\P7_defense_script_5min.md` | `slides/P7_defense_script_5min.md` | 4,299 B | 答辩准备 | PASS |
| 70 问参考答案 | `D:\Qwen3-course-project\qwen3-course-materials\slides\P7_defense_QA.md` | `slides/P7_defense_QA.md` | 21,072 B | 教师问答 | PASS；70 条 |
| 15 问速查 | `D:\Qwen3-course-project\qwen3-course-materials\slides\P7_defense_QA_quick_reference.md` | `slides/P7_defense_QA_quick_reference.md` | 2,304 B | 现场速查 | PASS；15 条 |
| P6 源码归档 | `D:\Qwen3-course-project\qwen3-course-materials\releases\p6\p6-source-8f85082.zip` | `releases/p6/p6-source-8f85082.zip` | 42,573,740 B | 源码快照 | PASS；5,393 条目，含 LICENSE/CMake/tests |
| P6 最终补丁 | `D:\Qwen3-course-project\qwen3-course-materials\source\patches\P6_final.patch` | `source/patches/P6_final.patch` | 11,427 B | 源码贡献 | PASS；5 文件，+136/−6，适用性通过 |
| 原始/派生实验数据 | `D:\Qwen3-course-project\qwen3-course-materials\results\p1`–`p6` | `results/p1`–`p6` | 5,469 文件 / 116,510,943 B | 实验证据 | PASS；未删改失败与负向结果 |
| 派生摘要 | `D:\Qwen3-course-project\qwen3-course-materials\04_Experiment_Data`（包内） | `04_Experiment_Data/` | 7 文件 / 205,223 B | 统计摘要与导航 | PASS |
| P7 演示/复算 | `D:\Qwen3-course-project\qwen3-course-materials\results\p7` | `results/p7/` | 18 文件 / 38,361 B | 演示日志与消融复算 | PASS |
| 27 组图件 | `D:\Qwen3-course-project\qwen3-course-materials\report\figures` | `report/figures/` | 54 文件 / 5,920,750 B | 报告图件 | PASS；27 SVG + 27 PNG |
| 复现文档 | `D:\Qwen3-course-project\qwen3-course-materials\README.md` 等 | `README.md`、`QUICK_START.md`、`REPRODUCIBILITY.md`、`THIRD_PARTY_NOTICES.md` | 7,467 / 4,211 / 12,425 / 4,506 B | 复现与许可 | PASS；`verify_submission.py` 29/29 |
| 最终交付报告 | `D:\Qwen3-course-project\qwen3-course-materials\reports\p7\P7_E_FINAL_REPORT.md` | `reports/p7/P7_E_FINAL_REPORT.md` | 本文件 | 项目验收 | PASS |
| 最终交付索引 | `D:\Qwen3-course-project\submission\P7_FINAL_DELIVERY_INDEX.md` | `submission/P7_FINAL_DELIVERY_INDEX.md` | 见索引 | 用户入口 | PASS |

说明：最终 ZIP 内 P1–P6 数据为 5,469 文件；工作区历史计数 5,476，差额 7 个为编译探针二进制（ZIP 排除，源码与日志保留）。

## 第四章：P1–P7 研究成果总结

1. **Windows 原生 CPU/CUDA 推理环境**：在单台笔记本上完成 llama.cpp b12855 及课程分支的 Windows 原生 CPU/CUDA 构建，记录 Intel i7-13620H（6P+4E / 16 线程）、RTX 4060 Laptop 8 GiB、15.65 GiB RAM、CUDA 13.2、MSVC 与 CMake 工具链。
2. **CPU/GPU 异构性能分析（RQ1）**：测量 Prefill/Decode、线程数、P/E 核、GPU Offload、上下文长度与带宽，形成架构性能画像。
3. **CPU 线程扩展**：Decode 在当前模型与硬件上于 8 线程达到 19.60 t/s；线程继续增加不再线性扩展，受内存带宽与调度影响。
4. **GPU Offload**：Qwen3-1.7B 全量 offload 时，Prefill 从 134.2 升至 8058.4 t/s（约 60×），Decode 从 18.3 升至 150.9 t/s（约 8.3×）；这是非配对 n=5 测量，且 CPU/CUDA 不是同一算子路径。
5. **上下文与带宽分析**：P2 记录上下文增长对 Prefill/Decode 与容量的影响，并用微基准解释带宽与缓存边界；原始数据与图件保留。
6. **权重量化（RQ2）**：Q4_K_M 体积 1,223 MiB，较 F16 3,881.1 MiB 下降约 68.5%；CPU Decode 从 8.13 升至 21.60 t/s；PPL 从 14.81 升至 16.49（+11.35%）。
7. **KV Cache 量化（RQ2）**：Q4/Q4 在 c4096 下容量从 448 降至 126 MiB（−72%），PPL +30.9%，不能声称无损；Q8/Q4 容量约 −59%。CPU c4096 tg128 n=3 吞吐：F16 8.58、Q8/Q8 10.01、Q8/Q4 10.20、Q4/Q4 9.29 t/s；容量下降不等于吞吐同比提升。
8. **ubatch 线程池选择问题（RQ3）**：原始谓词 `n_tokens > 1` 会把“每个序列一个 token”的多序列 Decode 送入 Batch 线程池；当 Decode 与 Batch 线程池配置存在差异时，错误选择可能放大性能影响。
9. **P5 候选补丁**：提交 `8326f614d1b0c48e64872dface44e1c115128d3a` 使用 `n_tokens > n_seqs_unq`；主条件吞吐比值 1.0417468，95% CI [1.0118483, 1.0741285]，10/10 为正，精确 Wilcoxon p=0.001953125。
10. **P6 最终补丁**：提交 `8f85082d29315553268693c570473cdf52484570`（父提交 `51b2562cd0db941d14dd58b39ccdd84c3ecd1086`）新增 `n_seq_tokens_total = Σ n_seq_id[i]`，改用 `n_seq_tokens_total > n_seqs_unq`；5 文件，+136/−6。
11. **正式性能实验**：P5 为 n=10 配对主实验；P6 PM1 为 n=3，PM2/PM3 为单配对；两类实验使用不同基线与 GGUF 工件，禁止合并统计。
12. **统计验证**：使用配对吞吐比值、bootstrap 中位数置信区间与精确 Wilcoxon；P5 主条件与 P6 PM1 的离线复算与原始值逐项一致。
13. **源码正确性验证**：P6 原生测试 63 用例 / 456 断言 / 0 失败 / 0 异常；`batch_threads_predicate` 覆盖 42 个断言，包含 P5 假阴性与共享 Token 反例。
14. **课程报告**：64 页（封面 1 + 目录 2 + 正文 61），中文正文 22,121 字（`report_build_meta.json` 口径），27 图、25 表、23 条参考文献、9 章；数据核对 25/25、版面 16/16。
15. **答辩及复现材料**：20 页 PPT（12 主讲 + 8 备用）、备注 20/20、10 分钟与 5 分钟讲稿、70 问与 15 问速查；轻量验收脚本 29/29，最终 ZIP 独立解包并完成离线复算与图表再生成。

## 第五章：关键实验结果

| 研究内容 | 关键结果 | 适用边界 |
|---|---|---|
| GPU Offload | Prefill 约 60×、Decode 约 8.3× | P2 对应条件；非配对 n=5；CPU/CUDA 非同一算子路径 |
| CPU 线程 | Decode 在 8 线程达到 19.60 t/s | 当前模型与硬件；继续增线程收益递减 |
| 权重量化体积 | Q4_K_M 约 −68.5% | 相对 F16 基线 |
| 权重量化质量 | PPL 约 +11.35% | 对应测量条件；PPL 14.81 → 16.49 |
| KV Cache 容量 | Q8/Q4 约 −59% | c4096 对应条件 |
| KV Cache 容量 | Q4/Q4 448 → 126 MiB（−72%） | c4096；PPL +30.9%，不能声称无损 |
| KV Cache 吞吐 | Q8/Q4 10.20 t/s，较 F16 8.58 约 +18.9% | CPU、c4096、tg128、n=3；不推广到其他条件 |
| P5 候选补丁 | 配对吞吐比值 1.0417；CI [1.0118, 1.0741]；10/10 正；p=0.001953125 | 特定 CPU 多并发条件（1.7B、l512、np4、-t 8 -tb 16、F16 KV、n=10） |
| P6 最终补丁 | PM1 比值 1.0120；CI [0.9763, 1.0435]；n=3 | CI 跨 1，未确认稳定收益；PM2/PM3 单配对 |
| P6 正确性 | 63 用例 / 456 断言 / 0 失败 | 实际测试覆盖范围；语义正确性不等于性能收益 |

P5 与 P6 使用不同基线与不同 GGUF 工件，禁止合并统计；P5 的 4.17% 收益不得归给 P6 最终补丁。

## 第六章：最终验证结果

### 6.1 验证结果与执行性质

| 验证项目 | 执行性质 | 结果 |
|---|---|---|
| 正式报告数据一致性 | 本次真实执行 | 25/25 PASS |
| 正式报告 PDF 版面 | 本次真实执行 | 16/16 PASS |
| 答辩材料审计 | 本次真实执行 | 41 项 / 0 失败；QA 70；mapping 18 |
| ZIP 完整性/安全/清单 | 本次真实执行 | 5,939 条目；CRC None；缺失/未列/大小不一致/危险路径/重复/凭据/权重/缓存均为 0 |
| 独立解包 | 本次真实执行 | 从实际 ZIP 解包到 `submission_verify/Qwen3_Course_Project` |
| 源码补丁适用性 | 本次真实执行 | 父基线 `git apply` 成功；5/5 文件与最终源码一致（CRLF 归一化后） |
| P6 原生测试构建与运行 | 本次真实执行（新构建） | 63 用例 / 456 断言 / 0 失败 / 0 异常 |
| 分阶段 pytest | 本次真实执行 | `tests/p6` 12/12 通过 |
| 轻量验收脚本 | 本次真实执行 | `VERIFY_OK: 29/29` |
| P5-C 离线复算 | 本次真实执行 | 80 行 / 16 单元 / 20 检验 / 0 点值不一致 |
| P5 主条件复算 | 本次真实执行 | 1.0417468；CI [1.0118483, 1.0741285]；10/10；p=0.001953125 |
| P6 PM1 复算 | 本次真实执行 | 1.0119662；CI [0.9763464, 1.0434618]；n=3 |
| 402 行汇总重建 | 本次真实执行 | 402 × 25；来源缺失 0 |
| 图表再生成 | 本次真实执行 | 21 图；5 张代表性图与报告图逐像素一致 |
| 谓词案例 | 本次真实执行 | 5 案例 / 0 失败；源码谓词存在 |
| 复现文档检查 | 仅静态检查 + 脚本执行 | `README.md`、`QUICK_START.md`、`REPRODUCIBILITY.md`、`THIRD_PARTY_NOTICES.md` 齐备 |
| P1–P6 正式实验 | 历史真实执行 | 原始数据、日志与负向结果保留；本阶段未重跑 |
| P5/P6 大规模性能实验 | 未执行 | 任务书禁止；本阶段仅离线复算 |
| 完整 CUDA 后端重建 | 未执行 | 成本高，任务书不强制；使用 CPU-only 原生测试目标 |
| 远程 push/fork/PR/Release | 未执行 | 任务书禁止 |
| 课程平台上传 | 未执行 | 由用户完成 |

### 6.2 E-AC01–E-AC30 验收

| 编号 | 验收项目 | 状态 | 证据 |
|---|---|---|---|
| E-AC01 | 原始课程要求已实际核查 | PASS | `reports/p7/P7_E1_REQUIREMENTS_AUDIT.md` |
| E-AC02 | 课程评分证据表已更新 | PASS | `docs/COURSE_GRADING_EVIDENCE.md` |
| E-AC03 | 正式报告可正常打开 | PASS | `report/report.pdf` |
| E-AC04 | 答辩 PPTX 可正常打开 | PASS | `slides/P7_defense.pptx` |
| E-AC05 | 答辩 PDF 可正常打开 | PASS | `slides/P7_defense.pdf` |
| E-AC06 | E-F01–E-F08 已处理或说明 | PASS | `reports/p7/P7_E2_DOCUMENT_CORRECTIONS.md` |
| E-AC07 | 三阶段谓词表述正确 | PASS | 报告 §6、PPT 第 9 页、谓词演示 |
| E-AC08 | P5 的 4.17% 未归给 P6 | PASS | 报告 §7、答辩审计、README |
| E-AC09 | P6 PM1 统计限制正确披露 | PASS | 报告 §7、答辩页、E6 复算 |
| E-AC10 | GGUF 工件来源正确 | PASS | `docs/DATA_SOURCES.md`、报告 §3 |
| E-AC11 | P6 最终源码补丁完整 | PASS | `source/patches/P6_final.patch` |
| E-AC12 | 补丁对应正确基线及 Commit | PASS | `P6_commit_info.txt`、E6 §5 |
| E-AC13 | 补丁适用性验证完成 | PASS | `submission_verify/patch_check` |
| E-AC14 | P1–P6 原始实验数据保留 | PASS | `results/p1`–`p6` |
| E-AC15 | 失败日志及负向结果保留 | PASS | `results/p1`–`p6`、报告负向章节 |
| E-AC16 | P7 派生数据可追溯 | PASS | `results/p7`、`reports/p7/*.csv` |
| E-AC17 | 正式图件及索引完整 | PASS | `report/figures`、`reports/p7/figure_index.csv` |
| E-AC18 | 复现文档完整 | PASS | README、QUICK_START、REPRODUCIBILITY、THIRD_PARTY_NOTICES |
| E-AC19 | 代表性离线复算成功 | PASS | E6 复现日志 §5–§6 |
| E-AC20 | 代表性图表可从解包数据重新生成 | PASS | E6 复现日志 §7 |
| E-AC21 | ZIP 已真实生成 | PASS | 96,892,146 B / 5,939 条目 |
| E-AC22 | ZIP 已独立解包验证 | PASS | `submission_verify/Qwen3_Course_Project` |
| E-AC23 | 无敏感凭据及无关大文件 | PASS | E6 §2；仅源码归档与构建日志为大文件 |
| E-AC24 | 第三方许可证与来源明确 | PASS | `THIRD_PARTY_NOTICES.md`、`docs/LICENSES.md` |
| E-AC25 | 上游贡献状态真实 | PASS | `docs/UPSTREAM_CONTRIBUTION_STATUS.md` |
| E-AC26 | 最终交付报告已生成 | PASS | 本文件 |
| E-AC27 | 用户最终提交指南已生成 | PASS | 本文件第九章、`submission/P7_FINAL_DELIVERY_INDEX.md` |
| E-AC28 | 未执行未经授权的远程操作 | PASS | 本阶段无 push/fork/PR/Release |
| E-AC29 | 原始数据及生产补丁未被擅自修改 | PASS | P6 HEAD 未变；P1–P6 数据未改写 |
| E-AC30 | 最终交付索引与实际文件一致 | PASS | `submission/P7_FINAL_DELIVERY_INDEX.md` |

## 第七章：剩余开放项

| 开放项 | 当前状态 | 影响范围 | 处理原则 |
|---|---|---|---|
| 个人信息（课程名称、姓名、学号、指导教师） | 占位 | 阻塞正式提交 | 用户填写后重新生成报告/PPT 与提交包，不得编造 |
| 班级 `52班` | 沿用既有值，待复核 | 阻塞正式提交 | 用户确认；无第二来源不擅自改写 |
| 课程要求的 Git 提交 | 未执行 | 阻塞正式提交 | 由用户按课程要求提交两个仓库；ZIP 不是正式渠道 |
| 上游 PR 合并 | 未创建、未合并 | 仅影响上游公开发布 | 不得申报 +10% 加分；后续是否推进由用户决定 |
| 顶层许可证 | 未选择 | 仅影响上游公开发布 | 不擅自为课程资料仓库授权 |
| P6 样本较少 | PM1 n=3，PM2/PM3 单配对 | 不阻塞课程提交 | 保留统计限制，不构造 CI |
| P5/P6 工件不同 | 不同基线与 GGUF | 不阻塞课程提交 | 不合并统计，不把 P5 收益归给 P6 |
| H2 未定论 | 保留未决 | 不阻塞课程提交 | 不强行得出结论 |
| RSS 每轮约 +280 MB 增长 | 未定位 | 不阻塞课程提交 | 不宣称根因已定位 |
| pytest 收集冲突 | P2/P3 同名文件 | 不阻塞课程提交 | 分阶段执行，不重构测试目录 |
| 硬件性能计数器缺失 | 未采集 | 不阻塞课程提交 | 不作严格硬件因果归因 |
| 完整 CUDA 重建 | 本阶段未重跑 | 不阻塞课程提交 | 记录为未重新执行；源码正确性由 CPU-only 原生测试覆盖 |

分类：

- **阻塞课程正式提交**：个人信息、班级复核、课程要求的 Git 提交；
- **不阻塞课程提交的研究/复现局限**：P6 样本、P5/P6 工件、H2、RSS、pytest 冲突、硬件计数器、CUDA 重建；
- **仅影响上游公开发布**：远程 PR、顶层许可证。

## 第八章：最终 Git 状态

### 8.1 相关工作树

| 工作树 | 分支/状态 | HEAD | 已跟踪修改 | 未跟踪/备注 |
|---|---|---|---|---|
| `D:\Qwen3-course-project\qwen3-course-materials` | `main` | `89c9c3fa64a2c4e4dc0ad2eeb76684eb57db0483` | 2 个：`README.md`、`docs/COURSE_GRADING_EVIDENCE.md`（合计 +190/−228） | 261 个未跟踪文件（12 个顶层路径：QUICK_START、REPRODUCIBILITY、SUBMISSION_README、THIRD_PARTY_NOTICES、docs/UPSTREAM_CONTRIBUTION_STATUS、figures/、report/、reports/p7/、results/p7/、scripts/p7/、slides/、source/） |
| `D:\Qwen3-course-project\llama.cpp` | `course/qwen3-inference-optimization` | `8326f614d1b0c48e64872dface44e1c115128d3a` | 0 | 干净 |
| `D:\Qwen3-course-project\llama-p5-diag` | detached | `8326f614d1b0c48e64872dface44e1c115128d3a` | 1 个：`src/llama-context.cpp`（+10/−1，既有诊断改动） | 不属于 P6 最终补丁；未纳入提交包 |
| `D:\Qwen3-course-project\llama-p6-base` | detached | `51b2562cd0db941d14dd58b39ccdd84c3ecd1086` | 0 | 干净；P6 父基线 |
| `D:\Qwen3-course-project\llama-p6-pr` | `fix/multi-sequence-decode-threadpool` | `8f85082d29315553268693c570473cdf52484570` | 0 | 干净；P6 最终补丁 |
| `D:\Qwen3-course-project\submission` | 非 Git | — | — | 候选 ZIP 与交付索引 |
| `D:\Qwen3-course-project\submission_verify` | 非 Git | — | — | E6 解包、补丁检查与构建目录 |

### 8.2 本阶段新增与修改

- 新增（未跟踪）：`reports/p7/P7_E1_*`–`P7_E7_*`、E6 CSV/日志、`scripts/p7/`、`report/`、`slides/`、`source/`、`results/p7/`、`figures/`、根目录 QUICK_START/REPRODUCIBILITY/SUBMISSION_README/THIRD_PARTY_NOTICES、`docs/UPSTREAM_CONTRIBUTION_STATUS.md`；
- 修改（已跟踪）：`README.md` 增加项目总览与实验结果摘要；`docs/COURSE_GRADING_EVIDENCE.md` 更新课程评分证据；
- 既有修改：`llama-p5-diag` 的 `src/llama-context.cpp` 为先前诊断改动，未在本阶段改动或提交；
- 本阶段未创建 Git Commit，未 push，未 fork，未创建 PR/Issue/Release；
- 未修改 P6 生产补丁算法逻辑，未修改 P1–P6 原始实验数据，未删除失败或负向结果。

## 第九章：用户最终提交指南

1. **打开项目目录**：`D:\Qwen3-course-project\qwen3-course-materials`。
2. **检查正式报告**：打开 `report\report.pdf`，确认 64 页、封面信息、第 1–9 章、附录 A–C 与页码。
3. **检查答辩 PPT**：打开 `slides\P7_defense.pptx` 与 `slides\P7_defense.pdf`，确认 20 页、12 主讲 + 8 备用、备注完整。
4. **课程提交方式**：课程明确要求所有工作走 Git，不接收 ZIP/邮件。请按课程指定位置提交 `qwen3-course-materials` 与核心仓库；候选 ZIP 仅用于本地审阅或教师另行要求时使用：
   `D:\Qwen3-course-project\submission\Qwen3_Course_Project_Submission_Candidate.zip`。
5. **PDF/PPTX 是否单独上传**：以课程通知为准。如平台分栏要求，分别上传 `report\report.pdf`、`slides\P7_defense.pptx`、`slides\P7_defense.pdf`。
6. **补全个人信息**：编辑 `scripts/p7/submission_config.py` 中的课程名称、姓名、学号、班级、指导教师；同时检查 `SUBMISSION_README.md`。不得填写无法核实的信息；班级 `52班` 请复核。
7. **重新生成提交包**：
   - 按 `reports\p7\P7_E2_DOCUMENT_CORRECTIONS.md` 第 11 节命令重建报告与 PPT，并重新导出 PDF；
   - 运行 `python scripts\p7\build_submission.py` 重新生成 staging 与 ZIP；
   - 运行 `python scripts\p7\verify_submission.py` 做轻量验收；
   - 如报告/PPT 有改动，重新执行数据与版面审计。
8. **准备现场演示**：使用 `slides\P7_defense_script.md`（10 分钟）或 `P7_defense_script_5min.md`（5 分钟）；用 `P7_defense_QA.md` 与 `P7_defense_QA_quick_reference.md` 准备问答；演示谓词案例可运行 `python scripts\p7\demo_ubatch_predicate.py`。
9. **只用于备查的材料**：`results\p1`–`p6` 原始数据、`reports\p7\` 审计与过程报告、`reports\p7\P7_E6_*` 验收记录、`04_Experiment_Data\` 派生摘要、`submission_verify\` 独立验收目录。
10. **尚未发布的上游贡献**：`source\patches\P6_final.patch`、`reports\p6\PR_*` 与 `07_Contribution\` 只是本地贡献准备；远程 PR 未创建、上游未合并，不得写成已发布或已合并。

## 第十章：最终结论

| 项目 | 结论 |
|---|---|
| 本地开发完成 | 是 |
| 实验研究完成 | 是（含明确统计与平台边界） |
| 正式报告完成 | 是（64 页，审计通过） |
| 答辩材料完成 | 是（20 页，审计通过） |
| 最终提交包生成完成 | 是（5,939 条目，CRC 通过） |
| 独立验收完成 | 是（解包、复算、补丁、图表、原生测试） |
| 是否可直接提交 | 待个人信息补全并按课程要求走 Git |

最终状态：

```text
P7_E1_STATUS = COMPLETE
P7_E2_STATUS = COMPLETE
P7_E3_STATUS = COMPLETE
P7_E4_STATUS = COMPLETE
P7_E5_STATUS = COMPLETE
P7_E6_STATUS = COMPLETE
P7_E7_STATUS = COMPLETE

P7_E_STATUS = COMPLETE_WITH_OPEN_ITEMS
COURSE_SUBMISSION_STATUS = PENDING_USER_INFO
UPSTREAM_CONTRIBUTION_STATUS = LOCAL_PATCH_NOT_SUBMITTED
PROJECT_LOCAL_DELIVERY_STATUS = COMPLETE_WITH_OPEN_ITEMS
```

本地交付完成不等于课程平台已经提交成功。用户补全个人信息、按课程要求完成 Git 提交后，课程提交状态才可能变为 READY_FOR_USER_SUBMISSION 或已提交。上游贡献仍为本地补丁，未 push、未 PR、未合并。

P7-E 到此停止；不启动 P8，不启动新的性能实验，不修改 P6 核心算法，不执行远程发布或课程平台自动提交。
