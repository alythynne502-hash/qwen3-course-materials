# 最终提交清单

状态标记：`[x]` 已完成且可核验；`[ ]` 待用户在已认证终端/网页执行或待上游决定。

## 1. 双仓库与 Git 同步

- [x] **核心 Fork 仓库（Public）**：`https://github.com/alythynne502-hash/llama.cpp`
  - 课程优化分支 `course/qwen3-inference-optimization`（`8326f614d`）：已推送并同步 `origin`。
  - 纯净贡献分支 `fix/multi-sequence-decode-threadpool-upstream`（`aaa19def6`，基于 `0f8f3d7b9`，5 文件 `+136/−6`）与归档分支 `fix/multi-sequence-decode-threadpool`（`8f85082d2`）：均已推送并同步 `origin`。
- [x] **资料主仓库（Private + 邀请教师为 Collaborator）**：`https://github.com/alythynne502-hash/qwen3-course-materials`
  - 分支 `main`：包含全部重构与去过程化交付物，支持统一入口 `run.py`。
- [x] **团队分工归属表**：已在 `README.md`、`SUBMISSION_README.md` 与 `report/report.md` 附录 D 写明安玲玉/熊可昕 50/50 均衡分工。
- [ ] **第二成员真实审阅 Commit**：由熊可昕按 `docs/ENGINEERING_SPEC.md` 指南用本人 GitHub 账号拉取并提交一次真实文档审阅与分工确认 commit。

## 2. 工程代码、测试与跨机器可复现

- [x] 统一 CLI 入口：`run.py`（`check-env` / `build` / `reproduce` / `demo` / `test` / `build-docs` / `audit`）。
- [x] 跨机器路径自动发现：`scripts/common/env_paths.py`，全仓零个人盘符路径硬编码（`tests/p6/test_portability.py` PASS）。
- [x] 全仓单命令单元测试：`pytest.ini` + 模块隔离加载，`python run.py test` 一次通过 236 个用例（0 failed）。
- [x] 原生 C++ 单元测试证据：`test-batch-alloc` 63 用例 / 456 断言 / 0 失败（含 42 条新增谓词断言）。
- [x] 文档体系：`README.md`、`QUICK_START.md`、`REPRODUCIBILITY.md`、`docs/ENGINEERING_SPEC.md`、`docs/DEVELOPMENT_LOG.md`、`docs/DISCUSSIONS.md`、`docs/RESULTS_GUIDE.md`。
- [x] 清理 AI 过程报告：8 个结构化 `.csv/.json` 资产已迁移至 `report/meta/`，冗余过程目录 `reports/` 已移除。

## 3. 数据来源与开源许可

- [x] 原始实验数据完整保留：`results/p1/`–`results/p6/`（含全部负向与中性结果）。
- [x] 数据来源清单：`docs/data_sources.csv`（24 条资产），`scripts/p6/check_sources.py` 0 错误 0 警告。
- [x] 顶层开源许可：根目录已添加标准 MIT `LICENSE`；第三方许可清晰登记于 `docs/LICENSES.md` 与 `THIRD_PARTY_NOTICES.md`。

## 4. 课程报告与答辩交付物

- [x] 最终课程报告 PDF：`report/report.pdf`（64 页、27 图、25 表、23 参考文献；课程名已修正为《计算机组成与体系结构》；正文已去 `P1–P7` 过程代号；含附录 D 团队分工表；数据 25/25 PASS，版面 16/16 PASS）。
- [x] 答辩幻灯片与配套材料：`slides/defense_slides.pptx`（20 页：12 主讲 + 8 备用）、`slides/defense_slides.pdf`、讲稿与 70 问 QA（全部去 `P7_` 前缀与过程代号；审计 41/41 PASS）。

## 5. 上游贡献状态（`ggml-org/llama.cpp`）

- [x] 上游可复现 Issue 已提交：https://github.com/ggml-org/llama.cpp/issues/34648 （`#34648`，open）。
- [x] 上游 Pull Request 已提交：https://github.com/ggml-org/llama.cpp/pull/34649 （`#34649`，`Fixes #34648`，基于最新 `master` `0f8f3d7b9`，原生 `test-batch-alloc` 63/456/0 PASS）。
- [ ] PR 上游合并（+10% 加分项）：open（等待维护者审阅与合并），当前不申报。
