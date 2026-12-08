# P3-B 模型与数据来源核查

## 1. 模型 revision

| 模型 | Revision | 文件 | 校验 |
| --- | --- | --- | --- |
| Qwen3-1.7B | `980712f58bdf09497308d37d0e30b535064cde04` | 2 个 safetensors 分片 + index | 按 API 的 Size/Sha256 校验，失败重下 |
| Qwen3-0.6B | `d033240f3f8fbdda767f6c43ba6d856b6871eaa6` | 单文件 safetensors | 同上 |

第一次使用带固定 revision 的下载地址时返回了 135 字节的 LFS 指针；改为仓库实际提供权重的 revision 后，文件大小与 SHA256 与 API 一致。0.6B 首次下载在 1,405,631,265 / 1,503,300,328 字节处截断，加入 `.part` + Range 续传后完成并通过 SHA256。

1.7B 分片下载多次被服务端提前关闭连接，使用 curl `-C -` 从断点继续，最终大小与 API 一致。下载日志保存在 `results/p3/quantization/raw/`。

## 2. 转换与量化记录

- F16 GGUF：`llama.cpp/convert_hf_to_gguf.py <source_dir> --outfile ... --outtype f16 --use-temp-file`。
- 量化：`llama-quantize <F16> <output> <TYPE> 6`；每个输出都用 `llama-cli` 冒烟加载。
- 结果表：`results/p3/quantization/quantization_results.csv`。
- 存储检查：`results/p3/storage/model_storage.csv`、`tensor_type_distribution.csv`。
- 每个 GGUF 的架构与 tokenizer 一致性检查通过后才进入实验。

| 模型 | 量化 | 文件字节 | 量化耗时 (s) | 状态 | 冒烟加载 |
| --- | --- | ---: | ---: | --- | --- |
| 1.7B | F16 | 4,069,678,944 | —（转换） | source_f16 | 通过 |
| 1.7B | Q8_0 | 2,165,038,944 | 26.8 | ok | 通过 |
| 1.7B | Q6_K | 1,673,006,944 | 65.3 | ok | 通过 |
| 1.7B | Q5_K_M | 1,471,805,280 | 91.0 | ok | 通过 |
| 1.7B | Q4_K_M | 1,282,439,008 | 64.8 | ok | 通过 |
| 1.7B | Q3_K_M | 1,073,241,952 | 43.8 | ok | 通过 |
| 1.7B | Q2_K | 879,896,416 | 50.0 | ok | 通过 |
| 0.6B | F16 | 1,509,347,168 | —（转换） | source_f16 | 通过 |
| 0.6B | Q8_0 | 804,753,248 | 3.2 | ok | 通过 |
| 0.6B | Q4_K_M | 484,219,744 | 36.2 | ok | 通过 |
| 0.6B | Q3_K_M | 413,978,464 | 10.0 | ok | 通过 |

量化耗时是 `llama-quantize` 进程的实际墙钟时间，受共享机器负载影响；F16 由 `convert_hf_to_gguf.py` 产生，转换日志见 `results/p3/quantization/raw/qwen3-1.7b_convert_f16.log` 与 `..._0.6b_convert_f16.log`。

## 3. 语料

WikiText-2 raw test，revision `49eb824fa289f9af1597ce71d505a9c21a1e1a63`，732,610 字节 parquet。处理后实际 token 数、字节数与可用 chunk 数见 `results/p3/quality/corpus_statistics.json`；本报告不预估、不填充。

## 4. 与 P1 参考文件的关系

P1 的 Q4_K_M 文件来源不同，只作为历史记录；P3 不使用它们做同源比较，也不把它们当作量化父本。
