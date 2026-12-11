# 许可证与再分发状态

本文件记录仓库内各来源材料的许可证证据、当前仓库自身的授权状态，以及公开发布前必须由用户决定的事项。许可证结论只写有直接证据的内容；没有证据的条目标记为未确认。

## 1. 当前仓库状态

- 资料仓库 `qwen3-course-materials` 目前**没有顶层 `LICENSE` 文件**。
- 在没有许可证声明的情况下，仓库自有代码、文档、图表与整理数据的默认版权状态是“保留所有权利”，不能默认视为开源或可自由再分发。
- 本项目**没有**把任何第三方许可证复制成项目自有许可证，也没有把上游 llama.cpp 的 MIT 文本套用到自有材料上。
- 是否添加顶层许可证、选择何种许可证，属于用户决定事项；本阶段不代替用户作出选择。

## 2. 第三方许可证（有证据）

| 材料 | 许可证 | 证据 | 再分发状态 |
|---|---|---|---|
| llama.cpp 源码（课程基线、P6 基线、P6 补丁） | MIT | 上游仓库根目录 `LICENSE`，`Copyright (c) 2023-2026 The ggml authors` | 源码未复制进资料仓库；以 commit 与补丁形式引用 |
| Qwen3-1.7B / Qwen3-0.6B 模型权重 | Apache-2.0 | ModelScope 模型卡片；revision 记录在 `results/p3/model_sources/model_sources.json` | 权重与派生 GGUF **不提交、不分发** |
| WikiText-2 raw test | CC BY-SA 3.0 | 数据集页面与 parquet 元数据；revision `49eb824fa289f9af1597ce71d505a9c21a1e1a63` | 原始 parquet 与处理后文本随资料仓库保留；需署名、注明变更、相同方式共享 |
| numpy | BSD-3-Clause | 包元数据 | 仅列为依赖，不随仓库分发 |
| matplotlib | PSF-based Matplotlib License | 包元数据 | 仅列为依赖 |
| psutil | BSD-3-Clause | 包元数据 | 仅列为依赖 |
| scipy | BSD-3-Clause | 包元数据 | 仅列为依赖 |
| pytest | MIT | 包元数据 | 仅列为依赖 |
| gguf（llama.cpp `gguf-py`） | MIT | llama.cpp 仓库 | 不随仓库分发；由 llama.cpp 检出提供 |

## 3. 未确认或有条件的事项

1. **项目自有内容的授权**：代码（`scripts/`）、文档（`docs/`、`reports/`）、图表（`results/*/figures/`）与整理数据目前没有许可证。公开发布前需决定：
   - 是否采用 Apache-2.0（与 Qwen3 生态一致，含专利授权条款）；
   - 是否采用 MIT（更短，但与上游 llama.cpp 相同）；
   - 是否采用 CC BY 4.0 仅覆盖文档/图表、代码另用软件许可证；
   - 或维持不授权（仅公开可读，不授予再分发/修改权）。
   
   上述选项的影响不同，需用户明确确认后才能在仓库根目录添加 `LICENSE` 与文件头声明。本阶段不添加。

2. **LMStudio GGUF 参考文件**：`lmstudio-community/Qwen3-1.7B-GGUF` 仓库未单独声明许可证，只能确认基础模型为 Apache-2.0。该文件仅用于 P1 与 P6 最小复现，不提交、不再分发。

3. **WikiText 处理文本**：`results/p3/quality/data/wikitext-2-raw-v1-test.txt` 是原始数据的派生文本，仍受 CC BY-SA 3.0 约束；项目自有的分析代码与结果统计不因包含该文本而自动适用 CC BY-SA。公开时需在数据说明中保留署名、变更说明与相同方式共享声明，不能把该文本改标为项目自有许可。

4. **实验日志中的第三方内容**：模型输出（WikiText 续写、提示词回答）由 Qwen3 生成。当前仓库保留的原始输出属于实验证据；公开前应确认模型输出再分发不违反模型许可与数据集许可。Qwen3 为 Apache-2.0，一般允许，但仍需在数据说明中注明来源与用途。

5. **上游 issue/PR 关联**：任务书要求不创建 issue、不推送、不建 PR。任何要求“关联 issue”的上游贡献流程与当前限制冲突，正式发布前需用户决定是否解除限制；本阶段不执行。

## 4. 文件级映射

| 路径 | 内容类型 | 当前授权状态 |
|---|---|---|
| `scripts/` | 项目自有代码（部分基于 llama.cpp 构建脚本改写） | 无项目许可证；llama.cpp 衍生部分仍受 MIT |
| `configs/` | 项目自有实验配置 | 无项目许可证 |
| `docs/` | 项目自有文档 | 无项目许可证 |
| `reports/` | 项目自有报告 | 无项目许可证 |
| `results/p1/`–`results/p5/` | 项目自有测量与日志；含模型输出 | 无项目许可证；模型输出受模型许可约束 |
| `results/p3/quality/data/` | WikiText 派生文本 | CC BY-SA 3.0 |
| `experiments/p1/prompts.json` 等 | 项目自拟提示词 | 无项目许可证 |
| 模型文件、构建产物、虚拟环境 | 第三方/本机生成 | 不纳入仓库 |

## 5. 公开发布前检查清单

- [ ] 用户确认项目自有代码/文档/数据的许可证，并添加顶层 `LICENSE`。
- [ ] 在 README 与数据说明中分别标注 llama.cpp（MIT）、Qwen3（Apache-2.0）、WikiText（CC BY-SA 3.0）。
- [ ] 确认 WikiText 派生文本保留署名、变更说明与相同方式共享。
- [ ] 确认仓库不含模型权重、GGUF、构建目录、虚拟环境、凭据或个人数据。
- [ ] 确认第三方依赖只以版本声明形式出现，未复制其源码或许可证文本。
- [ ] 若未来改变“不推送/不建 PR”的限制，先由用户确认 issue 关联与 DCO/CLA 要求。
