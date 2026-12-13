# P7-E6 独立解包复现日志

生成时间：2026-12-13  
执行对象：最终候选 ZIP（不是 staging 目录，也不是旧版 ZIP）  
执行目录：`D:\Qwen3-course-project\submission_verify\Qwen3_Course_Project`  
原始控制台日志：`reports/p7/P7_E6_EXECUTION_LOG.txt`

## 1. 环境

| 项目 | 值 |
|---|---|
| 操作系统 | Windows 10.0.26300 x64 |
| Python | 3.11.7 |
| 报告解析 | PyMuPDF |
| PPT 解析 | python-pptx |
| 图像比较 | Pillow |
| C/C++ 构建 | CMake 4.3.3、MSVC 19.51（VS 18 2026） |
| 控制台编码 | `PYTHONUTF8=1`、`PYTHONIOENCODING=utf-8` |

## 2. 待验收 ZIP 与解包目录

```text
ZIP: D:\Qwen3-course-project\submission\Qwen3_Course_Project_Submission_Candidate.zip
大小: 96,892,146 B（92.40 MiB）
条目: 5,939
解包: D:\Qwen3-course-project\submission_verify\Qwen3_Course_Project
解包结果: 5,939 文件 / 202,403,041 B（193.03 MiB）
```

解包目录由最终 ZIP 实际解压得到，未复制 staging 目录，也未覆盖原项目目录。

## 3. 打包缺陷与最终候选

| 阶段 | 问题 | 处理 | 结果 |
|---|---|---|---|
| 首版候选 | 遗漏 `experiments/p1/prompts.json` 与 `experiments/p3/quality_prompts.json`；`tests/p6/test_source_inventory.py` 第 15 行引用前者，`pytest tests/p6` 出现 1 个失败 | 将 `experiments/` 补入 `scripts/p7/build_submission.py` 的复制目录列表 | 分阶段 pytest 恢复通过 |
| 最终候选（内部记为 v3） | 过程报告若进入包内，会记录 ZIP 自身大小，形成自指循环 | 将 `P7_E5_PACKAGING_REPORT.md`、`P7_E6_INDEPENDENT_PACKAGE_VALIDATION.md`、`P7_E_FINAL_REPORT.md` 排除出包；验收记录与交付索引放包外 | ZIP 字节数稳定，不再循环重打包 |
| 最终候选 | 编译探针 `.exe/.obj` 与缓存目录可能混入 | 全局排除 `__pycache__`、`.pytest_cache`、`.build` 与 `.pyc/.exe/.obj/.o/.lib/.pdb/.dll/.a` | 包内编译产物 0、缓存目录 0 |

E6 的全部验收结论只针对上述最终候选 ZIP。首版失败记录保留在 `reports/p7/P7_E5_PACKAGING_REPORT.md` 第 13 节，未删除。

## 4. 实际执行的命令与结果

| 序号 | 命令 | 观察结果 |
|---:|---|---|
| 1 | `python submission_verify/zip_check.py` | 5,939 条目；CRC `None`；危险路径 0；重复 0；清单缺失/未列 0；大小不一致 0；敏感命中 0；权重 0；缓存/编译 0 |
| 2 | `python scripts/p7/verify_submission.py` | `VERIFY_OK: 29/29` |
| 3 | `python -m pytest tests/p6 -q` | `12 passed in 0.56s` |
| 4 | `python scripts/p7/verify_report_data.py` | `25/25 checks passed` |
| 5 | `python scripts/p7/audit_report_pdf.py` | `16/16 checks passed` |
| 6 | `python scripts/p7/audit_defense_materials.py` | `checks: 41 failures: 0`；QA 70；mapping 18 |
| 7 | `python scripts/p7/recompute_p5_ablation.py` | `rows=80 cells=16 tests=20 point_mismatches=0` |
| 8 | `python scripts/p7/build_experiment_summary.py` | 402 行；`P1 6 / P2 101 / P3 119 / P4 32 / P5 135 / P6 9` |
| 9 | `python scripts/p7/demo_ubatch_predicate.py` | 5 案例 / 0 失败；源码谓词存在 `True` |
| 10 | `python scripts/p7/generate_paper_figures.py` | 21 图生成到 `figures/p7` |
| 11 | `../p6_build/bin/Release/test-batch-alloc.exe` | 63 用例 / 456 断言 / 0 失败 / 0 异常；退出码 0 |
| 12 | `cmp`（CRLF 归一化） | 应用补丁后的 5/5 文件与最终源码归档一致 |

所有命令均在解包目录内执行；脚本使用包内相对路径，未读取原项目目录中的隐式文件。

## 5. P5-C 消融复算

```text
rows = 80
cells = 16
tests = 20
point_mismatches = 0
```

- 16 个有历史值的比较项全部一致；
- 4 个新配置比值（`OPT_config_C4_over_C2`、`ORIG_config_C3_over_C1`，np1/np4 各 2 个）历史值为 `NA`，仅计算、不冒充历史核对；
- 复算脚本：`scripts/p7/recompute_p5_ablation.py`。

