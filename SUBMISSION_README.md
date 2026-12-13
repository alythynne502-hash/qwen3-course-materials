# 课程提交说明

## 1. 项目名称

基于 CPU-GPU 异构架构的 Qwen3 大语言模型推理性能分析与优化

## 2. 学生信息

| 项目 | 内容 |
|---|---|
| 课程名称 | 计算机组成和体系结构 |
| 学生姓名 | 安玲玉 熊可昕 |
| 学号 | 2024141530124 2024141530097 |
| 完成日期 | 2026年12月 |

个人信息由 `scripts/p7/submission_config.py` 统一生成。班级与指导教师字段未提供，因此不显示、也不作为生成交付物的必要字段。

## 3. 交付性质

- 本目录是课程项目的**最终本地交付包**，用于归档与独立验收，已包含真实个人信息。
- 原课程说明要求通过 Git 仓库提交，并明确“不接收 zip / 邮件”。因此本 ZIP 不能替代正式课程平台/Git 提交流程。
- 未向任何课程平台上传，未 push，未创建远程 PR。
- 最终归档包命名为 `Qwen3_Course_Project_Final_Archive.zip`；上一阶段候选包 `Qwen3_Course_Project_Submission_Candidate.zip` 仅作历史备份保留。

## 4. 关键位置

| 内容 | 路径 |
|---|---|
| 正式报告 | `report/report.pdf`（独立副本 `report.pdf`） |
| 报告源文件 | `report/report.md`、`report/report.html`、`report/report.css`、`report/references.bib` |
| 答辩 PPTX | `slides/P7_defense.pptx`（独立副本 `P7_defense.pptx`） |
| 答辩 PDF | `slides/P7_defense.pdf`（独立副本 `P7_defense.pdf`） |
| 讲稿与问答 | `slides/P7_defense_script.md`、`P7_defense_script_5min.md`、`P7_defense_QA.md` |
| 自主源码补丁 | `source/patches/P6_final.patch` |
| 补丁说明 | `source/patches/P6_patch_summary.md` |
| P6 源码归档 | `releases/p6/p6-source-8f85082.zip` |
| 原始实验数据 | `results/p1/`–`results/p6/`（工作树 5,476 文件，111.80 MiB；包内 5,469 文件，7 个探针二进制按构建产物排除） |
| 派生数据 | `reports/p7/final_experiment_summary.csv` 等 |
| 复现说明 | `QUICK_START.md`、`REPRODUCIBILITY.md` |
| 验证与审计 | `reports/p7/`、`reports/p6/`、`results/p7/defense_demo/` |
| 第三方来源 | `THIRD_PARTY_NOTICES.md`、`docs/LICENSES.md` |

`01_Report/`–`08_Documentation/` 是按课程建议建立的导航入口；实际可复现工作树保留在根目录，以避免破坏脚本的相对路径依赖。

## 5. 代表性结果

| 结果 | 数值 | 归属 |
|---|---|---|
| P2 1.7B 全量 offload Prefill | 134.2 → 8058.4 t/s（约 60×） | 非配对 n=5 |
| P2 1.7B 全量 offload Decode | 18.3 → 150.9 t/s（约 8.3×） | 非配对 n=5 |
| Q4_K_M 体积 | 1223 MiB（较 F16 −68.5%） | P3 |
| Q4_K_M CPU Decode | 8.13 → 21.60 t/s | P3；PPL +11.35% |
| KV Q4/Q4 c4096 容量 | 448 → 126 MiB（−72%） | P3；PPL +30.9% |
| P5 CPU l512 np4 配对 | 1.0417，95% CI [1.0118, 1.0741]，10/10 正，p=0.001953 | P5 候选判据 |
| P6 PM1 | 1.0120，95% CI [0.9763, 1.0435]，n=3 | P6 最终补丁，CI 跨 1 |
| P6 原生测试 | 63 用例 / 456 断言 / 0 失败 | 语义正确性 |

P5 与 P6 基线、构建与 GGUF 工件不同，禁止合并统计；不得把 P5 收益归给 P6。

## 6. 推荐验收顺序

```text
1. 本文件
2. report/report.pdf
3. slides/P7_defense.pptx
4. source/patches/P6_patch_summary.md
5. QUICK_START.md Level 1
6. QUICK_START.md Level 2（原生测试）
7. results/p5/ 与 results/p6/ 对应原始数据
8. THIRD_PARTY_NOTICES.md 与 08_Documentation/
```

Level 1 不需要 GPU 或模型权重：

```powershell
python scripts\p7\verify_submission.py
python scripts\p7\recompute_p5_ablation.py
```

## 7. 已知限制

- 单台笔记本、单一 CPU/GPU 平台。
- P6 可统计复现仅 3 对（PM1）；PM2/PM3 为单配对，无 CI。
- 线程调度机制缺少硬件性能计数器证据。
- RSS 每轮约 +280 MB 的增长未定位。
- 全仓单次 `pytest` 存在历史收集冲突，需按阶段执行。
- 模型权重不随包分发；Level 3 需要自行准备模型。
- 上游 PR 未创建、未合并。
- 班级与指导教师信息未提供，封面不显示；个人姓名、学号与课程名称已填写。

## 8. 上游贡献真实状态

```text
本地补丁：已完成（8f85082d2）
贡献材料：已准备
远程 PR：未创建
上游合并：未完成
合并加分：当前不可申报
```

详见 `07_Contribution/CONTRIBUTION_STATUS.md` 与 `reports/p6/P6_I_FINAL_REPORT.md`。
