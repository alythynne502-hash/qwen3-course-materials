# P5-H 论文图表与结果数据报告

生成时间：2026-12-11
任务书：《P5 正式对比实验、消融实验与优化有效性验证开发任务书》
输入：`results/p5/analysis/` 下由 `analyze_results.py` 生成的 CSV；
本阶段只做可视化与论文表格整理，不重新测量、不手工录入数值。

## 1. 交付物

| 产物 | 内容 |
|---|---|
| `results/p5/figures/Fig-P5-01` … `Fig-P5-16` | 16 幅图，PNG（300 dpi）+ SVG 各一份 |
| `results/p5/figures/figure_manifest.json` | 每幅图的源 CSV、图注、样本量说明 |
| `results/p5/summary/paper_results.csv` | 91 行论文可直接引用的数值表 |
| `scripts/p5/plot_results.py` | 唯一绘图脚本，全部数值从 CSV 读取 |

图号与任务书阶段编号一致；没有把诊断构建的数据混入正式性能图。

## 2. 图目录与来源

| 图 | 内容 | 源数据 | 样本量 |
|---|---|---|---|
| Fig-P5-01 | CPU 聚合吞吐，ORIG vs OPT（l512/l4096 × np1/2/4） | `main_paired_windows.csv` | 每条件 5 对，l512 np4 为 10 对 |
| Fig-P5-02 | CUDA 聚合吞吐，ORIG vs OPT（同上 6 条件） | `main_paired_windows.csv` | 每条件 5 对 |
| Fig-P5-03 | OPT/ORIG 配对吞吐比值 + 95% bootstrap CI | `main_summary.csv` | n=5–10 对/条件 |
| Fig-P5-04 | 服务端 TPOT 中位数（ms/token） | `main_latency_pairs.csv` | n=5–10 对/条件 |
| Fig-P5-05 | 客户端 E2E 延迟中位数 | `main_latency_pairs.csv` | n=5–10 对/条件 |
| Fig-P5-06 | 客户端 TTFT 中位数（含排队时间） | `main_latency_pairs.csv` | n=5–10 对/条件 |
| Fig-P5-07 | 16 单元线程配置消融吞吐（C1–C8，np1/4） | `ablation_cells.csv` | 每单元 5 对 |
| Fig-P5-08 | 配置收益、源码收益、联合收益及交互（np1/4） | `ablation_hypotheses.csv` | 每格 5 对 |
| Fig-P5-09 | 0.6B 模型泛化（CPU np1/np4、CUDA np4） | `generalization_summary.csv` | 每条件 5 对 |
| Fig-P5-10 | 量化泛化（Q3_K_M / Q5_K_M / Q8_0） | `generalization_summary.csv` | 每条件 5 对 |
| Fig-P5-11 | KV 类型敏感性（F16 / Q8_0 / Q8_0+Q4_0，l4096） | `generalization_summary.csv` | 每条件 3 对 |
| Fig-P5-12 | GPU offload 敏感性（ngl 0/8/16/99） | `generalization_summary.csv` | 每条件 3 对 |
| Fig-P5-13 | 长上下文（l8192，np2，CPU/CUDA） | `generalization_summary.csv` | 每条件 5 对 |
| Fig-P5-14 | E1 贪心逐 token 一致长度 + E4 三条件 PPL | `quality_summary.csv` | 7 提示词×2 重复；3 个 PPL 条件 |
| Fig-P5-15 | 峰值进程内存 / 显存 | `resource_summary.csv` | 每侧 5–10 个窗口 |
| Fig-P5-16 | 持续并发逐轮吞吐（CPU 20 轮/侧，CUDA 5 轮/侧） | `stability/request_metrics.csv` | 50 个正式轮次 |

约定：

- Fig-P5-01/02 的柱为窗口中位数，须线为窗口间标准差；Fig-P5-03 的柱为
  配对比值中位数，须线为 95% bootstrap CI。
- Fig-P5-03 中大于 1 表示 OPT 更快；其余吞吐图只画绝对值，不隐含收益。
- Fig-P5-06 的 TTFT 是客户端观测值，包含并发排队；不是服务端纯 prefill 时延。
- Fig-P5-07 的蓝色为 ORIG、橙色为 OPT；C1–C4 为 8 线程，C5–C8 为 16 线程，
  横轴第二行是 `tb`。C1=(8,8)、C2=(8,16)、C3=(8,8)、C4=(8,16) 的配对关系
  见图注与 P5-C 报告。
