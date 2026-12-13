# P7-E3 源码与实验资产审计

生成日期：2026-12-13

## 1. 审计范围

本阶段检查并整理：

1. 第三方开源框架；
2. 自主实验脚本；
3. 自主源码补丁；
4. 原始实验数据；
5. 派生分析数据；
6. 测试与验证证据。

机器可读清单见：

- `reports/p7/P7_E3_SOURCE_PROVENANCE.csv`
- `reports/p7/P7_E3_DATA_INVENTORY.csv`
- `reports/p7/P7_E3_EXCLUDED_FILES.md`

## 2. P6 最终补丁核实

### 2.1 提交身份

```text
Commit: 8f85082d29315553268693c570473cdf52484570
Parent: 51b2562cd0db941d14dd58b39ccdd84c3ecd1086
Subject: fix: select the decode threadpool for multi-sequence decode
```

由 `git log -1 --format='%H%n%P%n%s'` 实际读取。

### 2.2 补丁统计

```text
5 files changed, 136 insertions(+), 6 deletions(-)
```

| 文件 | 状态 |
|---|---|
| `src/llama-batch.h` | M |
| `src/llama-batch.cpp` | M |
| `src/llama-context.cpp` | M |
| `src/llama-kv-cache-dsv4.cpp` | M |
| `tests/test-batch-alloc.cpp` | M |

与任务书预期完全一致。

### 2.3 生成文件

| 文件 | 来源 | 行数 / 大小 |
|---|---|---:|
| `source/patches/P6_final.patch` | `git format-patch -1 8f85082d2 --stdout` | 262 行 |
| `source/patches/P6_changed_files.txt` | `git diff --name-status 51b2562cd..8f85082d2` | 5 行 |
| `source/patches/P6_commit_info.txt` | `git log -1` | 完整元数据 |
| `source/patches/P6_patch_summary.md` | 人工整理，数据均来自 Git | 说明文档 |

补丁未根据论文描述手工重写。

### 2.4 适用性验证

在临时目录 `tmp/p6-base-verify` 中执行，未触碰正式基线工作树：

```bash
git -C llama-p6-pr archive 51b2562cd | tar -x -C tmp/p6-base-verify
cd tmp/p6-base-verify
git apply --check source/patches/P6_final.patch   # PASS
git apply source/patches/P6_final.patch
```

应用后五个文件与 Commit `8f85082d2` 的 blob 逐行一致。比较时忽略 Windows `core.autocrlf` 产生的 CRLF 差异；逻辑内容一致。

## 3. P6 源码归档

`releases/p6/p6-source-8f85082.zip`：

| 项目 | 结果 |
|---|---|
| 大小 | 42,573,740 B（40.60 MiB） |
| 条目数 | 5,393 |
| 解压测试 | `unzip -t` 无错误 |
| ZIP 注释 | `8f85082d29315553268693c570473cdf52484570` |
| 五个修改文件 | 与 Commit 内容一致（忽略 CRLF） |
| 构建文件 | `CMakeLists.txt`、`cmake/`、`tests/` 等存在 |
| 许可证 | `LICENSE` 存在 |
| 实验模型权重 | 无 Qwen3 权重；`models/` 仅为上游自带 tokenizer 词表测试文件 |

结论：归档对应真实 P6 Commit，可用于完整源码交付。

## 4. 早期源码版本与恢复方式

P1–P6 不全部使用同一 Commit。为避免重复打包完整源码树，采用“精确 Commit + 可恢复补丁”的方式：

| 阶段 | 版本 | 恢复方式 |
|---|---|---|
| 初始框架 / P2 | `9a278b02b83d476d7c9758c8c91e32392f896e66`（tag `b12855`） | 从 llama.cpp 上游获取该 Commit |
| P4 / P5 候选判据 | `8326f614d1b0c48e64872dface44e1c115128d3a` | 在 `9a278b02b` 上应用 `source/patches/P5_candidate_8326f614d_from_9a278b02b.patch`（1 文件，+2/−1） |
| P6 独立复现基线 | `51b2562cd0db941d14dd58b39ccdd84c3ecd1086` | 从 llama.cpp 上游获取该 Commit |
| P6 最终补丁 | `8f85082d29315553268693c570473cdf52484570` | 在 `51b2562cd` 上应用 `source/patches/P6_final.patch` |

补充事实：

- `8326f614d` 的直接父提交是 `9a278b02b`，差异仅为 `src/llama-context.cpp` 的谓词修改。
- `8326f614d` **不是** `8f85082d2` 的祖先；P6 不是直接建立在 P5 课程分支上。
- 因此不能只提供 P6 源码就声称可直接复现 P1–P5；上述恢复链是必要的。

## 5. 自主实验脚本

| 目录 | 文件数（排除缓存） | 大小 | 用途 |
|---|---:|---:|---|
| `scripts/p1/` | 6 | 49 KiB | 环境、模型与基准入口 |
| `scripts/p2/` | 15 | 247 KiB | CPU/CUDA、线程、offload、上下文、微基准 |
| `scripts/p3/` | 17 | 183 KiB | 量化、PPL、KV、存储分析 |
| `scripts/p4/` | 14 | 88 KiB | 源码审计与探索实验 |
| `scripts/p5/` | 19 | 198 KiB | 主实验、消融、泛化、质量、统计 |
| `scripts/p6/` | 7 | 76 KiB | 复现、原生测试、归档 |
| `scripts/p7/` | 17 | 262 KiB | 报告、答辩、图表、演示、审计 |
| 合计 | 95 | 1.08 MiB | — |

