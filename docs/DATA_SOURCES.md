# 数据、模型与第三方来源

本文件说明项目使用的源码、模型、数据集、自生成输入、原始实验数据与 Python 依赖。逐项登记见 `docs/data_sources.csv`（24 条）。缺失字段保持为空或标记 `UNKNOWN`/待确认，没有推断版本或许可证。

## 1. llama.cpp 源码

| 角色 | 仓库 | Commit | 许可 |
|---|---|---|---|
| 课程实验上游 | `ggml-org/llama.cpp` | `9a278b02b83d476d7c9758c8c91e32392f896e66`（b12855） | MIT |
| P4/P5 课程优化 | 同上 | `8326f614d1b0c48e64872dface44e1c115128d3a` | MIT |
| P6 最新上游基线 | 同上 | `51b2562cd0db941d14dd58b39ccdd84c3ecd1086` | MIT |
| P6 本地贡献 | 同上 | `8f85082d29315553268693c570473cdf52484570` | MIT |

上游 LICENSE 为 `Copyright (c) 2023-2026 The ggml authors`，MIT。P6 记录的最新 master `d3178706c44cca43ac5f4c37b60715f9aa254938` 来自 GitHub 网页观察，没有本地 fetch。

## 2. 官方模型

| 模型 | 平台 | Revision | 源格式 | 许可 |
|---|---|---|---|---|
| Qwen3-1.7B | ModelScope `Qwen/Qwen3-1.7B` | `980712f58bdf09497308d37d0e30b535064cde04` | BF16 safetensors | Apache-2.0 |
| Qwen3-0.6B | ModelScope `Qwen/Qwen3-0.6B` | `d033240f3f8fbdda767f6c43ba6d856b6871eaa6` | BF16 safetensors | Apache-2.0 |

文件大小、SHA256 与逐文件清单在 `results/p3/model_sources/model_sources.json`。模型许可证以对应 revision 的模型仓库为准；本项目只记录，不重新授权模型权重。

## 3. P1 参考 GGUF

| 模型 | 平台仓库 | Revision | 文件 | 许可记录 |
|---|---|---|---|---|
| Qwen3-1.7B Q4_K_M | ModelScope `lmstudio-community/Qwen3-1.7B-GGUF` | `6dbdb2e3a34cb53d8da7f5b238643e24b2bb26d4` | `Qwen3-1.7B-Q4_K_M.gguf`，1,282,439,328 B | 基础模型 Apache-2.0；该 GGUF 仓库元数据未单独声明许可 |
| Qwen3-0.6B Q4_K_M | ModelScope `lmstudio-community/Qwen3-0.6B-GGUF` | `c9563381d1f8c417cbed52088e96fe687e75f20f` | `Qwen3-0.6B-Q4_K_M.gguf`，484,219,808 B | Apache-2.0 |

来源、SHA256 与下载状态在 `results/p1/environment/model_sources.json`。P1 GGUF 只用于 P1 冒烟与 P6 最小复现，不参与 P3 同源量化比较。

## 4. P3 转换与量化

- F16 GGUF 由官方 BF16 源经 `llama.cpp/convert_hf_to_gguf.py --outtype f16 --use-temp-file` 生成。F16 是高精度公共参考，不是 BF16 的无损副本。
- 所有量化版本从同一 F16 一步生成，无二次量化、无 imatrix；量化工具为 `llama-quantize`（`9a278b02b`），线程数 6。
- 1.7B：F16、Q8_0、Q6_K、Q5_K_M、Q4_K_M、Q3_K_M、Q2_K；另生成 Q4_0/Q8_0 仅用于 KV block-size 交叉检查。
- 0.6B：F16、Q8_0、Q4_K_M、Q3_K_M。
- 文件大小、量化耗时、完整命令与退出码在 `results/p3/quantization/quantization_results.csv`；量化模型合计约 14.7 GiB。
- 权重文件不提交、不公开分发；GGUF 派生版本沿用基础模型 Apache-2.0 记录。

## 5. WikiText-2

| 项 | 值 |
|---|---|
| 数据集 | Salesforce/wikitext |
| 子集 / split | `wikitext-2-raw-v1` / `test` |
| Revision | `49eb824fa289f9af1597ce71d505a9c21a1e1a63` |
| 文件 | `wikitext-2-raw-v1/test-00000-of-00001.parquet`，732,610 B |
| 许可 | CC BY-SA 3.0 |
| 处理 | 读取 `text` 列，保持顺序，删除空行，保留文章标题 |
| 实际 token 范围 | `results/p3/quality/corpus_statistics.json` |

处理后的文本 `results/p3/quality/data/wikitext-2-raw-v1-test.txt` 与原始 parquet 均为第三方数据，按 CC BY-SA 3.0 保留在资料仓库，保留署名与相同方式共享要求，不套用项目代码许可证，也不声称原始数据由项目创建。

## 6. 自生成输入

| 输入 | 生成方式 | 固定条件 | 个人信息 |
|---|---|---|---|
| P1 冒烟提示词 | 手写中英文用例 | 见 `experiments/p1/prompts.json` | 无 |
| P3 质量提示词 | 手写中英文题目 | temperature 0、seed 42、96 new tokens | 无 |
| P4/P5 并发输入 | `p4_common.make_prompt` 对 `configs/p5/workload_config.json` 的 base_text 做 token 轮换 | 每请求/配对固定 seed，记录在脚本与配置 | 无 |
| P5 稳定性输入 | 同一请求策略重复轮次 | `configs/p5/workload_config.json` | 无 |

提示词文件均为项目自拟，不含外部受版权文本、聊天记录或个人信息。

## 7. 原始与派生实验数据

`results/p1/` 至 `results/p5/` 保存真实测量、失败记录与派生 CSV/JSON。P6 新增 `results/p6/`。原始日志中的本机绝对路径是实验事实，未改写；公开仓库不包含模型权重、构建产物或虚拟环境。

## 8. Python 依赖

| 包 | 实测版本 | 用途 | 许可 |
|---|---:|---|---|
| numpy | 1.26.4 | 数值与绘图 | BSD-3-Clause |
| matplotlib | 3.11.2 | 图表 | PSF-based Matplotlib license |
| psutil | 7.2.2 | CPU/RSS 采样 | BSD-3-Clause |
| scipy | 1.17.1 | 精确 Wilcoxon（可选） | BSD-3-Clause |
| pytest | 8.4.2 | 测试 | MIT |
| gguf | 来自 llama.cpp `gguf-py` | GGUF 元数据 | MIT |

依赖不随仓库分发，版本记录取自本机实际安装。

## 9. 未确认与待用户决定

- 资料仓库本身尚无顶层 LICENSE；自有代码、文档与数据的授权范围未定。
- LMStudio GGUF 仓库未单独声明许可，只确认基础模型许可证；该文件不分发。
- 上游 issue 关联要求与任务书“不创建 issue”的限制冲突，正式发布前需用户决定。