- Fig-P5-10/11 中低于 1.00 的柱子是保留的负向结果，未删除或改写。

## 3. 论文结果表 `paper_results.csv`

字段：`section, condition, metric, value, ci_low, ci_high, n, unit, source, note`。
共 91 行，构成如下：

| section | 行数 | 内容 |
|---|---:|---|
| `main` | 24 | 12 个主条件 ×（吞吐比值、TPOT 降幅） |
| `ablation` | 18 | 16 个假设对比 + 2 个交互项 |
| `generalization` | 15 | 模型 3、量化 3、KV 3、offload 4、上下文 2 |
| `quality` | 6 | 3 个 PPL 条件 × 2 实现 |
| `stability` | 4 | CPU/CUDA × ORIG/OPT |
| `resource` | 24 | 12 个主条件 × 2 实现的峰值显存 |

说明：`main` 的 `throughput_ratio` 为 OPT/ORIG 比值中位数，`ci_low/ci_high`
为 bootstrap 中位数区间；`tpot_reduction` 为正表示 TPOT 降低（性能改善）。
`ablation` 的比值均为“分子配置 / 分母配置”，不表示 OPT 相对 ORIG。
`resource` 表中 CPU 条件也记录峰值显存，是因为共享机器上仍可能有其他进程
占用 GPU；该列只作环境记录，不是 CPU 实验的优化指标。

## 4. 可直接引用的关键数值

### 4.1 主实验

| 结论 | 数值 | 出处 |
|---|---|---|
| 核心收益：CPU l512 np4 | 1.042×，95% CI [1.012, 1.074]，10/10 为正，p=0.002，TPOT −7.2% | Fig-01/03，`main` 段 |
| 方向一致：CPU l512 np2 | 1.057×，95% CI [1.004, 1.098]，5/5 为正，p=0.063 | Fig-01/03，`main` 段 |
| 单请求无回退：CPU l512/l4096 np1 | 0.992× / 0.993×，CI 均跨 1 | Fig-01/03，`main` 段 |
| CUDA 无收益声明 | 6 个 CUDA 条件比值 0.999–1.007，CI 均跨 1；l512 np1 点估计 1.062 但只有 3/5、CI 含 1 | Fig-02/03，`main` 段 |
| 高并发 4096 预填充主导 | CPU l4096 np4 0.996×，CI [0.931, 1.093] | Fig-01/03 |
| 无任何条件 CI 明确低于 1 | 主实验 12 条件均未出现 | Fig-03 |

### 4.2 消融与交互

| 结论 | 数值 | 出处 |
|---|---|---|
| np4 配置本身：ORIG tb8→16（C1/C3） | 0.954×，0/5，即 tb=16 比 tb=8 高约 4.8% | Fig-07/08，`ablation` 段 |
| np4 同配置源码收益：C4/C3 | 0.972×，2/5，未定论 | Fig-08 |
| np1 配置收益 C1/C3 | 0.989×，方向不一致 | Fig-08 |
| 交互项 (C4/C2)×(C1/C3) | np1=1.015，np4=1.051 | Fig-08，`ablation` 段 |
| 联合收益 np4（C4/C1） | 1.042× | Fig-08 |

解释边界：交互项由两个比值相乘得到，只作描述；H2 的 0.972 不能写成
“无源码收益”，只能写“在 P5-C 的 5 对重测中方向为负但未定论”。

### 4.3 泛化

| 条件 | 比值 | 95% CI | 方向 |
|---|---:|---|---|
| 0.6B CPU np4 | 1.123 | [0.978, 1.284] | 4/5，CI 含 1 |
| Q5_K_M CPU np4 | 0.953 | [0.936, 0.964] | 0/5，负向 |
| Q3_K_M CPU np4 | 0.926 | [0.880, 0.976] | 0/5，负向 |
| Q8_0 CPU np4 | 0.980 | [0.968, 1.099] | 2/5，中性 |
| KV Q8_0 l4096 np4 | 1.042 | [1.024, 1.070] | 3/3 |
| KV Q8_0/Q4_0 l4096 np4 | 0.981 | [0.940, 0.991] | 0/3 |
| ngl8 CUDA np4 | 1.092 | [0.800, 1.328] | 2/3，高方差 |
| l8192 CPU np2 | 0.973 | [0.946, 1.077] | 1/5 |
| l8192 CUDA np2 | 1.000 | [0.954, 1.026] | 2/5 |