同时保留：

- `configs/` 14 个配置文件；
- `tests/` 21 个测试文件（排除缓存）；
- `requirements.txt`；
- 请求生成、benchmark、分析和绘图脚本。

未只保留分析后的图表而遗漏生成脚本。

## 6. 原始实验数据

重新统计（2026-12-13）：

| 阶段 | 文件数 | 大小（MiB） | 主要扩展名 |
|---|---:|---:|---|
| P1 | 84 | 15.39 | txt / json / log / csv |
| P2 | 685 | 14.28 | json / txt / csv / png / log |
| P3 | 1,988 | 29.84 | json / txt / log / csv / png |
| P4 | 1,066 | 13.46 | json / log / bin / csv / png |
| P5 | 1,520 | 30.56 | log / json / bin / csv / png / svg |
| P6 | 133 | 8.27 | log / csv / json / png / svg |
| **合计** | **5,476** | **111.80** | — |

与 P7-A 历史审计的 5,476 文件、约 111.9 MiB 一致（MiB 显示精度差异）。

`results/` 全目录当前为 5,494 文件、111.83 MiB，差异的 18 个文件全部来自 `results/p7/`：

- 16 个真实演示日志（`results/p7/defense_demo/` 两次运行）；
- 2 个 P5 消融离线复算 CSV（`results/p7/reconciliation/`）。

原始 P1–P6 数据未修改、未删除、未重新筛选。

## 7. P7 派生数据

| 文件 | 行 × 字段 | 状态 |
|---|---:|---|
| `reports/p7/final_experiment_summary.csv` | 402 × 25 | 与预期一致 |
| `reports/p7/paper_claims_evidence.csv` | 15 × 11 | 与预期一致 |
| `reports/p7/figure_index.csv` | 27 × 13 | 一致 |
| `reports/p7/report_figure_mapping.csv` | 27 × 11 | 一致 |
| `slides/defense_figure_mapping.csv` | 18 × 12 | 一致；DFig10 标为 NA |
| `reports/p7/report_data_verification.csv` | 25 × 4 | 25/25 PASS |

P7-B 离线复算 CSV 位于 `results/p7/reconciliation/`，包含 20 行消融比对与 20 行复算结果。

## 8. 图件

| 资产 | 数量 | 说明 |
|---|---:|---|
| `report/figures/` | 27 SVG + 27 PNG | 正式报告图件 |
| `slides/figures/` | 12 SVG + 12 PNG | 答辩图件 |
| `slides/defense_figure_mapping.csv` | 18 条映射 | 含报告复用图与机制图 |

报告图件与 PPT 图件均保留来源映射；历史旧图未删除，最终包按 E5 规则避免重复收录。

## 9. 测试与演示证据

| 证据 | 路径 | 结果 |
|---|---|---|
| P6 原生测试 | `results/p7/defense_demo/20261213_final/06_native_test.txt` | 63 用例 / 456 断言 / 0 失败 |
| 谓词演示 | `.../04_predicate_demo.txt` | 三版本与共享 Token 反例通过 |
| 补丁范围 | `.../07_patch_scope.txt` | 5 files, +136/−6 |
| P7-D6 演示 | `results/p7/defense_demo/20261213_final/summary.txt` | 7/7 PASS |
| 报告审计 | `reports/p7/pdf_layout_checks.csv` | 16/16 PASS |
| 报告数据 | `reports/p7/report_data_verification.csv` | 25/25 PASS |
| 答辩审计 | `reports/p7/defense_data_verification.csv` | 41/41 PASS |
| 全仓 pytest 冲突 | `docs/COURSE_GRADING_EVIDENCE.md` | 真实记录，未伪称全部通过 |

分阶段测试通过数不得描述为“全仓一次性 pytest 已通过”。

## 10. 许可证与第三方来源

`docs/LICENSES.md` 与 `docs/DATA_SOURCES.md` 已记录：

- llama.cpp：MIT，保留 `LICENSE` 与版权声明；
- Qwen3-0.6B / 1.7B：Apache-2.0；
- WikiText-2：CC BY-SA 3.0，保留署名与相同方式共享；
- Python 分析栈：各自第三方许可。

资料仓库没有顶层 LICENSE。本次不自行选择 MIT、Apache-2.0 或其他许可证，不宣称整个课程项目已公开授权；仅作为课程本地交付。`THIRD_PARTY_NOTICES.md` 在 E4 建立。

## 11. 排除项

详见 `reports/p7/P7_E3_EXCLUDED_FILES.md`。摘要：

- `.git/`、`__pycache__/`、`.pytest_cache/`、IDE/构建缓存；
- `results/p2/microbench/build/` 的 `.exe` / `.obj`；
- Qwen3 模型权重与实验 GGUF（仓库内不存在）；
- 未发现凭据、私钥或令牌文件；
- 原始日志中的本机绝对路径未修改，复现文档改用相对路径。

## 12. 结论

P6 补丁可由真实 Commit 重建并通过基线适用性检查；P6 源码归档完整；P1–P5 的早期版本可通过精确 Commit 与小补丁恢复；脚本、原始数据、派生数据、图件和测试证据均可定位。E3 交付物已齐备。
