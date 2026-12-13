# 课程评分证据对应表

更新日期：2026-12-13（P7-E-Final）  
课程来源：`D:\Qwen3-course-project\第8讲-最终版.pdf` 第 68–70 页。  
原则：只列可核对证据，不填写预计得分，不宣称尚未发生的 PR 合并或教师评价，不用 ZIP 生成代替课程要求的 Git 提交。

## 1. 总表

| 评分项 | 原始要求 | 当前证据 | 证据路径 | 完成状态 | 剩余问题 |
|---|---|---|---|---|---|
| 优化效果（35%） | 相对各自基线、统一测法；不按题目难度加权 | P2 架构测量、P3 量化、P5 正式配对、P6 小样本复现；负向与中性结果保留 | `results/p2/`–`results/p6/`；`reports/p5/`；`reports/p6/`；`reports/p7/paper_claims_evidence.csv` | 部分满足 | P5 收益仅限 CPU l512 np4；P6 PM1 CI 跨 1；不能外推 |
| 代码质量与可复现（30%） | 构建/运行脚本、测试、README | P1–P7 脚本、分阶段测试、P6 原生测试、复现文档、审计脚本 | `scripts/`；`tests/`；`README.md`；`REPRODUCIBILITY.md`；`QUICK_START.md`；`results/p6/` | 部分满足 | 全仓 `pytest tests` 存在 P2/P3 同名文件收集冲突；只能分阶段执行 |
| 项目报告（25%） | 背景、方法、数据、结果、分析 | 64 页报告，27 图、25 表、23 条参考文献，数据与版面审计通过 | `report/report.pdf`；`report/report.md`；`reports/p7/P7_C_R_FINAL_REPORT.md`；`reports/p7/report_data_verification.csv`；`reports/p7/pdf_layout_checks.csv` | 已满足 | 课程名称、姓名、学号已填写；班级与指导教师未提供，不显示 |
| 提交规范（10%） | commit / PR、数据来源、许可 | 资料仓库本地提交 `f4d1e5b`；核心仓库与 P6 分支保留既有提交；数据来源 24 条、许可证记录、P6 补丁 | 本仓库 Git；`docs/data_sources.csv`；`docs/DATA_SOURCES.md`；`docs/LICENSES.md`；`reports/p6/`；`reports/p7/P7_E_FINAL_4_GIT_COMMIT_SUMMARY.md` | 部分满足 | 本地 commit 已完成；远程 Push 未授权且 SSH 认证失败；远程 fork 与 PR 未创建；顶层许可证未决定 |
| PR 被上游合并（+10%） | 加分项，附上游链接与 review 记录 | 无远程 PR、无 review、无合并记录 | 无 | 尚未获得 | 不得申报加分；P6 仅为本地补丁 |
| 参与系数 | 按材料核定贡献份额 `s_i`，`q_i = s_i/max(s)` | 材料未记录团队成员与份额 | 无 | 需要用户/教师确认 | 不得自行填写团队系数 |

状态词说明：`已满足` 表示证据完整且经本阶段复核；`部分满足` 表示主体证据存在但有明确边界或待办；`待个人信息补全` 表示不影响资产内容但影响正式提交；`尚未获得` 表示事实不存在；`需要用户/教师确认` 表示材料无权自行认定。

## 2. 优化效果（35%）

可核实证据：

- P2 架构测量：CPU/CUDA、线程、P/E 核、offload、上下文与带宽微基准；见 `results/p2/` 与 `reports/p2/`。这些是测量与解释，不是统一配对优化实验。
- P3 配置实验：7 档权重量化、4 组 KV 组合、体积/PPL/容量/吞吐；Q4_K_M 体积 −68.5%、PPL +11.35%，Q4/Q4 KV PPL +30.9%；见 `results/p3/`。
- P5 正式配对：Qwen3-1.7B、CPU、l512、np4、`-t 8 -tb 16`、F16 KV，配对吞吐比值 `1.0417468`，95% CI `[1.0118483, 1.0741285]`，10/10 为正，精确 Wilcoxon `p=0.001953125`，TPOT −7.204%，E2E −4.002%。该收益属于 **P5 候选判据** `8326f614d`。
- P6 独立复现：PM1 比值 `1.0119662`，95% CI `[0.9763464, 1.0434618]`，n=3；PM2/PM3 为单配对。未确认 P5 同量级收益，不合并统计。
- 负向/中性：P5 np1 中性、np2 未达显著、CUDA 中性；Q5_K_M/Q3_K_M 泛化比值 <1；P6 PM1 CI 跨 1。均保留。

