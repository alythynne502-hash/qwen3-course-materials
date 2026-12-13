# P7-B 执行一致性与实验复算报告

生成时间：2026-12-11
范围：P5 主实验、P5-C 批次 B 消融、P6 独立复现与 P7 汇总/图表输入。
原则：只读原始数据；不覆盖 P5/P6 原始与历史派生文件；不改历史
manifest 与失败日志；不把离线复算成功写成历史执行成功。

## 1. 结论摘要

1. P5-C 历史 `returncode=1` 是**后处理失败**，不是测量失败；80 个
   最终窗口数据完整。
2. 当前提交版 `scripts/p5/run_ablation.py` 已统一 `parallel`/`pair_id`
   的整型读取，历史缺陷不在当前源码中；P7 未修改 P5 分析器。
3. P7 使用独立只读脚本复算，16 个有历史记录的检验点估计逐位相同，
   20 个输出检验 `point_mismatches=0`，结论与方向计数无变化。
4. H2/H3 的正确映射是 **H2 = C4/C3 = `-t 8 -tb 16`**、
   **H3 = C6/C5 = `-t 16 -tb 8`**；B0 E3/E4 的文字标签错误已隔离，
   不复用到论文材料。
5. H2 在 np4 的 5 对批次 B 中仍为“当前无法确认”，主证据仍是 P5-B
   主实验的 10 对结果；本报告不合并两类证据。
6. P5 与 P6 的统计保持分离；P6 PM2/PM3 单配对未构造置信区间。

## 2. 数据与执行账本

### 2.1 P5 主实验（正式配对）

| 项 | 值 | 来源 |
|---|---:|---|
| 正式条件 | 12（CPU 6 + CUDA 6） | `results/p5/main/window_metrics.csv` |
| 配对单元 | 65 | `scenario_id + pair_id` 去重 |
| 窗口 | 130 | `window_metrics.csv` |
| 请求 | 320 | `request_metrics.csv` |
| 有效/失败 | 320/320 有效，0 失败 | B0 复核与 P5 报告一致 |

主实验是论文中 CPU np4 +4.2% 结论的唯一正式配对证据；批次 B 消融
（5 对/单元）不替代它，也不与之合并求统计量。

### 2.2 P5-C 批次 B 消融

| 项 | 值 | 来源 |
|---|---:|---|
| 单元 | 16（C1–C8 × np1/np4） | `results/p5/ablation/ablation_metrics_rerun.csv` |
| 每单元配对 | 5 | `pair_id = 0..4` |
| 行数 | 80 | 只读校验 |
| 每行有效请求 | np1=1/1，np4=4/4 | `valid_requests/total_requests` |
| `error` 非空 | 0 | 只读校验 |
| prompt 种子 | 4242（全单元统一） | `results/p5/ablation/raw/*.json`、P5-C 报告 |
| 历史阶段退出码 | `returncode=1` | `results/p5/run_p5_manifest.json` |

同一次运行内，同一 `pair_id` 的 16 个单元使用相同 prompt 种子，配对
比较以 `pair_id` 为键。P7 未重跑窗口，也未改写 CSV。

### 2.3 P6 独立复现

P6 PM1/PM2/PM3 的样本数为 3/1/1，来自 `results/p6/reproduction/derived/`
的独立派生 CSV。PM2/PM3 是单配对，P7 不构造置信区间，不把 PM1 的
中性结果与 P5 的 4.2% 合并。P6 工件溯源差异见 B0 E10；本报告测量
复算不依赖该文字表述。

## 3. 历史失败与当前分析器状态

历史日志 `logs/p5_stage_ablation.log` 的异常位置：

```text
TypeError: '<' not supported between instances of 'int' and 'str'
  paired_ratios(...)
  for pair, d in sorted(by.items()):
```

根因是同一字典中混有整数 `pair_id` 与从 CSV 复用的字符串 `pair_id`。
当前提交版 `scripts/p5/run_ablation.py`（仓库提交 `e8df58e`）已在
`paired_ratios`、`read_numeric`、`reuse_rows` 中统一 `int()`；因此
**当前源码不存在该缺陷，P7 不做补丁**。

当前分析器的 `--analyze-only` 会回写
`results/p5/ablation/summary.json` 与 `interaction_effects.csv`，违反
“不覆盖 P5 历史派生数据”的约束。P7 全程未调用该选项，改用：

```text
python scripts/p7/recompute_p5_ablation.py
```

该脚本只读批次 B CSV，校验 80 行/16 单元/5 对/无错误/请求完整，
调用 P5 自身的 `bootstrap_median_ci(n_boot=10000, alpha=0.05,
seed=20261210)`，输出到 `results/p7/reconciliation/`。

