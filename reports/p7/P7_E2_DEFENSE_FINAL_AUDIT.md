# P7-E2 答辩材料最终审计

生成日期：2026-12-13

## 1. 审计对象

| 项目 | 路径 |
|---|---|
| PPTX | `slides/P7_defense.pptx` |
| PPTX→PDF | `slides/P7_defense.pdf` |
| 预览图 | `slides/preview/slide_01.png` … `slide_20.png` |
| 联系表 | `slides/contact_sheet.png` |
| 图表映射 | `slides/defense_figure_mapping.csv` |
| 讲稿 | `slides/P7_defense_script.md` / `.docx` |
| 5 分钟讲稿 | `slides/P7_defense_script_5min.md` |
| 问答 | `slides/P7_defense_QA.md` / `.docx` |
| 速查 | `slides/P7_defense_QA_quick_reference.md` |
| 自动审计 | `reports/p7/defense_data_verification.csv` |

## 2. 文件与结构

| 项目 | 结果 |
|---|---|
| PPTX 大小 | 3,379,635 B |
| PDF 大小 | 1,838,820 B |
| PDF 页数 | 20 |
| 画面比例 | 16:9（1.7777） |
| 主讲页 | 1–12 |
| 备用页 | 13–20（B1–B8） |
| 演讲者备注 | 20/20 |
| 字体 | Microsoft YaHei、Consolas，均随 Office 渲染 |
| 越界形状 | 0 |
| 正文占位符 | 第 2–20 页无 `【待填写】`；仅封面保留个人信息占位 |

PPTX→PDF 由本机 PowerPoint COM 导出；20 页 PNG 由 PDF 以 130 dpi 渲染；联系表为 4×5 网格。

## 3. 自动审计

`python scripts/p7/audit_defense_materials.py`：

```text
checks: 41  failures: 0
fonts: ['Consolas', 'Microsoft YaHei']
QA questions: 70
mapping rows: 18
P5 ratio 1.0417468; P6 PM1 1.0119662
```

逐项结果见 `reports/p7/defense_data_verification.csv`，覆盖：

- PPT 结构、比例、备注、边界、字体；
- 封面占位符范围；
- PDF 页数、960×540 pt 页面、20 页标题可检索；
- 18 条图表映射的字段、路径、页码与数量；
- 70 个有效问答；
- P5/P6 关键数值、Q4_K_M 体积与 PPL、KV 容量与 PPL、P2 吞吐、原生测试与补丁规模；
- 主张边界：P5≠P6 归属、P5/P6 不合并、PM1 CI 跨 1、“不显著≠无效”、上游未合并；
- 禁止性表述未出现。

## 4. 修正页逐页检视

对 E-F01 至 E-F08 涉及页面进行了 130 dpi 渲染与目视检查：

| 页 | 修改 | 结果 |
|---:|---|---|
| 1 | 封面班级 `52班`，其余字段占位 | 信息不完整但未编造 |
| 3 | 环境表扩为 9 行，新增 P2/P4/P5/P6 源码版本 | 表格无重叠，请求路径框位置正常 |
| 4 | Prefill/Decode 表与 Roofline 要点放大 | 14 pt，投影可读 |
| 6 | 负向比值改标为 P5 泛化比值并加注 | 与量化曲线不再混读 |
| 7 | KV 表新增 `CPU Dec` 列与三条吞吐数据 | 数据与 P3 一致，结论保持“容量≠吞吐” |
| 8 | 影响表述分层，增加四层边界 | 红线与正文不重叠 |
| 9 | 原生三谓词卡片 + 共享 Token 反例 | 字号大，反例完整，无孤立标点 |
| 10 | P5 主结果与归属边界 | 数字和 CI 完整 |
| 11 | P6 正确性与性能边界 | 63/456/0、PM1 CI 跨 1 清晰 |
| 12 | 最终结论统一为 E-F06 口径 | 结论句完整落在页面内 |
| 13 / B1 | 11 行环境表，新增四版本源码 | 表格与脚注均在页面内 |
| 14 / B2 | 线程与带宽图放大 | 图例、坐标轴可读 |
| 17 / B5 | 五文件补丁范围 | 表格字号 11/11.5，无截断 |
| 19 / B7 | 复现、测试、数值一致性 | PM2/PM3 单配对说明完整 |

`slides/defense_figure_mapping.csv` 中 DFig10 已标为 `NA`，说明第 9 页改为原生代码卡片，图片仍保留在 `slides/figures/` 作为备用资产。映射总数仍为 18，所有 `source_path` 存在。

## 5. 讲稿与问答同步

| 材料 | 修改点 |
|---|---|
| `P7_defense_script.md` | 开场结论、补丁边界、数值一致性口径 |
| `P7_defense_script_5min.md` | 开场结论、补丁边界 |
| `P7_defense_script.docx` | 由 Markdown 重新生成 |
| `P7_defense_QA.md` | 一句话结论、Q5/Q3 负向结果、数值一致性、证伪条件、速查第 15 行 |
| `P7_defense_QA.docx` | 由 Markdown 重新生成 |
| `P7_defense_QA_quick_reference.md` | 一句话结论 |

四份材料均避免把 P5 收益归给 P6，避免宣称硬件计数器因果，避免无条件数值一致。

## 6. 结论

20 页答辩材料已完成最终修正并通过 41/41 自动检查。主讲页可读性、图表与结论一致性、讲稿与问答口径均已同步。唯一未完成项是封面个人信息，需用户提供后重新生成。
