# P7-E6 独立解包与最终验收报告

生成时间：2026-12-13  
验收对象：`submission/Qwen3_Course_Project_Submission_Candidate.zip`（最终候选）  
验收方式：从实际 ZIP 独立解包到 `submission_verify/Qwen3_Course_Project` 后执行  
结论：**PASS**（未发现需要再次重新打包的阻断缺陷；开放项为非阻断的个人信息与提交事项）

## 1. 验收目标与目录

### 1.1 目标

不复用原项目目录的结论，也不直接检查 staging 目录，而是对实际生成的 ZIP：

1. 校验压缩包完整性与安全性；
2. 从解包目录验收报告、答辩、源码与补丁；
3. 运行代表性离线复算、谓词案例、补丁适用性、图表再生成与原生测试；
4. 逐项核对课程评分要求；
5. 若发现缺陷，修复后重新打包并重新验收最终 ZIP。

### 1.2 独立目录

```text
ZIP:      D:\Qwen3-course-project\submission\Qwen3_Course_Project_Submission_Candidate.zip
解包目录: D:\Qwen3-course-project\submission_verify\Qwen3_Course_Project
```

解包目录与 staging、原工作区相互独立；未覆盖原项目目录。

### 1.3 最终包身份

| 项目 | 值 |
|---|---|
| ZIP 大小 | 96,892,146 B（92.40 MiB） |
| ZIP 条目 | 5,939 |
| 解包文件 | 5,939 |
| 解包字节 | 202,403,041 B（193.03 MiB） |
| 清单行数 | 5,938（不含清单自身） |
| CRC | `zipfile.testzip()` 返回 `None` |

解包初始为 5,939 文件。验收运行会在解包目录生成 `figures/p7/` 与 pytest 缓存，因此运行后的目录计数会大于 ZIP 条目；验收以 ZIP 实际条目为准。

## 2. 压缩包完整性（§9.3）

| 检查 | 期望 | 实际 | 状态 |
|---|---|---|---|
| ZIP 可打开 | 是 | 是 | PASS |
| CRC | 全部通过 | `None` | PASS |
| 全部条目可解压 | 5,939 | 5,939 | PASS |
| 绝对路径/盘符 | 0 | 0 | PASS |
| `..` 路径穿越 | 0 | 0 | PASS |
| 反斜杠路径 | 0 | 0 | PASS |
| 重复条目 | 0 | 0 | PASS |
| 清单缺失/未列 | 0 / 0 | 0 / 0 | PASS |
| 清单 `size_bytes` 不一致 | 0 | 0 | PASS |
| 关键文件缺失 | 0 | 0 | PASS |
| 敏感凭据 | 0 | 0（扫描 5,633 个文本条目） | PASS |
| 无关模型权重 | 0 | 0 | PASS |
| 构建缓存/编译产物 | 0 | 0 | PASS |
| 根目录独立报告/PPT 副本 | 与内层一致 | 3/3 SHA-256 一致 | PASS |
| P6 源码归档 | 5,393 条目，含 LICENSE/CMake/tests | 5,393；三项均存在 | PASS |
| 最大相对路径 | ≤260 | 112 字符 | PASS |

关键文件包括：`report/report.pdf`、`report/report.md`、`slides/P7_defense.pptx`、`slides/P7_defense.pdf`、`FILE_MANIFEST.csv`、`releases/p6/p6-source-8f85082.zip`、`experiments/p1/prompts.json`、`experiments/p3/quality_prompts.json`。

## 3. 正式报告验收（§9.4）

从解包目录直接打开 `report/report.pdf` 检查。

| 检查项 | 实际结果 | 状态 |
|---|---|---|
| 页数 | 64 页（封面 1 + 目录 2 + 正文 61） | PASS |
| 文件大小 | 7,548,072 B | PASS |
| 封面 | 标题、作者占位、课程信息占位存在 | PASS |
| 摘要/目录/正文 | 摘要、2 页目录、第 1–9 章齐备 | PASS |
| 图 | 27 个嵌入图像对象；图 1–26 + 附图 A-1 | PASS |
| 表 | 表 1–25 | PASS |
| 参考文献 | 23 条；引用编号 1–23 全部出现 | PASS |
| 附录 | 附录 A、B、C 齐备 | PASS |
| 页码 | 正文 61/61 页连续编号 1–61 | PASS |
| PDF 书签 | 88 条（86 个标题 + 封面/目录） | PASS |
| 字体 | 嵌入字体检查通过（SimHei/SimSun/Times/Consolas 等） | PASS |
| 图片显示/页面裁切 | 27/27 图片矩形在页面内；文本块在页面内 | PASS |
| 纸张 | A4，595.9 × 842.9 pt（公差 2 pt） | PASS |
| 中文正文 | 22,121 字（`report_build_meta.json`） | PASS |
| 正文 Markdown 残留 | 无字面竖线、粗体标记或 HTML 实体 | PASS |
| 正文关键数据 | P5 1.0417468 / CI [1.0118483,1.0741285] / 10/10 / p=0.001953125；P6 PM1 1.0119662 / CI [0.9763464,1.0434618] / n=3；63/456/0 | PASS |
| 个人信息 | 课程名称、姓名、学号、指导教师仍为占位；班级 52 班待复核 | PENDING_USER_INFO |

