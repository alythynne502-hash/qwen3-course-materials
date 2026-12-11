# P6-F 课程交付物报告

- 阶段：P6-F
- 日期：2026-12-11
- 范围：课程文档、论文资产、评分证据与提交清单
- 状态：`P6_F_COMPLETE`（仅表示本地材料完成，不代表 P6 最终状态或已发布）

## 1. 交付物

| 交付物 | 路径 | 内容 |
|---|---|---|
| 开发日志 | `docs/DEVELOPMENT_LOG.md` | P0–P6 时间线、真实失败、P4 v1 判据错误、P5 正式收益低于 P4 探索、H2 未定论、泛化负结果、环境限制 |
| 讨论记录 | `docs/DISCUSSIONS.md` | 10 个指定主题，仅用实际材料，无虚构他人意见 |
| 结果导读 | `docs/RESULTS_GUIDE.md` | 每阶段原始/派生/图/报告/脚本/结论/范围 |
| 评分证据 | `docs/COURSE_GRADING_EVIDENCE.md` | 35/30/25/10/+10 五行表，状态如实，不填预计得分 |
| 提交清单 | `docs/SUBMISSION_CHECKLIST.md` | 仓库、Commit、PR、README、脚本、测试、数据、来源、版本、许可、日志、PDF/PPT、Review/合并状态 |
| 论文资产 | `results/p6/paper_assets/` | 9 个 CSV + `limitations.md` + 图索引 |
| 资产导出 | `scripts/p6/export_paper_assets.py` | 只读取现有文件，不重跑实验 |
| 来源检查 | `scripts/p6/check_sources.py` | 字段、ID、类型、许可、上游/版本、本地文件存在性 |
| 测试 | `tests/p6/test_source_inventory.py`、`test_paper_assets.py` | 12 项通过 |

## 2. 论文资产计数

| 文件 | 行数 | 说明 |
|---|---:|---|
| `architecture_results.csv` | 22 | P2 架构/后端参考 |
| `weight_quantization_results.csv` | 86 | P3 权重条件 |
| `kv_quantization_results.csv` | 60 | P3 KV 条件（含 workload，ID 唯一） |
| `joint_quantization_results.csv` | 24 | P3 联合条件，含 4 个 t00–t11 质量指标 |
| `optimization_results.csv` | 80 | P4 32 + P5 48，`stage` 区分 |
| `ablation_results.csv` | 16 | P5 消融 |
| `quality_results.csv` | 36 | P3 F1/F2 + P5 E1–E5 |
| `stability_results.csv` | 80 | P5 4 + P3 76 |
| `figure_index.csv` | 47 | P3 17、P4 11、P5 16、P6 3；含源路径、图注、字节、SHA256 |

字段统一为 19 列：`asset_id, stage, experiment, condition_id, model,
backend, quantization, kv_variant, workload, metric, value, unit, n,
reference_group, optimized_group, statistic, source_file, evidence_limit,
notes`。每个 `source_file` 和图片路径均已验证存在；`asset_id` 唯一；
SHA256 为 64 位十六进制。

## 3. 必须保留的真实记录

- P4 首版判据 `n_seq_tokens > 1` 导致单流 Prefill 误路由（约 −10%），
  v1 数据与 `V1_PREDICATE_NOTE.json` 保留，未覆盖。
- P4 探索 +27.9% 与 P5 正式 +4.2% 明确分列，不合并、不相乘。
- P5 H2 np4 0.972 [0.791, 1.132] 未定论。
- Q5_K_M −4.7%、Q3_K_M −7.4%、CUDA CI 全部跨 1、0.6B 泛化不显著。
- P6-D 最新上游 PM1 1.0120 [0.9763, 1.0435]，不能声称复现 +4.2%。
- 环境限制：单机 Windows、共享 GPU 时钟爬坡、无 kernel 级 profiler、
  质量覆盖有限。

## 4. 验证

```text
python scripts/p6/export_paper_assets.py
python scripts/p6/check_sources.py
python -m pytest tests/p6 -q
python -m compileall -q scripts/p6 tests/p6
```

实际结果：

- 导出成功，计数与上表一致。
- 来源检查：0 错误、0 警告。
- 测试：12 passed。
- 编译检查：`COMPILE_OK`。
- 生成器幂等：重复运行覆盖同名 CSV，不追加、不改变行数。

## 5. 未完成与边界

- 项目报告 PDF、答辩 PPT 属 P7，未生成，清单中标“待完成”。
- 顶层许可证待用户确认；未擅自添加。
- 上游 issue/PR/Review/合并均不存在；未伪造链接或意见。
- 未 push、未创建远程 fork、未发布。
- P6-F 完成不等于整个 P6 完成；最终状态在 P6-H 统一判定。
