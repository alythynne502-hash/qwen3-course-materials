# 课程评分证据对应表

更新日期：2026-12-14  
课程来源：《计算机组成与体系结构》课程项目说明（`第8讲-最终版.pdf` 第 68–70 页）。  
原则：只列可核对证据，不填写预计得分，不宣称尚未发生的上游 PR 合并，不以 ZIP 替代正式 Git 提交。

## 1. 总表

| 评分项 | 课程要求 | 当前可核验证据 | 证据路径 | 当前状态 | 边界与待办 |
|---|---|---|---|---|---|
| **优化效果（35%）** | 相对各自基线、统一测法；不按题目难度加权 | 架构性能画像、7 档权重量化、4 组 KV 量化、候选修复正式配对（`+4.17%`，10/10）、最终语义补丁原生测试与独立复现；全部负向/中性结果保留 | `results/p2/`–`results/p6/`、`report/meta/paper_claims_evidence.csv`、`report/report.pdf` | 已核实（有条件） | 收益限定于 CPU 多并发；最终补丁 PM1 仅 `n=3` 且 CI 跨 1，不与候选版合并统计 |
| **代码质量与可复现（30%）** | 构建/运行脚本、测试、README | 统一 CLI `run.py`、跨机器路径适配 `env_paths.py`、全仓单命令 `pytest`（236/236 PASS）、路径泄露守卫、原生 C++ 测试（63/456/0）、完整复现手册 | `run.py`、`scripts/`、`tests/`、`pytest.ini`、`README.md`、`QUICK_START.md`、`REPRODUCIBILITY.md`、`docs/ENGINEERING_SPEC.md` | 已满足 | 模型权重不随仓库分发，需按来源清单自行下载 |
| **项目报告（25%）** | 背景、方法、数据、结果、分析 | 64 页中文报告 PDF（27 图、25 表、23 参考文献、附录 D 团队分工；已去过程代号；课程名《计算机组成与体系结构》；数据 25/25 PASS、版面 16/16 PASS）及 20 页答辩 PPT/PDF（41/41 PASS） | `report/report.pdf`、`report/report.md`、`report/meta/`、`slides/defense_slides.pptx`、`slides/defense_slides.pdf` | 已满足 | 已清除所有旧占位符与内部过程报告目录 `reports/` |
| **提交规范（10%）** | commit / PR、数据来源、许可 | 双仓库已推送至 `origin`；根目录 MIT `LICENSE`；24 条来源登记（0 错 0 警）；50/50 团队分工表；上游 Issue [#34648](https://github.com/ggml-org/llama.cpp/issues/34648) 与 PR [#34649](https://github.com/ggml-org/llama.cpp/pull/34649) 已提交（open） | 双仓库 Git、`LICENSE`、`docs/data_sources.csv`、`docs/LICENSES.md`、`docs/p6/pr/UPSTREAM_STATUS.md` | 已满足（待队友审阅 commit） | 上游 PR 已提交且待维护者审阅；待熊可昕用本人账号提交真实审阅 commit |
| **PR 被上游合并（+10%）** | 加分项，附上游链接与 review 记录 | 上游 PR [#34649](https://github.com/ggml-org/llama.cpp/pull/34649) 已创建（open，等待维护者审批 CI 与 Review），尚未合并 | `docs/p6/pr/UPSTREAM_STATUS.md` | 待上游审阅（未合并） | 未合并前不申报加分 |
| **参与系数** | 按材料核定贡献份额 `s_i`，`q_i = s_i/max(s)` | `README.md` 与报告附录 D 登记安玲玉 / 熊可昕 50/50 均衡分工 | `README.md`、`report/report.md`（附录 D）、`docs/ENGINEERING_SPEC.md` | 待第二成员提交审阅 commit 后闭环 | 建议由熊可昕用本人账号完成一次真实文档审阅 commit 以完善 Git 侧证据 |

## 2. 代表性定量证据摘要

- **异构架构对照**：1.7B `Q4_K_M` 全量 GPU offload 相对 CPU，Prefill `134.2 → 8058.4 t/s`（≈60×），Decode `18.3 → 150.9 t/s`（≈8.3×）；CPU Decode 在 8 线程达到峰值 `19.60 t/s`，16 线程回落至 `15.02 t/s`。
- **量化与质量权衡**：`Q4_K_M` 体积减至 `1223 MiB`（较 F16 `−68.5%`）、CPU Decode `8.13 → 21.60 t/s`（2.66×）、WikiText-2 PPL `+11.35%`；KV `Q4/Q4` 在 `c4096` 容量降 `72%` 但 PPL 上升 `+30.9%`。
- **候选修复版正式配对（`8326f614d`）**：Qwen3-1.7B `Q4_K_M`、CPU、`l512`、`np4`、`-t 8 -tb 16`、F16 KV，配对吞吐比值中位数 `1.0417468`，95% CI `[1.0118483, 1.0741285]`，`10/10` 同向，精确 Wilcoxon `p=0.001953125`，TPOT `−7.204%`，E2E `−4.002%`。
- **最终语义补丁（`8f85082d2`）**：修正共享 token 行边界，新增 42 条原生测试断言（总 63/456/0）；PM1 独立复现比值 `1.0119662`，95% CI `[0.9763464, 1.0434618]`（`n=3`，CI 跨 1）。

## 3. 明确不声称的内容

- 不填写“预计得分”或“预计等级”。
- 不把未合并 PR 写成已合并，不申报 +10% 加分。
- 不把早期探索值（`+27.9%`）或候选版收益（`+4.17%`）错误归因给最终语义补丁。
- 不删除负向/中性结果（如 `Q5_K_M` `0.953`、`Q3_K_M` `0.926`、CUDA 中性）。