审计结果：报告数据 25/25、PDF 版面 16/16。

## 4. 答辩材料验收（§9.5）

| 检查项 | 实际结果 | 状态 |
|---|---|---|
| PPTX 可打开 | 是，20 页 | PASS |
| PDF 可打开 | 是，20 页 | PASS |
| 主讲页 | 12 页 | PASS |
| 备用页 | 8 页（均标注“备用页”） | PASS |
| 演讲者备注 | 20/20 | PASS |
| 10 分钟讲稿 | `slides/P7_defense_script.md` 存在，覆盖 12 主讲页 | PASS |
| 5 分钟讲稿 | `slides/P7_defense_script_5min.md` 存在 | PASS |
| 70 问参考答案 | 70 条 | PASS |
| 15 问速查 | 15 条 | PASS |
| 图表映射 | 18 行，文件全部存在 | PASS |
| 字体 | Microsoft YaHei / Consolas | PASS |
| PPTX/PDF 一致性 | 页数、标题与关键数据一致 | PASS |
| P5/P6 结论 | 未把 P5 的 4.17% 归给 P6；P6 CI 跨 1 已披露 | PASS |
| 个人信息 | 封面占位；第 2–20 页无占位符 | PENDING_USER_INFO |

答辩审计：41 项检查 / 0 失败。

## 5. 源码补丁验收（§9.6）

| 检查项 | 实际结果 | 状态 |
|---|---|---|
| 目标 Commit | `8f85082d29315553268693c570473cdf52484570` | PASS |
| 父提交 | `51b2562cd0db941d14dd58b39ccdd84c3ecd1086` | PASS |
| 补丁可读取 | `P6_final.patch`，262 行，+136/−6 | PASS |
| 预期五个文件 | `llama-batch.h`、`llama-batch.cpp`、`llama-context.cpp`、`llama-kv-cache-dsv4.cpp`、`tests/test-batch-alloc.cpp` | PASS |
| 基线适用性 | 在父提交 `git archive` 导出的临时基线执行 `git apply --check` 与 `git apply` 成功 | PASS |
| 应用结果与最终源码 | 5/5 一致（CRLF 归一化后；Windows Git 检出为 CRLF，归档为 LF） | PASS |
| 源码快照构建文件 | 归档 5,393 条目，含 `LICENSE`、`CMakeLists.txt`、`tests/` | PASS |
| 上游许可证 | llama.cpp MIT，`THIRD_PARTY_NOTICES.md` 记录 | PASS |
| 修改边界 | 补丁摘要说明五个文件范围；未改写上游历史，未扩大算法改动 | PASS |
| 独立构建 | 从解包源码新建 CPU-only CMake 构建，生成 `test-batch-alloc` | PASS |
| 原生测试（本次执行） | 63 用例 / 456 断言 / 0 失败 / 0 异常，退出码 0 | PASS |
| 未复用既有构建产物 | 二进制位于 `submission_verify/p6_build`，由解包源码新建 | PASS |

`batch_threads_predicate` 覆盖 42 个断言，包含 P5 假阴性案例与共享 Token 反例。该结果是本次从解包源码构建并运行的结果，不是历史日志转抄。

## 6. 离线数据复算（§9.7）

### A. P5-C 消融

```text
rows = 80
cells = 16
tests = 20
point_mismatches = 0
```

16 个有历史值的比较项全部一致；4 个新配置比值历史值为 `NA`，仅计算并标注，不冒充历史核对。

### B. P5 主条件

| 项目 | 期望 | 实际 |
|---|---|---|
| 比值 | 1.0417468 | 1.0417467875535897 |
| 95% CI | [1.0118483, 1.0741285] | [1.0118483341997577, 1.0741285435227033] |
| 正值配对 | 10/10 | 10/10 |
| 精确 Wilcoxon | p=0.001953125 | 0.001953125 |

