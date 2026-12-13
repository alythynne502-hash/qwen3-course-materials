# P7-B 最终报告

生成时间：2026-12-11
阶段边界：B0–B7 已完成；未进入 P7-C；未生成论文 PDF/PPT；未 push、
rebase、创建 PR 或 Issue。

## 状态

**P7_B_STATUS = COMPLETE_WITH_OPEN_ITEMS**

B0–B7 的审计、复算、汇总、绘图、机制图、主张审查、索引与验证均已
完成，无阻断性缺陷。开放项均为已记录的历史溯源/统计不确定性/既有
测试结构问题，不需要也不允许通过改原始数据或生产源码来消除。

## 1. 变更文件

### 新增报告与数据

| 文件 | 内容 |
|---|---|
| `reports/p7/P7_B0_ERRATA.md` | E1–E10 历史勘误与影响 |
| `reports/p7/P7_B1_P5_ABLATION_RECONCILIATION.md` | P5 分析器根因与离线复算 |
| `reports/p7/P7_B_EXPERIMENT_RECONCILIATION.md` | 执行一致性、H2/H3 与结论影响 |
| `reports/p7/P7_B_FINAL_REPORT.md` | 本报告 |
| `reports/p7/P2_FIGURE_INDEX_REVIEW.md` | P2 34 张 PNG 审计与索引对照 |
| `reports/p7/P7_B5_PAPER_CLAIMS_REVIEW.md` | 15 项论文主张审查 |
| `reports/p7/final_experiment_summary.csv` | 402 行 P1–P6 汇总 |
| `reports/p7/paper_claims_evidence.csv` | 15 项主张证据表 |
| `reports/p7/figure_index.csv` | 27 行中央图表索引 |
| `results/p7/reconciliation/p5_ablation_recomputed.csv` | 20 行复算结果 |
| `results/p7/reconciliation/p5_ablation_comparison.csv` | 20 行历史对照 |

### 新增脚本

- `scripts/p7/recompute_p5_ablation.py`
- `scripts/p7/build_experiment_summary.py`
- `scripts/p7/generate_paper_figures.py`
- `scripts/p7/generate_mechanism_figures.py`
- `scripts/p7/build_figure_index.py`

### 新增图表

- `figures/p7/`：21 张实验图 ×（SVG + 300 dpi PNG）
- `figures/p7/mechanism/`：6 张机制图 ×（SVG + 300 dpi PNG）

### 未修改

- P1–P6 原始 CSV/JSON、失败日志、历史 manifest；
- P5 分析器 `scripts/p5/run_ablation.py`；
- 三个 llama.cpp 工作树的生产源码与 Commit；
- 许可证、Git 历史、远程仓库。

## 2. P5 分析器根因

历史失败不是测量失败，而是后处理中 `pair_id` 类型混用：

- 实测行的 `pair_id` 为整数；
- 从 P5-B CSV 复用的行经 `DictReader` 读成字符串；
- 历史版 `paired_ratios` 直接 `sorted(by.items())`，int/str 键无法比较，
  抛出 `TypeError`。

失败发生时 16/16 单元、80 个最终窗口已写入 CSV。当前提交版
`scripts/p5/run_ablation.py`（`e8df58e`）已在读取、复用和配对处统一
`int()`，因此**当前源码无此缺陷，P7 未修改分析器**。P5-C 历史
`returncode=1` 与失败日志原样保留。

## 3. 复算差异

`python scripts/p7/recompute_p5_ablation.py`：

```text
rows=80 cells=16 tests=20 point_mismatches=0
```

- 16 个有历史记录的检验点估计逐位相同（`abs_diff=0`）；
- 正方向计数相同，CI 在报告三位小数内一致；
- 无符号翻转、无结论等级变化；
- 新增 OPT/ORIG 配置分量行在历史中无对应项，记为 `NA`，不改变 H1–H4；
- 未调用 `--analyze-only`，未覆盖 `results/p5/**`。

## 4. H2/H3 影响

- **H2 = C4/C3 = `-t 8 -tb 16`**。批次 B np4 为 0.9716
  [0.7913, 1.1322]、2/5 为正，仍是“当前无法确认”；主证据保持
  P5-B 主实验 1.0417 [1.0118, 1.0741]、10/10。
- **H3 = C6/C5 = `-t 16 -tb 8`**。np4 0.9909、np1 1.0064，均跨 1，
  与“无预期收益”一致。
- B0 E3/E4 的 H2/H3 标签互换只影响历史报告文字；P7 汇总、图表和
  主张审查均使用正确映射。
- 批次 B np4 的 `C1/C3 = 0.9538 [0.9187, 0.9949]` 是 tb 配置贡献，
  不得归因于源码补丁。
- 核心结论与原始测量均未改变；P5 与 P6 未合并统计，单配对未构造 CI。

## 5. 最终实验汇总

`reports/p7/final_experiment_summary.csv`：

- **402 行，25 字段**；
- 阶段分布：P1=6、P2=101、P3=119、P4=32、P5=135、P6=9；
- 证据类别：配置比较 119、架构测量 101、正式配对 60、探索性 57、
  正确性测试 30、消融 20、独立复现 9、环境验证 6；
- 无空单元格、无重复 `experiment_id`、无缺失 `source_commit`；
- 明确区分探索性、正式配对、消融和独立复现；`NA` 保留为“未计算”，
  未填 0 或伪造区间。

## 6. 图表数量

