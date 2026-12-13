# P7-E3 排除文件与脱敏说明

生成日期：2026-12-13

## 1. 排除原则

最终提交包只纳入课程交付需要的报告、答辩材料、源码与补丁、实验脚本、原始/派生数据、图件、测试证据和文档。

以下内容不纳入提交包，但**不在原仓库中删除**：

- Git 历史与工作树元数据；
- Python/测试/IDE/构建缓存；
- 可再生成的编译产物；
- 模型权重与大型 GGUF 工件；
- 任何凭据、密钥或访问令牌。

原始实验数据的内容与相对目录结构保持不变。

## 2. 已排除的缓存与元数据

| 类型 | 路径示例 | 处理 |
|---|---|---|
| Git 元数据 | `.git/`、各 worktree 的 `.git` 文件 | 不纳入压缩包 |
| Python 缓存 | `scripts/*/__pycache__/`、`tests/*/__pycache__/` | 不纳入压缩包 |
| pytest 缓存 | `.pytest_cache/` | 不纳入压缩包 |
| 虚拟环境 | `.venv/`、`venv/` | 本仓库当前不存在；如存在不纳入 |
| IDE 缓存 | `.idea/`、`.vscode/` | 本仓库当前未发现 |
| 构建缓存 | 各 `build/CMakeFiles/`、`*.obj`、`*.exe` | 见下节 |

统计脚本已显式排除 `__pycache__` 与 `.pytest_cache`：`scripts/` 实际 95 个文件，`tests/` 实际 21 个文件。

## 3. 编译产物

`results/p2/microbench/build/` 中包含微基准编译产物：

```text
cpu_memory_bandwidth.exe
cpu_memory_bandwidth.obj
cuda_memory_bandwidth.exe
cuda_memory_bandwidth.obj
```

这些文件可由 `results/p2/microbench/` 下的源码和构建日志重新生成，不纳入最终提交包。原始构建日志和测量输出保留。

`results/p1/build/` 与 `results/p6/reproduction/build/` 主要是 configure/build 日志、帮助输出和版本记录，属于实验证据，保留。

## 4. 模型权重与 GGUF

- 仓库内未发现 Qwen3 模型权重、`.safetensors` 或实验用 `.gguf` 文件。
- `results/p4/p4h/stdout/*.bin` 与 `results/p5/**/stdout/*.bin` 是 `llama-cli` 生成的 token 输出文件，不是模型权重，保留为实验证据。
- `releases/p6/p6-source-8f85082.zip` 的 `models/` 目录包含上游仓库自带的 `ggml-vocab-*.gguf` tokenizer 词表测试文件。它们是 llama.cpp 源码树的一部分，不是 P1–P6 使用的 Qwen3 权重；为使归档与 Commit `8f85082d2` 一致，未删除。
- 模型获取方式、源模型 revision 与 GGUF revision 记录在 `docs/DATA_SOURCES.md`、`docs/LICENSES.md` 和 `reports/p7/P7_E3_SOURCE_PROVENANCE.csv`。

## 5. 凭据与敏感信息

已扫描：

```text
.env / *.env
*secret*
*.pem / *.key / *.pfx
id_rsa*
浏览器凭据目录
```

结果：未发现实际凭据文件。本机绝对路径只出现在原始日志中，按任务书要求未修改原始数据；面向教师的复现文档使用相对路径。

如后续发现真实敏感信息，应生成明确标注的脱敏副本，并在提交前记录脱敏范围，而不是修改原始实验数据。

## 6. 重复与历史图件

- 正式报告使用 `report/figures/` 的 27 组 SVG + PNG。
- 答辩使用 `slides/figures/` 的图件，并通过 `slides/defense_figure_mapping.csv` 标注来源。
- `DFig10_p6_predicate.png` 在 P7-E2 后不再用于第 9 页，但作为备用资产保留，映射表中 `slide_number=NA`。
- 原始仓库中的历史图件不删除；最终压缩包可按 E5 规则避免重复收录无关副本，但不得遗漏报告或 PPT 实际引用的图片。

## 7. 全仓 pytest 收集冲突记录

`docs/COURSE_GRADING_EVIDENCE.md` 与各阶段测试报告保留了全仓单次 `pytest` 收集冲突的真实记录。分阶段测试通过数不得描述为“全仓一次性 pytest 已通过”。

## 8. 结论

排除项均为可再生成产物、缓存、元数据或非实验模型资产；原始实验数据、失败/负向日志和测试证据未被删除或改写。