### C. P6 PM1

| 项目 | 期望 | 实际 |
|---|---|---|
| 比值 | 1.0119662 | 1.0119661787831913 |
| 95% CI | [0.9763464, 1.0434618] | [0.9763463821056286, 1.0434617588054202] |
| 样本数 | n=3 | n=3；2/3 为正；CI 跨 1 |

### D. 汇总数据

- 统一摘要 402 行 × 25 字段；
- 来源文件缺失 0；
- 分阶段行数：P1 6、P2 101、P3 119、P4 32、P5 135、P6 9；
- 未合并 P5/P6 统计。

### E. 图表再生成

从解包目录重新生成 21 张论文图。以下 5 张与报告同名 PNG 逐像素一致（Pillow 差异包围盒为 `None`）：

| 图 | 内容 | 结果 |
|---|---|---|
| `Fig04_gpu_offload` | CPU/GPU Offload | 逐像素一致 |
| `Fig08_weight_quantization_performance` | 权重量化 | 逐像素一致 |
| `Fig14_p5_cpu_throughput` | P5 配对性能 | 逐像素一致 |
| `Fig16_p5_ratio_forest` | P5 置信区间 | 逐像素一致 |
| `Fig21_p5_p6_evidence_comparison` | P5/P6 证据对比 | 逐像素一致 |

图表生成在解包目录内完成，未读取原项目目录的隐式文件。

## 7. 代表性运行验证（§9.8）

| 验证 | 执行性质 | 结果 |
|---|---|---|
| Python 脚本冒烟（验收脚本、报告数据、版面、答辩、复算、汇总） | 本次真实执行 | 29/29、25/25、16/16、41/41、80/16/20/0、402 行 |
| P6 谓词构造案例 | 本次真实执行 | 5 案例 / 0 失败；P5 假阴性、P6 共享 Token 反例正确 |
| P6 补丁适用性 | 本次真实执行 | 父基线 apply 成功；5/5 文件与最终源码一致 |
| 关键统计量离线复算 | 本次真实执行 | P5、P6 PM1 全部精确一致 |
| 图表重新生成 | 本次真实执行 | 21 图；代表性 5 图逐像素一致 |
| P6 原生测试构建与运行 | 本次真实执行 | 63/456/0，退出码 0 |
| 正式报告/答辩静态内容审计 | 本次真实执行 | 报告 25/25、版面 16/16、答辩 41/41 |
| 完整 CUDA 后端重建 | 未执行 | 成本高，任务书不强制；使用 CPU-only 原生测试目标 |
| P5/P6 大规模正式性能实验 | 未执行 | 任务书禁止；离线复算复用历史原始数据 |
| 历史原生测试日志 | 历史真实执行 | 仅作背景，不作为本次新执行结果；本次已重新构建并运行 |

## 8. pytest 收集冲突（§9.9）

- 全仓 `pytest tests` 仍可能因 P2/P3 同名 `test_analysis.py` 发生收集冲突；
- 未重构测试目录；
- 使用既有分阶段方式：`python -m pytest tests/p6 -q` → `12 passed`；
- 冲突与正确命令保留在 `docs/COURSE_GRADING_EVIDENCE.md`；
- 不宣称“全仓一次 pytest 通过”。

## 9. 课程评分要求最终验收（§9.10）

逐项对照 E1 提取的课程要求，详见 `reports/p7/P7_E6_REQUIREMENTS_CHECKLIST.csv`。

| 课程要求 | 验收结果 | 主要剩余问题 |
|---|---|---|
| 优化效果（35%） | PASS | P5 收益仅限 CPU l512 np4；P6 PM1 CI 跨 1；不外推 |
| 代码质量与可复现（30%） | PASS | 全仓 pytest 收集冲突；分阶段测试可用 |
| 项目报告（25%） | PASS | 个人信息仍为占位 |
| 提交规范（10%） | NOT_VERIFIED | P7 资产未 commit/push；远程 PR 未创建；顶层许可证未决定 |
| PR 被上游合并（+10%） | NOT_APPLICABLE | 加分项未获得，不得申报 |
| 参与系数 | PENDING_USER_INFO | 需用户/教师确认团队份额 |
| 课程提交方式（Git，不接收 ZIP/邮件） | NOT_VERIFIED | 未执行远程提交；ZIP 仅为候选交付包 |
| 个人信息完整性 | PENDING_USER_INFO | 课程名称、姓名、学号、指导教师待填写 |
| 数据来源与第三方许可 | PASS | 顶层许可证未选择 |
| 分阶段测试可执行 | PASS | 不得宣称全仓一次 pytest 通过 |
| 独立解包与离线复现 | PASS | CUDA 重建与大规模性能实验未重跑 |
| 课程平台提交结果 | NOT_VERIFIED | 由用户按课程要求完成 |