结论写法：修复收益依赖模型、量化与 KV 配置，不能写成“所有条件均提升”。
Q5_K_M、Q3_K_M 是 0/5 的直接测量，必须进入论文的负向结果或限制章节。

### 4.4 质量、稳定性与资源

| 项 | 数值 | 出处 |
|---|---|---|
| E1 单请求贪心 | 7 提示词 × 2 重复 × 2 实现，28/28 逐 token 相同 | Fig-14 左 |
| E2 并发同提示词 | 20/20 相同；固定提示词补充对照 12/12 相同 | P5-E 报告 / `quality_summary.csv` |
| E4 PPL（1.7B CPU / 1.7B CUDA / 0.6B CPU） | 16.3627 / 16.4878 / 20.3171，两版四位小数相同 | Fig-14 右 |
| CPU 持续吞吐中位数 | ORIG 26.34 vs OPT 28.22 t/s；CV 11.6% vs 2.1% | Fig-16 |
| CUDA 持续吞吐中位数 | ORIG 367.46 vs OPT 367.12 t/s；CV 0.8% vs 0.7% | Fig-16 |
| 失败请求 | 稳定性 200/200 有效；主实验 320/320 有效 | `execution_accounting.json` |
| 峰值显存 | CPU 条件 1.07–2.11 GiB 环境占用；CUDA 3.18–3.41 GiB | Fig-15 |

稳定性解释：CPU 末 5 轮不低于首 5 轮（ORIG +6.7%、OPT +3.9%），没有随轮次
退化；CUDA 两版几乎重合。RSS 在两版、两后端均约 +280 MB/轮后平台化，
应与修复分开陈述。CPU 可用内存最低 294 MB、热区最高 89.9°C，
属于共享机器环境风险，已保留在 P5-F 与最终报告。

## 5. 图注与数据一致性修正记录

P5-H 生成后对绘图脚本做了以下修正，并重新生成 16/16 幅图：

1. Fig-03/04/05/06 的样本量注记原先把窗口行数除以 2（显示 n=2）；
   已改为按场景直接计数，现为 `n=5–10 pairs per workload`。
2. Fig-08 的 H4 横轴标签曾把 C1/C3 写成 t16/tb8；已改为实际的
   `ORIG 8/16 vs 8/8`，并缩短为三行避免叠字，同时在柱顶标出比值。
3. Fig-09–13 的样本量注记原为硬编码 3；已按条件计算，现为
   `3–5 pairs per condition`。
4. Fig-11 的顶部注记曾压住第一个比值标签；已为泛化图统一增加 18% 顶部
   余量，Fig-11 的 `x0.97` 现在完整可见。
5. Fig-14 左侧绿色柱原先画“序列长度+1”作为“完全一致”的标记；已改为
   真实序列长度（96 或 128），图注明确“绿色=整段一致，柱高=序列长度”。
6. Fig-15 的样本量改为 `n=5–10 windows per side`；Fig-16 图注改为
   `CPU 20 rounds/side; CUDA 5 rounds/side`。
7. 消融交互项在 P5-G 已由错误的 H2×H4 改为 `(C4/C2)×(C1/C3)`；
   P5-H 使用修正后的 `ablation_summary.csv`，Fig-08 与 `paper_results.csv`
   均为 1.015（np1）/1.051（np4）。
8. `figure_manifest.json` 中 Fig-04–13 的 `caption` 去掉了重复的
   “Fig-P5-xx:”前缀；图号仍由 `fig` 字段唯一标识。

## 6. 复现与校验

```bash
python scripts/p5/analyze_results.py
python scripts/p5/plot_results.py
```

第二条命令只读 `results/p5/analysis/*.csv` 与
`results/p5/stability/request_metrics.csv`，输出 16 幅图、manifest 和
`paper_results.csv`。正常输出末行：

```text
figures=16 skipped=0
```

本次运行结果：`paper_results.csv rows=91`，`figures=16 skipped=0`，
PNG 16 份、SVG 16 份。

完整性约束：

- 未删除任何失败、超时、OOM 或负向结果；Q5_K_M/Q3_K_M 的 0/5 负向、
  H4 的 0/5 负向、H2 的未定论都保留在图中与表中。
- 未为“看起来更好”而更换工作负载、token 数或窗口；所有图对应 P5-B–P5-F
  已记录的正式窗口。
- 诊断构建只用于 P5-F 的线程池路由证据，未进入 Fig-01–16 的性能曲线。
- 图表不替代统计报告；p 值、CI 与效应量口径见
  `reports/p5/P5_G_STATISTICAL_ANALYSIS.md`。
