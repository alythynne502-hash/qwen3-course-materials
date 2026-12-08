# P3 量化与 KV Cache 计算口径

## 1. 有效张量 BPW

对某个 GGUF 文件：

```
effective_tensor_bpw = 8 × bytes(tensor_data) / stored_elements
```

`stored_elements` 是 GGUF 张量实际保存的元素数，不是逻辑参数量。若把文件总字节直接除以逻辑参数量，会得到另一个指标：

```
file_bits_per_logical_parameter = 8 × file_bytes / logical_parameters
```

两者不可混用。P3 的存储表同时给出这两个值，并在图中标注使用的是哪一个。

## 2. 压缩率与节省比例

以同源 F16 为基准：

```
compression_ratio = bytes_F16 / bytes_quant
storage_reduction = 1 - bytes_quant / bytes_F16
```

两者都按整个文件字节计算。若文件包含相同规模的 tokenizer 与元数据，压缩率会低于纯张量字节比。

## 3. KV Cache 每 token 字节

```
kv_bytes_per_token =
    layers × kv_heads × (head_dim_k × bytes_per_element(k_type)
                       + head_dim_v × bytes_per_element(v_type))
```

其中 GGML 存储字节/元素为：

| 类型 | block 元素数 | block 字节数 | 字节/元素 |
| --- | ---: | ---: | ---: |
| f32 | 1 | 4 | 4.0 |
| f16 | 1 | 2 | 2.0 |
| bf16 | 1 | 2 | 2.0 |
| q8_0 | 32 | 34 | 1.0625 |
| q4_0 | 32 | 18 | 0.5625 |
| q4_1 | 32 | 20 | 0.625 |
| q5_0 | 32 | 22 | 0.6875 |
| q5_1 | 32 | 24 | 0.75 |
| iq4_nl | 32 | 18 | 0.5625 |

K 与 V 可以使用不同类型，因此混合组合的每 token 字节是两者之和。

## 4. 容量与填充

请求上下文长度为 `c` 时，理论容量：

```
theoretical_bytes = kv_bytes_per_token × (c + padding_tokens)
```

实际分配由 `llama-cli` 日志中的 KV summary 给出（cell 数、K/V 类型、总 MiB、CPU/CUDA buffer 大小）。实际值可能大于理论值，原因包括：

- allocator 与 backend buffer 对齐；
- 每层 buffer 单独分配带来的取整；
- 上下文容量按 cell 向上取整。

比较时记录：

```
padding_bytes = actual_bytes - theoretical_bytes
padding_ratio = padding_bytes / theoretical_bytes
```

P3 不把 `padding_bytes` 解释为“量化误差”，它只是分配开销。

## 5. 量化 V Cache 与 Flash Attention

本地 `llama.cpp/src/llama-context.cpp` 明确要求：量化 V Cache 必须启用 Flash Attention（源码核实记录见 `results/p3/environment/source_verification.md`）。因此所有 KV 量化条件统一使用 `-fa on`；F16/F16 也使用 `-fa on`，以保证对照只改变 KV 类型，不改变 attention 实现。

若某组合在 `-fa on` 下日志仍把 K/V 转为 F16，说明该类型组合没有对应 kernel，实测吞吐不能当作该量化类型的收益，必须单独报告。

## 6. 交互比

联合实验中，以权重和 KV 两个因素构造 2×2：

```
InteractionRatio = T11 × T00 / (T10 × T01)
```

`T00` 为 F16 权重 + F16 KV，`T10` 为量化权重 + F16 KV，`T01` 为 F16 权重 + 量化 KV，`T11` 为两者都量化。该比值只作描述：大于 1 表示两项优化的相对收益叠加后略优，小于 1 表示存在相互抵消。它不是统计检验，也不单独作为因果结论。

## 7. PPL 与 NLL

```
NLL = ln(PPL)
```

PPL 由 `llama-perplexity` 在固定语料、固定 chunk 数、固定上下文长度下计算。PPL 派生的 NLL 是**平均 NLL**，不是 token 级不确定性，也不能当作校准误差。相对变化定义为：

```
delta_nll = ln(PPL_quant) - ln(PPL_ref)
ppl_relative_change = (PPL_quant - PPL_ref) / PPL_ref
```

权重实验的参考是同模型 F16；KV 实验的参考是同上下文长度的 F16/F16。
