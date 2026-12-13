# P7-B1 P5 消融分析器核查与批次 B 独立复算

生成时间：2026-12-11
对象：P5-C 线程配置消融（16 单元 × 5 对 = 80 行）
数据：`results/p5/ablation/ablation_metrics_rerun.csv`（批次 B，统一种子 4242）
原则：只读原始数据；不改 P5 分析器；不覆盖 P5 任何派生文件；历史
manifest 的 `rc=1` 保持不变。

## 1. 历史失败与根因

`logs/p5_stage_ablation.log` 记录：16/16 单元测量完成后，在交互项计算处
抛出：

```text
TypeError: '<' not supported between instances of 'int' and 'str'
  ... run_ablation.py, line 170, in interaction
  ... paired_ratios(rows, ("C4","opt"), ("C3","orig"), np_)
  ... line 143, in paired_ratios
      for pair, d in sorted(by.items()):
```

根因是 `pair_id` 类型不一致：

- 首轮设计中 C3/C4 的 ORIG/OPT 行从 P5-B 主实验 CSV 复用
  （`reuse_rows`），CSV `DictReader` 读出的是字符串 `"0"`…`"4"`；
- 其余单元是本次实测记录，`pair_id` 为整数 `rec["pair_id"]`；
- 历史版 `paired_ratios` 直接以原始 `pair_id` 为字典键，`sorted`
  在对混合 int/str 键排序时失败。

因此失败发生在后处理，不是测量失败：16 个单元、80 个最终窗口的数据
已完整写入 CSV，失败只导致当次 `summary.json`/`interaction_effects.csv`
未生成。`results/p5/run_p5_manifest.json` 中 P5-C 的 `returncode=1`
是真实历史记录，P7 不修改它。

## 2. 当前分析器缺陷状态

结论：**当前提交版已无该缺陷，无需修改 P5 源码。**

核查 `scripts/p5/run_ablation.py`（仓库仅一次提交 `e8df58e`）：

- `paired_ratios` 以 `int(r["parallel"])`、`int(r["pair_id"])` 读取和分组
  （当前文件第 145、147 行）；
- `read_numeric` 在加载 CSV 时将 `parallel`、`pair_id` 转为 `int`
  （第 213–214 行）；
- `reuse_rows` 返回 `int(r["pair_id"])`（第 105 行）；
- 计分/方向统计按数值处理。

也就是说，历史执行版本与当前提交版在这一点上不同；当前版本在唯一
一次提交中已包含整型归一化。P7 不为一个已修复的问题再改分析器，也不
新增源码回归测试去覆盖不存在的分支。

但当前分析器的 `--analyze-only` 会把结果写回
`results/p5/ablation/summary.json` 与 `interaction_effects.csv`，违反
“不覆盖 P5 原始及历史派生数据”。因此 P7 **没有调用** `--analyze-only`，
而是新增只读复算脚本，输出到 `results/p7/reconciliation/`。

## 3. 独立复算方法

新增 `scripts/p7/recompute_p5_ablation.py`：

1. 只读加载 `results/p5/ablation/ablation_metrics_rerun.csv`；
2. 校验 80 行、16 单元、`pair_id ∈ {0,1,2,3,4}`、每单元 5 行、
   单元与实现/线程映射一致、无 `error`、`valid_requests == total_requests`、
   吞吐为正；
3. 按同一配对窗口计算 OPT/ORIG 与配置比值；点估计取比值中位数；
4. 用 P5 自身的 `bootstrap_median_ci`（10,000 次、alpha=0.05、
   seed=20261210）给出 95% CI；该函数通过文件路径显式加载，避免
   Python 标准库 `statistics` 名称遮蔽；
5. 计算 H1–H4、两个补充配置分量、交互点估计
   `median(C4/C2) / median(C3/C1)`，以及逐对交互比的中位数与 CI；
6. 输出：
   - `results/p7/reconciliation/p5_ablation_recomputed.csv`（20 行）；
   - `results/p7/reconciliation/p5_ablation_comparison.csv`（20 行）。

执行命令与结果：

```text
python scripts/p7/recompute_p5_ablation.py
rows=80 cells=16 tests=20 point_mismatches=0
EXIT=0
```

## 4. 复算结果与 P5-C 对照

### 4.1 np1

| 检验 | 复算中位数 | 95% CI | 正/5 | P5-C 中位数 | 点估计一致 |
|---|---:|---|---:|---:|---|
| H1 C2/C1 | 0.9498 | [0.6120, 1.0745] | 2 | 0.950 | 是 |
| H1 C8/C7 | 0.9902 | [0.9610, 1.2377] | 2 | 0.990 | 是 |
| H2 C4/C3 | 0.9942 | [0.9582, 1.0145] | 2 | 0.994 | 是 |
| H3 C6/C5 | 1.0064 | [0.8825, 1.2083] | 4 | 1.006 | 是 |
| H4 C1/C3 | 0.9888 | [0.9017, 1.0515] | 2 | 0.989 | 是 |
| H4 C4/C1 | 0.9690 | [0.9365, 1.1026] | 2 | 0.969 | 是 |
| H4 C4/C7 | 0.9961 | [0.8832, 1.2534] | 2 | 0.996 | 是 |
| 交互比 | 1.0147 | 逐对中位 [0.9253, 1.6425] | 4 | 1.015 | 是 |

