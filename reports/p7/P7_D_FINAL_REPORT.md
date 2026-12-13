# P7-D 答辩材料制作与验证最终报告

生成时间：2026-12-13  
执行范围：P7-D1 至 P7-D7  
状态：`P7_D_STATUS = COMPLETE_WITH_OPEN_ITEMS`

## 1. 结论

P7-D 的七项任务均已实际执行并产出文件：

- 已将课程答辩要求转化为可核查的设计约束；
- 已生成 20 页可编辑 PPTX（12 主讲 + 8 备用）及 PDF；
- 已生成 12 张答辩图与 18 条来源映射；
- 已生成 10 分钟讲稿、DOCX、5 分钟版与提词卡，20/20 页含演讲者备注；
- 已生成 70 问参考答案、DOCX 与 15 问速查页；
- 已真实运行环境检查、CPU/CUDA 冒烟推理、谓词演示、数据溯源、原生测试与补丁范围检查，日志留存；
- 已完成 41 项自动审计（41/41 PASS）、20 页逐页目视检查与主张一致性审计。

开放项均为研究限制、提交前人工填写或远程状态，不影响本轮材料完整性。

## 2. 交付物清单

### 2.1 设计与图表

| 文件 | 说明 |
|---|---|
| `reports/p7/P7_D1_DEFENSE_REQUIREMENTS.md` | 课程要求、评分权重、设计选择与证据边界 |
| `slides/P7_defense_outline.md` | 12 主讲页 + 8 备用页大纲 |
| `slides/P7_defense_storyline.md` | 五幕叙事线 |
| `slides/figures/DFig01–DFig12` | 12 张 PNG + 12 张 SVG |
| `slides/defense_figure_mapping.csv` | 18 条图表来源映射 |
| `scripts/p7/generate_defense_figures.py` | 图表生成脚本（读取真实 CSV） |

### 2.2 PPT 与 PDF

| 文件 | 规格 |
|---|---|
| `slides/P7_defense.pptx` | 20 页，16:9，3.64 MB，可编辑，含备注 |
| `slides/P7_defense.pdf` | 20 页，960×540 pt，2.00 MB |
| `slides/preview/slide_01–20.png` | 1600×900 逐页预览 |
| `slides/contact_sheet.png` | 20 页联系表 |
| `scripts/p7/build_defense_ppt.py` | PPTX 生成脚本 |

### 2.3 讲稿与问答

| 文件 | 内容 |
|---|---|
| `slides/P7_defense_script.md` | 10 分钟逐页讲稿，含时间分配与备用页提示 |
| `slides/P7_defense_script.docx` | 4 页 Word 版 |
| `slides/P7_defense_script_5min.md` | 5 分钟精简版，8 个关键页 |
| `slides/P7_defense_cue_cards.md` | 12 页提词卡 + 备用页速查 + 三条边界 |
| `slides/P7_defense_QA.md` | 70 问参考答案 |
| `slides/P7_defense_QA.docx` | 11 页 Word 版 |
| `slides/P7_defense_QA_quick_reference.md` | 15 问 + 六个数字 + 禁止表述 |
| `scripts/p7/build_defense_docs.py` | MD→DOCX 生成脚本 |

### 2.4 演示与日志

| 文件 | 说明 |
|---|---|
| `scripts/p7/run_defense_demo.ps1` | 演示编排，不终止已有进程 |
| `scripts/p7/demo_ubatch_predicate.py` | 5 个构造 ubatch 用例 |
| `scripts/p7/demo_experiment_evidence.py` | 11 项 CSV 断言 |
| `results/p7/defense_demo/20261213_final/` | 最终真实日志（7 个文件 + summary） |
| `reports/p7/P7_D6_DEMO_VALIDATION.md` | 演示验证报告 |

### 2.5 审计

| 文件 | 结果 |
|---|---|
| `scripts/p7/audit_defense_materials.py` | 自动审计脚本 |
| `reports/p7/defense_data_verification.csv` | 41/41 PASS |
| `reports/p7/P7_D_PPT_LAYOUT_AUDIT.md` | 版面 PASS |
| `reports/p7/P7_D_CLAIMS_AUDIT.md` | 主张一致性 PASS |
| `reports/p7/P7_D_GRADING_EVIDENCE.md` | 35/30/25/10/+10 对照 |
| 本文件 | P7-D 最终报告 |

## 3. D1–D7 执行摘要

| 阶段 | 结果 | 关键证据 |
|---|---|---|
| D1 要求核查与内容设计 | 完成 | 课程第 68–70 页要求、10 分钟/12+8 页设计、证据边界 |
| D2 PPT 制作 | 完成 | PPTX + PDF 各 20 页，PowerPoint COM 导出 |
| D3 答辩图表 | 完成 | 12 张双格式图；18 条映射；所有路径存在 |
| D4 逐页讲稿 | 完成 | MD/DOCX/5 分钟/提词卡；备注 20/20 |
| D5 问题与答案 | 完成 | 70 问、15 问速查、DOCX |
| D6 演示与验证 | 完成 | 7 环节全部退出码 0；日志真实 |
| D7 综合审计 | 完成 | 41 项自动检查、20 页目视、主张审计 |

