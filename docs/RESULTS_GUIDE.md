# 结果导读

本文件说明每一阶段的原始数据、派生分析、图、报告、复现脚本、关键结论
与适用范围。它不替代阶段报告；原始数据是唯一事实来源，派生表和论文
资产均由原始数据生成，不重新实验。

通用约定：

- CPU/CUDA、PP/Prefill、TG/Decode、上下文长度、并发数、量化类型和
  n 必须一起引用。
- P4 探索值与 P5 正式配对值分开引用，不互相替代或相乘。
- CI 跨 1 时只写“未检测到显著差异”或“方向性”，不写“无回退”。
- 所有负结果和未定论项保留。

## 1. P1：Windows 原生构建与部署

- 原始数据：`results/p1/benchmark/`、`inference/`、`environment/`、
  `build/`；构建日志 `logs/`。
- 派生汇总：`results/p1/summary/`（由 `scripts/p1/summarize_p1.py`）。
- 报告：`reports/p1/P1_FINAL_REPORT.md` 及 P1_D–P1_H 分阶段报告。
- 复现脚本：`scripts/p1/build_cpu.ps1`、`build_cuda.ps1`、
  `download_models.py`、`run_benchmark_smoke.py`、
  `run_inference_smoke.py`。
- 关键结论：CPU/CUDA 原生构建成功；Qwen3-1.7B/0.6B 可加载并生成；
  基线吞吐为后续阶段提供参考。
- 范围：只验证部署与冒烟，不提供优化结论；构建失败与 CUDA 下载
  竞态记录在 P1 报告第 11 节。

## 2. P2 与 P2-R：体系结构与性能建模

- 原始数据：`results/p2/reference/`、`cpu/`、`offload/`、`context/`、
  `microbench/`、`resource/`、`environment/`、`model/`。
- 派生分析：`results/p2/analysis/`、`theory/`、`review/`；
  由 `scripts/p2/analyze_results.py`、`performance_model.py` 生成。
- 图：`results/p2/figures/`（`scripts/p2/plot_results.py`）。
- 报告：`reports/p2/P2_FINAL_REPORT.md`、P2_R_CORRECTION_REPORT.md
  及各分阶段报告。
- 复现脚本：`scripts/p2/run_p2.py` 及 `run_*_experiment.py`；
  服务器/bench 调用封装在 `benchmark_runner.py`。
- 关键结论：线程扩展、P/E 核差异、offload 层窗口、上下文/KV 与
  资源监测为 P3–P5 提供背景；默认线程/亲和配置已接近最优。
- P2-R 修正：TG 深度语义、GGUF 存储元素与逻辑参数、Prefill 带宽、
  Roofline 坐标、跨批次波动和瓶颈归因均已修正；未重跑实验。
- 范围：建模与背景实验，不作为补丁收益证据；GPU 时钟爬坡与共享机
  负载限制适用于所有 CUDA 结论。

## 3. P3：权重量化与 KV Cache 量化

- 原始数据：
  - 量化模型与来源：`results/p3/quantization/`、`model_sources/`；
  - 权重：`results/p3/weight/`；
  - KV：`results/p3/kv/`；
  - 质量：`results/p3/quality/`；
  - 联合：`results/p3/joint/`；
  - 生成检查：`results/p3/generation/`；
  - 存储与理论：`results/p3/storage/`、`theory/`。
- 派生分析：`results/p3/analysis/`、`summary/`；
  由 `scripts/p3/analyze_results.py`、`build_aux_tables.py`、
  `build_theory_tables.py` 生成。
- 图：`results/p3/figures/`（`scripts/p3/plot_results.py`）。
- 报告：`reports/p3/P3_FINAL_REPORT.md` 及 P3_A–P3_H。
- 复现脚本：`scripts/p3/run_p3.py`、`prepare_models.py`、
  `quantize_models.py`、`run_weight_experiment.py`、
  `run_kv_experiment.py`、`run_quality_evaluation.py`、
  `run_joint_experiment.py`。
- 关键结论：
  1. 权重量化显著降低 Decode 权重流量；CUDA Decode d0 F16 49.45 →
     Q4_K_M 120.65 t/s（2.44×）。
  2. PP512 上 Q4_K_M 与 F16 不可区分，Prefill 受计算/调度限制。
  3. CPU Prefill 上量化 KV 无收益；PP2048 时 72–76 对 141.95 t/s。
  4. 质量在已测 PPL/生成条件下未发现异常，但只覆盖 c512 等条件。
- 范围：单机、单模型家族；GPU 轮间 CV 最高 59.4%，排序只作方向；
  无 kernel 级 profiler。

## 4. P4：并发 Decode 问题与源码优化

- 原始数据：`results/p4/e2/`（线程/亲和）、`e5/`（并发批次）、
  `e7/`（判据对照，含 `v1_nseq_tokens_*` 与
  `V1_PREDICATE_NOTE.json`）、`p4h/`（回归）、`source_audit/`。
