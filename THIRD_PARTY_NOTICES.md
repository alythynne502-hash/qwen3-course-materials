# 第三方来源与许可声明

本文件记录课程项目使用的主要第三方软件、模型、工件与数据。它不构成对整个课程资料仓库的许可证选择。

## 1. 本仓库的许可状态

- 资料仓库当前没有顶层 `LICENSE`。
- 本次交付为课程本地交付，不宣称整个项目已按某一开源许可证公开授权。
- 是否公开、采用何种许可证，留待项目负责人另行决定。
- 第三方组件与数据继续适用其各自许可，不因被本项目引用而改变。

## 2. llama.cpp

| 项目 | 内容 |
|---|---|
| 来源 | https://github.com/ggml-org/llama.cpp |
| 历史版本 | `9a278b02b83d476d7c9758c8c91e32392f896e66`（tag `b12855`） |
| P4/P5 课程分支 | `8326f614d1b0c48e64872dface44e1c115128d3a` |
| P6 基线 | `51b2562cd0db941d14dd58b39ccdd84c3ecd1086` |
| P6 最终补丁 | `8f85082d29315553268693c570473cdf52484570` |
| 许可证 | MIT |
| 版权与许可文件 | `releases/p6/p6-source-8f85082.zip` 内 `LICENSE` |

P6 补丁沿用上游仓库许可，不改变 llama.cpp 的许可证。补丁是本地提交，未 push、未创建 PR、未合并。

## 3. Qwen3 模型

| 模型 | 来源 | 许可证 |
|---|---|---|
| Qwen3-1.7B | `Qwen/Qwen3-1.7B`，revision `980712f58bdf09497308d37d0e30b535064cde04` | Apache-2.0 |
| Qwen3-0.6B | `Qwen/Qwen3-0.6B`，revision `d033240f3f8bfbda767f6c43ba6d856b6871eaa6` | Apache-2.0 |

模型权重不随提交包分发。模型输出（提示词回答、WikiText 续写等）作为实验证据保留；公开再分发前应再次核对模型许可与数据许可。

## 4. GGUF 工件

| 工件 | 来源 | revision | 使用阶段 |
|---|---|---|---|
| Qwen3-1.7B Q4_K_M | `lmstudio-community/Qwen3-1.7B-GGUF` | `6dbdb2e3a34cb53d8da7f5b238643e24b2bb26d4` | P1 / P2 / P6 |
| Qwen3-0.6B Q4_K_M | `lmstudio-community/Qwen3-0.6B-GGUF` | `c95633811d1f8c417cbed52088e96fe687e75f20f` | P1 / P2 / P6 |
| F16 与 Q8_0–Q2_K | 由 Qwen 源模型经 llama.cpp 工具自量化 | 源模型 revision 见上 | P3 / P5 |

源模型 revision 与实际 GGUF revision 不同。两条工件链属于不同仓库与工件族，不构成同一工件的重复测量。

`releases/p6/p6-source-8f85082.zip` 的 `models/ggml-vocab-*.gguf` 是 llama.cpp 上游源码树自带的 tokenizer 词表测试文件，不是 Qwen3 权重。

## 5. 数据集

| 数据集 | 来源 | revision / 文件 | 许可证 |
|---|---|---|---|
| WikiText-2 raw test | `Salesforce/wikitext`（经 ModelScope 下载） | `49eb824fa289f9af1597ce71d505a9c21a1e1a63`；`wikitext-2-raw-v1/test-00000-of-00001.parquet`（732,610 B） | CC BY-SA 3.0 |

处理后的 `results/p3/quality/data/wikitext-2-raw-v1-test.txt` 仍是第三方数据的派生文本，继续受 CC BY-SA 3.0 约束。保留署名、变更说明与相同方式共享要求；不把该文本改标为项目自有许可。

## 6. 第三方软件库

| 组件 | 用途 | 许可（按包元数据） |
|---|---|---|
| NumPy | 数值计算 | BSD-3-Clause |
| SciPy | 配对统计 | BSD-3-Clause |
| Matplotlib | 图表生成 | PSF-based / Matplotlib License |
| psutil | 进程与内存采样 | BSD-3-Clause |
| pytest | 测试 | MIT |
| Playwright | HTML→PDF | Apache-2.0 |
| PyMuPDF | PDF 合并与审计 | AGPL-3.0 或 Artifex 商业许可（双许可） |
| python-pptx | PPT 生成 | MIT |
| python-docx | DOCX 生成 | MIT |
| Markdown | Markdown→HTML | BSD-3-Clause |

`requirements.txt` 只声明最低兼容版本，未生成未经核实的精确锁定版本。各库的完整许可文本以其安装包或官方仓库为准。

PyMuPDF 的双许可需要特别注意：本项目仅在课程本地环境使用它生成和审计 PDF；如未来公开分发包含 PyMuPDF 的完整工具链，应重新评估 AGPL-3.0 义务或商业许可。

## 7. 字体与 Office 渲染

- 报告 PDF 使用 SimSun、SimHei、Times New Roman、Consolas 等系统字体，字体文件不随包分发。
- PPTX→PDF 与 PNG 预览使用本机 Microsoft PowerPoint 渲染；Microsoft Office 不随包分发。

## 8. 归属与限制

- 项目未重新实现 llama.cpp 的量化算法、CPU/CUDA 算子或 Qwen3 模型。
- 量化实验属于对上游已有功能的配置评估，不声称算法创新。
- 自主源码贡献仅为 P6 的线程池谓词修复及测试。
- 任何第三方名称与商标归其各自所有者。

如发现遗漏的第三方组件，应在公开分发前补充来源、版本与许可，而不是默认假设其属于项目自有资产。