边界：优化效果不是“普遍加速”；P5 与 P6 使用不同基线与不同 GGUF 工件；未用硬件计数器证明调度开销下降。故状态为“部分满足”。

## 3. 代码质量与可复现（30%）

- 构建：`scripts/p1/build_cpu.ps1`、`build_cuda.ps1`；`scripts/p6/build_cpu.ps1`、`build_cuda.ps1`；构建日志在 `results/p1/build/`、`results/p6/reproduction/build/`。
- 运行：各阶段 `run_*.py`、`server_runner.py`、`reproduce.py`；P7 复算、绘图、报告与审计脚本。
- 测试：`tests/p1`–`tests/p6` 分阶段；P6 原生测试 63 用例 / 456 断言 / 0 失败（历史真实执行，日志在 `results/p6/`）。
- 文档：`README.md`、`REPRODUCIBILITY.md`、`QUICK_START.md`、`THIRD_PARTY_NOTICES.md`、`docs/REPRODUCIBILITY.md`、`docs/RESULTS_GUIDE.md`。
- 已知限制：`pytest tests` 因 P2/P3 同名 `test_analysis.py` 发生收集冲突；正确方式是分阶段执行。不得写成“全仓一次 pytest 通过”。
- 复现包验证：P7-E6 从最终 ZIP 独立解包执行离线复算、谓词案例、补丁适用性与图表再生成。

状态为“部分满足”，原因是全仓单次 pytest 仍不可用，但分阶段测试与复现入口可用。

## 4. 项目报告（25%）

- `report/report.pdf`：64 页（封面 1 + 目录 2 + 正文 61），中文正文 22,121 字，27 图、25 表、23 条参考文献、9 章。
- 数据一致性：`scripts/p7/verify_report_data.py` 25/25 PASS；版面：`scripts/p7/audit_report_pdf.py` 16/16 PASS；逐页检查见 `reports/p7/P7_C_PDF_LAYOUT_AUDIT.md`。
- 三阶段谓词、P5/P6 归属、GGUF 双工件链与负结果均已披露。
- 封面课程名称、姓名、学号已填写；班级与指导教师未提供，不显示。

状态为“已满足”，报告内容与封面信息均已生成并审计。

## 5. 提交规范（10%）

- 资料仓库：`qwen3-course-materials`，分支 `main`，资产提交 `f4d1e5b`；后续文档提交见 `git log --oneline f4d1e5b..HEAD`；工作区干净，相对 `origin/main` 领先提交数以 `git rev-list --count origin/main..HEAD` 为准；当前 HEAD 以 `git rev-parse HEAD` 为准。
- 核心仓库：`llama.cpp`，分支 `course/qwen3-inference-optimization`，HEAD `8326f614d1b0c48e64872dface44e1c115128d3a`；工作区干净。
- P6：`llama-p6-pr` 分支 `fix/multi-sequence-decode-threadpool`，HEAD `8f85082d29315553268693c570473cdf52484570`；父提交 `51b2562cd`；工作区干净；未 push、未创建 PR。
- 数据来源：`docs/data_sources.csv` 24 条；`scripts/p6/check_sources.py` 0 错误、0 警告。
- 许可：`docs/LICENSES.md` 记录 llama.cpp MIT、Qwen3 Apache-2.0、WikiText-2 CC BY-SA 3.0；本仓库顶层许可证未决定，未擅自添加。
- 课程明确“所有工作走 Git，不接收 zip / 邮件”；因此 ZIP 不是正式提交渠道。
- 远程只读检查：三个远程均返回 `Permission denied (publickey)`；未 push、未修改 SSH 配置、未创建远程仓库。

状态为“部分满足”：本地 commit 已完成，但远程 Push、课程平台链接提交与上游 PR 仍未完成。

## 6. PR 被上游合并（+10%）

- 无远程 fork、无 issue、无 PR、无 review、无合并链接。
- P6-G/P6-I 仅准备英文 PR 草稿与贡献材料。
- 状态为“尚未获得”，不得申报加分。

## 7. 明确不写的内容

- 不填写“预计得分”或“预计等级”。
- 不把未合并 PR 写成已合并。
- 不把 P4 探索值写成正式结果。
- 不把本地 ZIP 验收写成课程平台已提交。
- 不把 P5 的 4.17% 归给 P6 最终补丁。
- 不删除负结果来抬高优化效果叙述。