- 图：`results/p4/figures/`（`scripts/p4/plot_results.py`）。
- 报告：`reports/p4/P4_FINAL_REPORT.md`、P4_0 源码审计、
  P4_A–P4_H 分阶段报告。
- 复现脚本：`scripts/p4/run_e2.py`、`run_e5.py`、`run_e7.py`、
  `run_p4h_regression.py`、`run_c1_ab.py`、`inspect_source.py`、
  `analyze_results.py`。
- 关键结论：问题不在静态线程配置，而在并发 decode 的线程池选择；
  首版判据 `n_seq_tokens > 1` 导致单流 Prefill 误路由（约 −10%），
  修正为 `n_tokens > n_seqs_unq`；E7 探索值 CPU np4 l512 +27.9%。
- 范围：E7 是探索性单批次对照，不能替代 P5 正式配对；v1 错误数据
  永久保留，不用于对外主张。

## 5. P5：正式性能、消融、泛化与质量

- 原始数据：
  - 主实验：`results/p5/main/`（窗口、请求、原始输出）；
  - 消融：`results/p5/ablation/`；
  - 泛化：`results/p5/generalization/`；
  - 质量：`results/p5/quality/`；
  - 稳定性：`results/p5/stability/`；
  - 正确性：`results/p5/correctness/`；
  - 回归：`results/p5/p5i/`。
- 派生分析：`results/p5/analysis/`、`summary/`；
  由 `scripts/p5/analyze_results.py` 生成；统计函数在
  `statistics.py`（bootstrap CI + Wilcoxon）。
- 图：`results/p5/figures/`（`scripts/p5/plot_results.py`）。
- 报告：`reports/p5/P5_FINAL_REPORT.md`、P5_0–P5_H。
- 复现脚本：`scripts/p5/run_p5.py`、`run_main_experiment.py`、
  `run_ablation.py`、`run_generalization.py`、`run_quality_regression.py`、
  `run_stability.py`、`server_runner.py`。
- 关键结论：
  - CPU l512 np4 +4.2%，CI [1.012, 1.074]，10/10；
  - CPU l512 np2 +5.7%，CI 下界 1.004；
  - CPU np1 0.992，CI 跨 1；
  - CUDA 6 个主条件 0.999–1.062，CI 全部跨 1。全部 12 个主条件包含 CPU 与 CUDA 各 6 个。
  - H2 np4 0.972 [0.791, 1.132]，未定论；
  - Q5_K_M −4.7%、Q3_K_M −7.4%，负结果保留；
  - 稳定性无失败，RSS 增长约 0.0033 MB/轮。
- 范围：正式收益低于 P4 探索的 +27.9%；不能把 P4 数字写入 P5
  结论。CPU 与 CUDA 分开陈述；低比特量化和泛化条件不显著或为负。

## 6. P6：复现与上游贡献准备

- 原始数据：`results/p6/p5_audit/`、`source_audit/`、`upstream/`、
  `upstream_patch/`、`reproduction/`（含 `build/` 日志，按 `.gitignore`
  例外归档）。
- 论文资产：`results/p6/paper_assets/`：
  - `architecture_results.csv` 22 行；
  - `weight_quantization_results.csv` 86 行；
  - `kv_quantization_results.csv` 60 行；
  - `joint_quantization_results.csv` 24 行；
  - `optimization_results.csv` 80 行（P4 32 + P5 48，stage 字段区分）；
  - `ablation_results.csv` 16 行；
  - `quality_results.csv` 36 行；
  - `stability_results.csv` 80 行（P5 4 + P3 76）；
  - `figure_index.csv` 47 行；
  - `limitations.md`。
- 生成脚本：`scripts/p6/export_paper_assets.py`（只读取现有文件，
  不重跑实验）；校验 `scripts/p6/check_sources.py`；测试
  `tests/p6/`。
- 复现脚本：`scripts/p6/reproduce.py`（分析复算）、
  `audit_p5_results.py`、`probe_shared_seq.cpp`、`build_*.ps1`。
- 报告：`reports/p6/P6_0`–`P6_H`。
- 关键结论：P5 计数与统计可复算；补丁在最新上游 CPU np4 为 1.0120，
  CI [0.9763, 1.0435]，2 正 1 负，属中性；原生测试 63/456/0。
- 范围：最新上游结果不能声称复现 P5 的 +4.2%；没有 push、fork、
  PR、issue 或远程发布。

## 7. 引用论文资产时的最低要求

1. 写清 stage、模型、后端、量化/KV、负载、n 和 CI（若为配对结果）。
2. 不把 P4 探索比值与 P5 正式比值合并成一个“总加速”。
3. 负结果必须与正结果同时出现，尤其 Q5_K_M/Q3_K_M 和 CUDA。
4. 图必须通过 `figure_index.csv` 追溯到源 CSV 和图注。
5. 任何外推都要注明环境限制与未测试条件。