### 4.2 np4

| 检验 | 复算中位数 | 95% CI | 正/5 | P5-C 中位数 | 点估计一致 |
|---|---:|---|---:|---:|---|
| H1 C2/C1 | 1.0016 | [0.8722, 1.0542] | 3 | 1.002 | 是 |
| H1 C8/C7 | 1.0314 | [0.9753, 1.0844] | 4 | 1.031 | 是 |
| H2 C4/C3 | 0.9716 | [0.7913, 1.1322] | 2 | 0.972 | 是 |
| H3 C6/C5 | 0.9909 | [0.7938, 1.1743] | 2 | 0.991 | 是 |
| H4 C1/C3 | 0.9538 | [0.9187, 0.9949] | 0 | 0.954 | 是 |
| H4 C4/C1 | 1.0418 | [0.8252, 1.1380] | 3 | 1.042 | 是 |
| H4 C4/C7 | 0.9851 | [0.7095, 1.0715] | 2 | 0.985 | 是 |
| 交互比 | 1.0506 | 逐对中位 [0.7506, 1.1024] | 3 | 1.051 | 是 |

补充分量（P5-C 未列出，用于交互解释，不改变结论）：

| 分量 | np1 | np4 |
|---|---:|---:|
| OPT 侧 C4/C2（8/16 vs 8/8） | 1.0262 [1.0120, 1.5620] (5/5) | 1.1014 [0.7828, 1.1080] (4/5) |
| ORIG 侧 C3/C1（8/16 vs 8/8） | 1.0113 [0.9510, 1.1090] (3/5) | 1.0484 [1.0051, 1.0885] (5/5) |

说明：np4 的 OPT 侧点估计 1.101 的上界 1.108 看似“点估计接近上界”，
这是 bootstrap 中位数分布的偏斜与 5 对样本离散造成；下界 0.783 跨 1，
不能据此新增“8/16 在 OPT 侧必然优于 8/8”的结论。P5-C 的交互结论仍以
两个中位数之比和逐对 CI 为准。

### 4.3 差异

- 16 个有历史记录的检验（7 个假设 × 2 并发 + 交互 × 2）点估计
  **逐位相同**，`abs_diff = 0`；正方向计数相同；
- CI 与 P5-C 报告值在三位小数上完全一致（报告按三位/两位四舍五入）；
- 无符号翻转、无方向计数变化、无结论等级变化。

## 5. 对 H2/H3 的影响

- **H2 = C4/C3 = `-t 8 -tb 16`**。复算 np4 = 0.9716
  [0.7913, 1.1322]，2/5 为正；np1 = 0.9942 [0.9582, 1.0145]。
  与 P5-C 一致：np4 在本批次 5 对下**当前无法确认**修复收益；
  主证据仍是 P5-B 主实验的 10 对 +4.2% [1.012, 1.074]。
- **H3 = C6/C5 = `-t 16 -tb 8`**。复算 np4 = 0.9909
  [0.7938, 1.1743]，np1 = 1.0064 [0.8825, 1.2083]，均跨 1；
  与“修复把解码改到更大池、机制上不预期收益”一致。
- P5 最终报告与 P6 最终报告的 H2/H3 标签互换见 B0 E3/E4；本复算
  以 CSV 的 `threads/threads_batch` 为准，不受文字标签影响。

## 6. 对既有结论的影响

无改变。逐项确认：

1. `t == tb` 空对照仍接近 1；np4 C8/C7 的 +3.1% 仍是本批次噪声底。
2. H2 np4 仍为“当前无法确认”，不能写成“已证明无收益”或“已确认收益”。
3. H3 仍为“无预期收益、无额外损失”。
4. np4 配置贡献 C1/C3 = 0.9538 [0.9187, 0.9949]、0/5，
   即 ORIG 下 tb 8→16 约 +4.8%，仍是本批次唯一 CI 不跨 1 的效应；
   这是**配置贡献**，不得归因于源码补丁。
5. 交互比 1.015/1.051，仍不支持“修复只在特定配置下才有效”的强交互。
6. P5-C 的 5 对噪声底大于待检效应，不能否证 P5-B 的 10 对直接测量。

## 7. 文件与验证记录

- 新增：`scripts/p7/recompute_p5_ablation.py`
- 新增：`results/p7/reconciliation/p5_ablation_recomputed.csv`（20 行）
- 新增：`results/p7/reconciliation/p5_ablation_comparison.csv`（20 行）
- 未修改：`scripts/p5/run_ablation.py`（工作树干净）
- 未修改：`results/p5/ablation/ablation_metrics_rerun.csv`
- 未修改：`results/p5/run_p5_manifest.json`（P5-C 仍为 `rc=1`）
- 未调用：`run_ablation.py --analyze-only`
- 实际执行：`python scripts/p7/recompute_p5_ablation.py`，退出码 0，
  `rows=80 cells=16 tests=20 point_mismatches=0`。

边界声明：本次是**离线后处理复算成功**，不等于 P5 历史阶段执行成功；
历史 `rc=1` 与失败日志继续保留。P7 未重新运行 80 个 server 窗口，也
不需要为文档问题重跑实验。
