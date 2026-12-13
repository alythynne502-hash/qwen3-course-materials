# P7-E4 复现文档报告

生成日期：2026-12-13

## 1. 交付物

| 文件 | 作用 |
|---|---|
| `README.md` | 教师快速阅读的项目总览，覆盖 15 项要求 |
| `QUICK_START.md` | 三级复现路径：离线复核、源码正确性、实际性能 |
| `REPRODUCIBILITY.md` | A–K 完整复现指南 |
| `THIRD_PARTY_NOTICES.md` | 第三方来源、版本与许可 |
| `scripts/p7/verify_submission.py` | 29 项轻量验收 |
| `reports/p7/P7_E4_REPRODUCIBILITY_REPORT.md` | 本报告 |

## 2. README 覆盖检查

| 要求 | 位置 |
|---|---|
| 项目简介 | §1 |
| 研究目标 | §2 |
| RQ1–RQ4 | §3 表 |
| 三层研究框架 | §4 |
| 主要贡献 | §5 |
| 项目目录说明 | §6 表 |
| 正式报告入口 | §7 |
| 答辩材料入口 | §8 |
| 源码及补丁入口 | §9 |
| 实验数据入口 | §10 |
| 复现文档入口 | §11 |
| 关键结果 | §12 表 |
| 研究局限 | §13 |
| 第三方来源 | §14 |
| 上游贡献真实状态 | §15 |

README 同时给出资料仓库路径与提交包 `01_Report`–`08_Documentation` 的对应关系，便于两种目录布局使用。

## 3. 复现指南覆盖检查

| 章节 | 内容 | 状态 |
|---|---|---|
| A | 实验平台、历史版本、必须一致的条件、性能差异来源 | 完成 |
| B | Python、MSVC、CUDA、CMake 依赖 | 完成 |
| C | 两条模型/GGUF 工件链、revision、放置路径、量化命令 | 完成 |
| D | CPU configure/build/产物/冒烟 | 完成 |
| E | CUDA 构建、设备检查、冒烟、显存注意 | 完成 |
| F | P2 架构实验输入/命令/输出/分析/限制 | 完成 |
| G | P3 量化、体积、吞吐、PPL、分析、单次测量限制 | 完成 |
| H | P4/P5 源码恢复、服务、并发、配对实验、统计定义、P5-C 失败说明 | 完成 |
| I | P6 基线、补丁、CPU/CUDA 构建、原生测试、反例、PM1–PM3 | 完成 |
| J | P5-C 80 行复算、402 行摘要、统计、27 图、报告、PPT、审计 | 完成 |
| K | 每环节输入/命令/工作目录/输出/成功判断/限制 | 完成 |

所有路径均为相对路径。面向教师的四份文档均不含 `D:\` 或 `D:/` 绝对路径。

## 4. 快速路径验证

### Level 1 离线复核

实际执行：

```text
python scripts/p7/recompute_p5_ablation.py
→ rows=80 cells=16 tests=20 point_mismatches=0

python scripts/p7/build_experiment_summary.py
→ rows=402
→ by_phase={"P1": 6, "P2": 101, "P3": 119, "P4": 32, "P5": 135, "P6": 9}
```

图表重生成后 `report/figures/` 仍为 27 SVG + 27 PNG。

### Level 2 源码正确性

- P6 补丁在临时基线目录 `git apply --check` 通过；
- 五文件与 Commit `8f85082d2` 内容一致（忽略 CRLF）；
- 原生测试命令与预期 63/456/0 已写入 `QUICK_START.md`；
- 共享 Token 反例入口为 `scripts/p7/demo_ubatch_predicate.py`。

### Level 3 实际性能

- CPU/CUDA 构建、设备检查、单请求冒烟、P6 PM3 入口均已给出；
- 明确不承诺不同电脑得到完全相同的吞吐量；
- 大规模 P1–P6 全量重跑标记为可选，不作为教师验收必需步骤。

## 5. 轻量验收脚本

`python scripts/p7/verify_submission.py` 实际结果：

```text
VERIFY_OK: 29/29
```

检查项：

| 类别 | 数量 | 内容 |
|---|---:|---|
| 文档存在 | 4 | README、QUICK_START、REPRODUCIBILITY、THIRD_PARTY_NOTICES |
| 报告/PPT | 5 | PDF 存在、`%PDF` 头、大小；PPTX 存在、大小 |
| CSV 形状 | 7 | 402×25、15×11、25 行核对；字段完整性 |
| 统计量 | 5 | P5 比值/CI/10 对 10 正；P6 PM1 比值/n=3 |
| 补丁 | 3 | 5 个 diff、含 `n_seq_tokens_total`、含原始谓词上下文 |
| 图表映射 | 4 | 报告 27、答辩 18，源文件均存在 |
| 路径 | 1 | 面向教师文档无 D: 绝对路径 |

脚本仅使用标准库，不联网、不需要模型或 GPU。可在资料仓库根目录或打包后的根目录运行，自动向上查找根目录。

## 6. 已知限制

- 原生测试与 CUDA 构建需要 MSVC/CMake/CUDA，本报告未在教师环境重跑。
- PPTX→PDF 依赖本机 Microsoft PowerPoint；无 Office 时可只查看 PPTX。
- 全仓单次 `pytest` 存在历史收集冲突，指南要求按阶段执行，未伪称全仓一次通过。
- 模型权重不随包分发；无模型时只能完成 Level 1。
- `reports/p7/report_data_verification.csv` 的 `source` 字段保留了原始审计的本机绝对路径；它属于验证记录，不是面向教师的复现说明，未改写。

## 7. 结论

E4 文档已齐全，三级快速路径、A–K 完整指南、第三方声明与 29 项轻量验收均可用。教师可在无 GPU/模型的情况下完成报告、数据与图表复核，并在具备工具链时继续源码与性能复现。