边界：这是**离线后处理复算成功**；P5-C 历史阶段仍记为失败，manifest
`rc=1` 与失败日志均保留，不能表述为“P5 历史执行成功”。

## 4. 复算结果与差异

### 4.1 复算输出

| 文件 | 行数 | 内容 |
|---|---:|---|
| `results/p7/reconciliation/p5_ablation_recomputed.csv` | 20 | H1–H4、交互、OPT/ORIG 配置分量 |
| `results/p7/reconciliation/p5_ablation_comparison.csv` | 20 | 复算与历史对照及 `match` 标志 |

执行输出：

```text
rows=80 cells=16 tests=20 point_mismatches=0
EXIT=0
```

### 4.2 与 P5-C 历史结果的差异

- 16 个有历史记录的检验（H1–H4 共 7 项 × 2 并发 + 交互 × 2）：
  点估计 `abs_diff=0`，逐位相同；
- 正方向计数完全相同；
- 复算 CI 与 P5-C 报告值在三位小数内一致（报告按三位/两位四舍五入）；
- 无符号翻转、无结论等级变化、无新增显著项；
- 新增的 OPT 侧 `C4/C2` 与 ORIG 侧 `C3/C1` 配置分量在历史汇总中
  没有单独行，`historical_*` 记为 `NA`；它们只用于解释交互，
  不改变 H1–H4。

### 4.3 关键复算值

np1：

| 检验 | 中位数 | 95% CI | 正/5 |
|---|---:|---|---:|
| H2 C4/C3 | 0.9942 | [0.9582, 1.0145] | 2 |
| H3 C6/C5 | 1.0064 | [0.8825, 1.2083] | 4 |
| 交互比 | 1.0147 | 逐对中位 [0.9253, 1.6425] | 4 |

np4：

| 检验 | 中位数 | 95% CI | 正/5 |
|---|---:|---|---:|
| H2 C4/C3 | 0.9716 | [0.7913, 1.1322] | 2 |
| H3 C6/C5 | 0.9909 | [0.7938, 1.1743] | 2 |
| H4 C1/C3 | 0.9538 | [0.9187, 0.9949] | 0 |
| 交互比 | 1.0506 | 逐对中位 [0.7506, 1.1024] | 3 |

np4 的 `C1/C3 = 0.9538`（ORIG 下 `tb 8→16` 约 +4.8%）是本批次唯一
CI 不跨 1 的配置效应；它是**量化配置贡献**，不得归因于自主源码补丁。

## 5. H2/H3 影响

- **H2 = C4/C3 = `-t 8 -tb 16`**：np4 复算 0.9716
  [0.7913, 1.1322]，2/5 为正，5 对噪声底大于待检效应，故仍为
  “当前无法确认”。不得写成“已证明无收益”或“已复现收益”。
- **H3 = C6/C5 = `-t 16 -tb 8`**：np4 0.9909、np1 1.0064，均跨 1，
  与“修复把解码改到更大线程池、机制上不预期收益”一致。
- 主实验 P5-B 的 CPU np4 结果（1.0417，CI [1.0118, 1.0741]，10/10）
  不受批次 B 影响；两者样本量与配对结构不同，禁止合并。
- P5/P6 历史报告中的 H2/H3 标签互换只影响文字，不影响 CSV 映射；
  P7 图表与汇总均从 `threads/threads_batch` 字段读取条件。

## 6. 对既有结论与论文表述的影响

| 事项 | 是否改变原始测量 | 是否改变核心结论 | 论文处理 |
|---|---|---|---|
| P5-C 后处理失败 | 否 | 否 | 说明离线复算，不称历史成功 |
| 当前分析器已修复 | 否 | 否 | 不修改、不重复补丁 |
| H2/H3 标签 | 否 | 否 | 使用正确映射 |
| H2 np4 5 对不确定 | 否 | 否 | 保持“当前无法确认” |
| np4 配置效应 | 否 | 否 | 归因配置，不归因源码 |
| P6 单配对 | 否 | 否 | 不构造 CI，不与 P5 合并 |

## 7. 验证记录

```text
python scripts/p7/recompute_p5_ablation.py
rows=80 cells=16 tests=20 point_mismatches=0   (EXIT=0)

python scripts/p7/build_experiment_summary.py
rows=402, phase P1=6 P2=101 P3=119 P4=32 P5=135 P6=9

python scripts/p7/generate_paper_figures.py     (EXIT=0)
python scripts/p7/build_figure_index.py         (rows=27)
```

未修改：`scripts/p5/run_ablation.py`、`results/p5/**`、
`results/p6/**`、历史 manifest 与日志。未执行 `--analyze-only`，
未重跑 80 个 server 窗口，未执行 push/rebase/PR/Issue。
