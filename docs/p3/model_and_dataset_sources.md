# P3 模型与数据集来源

## 模型

| 用途 | 模型 | 来源 | Revision | 源格式 | 许可 |
| --- | --- | --- | --- | --- | --- |
| 主实验 | Qwen3-1.7B | ModelScope `Qwen/Qwen3-1.7B` | `980712f58bdf09497308d37d0e30b535064cde04` | BF16 safetensors | Apache-2.0 |
| 辅助实验 | Qwen3-0.6B | ModelScope `Qwen/Qwen3-0.6B` | `d033240f3f8fbdda767f6c43ba6d856b6871eaa6` | BF16 safetensors | Apache-2.0 |

下载清单、文件大小与 SHA256 记录在 `results/p3/model_sources/model_sources.json`。转换与量化结果记录在 `results/p3/quantization/quantization_results.csv`，存储统计在 `results/p3/storage/`。

## 质量语料

| 项目 | 值 |
| --- | --- |
| 数据集 | Salesforce/wikitext |
| 子集 | wikitext-2-raw-v1 |
| split | test |
| Revision | `49eb824fa289f9af1597ce71d505a9c21a1e1a63` |
| 文件 | `wikitext-2-raw-v1/test-00000-of-00001.parquet` |
| 文件大小 | 732,610 bytes |
| 许可 | CC BY-SA 3.0 |
| 来源 | ModelScope `Salesforce/wikitext` |

处理规则：读取 `text` 列，保持原始顺序，删除空行，保留文章标题；写入 `results/p3/quality/data/wikitext-2-raw-v1-test.txt`。实际统计（token 数、字节数、可用 chunk 数）记录在 `results/p3/quality/corpus_statistics.json`，报告只引用该文件的实际值。

## 本地参考文件

P1 下载的 `models/Qwen3-1.7B/Qwen3-1.7B-Q4_K_M.gguf` 和 `models/Qwen3-0.6B/Qwen3-0.6B-Q4_K_M.gguf` 来源与本阶段不同，仅作为历史参考，不参与 P3 同源比较。P3 的所有量化版本均由本阶段生成的 F16 GGUF 产生。

## 工具链

- 上游 llama.cpp，commit `9a278b02b83d476d7c9758c8c91e32392f896e66`，本地路径 `D:\Qwen3-course-project\llama.cpp`；未修改上游源码。
- 转换：`llama.cpp/convert_hf_to_gguf.py`，`--outtype f16 --use-temp-file`。
- 量化：`llama-quantize`，CPU/CUDA 版本均来自同一 commit。
- 推理与基准：`llama-bench`、`llama-cli`、`llama-perplexity`。
- 构建信息与二进制路径：`results/p3/environment/environment.json` 与 `tool_support.json`。
