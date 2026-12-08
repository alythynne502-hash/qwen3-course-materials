# P3 量化来源与生成链路

## 1. 唯一来源

P3 的两个模型都来自 ModelScope 上的官方 Qwen 仓库，并固定到具体 commit：

| 模型 | 仓库 | Revision | 源精度 | 许可 |
| --- | --- | --- | --- | --- |
| Qwen3-1.7B（主） | `Qwen/Qwen3-1.7B` | `980712f58bdf09497308d37d0e30b535064cde04` | BF16 safetensors | Apache-2.0 |
| Qwen3-0.6B（辅） | `Qwen/Qwen3-0.6B` | `d033240f3f8fbdda767f6c43ba6d856b6871eaa6` | BF16 safetensors | Apache-2.0 |

每次下载都按仓库返回的 `Size` 与 `Sha256` 校验；已存在的文件会重新计算 SHA256，不匹配则删除重下。分片下载使用 `.part` 文件与 HTTP Range 续传。

## 2. 为什么先转 F16 GGUF

源权重是 BF16。`llama-quantize` 不直接读取 Hugging Face safetensors，因此先用本地 `llama.cpp/convert_hf_to_gguf.py` 将同一份源权重转换为 F16 GGUF。F16 GGUF 是本阶段所有量化版本的共同父本：

```
BF16 safetensors
      │ convert_hf_to_gguf.py --outtype f16
      ▼
   F16 GGUF  ──llama-quantize──> Q8_0 / Q6_K / Q5_K_M / Q4_K_M / Q3_K_M / Q2_K
```

- 不做二次量化：不存在 F16→Q8_0→Q4_K_M 这样的链路。
- 不使用 imatrix：任务书未要求，且引入校准数据会混淆“纯权重格式”的影响。
- `--pure` 与 `--allow-requantize` 均未使用；输入本身就是 F16，不需要重量化。
- F16 不是 BF16 的无损副本，文档中凡涉及“相对 F16”的结论都以此为前提。

转换使用 `--use-temp-file`，避免大模型转换时的内存峰值；转换后用 `llama-cli` 做一次冒烟加载，确认架构与 tokenizer 可读。

## 3. 目标量化组合

主模型 Qwen3-1.7B：`F16, Q8_0, Q6_K, Q5_K_M, Q4_K_M, Q3_K_M, Q2_K`。
辅助模型 Qwen3-0.6B：`F16, Q8_0, Q4_K_M, Q3_K_M`。
另外为 KV Cache 的 block-size 对照生成 `Q4_0`、`Q8_0`，但它们不作为主权重实验的 7 个水平。

## 4. 存储语义

两个指标严格区分：

- 有效张量 BPW = `8 × 张量区字节数 / GGUF 实际存储元素数`。它反映 GGML block 的真实占用，而不是量化名称的标称位宽。
- 文件位/逻辑参数 = `8 × 整个文件字节数 / 逻辑参数量`。它包含 tokenizer、元数据、对齐与未量化张量（如 embedding、输出层可能保留更高精度），因此通常高于有效张量 BPW。

Q8_0 每 32 个元素占 34 字节（2 字节 scale + 32 个 int8），即 1.0625 B/element、8.5 bit/element；Q4_0 每 32 个元素占 18 字节（2 字节 scale + 16 字节），即 0.5625 B/element、4.5 bit/element。K-quant 使用 256 元素的 super-block（`QK_K = 256`，见本地 `llama.cpp/ggml/src/ggml-common.h:89`），因此同名量化的实际 BPW 与 Q4_0/Q8_0 的 32 元素 block 不同。

## 5. 与 P1 参考模型的关系

`models/Qwen3-1.7B/Qwen3-1.7B-Q4_K_M.gguf` 与 `models/Qwen3-0.6B/Qwen3-0.6B-Q4_K_M.gguf` 是 P1 从第三方渠道获得的参考文件，只用于来源差异说明，不参与 P3 的同源对照。P3 的 Q4_K_M 全部由本阶段 F16 父本重新生成，因此同源比较不受 P1 文件影响。