## 4. 审计结果

### 4.1 自动检查

| 类别 | 通过 |
|---|---|
| PPT 页数、比例、备注、边界、字体、占位 | 6/6 |
| PDF 页数、尺寸、标题检索、正文占位 | 4/4 |
| 图表映射字段、路径、页码、条目 | 4/4 |
| 问答数量 | 1/1（70 ≥ 50） |
| 数据核对（P2/P3/P5/P6/提交） | 17/17 |
| 演示日志（原生测试/补丁范围） | 2/2 |
| 主张边界与禁止表述 | 6/6 |
| 视觉联系表 | 1/1 |
| **合计** | **41/41 PASS** |

### 4.2 演示结果

| 环节 | 结果 |
|---|---|
| CPU 冒烟推理 | 退出码 0，62.9 tokens/s（8 Token，不进入结论） |
| CUDA 冒烟推理 | 退出码 0，101.6 tokens/s（同上） |
| 谓词演示 | 5 用例 0 失败；共享行 P5 false、P6 true |
| 数据溯源 | 11 项 PASS |
| P6 原生测试 | 63 用例 / 456 断言 / 0 失败 |
| 补丁范围 | 5 文件，+136/−6 |

### 4.3 目视检查

20 张 1600×900 预览逐页查看，并检查联系表。未发现文字截断、图片拉伸、元素重叠或页面越界。已知取舍：第 9 页决策表字号偏小、B3 表格 8.5 pt、B6/B7 复用图内英文较小、DFig10 底部留白。

## 5. 禁止事项合规核查

| # | 禁止项 | 执行情况 |
|---:|---|---|
| 1 | 修改 llama.cpp 核心生产源码 | 未修改；仅读取与运行已构建二进制 |
| 2 | 修改 P5 候选或 P6 最终补丁 | 未修改；`git status` 未记录改动 |
| 3 | 修改 P1–P6 原始 CSV/JSON/日志/测量 | 未修改；`git status -- results/p1..p6` 为 0 条 |
| 4 | 删除失败记录或负向结果 | 未删除；Q5/Q3/KV 负向结果保留在 B6 与报告 |
| 5 | 将 P5 的 4.17% 归给 P6 | 未归给；PPT/问答/报告三处均写明属于 P5 |
| 6 | 编造数据、截图、测试或合并状态 | 未编造；日志与 PDF 均来自实际运行 |
| 7 | 重跑 P5/P6 大规模正式实验 | 未重跑；仅 8 Token 冒烟与已构建测试 |
| 8 | Git push / rebase / force push | 未执行 |
| 9 | 远程 Fork/PR/Issue/Release | 未创建、未验证 |
| 10 | 擅自增加许可证 | 未新增 |
| 11 | 提交当前全部未跟踪文件 | 未提交任何文件 |
| 12 | 修改既有诊断工作树 | 未修改 `llama-p5-diag` 等 |
| 13 | 自动进入 P7-E | 未进入 |

其他约束：未复制教师课程 PDF 到公开仓库；未 checkout/reset/rebase 覆盖工作区；未新增 hash/冻结合同/额外基线/复杂门禁；未把历史测试通过写成本轮重新执行通过（本轮实际运行了原生测试并单独记录）；构造谓词样例已明确标注，不是端到端 trace；演示脚本只启动并等待自身进程，不终止已有服务。

## 6. 开放项

1. 封面课程名称、姓名、学号、班级、指导教师 5 处占位符待人工填写。
2. P6 仍为本地提交，未 push、未创建 PR、未合并；不申报 +10%。
3. P6 独立复现 PM1 仅 3 对且工件不同，CI 跨 1；不能确认 P5 同量级收益。
4. PM2/PM3 各 1 对，无置信区间。
5. RSS 每轮约 +280 MB 的增长未定位。
6. H2（量化与线程池交互）仍无法判定。
7. 全仓 `pytest tests` 存在同名测试收集冲突，只能分阶段运行。
8. 本轮未重新编译 llama.cpp；演示使用已构建二进制。
9. 第 9 页决策表、B3 表格与 B6/B7 复用图字号偏小，投影时需配合口头解释。
10. B8 上游状态具有时点性；若后续发生远程操作需更新。

## 7. 最终状态

```text
P7_D_STATUS = COMPLETE_WITH_OPEN_ITEMS
P7_E_STATUS = NOT_STARTED
P7_E_AUTHORIZATION = WAITING_FOR_USER
```

P7-D 到此停止。按任务书要求，不自动进入 P7-E；等待用户明确授权后再继续。
