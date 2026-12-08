# P3 源码核实记录

- 核实时间：2026-12-07T11:05:57Z
- 上游：`D:\Qwen3-course-project\llama.cpp`
- 方法：读取本地源码并记录实际行号；未修改任何上游文件。

## offload 与 KV 分配

| 检查项 | 文件 | 行号 | 实际代码 | 与 P2-R 结论 |
| --- | --- | ---: | --- | --- |
| i_gpu_start | src/llama-model.cpp | 1923 | `const int i_gpu_start = std::max(n_layer_all + 1 - n_gpu_layers, 0);` | 一致 |
| act_gpu_layers | src/llama-model.cpp | 1924 | `const int act_gpu_layers = devices.empty() ? 0 : std::min(n_gpu_layers, n_layer_all + 1);` | 一致 |
| dev_output assigned from output unit | src/llama-model.cpp | 1948 | `pimpl->dev_output = get_layer_buft_list(n_layer_all);` | 一致 |
| get_layer_buft_list | src/llama-model.cpp | 1925 | `auto get_layer_buft_list = [&](int il) -> llama_model::impl::layer_dev {` | 一致 |
| K cache allocation | src/llama-kv-cache.cpp | 233 | `ggml_tensor * k = has_k ? ggml_new_tensor_3d(ctx, type_k, n_embd_k_gqa, kv_size, n_stream) : nullptr;` | 一致 |
| V cache allocation | src/llama-kv-cache.cpp | 234 | `ggml_tensor * v = has_v ? ggml_new_tensor_3d(ctx, type_v, n_embd_v_gqa, kv_size, n_stream) : nullptr;` | 一致 |
| quantized V requires FA | src/llama-context.cpp | 4541 | `LLAMA_LOG_ERROR("%s: quantized V cache requires flash_attn to be enabled\n", __func__);` | 一致 |

## 结论

- offload 单元数为 `min(ngl, layers+1)`，GPU 起始层为 `max(layers+1-ngl, 0)`；
  输出层（索引 `layers`）随 `ngl>0` 一起进入 GPU 窗口，输入 embedding 不计入该窗口。
- KV Cache 按层分别创建 K/V Tensor，K 与 V 可使用独立类型；
  实际容量由 `kv_size`（cell 数）与类型决定，日志同时输出 backend buffer 大小。
- 量化 V Cache 必须启用 Flash Attention；本阶段所有 KV 对照统一 `-fa on`。
- 未发现与 P2-R 结论冲突的源码差异。
