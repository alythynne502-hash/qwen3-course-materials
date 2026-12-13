# P7-B0 历史勘误与一致性审计

生成时间：2026-12-11
范围：P1–P6 已完成报告、原始结果目录、图表索引与 P5 消融分析链。
原则：只新增勘误与修正材料，不改原始 CSV/JSON，不改历史 manifest，
不修改 llama.cpp 生产源码，不删除负结果。

## 1. 审计方法

逐项检查三类材料：

1. 报告中的计数、标签、配置映射是否与原始 CSV/JSON 及生成脚本一致；
2. 图表文件是否可由索引追溯到源数据与生成脚本，是否存在复制冒充独立产物；
3. 历史失败记录（非零退出码、中止批次、污染数据）是否仍可追溯。

判定分三档：

- **错误**：与原始数据或权威映射直接矛盾，必须勘误；
- **过时**：数值在生成时点正确，但后续新增材料后不再代表当前仓库；
- **表述风险**：数值本身正确，但限定不足，易被误读。

任何一项均不回写原始实验数据，不改变历史退出码与失败日志。

## 2. 勘误清单

### E1 P2 测试数量：78 → 118

| 项 | 内容 |
|---|---|
| 原文位置 | `reports/p2/P2_FINAL_REPORT.md:581`：“78 个 P2 测试 + 27 个 P1 回归通过” |
| 正确依据 | `reports/p2/P2_R_CORRECTION_REPORT.md:247` 记录 `python -m pytest tests/p2 -q` 为 **118 passed**；`reports/p5/P5_FINAL_REPORT.md:263` 亦引用 `tests/p2` 118 passed |
| 性质 | 过时（P2 最终报告记录的是 P2-R 扩充测试前的数量） |
| 原始测量影响 | 无；测试数量不是性能测量 |
| 此前结论影响 | 无；只影响“测试规模”表述 |
| P7 处理 | 后续汇总与论文统一写“P2 测试 118 项（P2-R 修正后）”；不修改 P2 历史报告原文 |

### E2 P6 受跟踪文件数：5,442 → 5,626（时点值）

| 项 | 内容 |
|---|---|
| 原文位置 | `reports/p6/P6_E_REPOSITORY_AND_LICENSES.md:96`、`:117`；`reports/p6/P6_FINAL_REPORT.md:200`：“5,442 个受跟踪文件” |
| 正确依据 | P7-A 审计时点 `git ls-files \| wc -l` = **5,626**（2026-12-11，P7 新增文件尚未跟踪）；P7-B 结束时如未提交，仍为 5,626 |
| 性质 | 时点漂移。5,442 是 P6-E 执行时点的真实值，不是伪造 |
| 原始测量影响 | 无 |
| 此前结论影响 | 无；仓库规模结论（约 133 MiB，未含权重）不受影响 |
| P7 处理 | 引用时注明“P6-E 时点 5,442；P7-A 时点 5,626”；不覆盖 P6 报告 |

### E3 P5 最终报告 H2/H3 标签互换

| 项 | 内容 |
|---|---|
| 原文位置 | `reports/p5/P5_FINAL_REPORT.md:134-135`：H2 写作“（t16/tb8）”，H3 写作“（t8/tb16）” |
| 正确依据 | `scripts/p5/run_ablation.py` 的单元映射与 `results/p5/ablation/ablation_metrics_rerun.csv`：C3=ORIG 8/16、C4=OPT 8/16、C5=ORIG 16/8、C6=OPT 16/8；因此 **H2 = C4/C3 = 8/16**，**H3 = C6/C5 = 16/8**。`reports/p5/P5_C_ABLATION.md:33-36` 与 `:142-160` 的单元表和正文均正确 |
| 性质 | 标签错误（只错在最终报告的两行文字，数据与 P5-C 报告正确） |
| 原始测量影响 | 无；CSV 中 threads/threads_batch 字段与单元映射正确 |
| 此前结论影响 | 数值结论不变：H2 np4 0.972 仍表示“8/16 下修复收益当前无法确认”；H3 仍表示“16/8 无预期收益”。但读者若按错误标签理解，会把两个实验条件对调 |
| P7 处理 | P7 汇总、图表与主张审查一律使用 H2=8/16、H3=16/8；新增 PM/机制图时显式标注；不回写 P5 原报告 |

