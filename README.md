# 基于 CPU-GPU 异构架构的 Qwen3 大语言模型推理性能分析与优化

课程设计项目 P7 最终交付。项目在单台 Windows 笔记本上测量 Qwen3-0.6B/1.7B 的 CPU/GPU 推理性能，评估权重量化与 KV Cache 量化，并自主修复 llama.cpp 中 ubatch 线程池选择的一个语义问题。

## 1. 项目简介

- 模型：Qwen3-0.6B、Qwen3-1.7B，GGUF Q4_K_M（另有 F16/Q8_0/Q6_K/Q5_K_M/Q3_K_M/Q2_K 量化档位）。
- 框架：llama.cpp b12855 及后续课程分支；Windows 原生 CPU/CUDA 构建。
- 平台：Intel i7-13620H（6P+4E / 16 线程）、RTX 4060 Laptop 8 GiB、15.65 GiB RAM、CUDA 13.2。
- 交付：64 页正式报告、20 页答辩 PPT、P1–P6 原始数据、实验脚本、P6 源码补丁与验证记录。

## 2. 研究目标

1. 解释 Prefill 与 Decode 在 CPU-GPU 异构平台上的不同瓶颈。
2. 量化权重量化与 KV Cache 量化在体积、吞吐和质量之间的权衡。
3. 审计并发 Decode 的线程池选择逻辑，完成最小源码修复。
4. 用配对实验和独立复现区分“语义正确”与“性能收益”。

## 3. 四个研究问题

| 编号 | 问题 | 主要证据 |
|---|---|---|
| RQ1 | CPU/GPU、线程数、offload 与上下文如何影响吞吐？ | P2 架构测量 |
| RQ2 | 权重量化与 KV 量化如何权衡体积、吞吐与质量？ | P3 七档权重与四组 KV |
| RQ3 | 多序列纯 Decode 是否被错误分配到 Batch 线程池？ | P4 源码审计、P5/P6 谓词 |
| RQ4 | 修复是否带来可测性能收益，边界在哪里？ | P5 配对主实验、P6 独立复现 |

## 4. 三层研究框架

```text
架构性能分析（RQ1）
        ↓
配置层优化：权重 / KV 量化（RQ2）
        ↓
源码级修复：ubatch 线程池谓词（RQ3–RQ4）
```

## 5. 主要贡献

- 建立 Qwen3 在单机 CPU-GPU 平台上的 Prefill/Decode、线程、offload 与上下文性能画像。
- 系统报告七档权重量化与四组 KV Cache 的体积、吞吐和 PPL，并保留所有负向结果。
- 发现原始谓词 `n_tokens > 1` 会把“每个序列一个 token”的多序列 Decode 送入 Batch 池。
- 提交 P6 本地补丁 `8f85082d2`：新增 `n_seq_tokens_total = Σ n_seq_id[i]`，改用 `n_seq_tokens_total > n_seqs_unq`；5 文件，+136/−6。
- 原生测试 63 用例 / 456 断言 / 0 失败；P5 候选判据在特定 CPU 多并发条件下取得可测收益，P6 最终补丁的性能收益仍待进一步验证。

## 6. 目录说明

| 路径 | 内容 |
|---|---|
| `report/` | 正式报告 Markdown、CSS、HTML、PDF 与 27 组图件 |
| `slides/` | 20 页答辩 PPTX/PDF、讲稿、70 问答、预览图 |
| `reports/p1`–`reports/p6` | 分阶段报告与测试记录 |
| `reports/p7` | P7 资产、数据核对、打包与最终报告 |
| `results/p1`–`results/p6` | 原始与派生实验数据（5,476 文件，111.80 MiB） |
| `results/p7` | 演示日志与离线复算 CSV |
| `scripts/p1`–`scripts/p7` | 实验、分析、绘图、构建、审计脚本 |
| `experiments/` | P1/P3 固定提示词集 |
| `configs/` | 实验配置 |
| `tests/` | 分阶段测试 |
| `docs/` | 来源、许可证、环境、构建与复现文档 |
| `source/patches/` | P5 候选版本差异与 P6 最终补丁 |
| `releases/p6/` | P6 源码归档 |

提交包中对应路径为 `01_Report/`、`02_Defense/`、`03_Source_Code/`、`04_Experiment_Data/`、`05_Figures/`、`06_Validation/`、`07_Contribution/`、`08_Documentation/`。

## 7. 正式报告

- `report/report.pdf`（64 页：封面 1 + 目录 2 + 正文 61）
- 源文件：`report/report.md`
- 预览：`report/report.html`
- 元数据：`reports/p7/report_build_meta.json`
- 审计：`reports/p7/pdf_layout_checks.csv`（16/16）、`reports/p7/report_data_verification.csv`（25/25）