合计：PASS 6、NOT_VERIFIED 3、PENDING_USER_INFO 2、NOT_APPLICABLE 1、FAIL 0。

## 10. 缺陷修复与重新打包（§9.11）

| 缺陷 | 发现方式 | 修复 | 重新验收 |
|---|---|---|---|
| 首版 ZIP 遗漏 `experiments/` 两个提示词文件 | 解包后 `python -m pytest tests/p6 -q` 失败 1 项（`test_source_inventory.py`） | 将 `experiments/` 加入打包目录 | `pytest tests/p6` 12/12；最终 ZIP 重新解包 |
| 过程报告记录 ZIP 自身大小，可能形成自指循环 | E5 自检 | E5/E6/最终报告排除出包；验收记录放包外 | 最终 ZIP 字节稳定 |
| 编译探针 `.exe/.obj` 可能混入 | 首版结构检查 | 全局排除缓存与编译后缀 | 包内编译产物 0、缓存 0 |

修复后重新生成 ZIP、重新独立解包，并对最终 ZIP 重跑本报告第 2–7 节全部受影响项目。最终 ZIP 与解包目录文件数、路径、大小完全一致。

## 11. 最终一致性

| 检查 | 结果 |
|---|---|
| ZIP 条目与清单 | 5,939 / 5,938 行，缺失 0、未列 0 |
| ZIP 与解包目录 | 文件数、路径、大小一致 |
| 独立副本 | `report.pdf`、`P7_defense.pptx`、`P7_defense.pdf` 与内层三个文件 SHA-256 一致 |
| 报告/答辩/补丁版本 | 报告 §7、答辩页与 P6 补丁均指向 `8f85082d2` 的本地补丁事实 |
| P5/P6 归属 | P5 4.17% 未归给 P6；P6 PM1 CI 跨 1 已披露 |
| 上游状态 | 本地补丁、未 push、未 PR、未合并 |

## 12. 交付物（§9.12）

```text
reports/p7/P7_E6_INDEPENDENT_PACKAGE_VALIDATION.md
reports/p7/P7_E6_VALIDATION_RESULTS.csv        # 79 项检查
reports/p7/P7_E6_REPRODUCTION_LOG.md
reports/p7/P7_E6_REQUIREMENTS_CHECKLIST.csv    # 12 项课程要求
reports/p7/P7_E6_EXECUTION_LOG.txt             # 真实控制台输出
```

## 13. 开放项与限制

### 13.1 阻塞课程正式提交

1. 课程名称、学生姓名、学号、指导教师仍为占位，需填写后重新导出报告与 PPT；
2. 课程要求通过 Git 提交，本包只是候选 ZIP；未执行远程提交或平台上传；
3. 班级“52 班”沿用现有材料，需用户复核。

### 13.2 不阻塞课程提交的研究局限

- P6 可统计复现仅 3 对（PM1），PM2/PM3 为单配对；
- P5 与 P6 使用不同基线与 GGUF 工件，不合并统计；
- RSS 每轮约 +280 MB 的增长未定位；
- 线程调度缺少硬件性能计数器证据；
- 全仓 pytest 仍存在 P2/P3 收集冲突，使用分阶段执行。

### 13.3 仅影响上游公开发布

- 远程 PR 未创建、上游未合并；不得申报 +10% 加分；
- 课程资料仓库顶层许可证未选择，未擅自授权；
- P6 补丁仅为本地提交。

## 14. 结论

最终候选 ZIP 已从实际压缩包独立解包，并完成完整性、安全、报告、答辩、源码补丁、离线复算、谓词、图表与原生测试验证：

```text
P7_E6_STATUS = COMPLETE
ZIP_VALIDATION = PASS
REPORT_VALIDATION = PASS
DEFENSE_VALIDATION = PASS
PATCH_VALIDATION = PASS
OFFLINE_RECOMPUTATION = PASS
NATIVE_TEST = 63/63 PASS（456 断言，0 失败）
REPACKAGING_REQUIRED = NO
COURSE_SUBMISSION_STATUS = PENDING_USER_INFO
```

未发现需要再次重新打包的阻断缺陷。正式提交前需补全个人信息，并按课程要求通过 Git 提交。
