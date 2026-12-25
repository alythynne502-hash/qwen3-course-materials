# 最终提交清单

状态标记：`[x]` 已完成且可核验；`[ ]` 待用户在已认证终端/网页执行或待上游决定。

## 1. 双仓库与 Git 同步

- [x] **核心 Fork 仓库（Public）**：`https://github.com/alythynne502-hash/llama.cpp`
  - 课程优化分支 `course/qwen3-inference-optimization`（`8326f614d`）：已推送并同步 `origin`。
  - 纯净贡献分支 `fix/multi-sequence-decode-threadpool-upstream`（`8c11ad2b9`，基于 `237d04487`，5 文件 `+135/−6`）与归档分支 `fix/multi-sequence-decode-threadpool`（`8f85082d2`）：均已推送并同步 `origin`。
- [x] **资料主仓库（Public，评分结束后方可转私有）**：`https://github.com/alythynne502-hash/qwen3-course-materials`
  - 分支 `main`：包含全部重构与去过程化交付物，支持统一入口 `run.py`。
- [x] **团队成员信息与贡献核定规范**：已在 `README.md`、`SUBMISSION_README.md`、`report/course_project_report.pdf` 与 `report/report.md` 附录 D 登记队员信息，严格遵从课程要求**不自报贡献份额**（由教师侧 AI 分析三仓库 commit / PR 历史核定）。

## 2. 工程代码、测试与跨机器可复现

- [x] 统一 CLI 入口：`run.py`（`check-env` / `build` / `reproduce` / `demo` / `test` / `build-docs` / `audit`）。
- [x] 主要入口可从工作区、环境变量和配置文件发现源码和模型。历史原始日志保留测量机路径。
- [x] 资料库单独运行 227 通过、9 项真实模型测试跳过。源码和模型就位后 236 通过。
- [x] 原生 C++ 测试：历史最终补丁 63/456/0，当前 PR 64/486/0。
- [x] 文档体系：`README.md`、`QUICK_START.md`、`REPRODUCIBILITY.md`、`docs/ENGINEERING_SPEC.md`、`docs/DEVELOPMENT_LOG.md`、`docs/DISCUSSIONS.md`、`docs/RESULTS_GUIDE.md`。
- [x] 清理 AI 过程报告：8 个结构化 `.csv/.json` 资产已迁移至 `report/meta/`，冗余过程目录 `reports/` 已移除。

## 3. 数据来源与开源许可

- [x] 原始实验数据保留在 `results/p1/`–`results/p6/`，当前 PR 的同源配对复测见 [P8](../results/p8/PR34649_cpu_l512_np4/)。
- [x] 数据来源清单：`docs/data_sources.csv`（24 条资产），`scripts/p6/check_sources.py` 0 错误 0 警告。
- [x] 顶层开源许可：根目录已添加标准 MIT `LICENSE`；第三方许可清晰登记于 `docs/LICENSES.md` 与 `THIRD_PARTY_NOTICES.md`。

## 4. 课程报告与答辩交付物

- [x] 正式提交版：[课程模板 PDF](../report/course_project_report.pdf)、[学习通答题框稿](../report/chaoxing_submission.md)。[扩展技术报告](../report/report.pdf) 保存详细方法与证据。
- [x] 答辩幻灯片与配套材料：`slides/defense_slides.pptx`（20 页：12 主讲 + 8 备用）、`slides/defense_slides.pdf`、讲稿与 70 问 QA（全部去 `P7_` 前缀与过程代号；审计 41/41 PASS）。

## 5. 上游贡献状态（`ggml-org/llama.cpp`）

- [x] 上游可复现 Issue 已提交：https://github.com/ggml-org/llama.cpp/issues/34648 （`#34648`，open）。
- [x] 上游 Pull Request 已提交：https://github.com/ggml-org/llama.cpp/pull/34649 （`#34649`，`Fixes #34648`，基于 `237d04487`，PR head `8c11ad2b9`，原生 `test-batch-alloc` 64/486/0）。
- [ ] PR 上游合并（+10% 加分项）：open（等待维护者审阅与合并），当前不申报。