### E4 P6 最终报告继承 H2 错误标签

| 项 | 内容 |
|---|---|
| 原文位置 | `reports/p6/P6_FINAL_REPORT.md:47`、`:323`：“H2（t16/tb8）” |
| 正确依据 | 同 E3；P6 引用的 H2 数值（np4 0.791–1.132）对应 C4/C3，即 OPT/ORIG 均为 `-t 8 -tb 16` |
| 性质 | 标签错误（继承自 E3） |
| 原始测量影响 | 无 |
| 此前结论影响 | 无；P6 的“H2 未定论、不合并、不否证主实验”结论与正确映射一致 |
| P7 处理 | P7 报告中引用 P6 该结论时写正确条件；不以 P6 原文标签作为证据 |

### E5 P5 最终报告“CUDA 12 条件”

| 项 | 内容 |
|---|---|
| 原文位置 | `reports/p5/P5_FINAL_REPORT.md:115`：“CUDA：12 条件比值 0.999–1.062”；`:324`：“CUDA 中性结果：12 条件 CI 全部跨 1”；`:403`：“PASS 12 条件 CI 跨 1” |
| 正确依据 | 主矩阵为 2 输入长度 × 3 并发 × 2 后端 = **12 个总条件**；其中 CPU 6 个、CUDA 6 个（见同报告 `:40`）。CUDA 只有 6 个条件，比值范围 0.999–1.062 也对应 CUDA 的 6 行 |
| 性质 | 计数错误（把总矩阵 12 误写为 CUDA 子集） |
| 原始测量影响 | 无；12 行主结果表完整且分后端列出 |
| 此前结论影响 | 无；“CUDA 全部 CI 跨 1、不能声明收益”仍成立，只是样本条件数为 6 |
| P7 处理 | 汇总写“主实验 12 条件（CPU 6、CUDA 6）；CUDA 6 条件 CI 均跨 1”；不修改 P5 原文 |

### E6 P5 消融图 Fig-P5-07 的 C2/C3、C6/C7 刻度标签错误

| 项 | 内容 |
|---|---|
| 原文位置 | `scripts/p5/plot_results.py:217-219`；产物 `results/p5/figures/Fig-P5-07.png/.svg` |
| 现象 | 脚本按 `(8,16,8,16,8,16,8,16)` 生成 `t/tb` 刻度，但实际单元为 C1 8/8、C2 8/8、C3 8/16、C4 8/16、C5 16/8、C6 16/8、C7 16/16、C8 16/16。结果 **C2 标成 8/16、C3 标成 8/8、C6 标成 16/16、C7 标成 16/8**，四格互换 |
| 正确依据 | `scripts/p5/run_ablation.py` 单元定义；`reports/p5/P5_C_ABLATION.md:15-24` 单元表；`ablation_metrics_rerun.csv` 每行 `threads/threads_batch` |
| 性质 | 图表标签错误。柱高来自正确 cell 数据，只有刻度文字错 |
| 原始测量影响 | 无；CSV 与 P5-C 表正确 |
| 此前结论影响 | 无；但该图不能直接用于论文，否则读者会把 C2/C3、C6/C7 的条件读反 |
| P7 处理 | P7 重新绘制修正版（Fig17）；旧图保留不删；新图刻度从 CSV 的 threads/threads_batch 读取，禁止硬编码；P7 图表索引中标注“替代 Fig-P5-07 的错误刻度” |

### E7 P5 分析阶段历史 rc=1 必须保留