| 类别 | 数量 |
|---|---:|
| 实验图 | 21 |
| 机制图 | 6 |
| 合计图 | 27（SVG 27 + PNG 27） |
| 中央索引行 | 27 |
| P2 审计 PNG | 34（17 最终 + 17 阶段） |

实验图来源：P2 6 张（Fig01–06）、P3 6 张（Fig07–12）、P4 1 张
（Fig13）、P5 6 张（Fig14–19）、P6 2 张（Fig20–21）。所有实验图由
真实 CSV/JSON 生成；负结果、CI、探索性标识和修正后的 H2/H3 标签
均保留。P6 图由 P6 派生数据独立重绘，未把 P5 复制图计为独立图。
21 张实验图与 6 张机制图均在最终版本逐张目检；Fig03/05/07/11/13
的注释遮挡与 Fig13 场景重名问题已修正。

## 7. 机制图清单

| ID | 文件 | 内容 |
|---|---|---|
| Mech01 | `Mech01_cpu_gpu_architecture` | CPU/CUDA 后端、内存层级、线程池与 PCIe 数据流 |
| Mech02 | `Mech02_prefill_decode` | Prefill 与 Decode 的权重/KV 读写差异 |
| Mech03 | `Mech03_threadpool_selection` | 原谓词 `n_tokens > 1` 与 P5 谓词的线程池选择 |
| Mech04 | `Mech04_p6_predicate` | P6 `Σ n_seq_id > n_seqs_unq` 与三个批实例 |
| Mech05 | `Mech05_p6_call_path` | 从 `decode` 到 `graph_compute` 的真实调用路径与行号 |
| Mech06 | `Mech06_research_flow` | P1–P7 研究流程及证据边界 |

机制图是源码/调用路径解释，不是硬件测量；Mech05 使用实际文件行号。

## 8. 论文主张审查

`paper_claims_evidence.csv` 共 **15 项（C01–C15）、11 字段**：

- 支持：6 项（含限定条件与源码+测试证据）；
- 不支持：6 项（其中 2 项方向为中性，不是负向成功）；
- 有条件支持：2 项（C03 访存解释、C05 量化折中）；
- 不成立：1 项（C15 上游合并，无 push/PR/合并记录）。

结果方向计数：正向 5、负向 5、条件 2、中性 2、不成立 1。已明确禁止
“P4 证明 27.9% 收益”“P6 确认 4.2%”“CUDA 显著提升”“已被上游合并”
等 12 类夸大表述。

## 9. 测试与回归

| 检查 | 结果 |
|---|---|
| `python -m compileall -q scripts/p7` | rc=0 |
| `git diff --check` | rc=0 |
| `pytest tests/p1` | 27 passed |
| `pytest tests/p2` | 118 passed |
| `pytest tests/p3` | 53 passed |
| `pytest tests/p4` | 19 passed |
| `pytest tests/p5` | 6 passed |
| `pytest tests/p6` | 12 passed |
| 合计 | **235 passed** |
| 汇总脚本重跑 | 402 行，阶段计数不变 |
| P5 复算重跑 | 80/16/20，`point_mismatches=0` |
| 实验图生成重跑 | 21 张，rc=0 |
| 图表索引重跑 | 27 行，路径与哈希校验通过 |

说明：一次性 `pytest tests` 会在收集阶段因 P2/P3 同名
`test_analysis.py` 产生模块冲突（既有测试布局问题）；按阶段目录运行
全部通过。P7 未修改源码，因此未新增 `tests/p7`，回归以既有测试和
只读脚本的幂等重跑为准。

## 10. 开放事项

1. **E10 P6 工件溯源**：P6 历史报告把源模型 revision 写成运行工件
   revision；实际运行使用 P2 的 Qwen3-1.7B/0.6B GGUF。无测量值变化。
   论文必须写实际 GGUF revision，且不得声称 P6 重新量化。
2. **H2 np4 不确定性**：批次 B 5 对无法确认收益，也不否证 P5-B
   10 对主结果；论文保持“特定条件 + 当前无法确认”的限定。
3. **既有测试收集冲突**：全仓库单次 `pytest tests` 因同名测试模块
   中断；分阶段运行 235 项全部通过。P7 未改动测试结构。
4. P6 PM2/PM3 为单配对、无 CI，这是设计限制而非缺失。
5. P2 阶段目录中 17 张旧图未纳入中央索引；已由 17 张最终图替代，
   旧文件保留不删。

## 11. Git 状态

| 仓库/工作树 | HEAD | 分支/状态 |
|---|---|---|
| `qwen3-course-materials` | `89c9c3f` | `main`；仅 `figures/`、`reports/p7/`、`results/p7/`、`scripts/p7/` 未跟踪；无已跟踪修改 |
| `llama.cpp` | `8326f614d` | `course/qwen3-inference-optimization`；干净 |
| `llama-p6-pr` | `8f85082d2` | `fix/multi-sequence-decode-threadpool`；干净 |
| `llama-p6-base` | `51b2562cd` | detached；干净 |

P5 manifest 的 P5-C `returncode=1` 仍保留；两张 P5 派生对照表只写在
`results/p7/reconciliation/`。本阶段未提交、未 push、未 rebase、
未创建 PR/Issue。

## 12. 结论

P7-B 已完成 B0–B7，所有新增材料可追溯、可复跑，未改动 P1–P6 原始
数据、生产源码或 Git 历史。开放事项均已文档化，不构成 P7-B 阻断；
可在独立审阅后进入 P7-C。
