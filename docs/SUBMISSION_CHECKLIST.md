# 最终提交清单

状态标记：`[x]` 本地已有且可核对；`[ ]` 待完成或待外部决定。
本清单不把 P7 尚未生成的文件标为完成，也不把未推送的远端写成已发布。

## 1. 仓库与提交

- [x] 核心 Fork 仓库（本地配置目标）：
  `ssh://git@ssh.github.com:443/alythynne502-hash/llama.cpp.git`
  ——仅配置 remote，**未 push**，远端是否已创建/可访问未验证。
- [x] 资料仓库（本地配置目标）：
  `ssh://git@ssh.github.com:443/alythynne502-hash/qwen3-course-materials.git`
  ——仅配置 remote，**未 push**。
- [x] 课程实验 Commit（资料仓库）：`c0c31fe`（P1）、`e6d6d66`（P2）、
  `2619624`（P2-R）、`6099ab2`（P3）、`7ecf339`（P3 记录）。
- [x] 优化 Commit（资料仓库）：`71ac7f4`（P4）、`e8df58e`（P5）、
  `872ba75`（P5 记录）；上游隔离分支补丁提交
  `8f85082d29315553268693c570473cdf52484570`（仅本地，未推送）。
- [x] P6 本地提交：`636825a`（P5 措辞澄清）、`2edff1d`（P6 资料与
  上游贡献准备）、`8248020`（最终审查与发布计划）；记录提交号的
  文档提交紧随其后，见 `git log`。
- [ ] 上游 PR 链接：无（未创建 issue/PR）。
- [x] 资料仓库链接：见上方本地配置目标（未发布）。

## 2. 代码与文档

- [x] README：`README.md`（上游/自有工作区分、环境、快速开始、
  P1–P6 入口、结果、限制、上游状态）。
- [x] 构建脚本：`scripts/p1/build_cpu.ps1`、`build_cuda.ps1`；
  P6 隔离构建 `scripts/p6/build_cpu.ps1`、`build_cuda.ps1`。
- [x] 运行脚本：各阶段 `scripts/p*/run_*.py`、`server_runner.py`、
  `scripts/p6/reproduce.py`。
- [x] 测试：`tests/p6/test_source_inventory.py`、
  `tests/p6/test_paper_assets.py`；上游原生测试证据在
  `reports/p6/P6_C_PATCH_AND_TESTS.md`。
- [x] 开发记录：`docs/DEVELOPMENT_LOG.md`。
- [x] 讨论记录：`docs/DISCUSSIONS.md`。
- [x] 结果导读：`docs/RESULTS_GUIDE.md`。
- [x] 复现指南：`docs/REPRODUCIBILITY.md`。

## 3. 数据与来源

- [x] 原始实验数据：`results/p1/`–`results/p6/`；P4 v1 错误判据数据、
  P5 负结果与 H2 未定论均保留。
- [x] 输入来源：`docs/data_sources.csv`（24 条、6 类资产）、
  `docs/DATA_SOURCES.md`；`scripts/p6/check_sources.py` 0 错误 0 警告。
- [x] 版本记录：README、P6-B、P6-D 与 `docs/REPRODUCIBILITY.md`
  记录 llama.cpp 基线/补丁/上游观察提交、模型 revision、依赖版本。
- [x] 论文资产：`results/p6/paper_assets/` 9 个 CSV +
  `limitations.md` + 图索引 47 行。
- [x] 许可证记录：`docs/LICENSES.md`（第三方许可证据；顶层许可待定）。
- [ ] 顶层许可证：**待用户确认**，未擅自添加 LICENSE。

## 4. 课程交付物（P7 范围）

- [ ] 项目报告 PDF：待 P7 生成；当前只有 Markdown 阶段报告，
  不冒充最终 PDF。
- [ ] 答辩 PPT：待 P7 生成。

## 5. 上游贡献状态

- [ ] 上游 issue：无（任务书禁止创建）。
- [ ] 上游 PR 链接：无。
- [ ] Review 记录：无。
- [ ] PR 合并状态：未提交、未合并；不标记 +10%。

## 6. 发布边界

- 未 push、未 force-push、未创建远程 fork、未创建 PR/issue、
  未发布 release、未改变仓库可见性、未上传模型或未确认数据。
- 是否推送、是否提交上游、如何关联 issue，均由用户后续决定。
