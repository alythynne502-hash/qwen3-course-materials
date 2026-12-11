# 课程评分证据对应表

本表只列可核对的证据和当前状态，不填写预计得分，不宣称尚未发生的
PR 合并或教师评价。P7 的最终 PDF/PPT 不属本次 P6 范围，保持“待完成”。

| 评分项 | 占比 | 对应证据 | 文件位置 | 当前状态 |
|---|---:|---|---|---|
| 优化效果 | 35% | P2–P5 原始实验与正式配对结果 | `results/p2/`–`results/p5/`；`reports/p1`–`reports/p5`；`results/p6/paper_assets/optimization_results.csv` | 已核实（有条件） |
| 代码质量与可复现 | 30% | 构建脚本、运行脚本、测试、README、复现指南 | `scripts/p1`–`scripts/p6`；`tests/p6/`；`README.md`；`docs/REPRODUCIBILITY.md` | 已核实 |
| 项目报告 | 25% | 最终课程 PDF/PPT | P7 待完成 | 待完成 |
| 提交规范 | 10% | Git 历史、Fork 配置、PR 状态、数据来源、许可 | 本仓库 Git；`docs/data_sources.csv`；`docs/DATA_SOURCES.md`；`docs/LICENSES.md`；P6-G 材料 | 部分核实（PR 与许可待定） |
| PR 被上游合并 | +10% | 上游链接与 Review 记录 | 尚无 | 待上游决定 |

## 1. 优化效果（35%）

可核实证据：

- P4 探索：`results/p4/e7/`，CPU np4 l512 +27.9%；仅探索性单批次，
  **不作为正式主张**。
- P5 正式：`results/p5/main/`、`results/p5/summary/main_summary.csv`，
  CPU l512 np4 +4.2%（CI [1.012, 1.074]，10/10）；CPU l512 np2 +5.7%
  （CI 下界 1.004）；CPU np1 与 CUDA 全部 CI 跨 1。
- 负/中性：Q5_K_M −4.7%、Q3_K_M −7.4%、CUDA 12 条件 CI 跨 1、
  H2 np4 未定论，均在 `reports/p5/P5_FINAL_REPORT.md` 中保留。
- 最新上游：P6-D PM1 1.0120（CI [0.9763, 1.0435]，2 正 1 负），
  不能声称复现 P5 的 +4.2%。

状态说明：实验与统计可复算，但优化效果有明确适用边界，不是所有
条件正收益；P4 探索值与 P5 正式值不可混用。因此标为“已核实（有条件）”。

## 2. 代码质量与可复现（30%）

- 构建：`scripts/p1/build_cpu.ps1`、`build_cuda.ps1`；P6 隔离构建
  脚本 `scripts/p6/build_cpu.ps1`、`build_cuda.ps1`；构建日志归档。
- 运行：各阶段 `run_*.py`、`server_runner.py`、`reproduce.py`。
- 测试：`tests/p6/test_source_inventory.py`、
  `test_paper_assets.py`；`python -m pytest tests/p6 -q` 通过；
  上游原生测试 baseline 62/412/0，patched 63/456/0。
- 文档：`README.md`、`docs/REPRODUCIBILITY.md`、
  `docs/RESULTS_GUIDE.md`、`docs/DATA_SOURCES.md`、`docs/LICENSES.md`。
- 限制：CUDA 复现受共享机时钟影响；模型权重不随仓库分发，
  需要按来源清单重新下载。

## 3. 项目报告（25%）

- 已有各阶段 Markdown 报告，但不是最终课程 PDF/PPT。
- 最终报告需在 P7 整合背景、方法、数据、结果、分析和限制；
  当前不把 Markdown 报告冒充最终 PDF。
- 状态：待完成。

## 4. 提交规范（10%）

- Git：本地提交历史完整，P0/P1–P6 阶段可追溯；未 push。
- Fork/remote：已配置远端，但未推送、未创建远程 fork、未开 PR。
- 数据来源：`docs/data_sources.csv` 24 条记录，`check_sources.py`
  0 错误、0 警告；`docs/DATA_SOURCES.md` 说明未确认项。
- 许可：`docs/LICENSES.md` 记录 llama.cpp MIT、Qwen3 Apache-2.0、
  WikiText-2 CC BY-SA 3.0 等；本仓库顶层许可仍待用户确认，未擅自添加。
- 状态：部分核实；PR 链接和顶层许可未完成，不能写“全部完成”。

## 5. PR 被上游合并（+10%）

- 当前没有任何上游 PR、Review 或合并记录。
- P6-G 只准备英文 PR 材料；P6-B 已记录上游要求 issue 关联，而任务书
  禁止创建 issue。
- 状态：待上游决定；不标记为已获得加分。

## 6. 明确不写的内容

- 不填写“预计得分”或“预计等级”。
- 不把未合并 PR 写成已合并。
- 不把 P4 探索值写成正式结果。
- 不删除负结果来抬高优化效果叙述。