## 6. P5 主条件与 P6 PM1

| 项目 | 期望 | 实际 | 结论 |
|---|---|---|---|
| P5 比值 | 1.0417468 | 1.0417467875535897 | 一致 |
| P5 95% CI | [1.0118483, 1.0741285] | [1.0118483341997577, 1.0741285435227033] | 一致 |
| P5 方向 | 10/10 正 | 10/10 | 一致 |
| P5 精确 Wilcoxon | p=0.001953125 | 0.001953125 | 一致 |
| P6 PM1 比值 | 1.0119662 | 1.0119661787831913 | 一致 |
| P6 PM1 95% CI | [0.9763464, 1.0434618] | [0.9763463821056286, 1.0434617588054202] | 一致 |
| P6 PM1 样本 | n=3 | n=3；2/3 为正 | 一致，CI 跨 1 |

统计函数复用 `scripts/p5/statistics.py`；未重新筛选样本，未合并 P5/P6。

## 7. 图表再生成

- 从解包目录的数据重新生成 21 张论文图，输出到 `figures/p7/`。
- 代表性核对（与 `report/figures/` 同名 PNG 逐像素比较，Pillow `difference().getbbox()` 为 `None`）：
  - `Fig04_gpu_offload`：CPU/GPU Offload；
  - `Fig08_weight_quantization_performance`：权重量化；
  - `Fig14_p5_cpu_throughput`：P5 配对性能；
  - `Fig16_p5_ratio_forest`：P5 置信区间对比；
  - `Fig21_p5_p6_evidence_comparison`：P5/P6 证据对比。
- 5/5 逐像素一致，说明图表可从包内数据独立重建，而不是只检查旧 PNG 是否存在。

## 8. 源码补丁适用性

1. 目标补丁为 `8f85082d29315553268693c570473cdf52484570`，父提交为 `51b2562cd0db941d14dd58b39ccdd84c3ecd1086`。
2. 从本地 `llama-p6-pr` 仓库用 `git archive` 导出父提交到 `submission_verify/patch_check/base2`。
3. `git apply --check` 与 `git apply` 均成功；补丁包含预期的 5 个文件：
   - `src/llama-batch.h`
   - `src/llama-batch.cpp`
   - `src/llama-context.cpp`
   - `src/llama-kv-cache-dsv4.cpp`
   - `tests/test-batch-alloc.cpp`
4. 将应用结果与 `releases/p6/p6-source-8f85082.zip` 解出的最终源码比较：
   - 原始字节比较因 Windows Git 检出的 CRLF 与归档 LF 不同而显示差异；
   - 去除 `\r` 后，5/5 文件内容完全一致。
5. 该 CRLF 差异是检出格式差异，不是补丁内容差异；未改写补丁或归档。

## 9. 原生测试独立构建

- 构建目录：`submission_verify/p6_build`（新建，未复用原项目已构建产物）。
- 构建方式：CPU-only CMake 配置 + MSVC 编译，目标 `test-batch-alloc`。
- 运行结果：

```text
tests      : 63
assertions : 456
failures   : 0
exceptions : 0
skipped    : 0
```

其中 `batch_threads_predicate` 覆盖 42 个断言，包含 P5 假阴性与 P6 共享 Token 反例。该结果本次真实执行，不引用历史日志冒充。

## 10. pytest 收集冲突处理

- 已知全仓 `pytest tests` 可能因 P2/P3 同名 `test_analysis.py` 发生收集冲突。
- 本阶段未重构测试目录，使用课程项目既有的分阶段方式：
  - `python -m pytest tests/p6 -q` → `12 passed`；
- 冲突记录保留在 `docs/COURSE_GRADING_EVIDENCE.md` 与 `08_Documentation/course_grading_evidence.md`，不宣称“全仓一次 pytest 通过”。

## 11. 未重新执行的项目

| 项目 | 状态 | 原因 |
|---|---|---|
| 完整 CUDA 后端重建 | 未执行 | 成本高，任务书不强制；本轮以 CPU-only 原生测试目标验证源码正确性 |
| P5/P6 大规模正式性能实验 | 未执行 | 任务书禁止；离线复算复用历史原始数据 |
| 远程 push / fork / PR | 未执行 | 任务书禁止；上游保持本地补丁状态 |
| 课程平台上传 | 未执行 | 由用户按课程要求执行 |

## 12. 日志说明

- 原始控制台输出保存在 `reports/p7/P7_E6_EXECUTION_LOG.txt`（UTF-8）。
- 第 1 节 ZIP 检查首次通过 shell heredoc 调用时出现反斜杠转义错误，随后改用 `submission_verify/zip_check.py` 独立执行并拼接真实输出；检查项与结果不变。
- 执行日志中的路径包含本机绝对路径，属于验证记录，不作为包内教程路径。

## 13. 结论

最终候选 ZIP 已从实际压缩包独立解包并通过完整性、安全、报告、答辩、补丁、离线复算、谓词、图表与原生测试验证。E6 未发现需要再次重新打包的阻断缺陷；开放项仅为个人信息、课程平台提交与上游贡献状态。