| 项 | 内容 |
|---|---|
| 原文位置 | `results/p5/run_p5_manifest.json`：P5-C 阶段 `returncode=1`，耗时 4770.8 s |
| 历史原因 | 执行时分析器在 `sorted(by.items())` 处因 `pair_id` 同时存在 int 与 str 抛出 `TypeError`；测量阶段 16/16 单元已完成 |
| 正确依据 | `logs/p5_stage_ablation.log` 的异常栈；当前提交版 `scripts/p5/run_ablation.py` 已在读取与配对处统一 `int()`；详细复算见 `reports/p7/P7_B1_P5_ABLATION_RECONCILIATION.md` |
| 性质 | 历史执行失败记录，不是待修改的错误值 |
| 原始测量影响 | 无；80 个最终窗口数据完整，失败发生在后处理 |
| 此前结论影响 | 无；但不得把 P7 离线复算成功描述为“P5 历史执行成功” |
| P7 处理 | manifest 原文保持不变；P7 仅以只读方式加载批次 B CSV，在 `results/p7/reconciliation/` 生成独立复算产物 |

### E8 P6 “独立图”实际为 P5 图复制

| 项 | 内容 |
|---|---|
| 原文位置 | `results/p6/paper_assets/figure_index.csv` 的 `P6-Fig-P5-01..03`；文件位于 `results/p6/reproduction/derived/figures/` |
| 现象 | 三个 PNG/SVG 与 P5 的 Fig-P5-01/02/03 **字节相同、SHA256 相同**，只是复制到 P6 目录，不是独立复现图 |
| 正确依据 | `results/p5/figures/` 与 `results/p6/reproduction/derived/figures/` 的 SHA256 对比；P6 独立证据在 `results/p6/reproduction/derived/*.csv` 与 PM1–PM3 数据，而非这三张图 |
| 性质 | 命名与索引误导（称 P6 图，实为 P5 图副本） |
| 原始测量影响 | 无；P6 派生 CSV 是独立复算结果 |
| 此前结论影响 | 无；P6“未复现 +4.2%，PM1 中性”的结论来自派生数据，不依赖这三张图 |
| P7 处理 | 保留旧文件；P7 用 P6 派生 CSV 生成真正的 PM1–PM3 图；P7 索引明确标注“P5 原图”与“P6 独立重绘图”，禁止把复制图计为独立图 |

### E9 P2 图表未进入中央论文图表索引

| 项 | 内容 |
|---|---|
| 原文位置 | `results/p6/paper_assets/figure_index.csv`：无任何 `stage=P2` 行（0 条） |
| 现象 | 该索引含 P3/P4/P5/P6，共 47 行，但 P2 架构/roofline 图缺席；P2 自己的 `results/p2/figures/figure_manifest.csv` 只有 17 条最终图，而目录中有 34 张 PNG（17 张最终 + 17 张阶段图） |
| 正确依据 | P7-A 文件时间与 manifest 对照：最终 17 张 mtime 17:31；另 17 张为 14:30–16:04 的阶段产物，其中 roofline 经 P2-R 重绘；`P2-R` 报告记录 118 项测试与重绘 |
| 性质 | 索引缺口（不是数据错误） |
| 原始测量影响 | 无 |
| 此前结论影响 | 无；但论文选图若只查中央索引会漏掉 P2 架构证据 |
| P7 处理 | P7 新建 `reports/p7/figure_index.csv`，补入实际采用的 P2 图（架构/roofline/线程扩展），并在 B6 校验每条路径与源数据 |

### E10 P6 模型工件溯源表述与运行路径不一致