## 8. 答辩材料

- `slides/P7_defense.pptx`（20 页：12 主讲 + 8 备用）
- `slides/P7_defense.pdf`
- 10 分钟讲稿：`slides/P7_defense_script.md`
- 5 分钟讲稿：`slides/P7_defense_script_5min.md`
- 70 问：`slides/P7_defense_QA.md`
- 15 问速查：`slides/P7_defense_QA_quick_reference.md`
- 审计：`reports/p7/defense_data_verification.csv`（41/41）

## 9. 源码与补丁

- P6 最终补丁：`source/patches/P6_final.patch`
- 补丁说明：`source/patches/P6_patch_summary.md`
- 提交信息：`source/patches/P6_commit_info.txt`
- P5 候选源码差异：`source/patches/P5_candidate_8326f614d_from_9a278b02b.patch`
- P6 源码归档：`releases/p6/p6-source-8f85082.zip`

版本关系：

```text
9a278b02b（b12855，P2 等早期实验）
   └── 8326f614d（P4/P5 候选判据）
51b2562cd（P6 基线）
   └── 8f85082d2（P6 最终补丁）
```

`8326f614d` 不是 `8f85082d2` 的祖先，P6 不是直接建立在 P5 分支上。

## 10. 实验数据

- 原始数据入口：`results/p1/`–`results/p6/`
- 统一摘要：`reports/p7/final_experiment_summary.csv`（402 行 × 25 字段）
- 主张证据：`reports/p7/paper_claims_evidence.csv`（15 条 × 11 字段）
- 图表索引：`reports/p7/figure_index.csv`、`reports/p7/report_figure_mapping.csv`
- 数据说明：`docs/DATA_SOURCES.md`、`docs/LICENSES.md`

原始数据保持原内容和相对目录结构；失败与负向实验未删除。

## 11. 复现文档

- 快速入口：`QUICK_START.md`
- 完整指南：`REPRODUCIBILITY.md`
- 历史分阶段指南：`docs/REPRODUCIBILITY.md`
- 轻量验收：`python scripts/p7/verify_submission.py`

## 12. 关键结果

| 结果 | 数值 | 边界 |
|---|---|---|
| P2 全量 offload，1.7B Prefill | 134.2 → 8058.4 t/s（约 60×） | 非配对 n=5，不同后端不是同一算子路径 |
| P2 全量 offload，1.7B Decode | 18.3 → 150.9 t/s（约 8.3×） | 非配对 n=5 |
| Q4_K_M 体积 / CPU Decode | 1223 MiB（−68.5%）/ 8.13 → 21.60 t/s | PPL 14.81 → 16.49（+11.35%） |
| KV Q4/Q4 容量 c4096 | 448 → 126 MiB（−72%） | PPL +30.9%，不能声称无损 |
| P5 主条件配对 | 比值 1.0417，95% CI [1.0118, 1.0741]，10/10 正，p=0.001953 | 属于 P5 候选判据 |
| P6 PM1 | 比值 1.0120，95% CI [0.9763, 1.0435]，n=3 | CI 跨 1，未确认稳定收益 |
| P6 原生测试 | 63 用例 / 456 断言 / 0 失败 | 语义正确性，不等于性能收益 |

P5 与 P6 使用不同基线与 GGUF 工件，禁止合并统计。

## 13. 研究局限

- 单台笔记本、单一 CPU/GPU 平台，绝对吞吐不可直接外推。
- P6 可统计复现仅 3 对（PM1），PM2/PM3 为单配对，不能构造 CI。
- 线程调度机制缺少硬件性能计数器证据。
- RSS 每轮约 +280 MB 的增长未定位。
- 上游合并未完成。
- 个人信息字段仍需用户填写。

## 14. 第三方来源与许可

- llama.cpp：MIT，保留上游 `LICENSE` 与版权声明。
- Qwen3-0.6B / 1.7B：Apache-2.0。
- WikiText-2：CC BY-SA 3.0，保留署名与相同方式共享。
- Python 分析栈：各自第三方许可。

完整说明见 `THIRD_PARTY_NOTICES.md`。资料仓库没有顶层 LICENSE，本次为课程本地交付，未擅自选择项目许可证。

## 15. 上游贡献真实状态

```text
本地补丁：已完成（8f85082d2）
贡献材料：已准备
远程 PR：未创建
上游合并：未完成
```

不得把本地提交描述为已合并。未执行 push、fork、PR、Review 或 Release。