| 项 | 内容 |
|---|---|
| 原文位置 | `reports/p6/P6_FINAL_REPORT.md:209-213`、`reports/p6/P6_E_REPOSITORY_AND_LICENSES.md:43`；对照 `configs/p6/reproduction.json` 的 `models` 与 PM1–PM3 raw 的 server 参数 |
| 现象 | P6 报告写“ModelScope revision `980712f…`/`d033240…`、转换、一步量化”，但 P6 实际运行路径是 `models/Qwen3-1.7B/Qwen3-1.7B-Q4_K_M.gguf`（P2 预构建 GGUF，`results/p2/model/model_summary.json` 记录的 GGUF 仓库 revision 为 `6dbdb2e3…`）与 `models/Qwen3-0.6B/…`（`c9563381…`）；P6 并未使用 P3 的 `models/p3/…` 自量化工件 |
| 正确依据 | `configs/p6/reproduction.json:6-9`；PM1/PM2/PM3 raw JSON 中 `llama-server` 的 `-m` 路径；`results/p2/model/model_summary.json` |
| 性质 | 工件溯源表述错误（报告把源模型 revision 当成实际 GGUF 工件 revision）；不涉及测量值 |
| 原始测量影响 | 无；raw 文件、派生 CSV 与 Commit 记录不变 |
| 此前结论影响 | 无；Q4_K_M 工件族相同，PM1–PM3 结论仍只适用于该 GGUF 工件 |
| P7 处理 | 汇总表 P6 行使用实际 GGUF revision（`6dbdb2e…`/`c9563381…`），并在 limitations 注明报告原文的差异；论文引用必须写实际工件路径与 GGUF revision，不写“P6 重新量化” |
| P7-C-R 复核 | 已核对 `docs/data_sources.csv`、`results/p1/environment/model_sources.json`、`results/p2/model/model_summary.json`、`results/p3/model_sources/model_sources.json`、`configs/p5/experiment_config.json`、`configs/p6/reproduction.json` 与 P6 raw 的 `-m` 路径。P1/P2/P6 使用 lmstudio-community 预构建 GGUF（1.7B `6dbdb2e3…`、0.6B `c9563381…`）；P3/P5 使用官方源模型（1.7B `980712f…`、0.6B `d033240…`）本地转换并量化，P5 的 Q4_K_M 路径为 `models/p3/Qwen3-1.7B/gguf/`。两条链属于不同仓库与不同工件族，revision 不同本身不是错误；原 P6 报告的表述错误在于把源模型 revision 当成了实际运行的 GGUF revision。该差异不改变任何测量值，但说明 P5 与 P6 的模型工件生产者不同，不能把两者当作同一工件的重复测量。 |

## 3. 影响汇总

| 勘误 | 改原始测量？ | 改此前数值结论？ | 影响论文表述？ |
|---|---|---|---|
| E1 P2 78→118 | 否 | 否 | 是（测试规模） |
| E2 P6 5,442→5,626 | 否 | 否 | 是（注明时点） |
| E3 P5 H2/H3 标签 | 否 | 否 | 是（条件映射） |
| E4 P6 继承 H2 标签 | 否 | 否 | 是（条件映射） |
| E5 CUDA 12→6 | 否 | 否 | 是（条件计数） |
| E6 Fig-P5-07 刻度 | 否 | 否 | 是（必须重绘） |
| E7 manifest rc=1 | 否（保留） | 否 | 是（不得称历史成功） |
| E8 P6 图复制 | 否 | 否 | 是（不得称独立图） |
| E9 P2 索引缺口 | 否 | 否 | 是（补索引） |
| E10 P6 模型工件溯源 | 否 | 否 | 是（写实际 GGUF revision） |

结论：十项均不改变 P1–P6 的原始测量值或核心统计结论；其中 E3/E4/E5/E6
会改变读者对“哪个条件对应哪个结论”的理解，E10 会改变读者对 P6 工件
来源的理解，P7 的汇总、图表和主张审查必须使用修正后的映射。原始报告、
CSV、JSON、图表和失败日志一律保留。

## 4. 未发现问题的重点项

- P5-B 主实验：65 对 / 130 窗口 / 320 请求，320/320 有效，失败 0；
  与 CSV 行数、window_id/request_id 唯一性一致。
- P5-C 批次 B：80 行、16 单元、5 对、统一种子 4242；P5-C 报告表格
  与 CSV 及离线复算一致（详见 B1）。
- P6 P5 复现：PM1/PM2/PM3 的配对方向与样本数（3/1/1）在派生 CSV
  中一致；单配对不构造 CI 的限制已被报告披露。
- 负结果：Q3_K_M、Q5_K_M 的 0/5 方向、CUDA CI 跨 1、GQA 小模型的
  弱结果均保留。
- 许可证：未发现新增或删除许可证；仓库顶层许可证仍为待决事项。
