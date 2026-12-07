# P2-A：llama.cpp 源码执行路径（b12855 / 9a278b02）

本文件所有结论均来自本机 `D:\Qwen3-course-project\llama.cpp` 的实际源码（commit `9a278b02b83d476d7c9758c8c91e32392f896e66`，version 12855）。行号为该 commit 下的实际行号，上游源码未做任何修改。

## 1. 端到端路径

```mermaid
flowchart TD
    A["GGUF 文件"] --> B["llama_model_load_from_file_impl<br/>src/llama.cpp:379"]
    B --> C["llama_model_base::load_hparams<br/>src/llama-model.cpp:1565"]
    C --> D["架构识别 LLM_ARCH_QWEN3<br/>src/llama-arch.cpp:38"]
    D --> E["llama_model_qwen3::load_arch_tensors<br/>src/models/qwen3.cpp:15"]
    E --> F["llama_model_base::load_tensors<br/>src/llama-model.cpp:1834"]
    F --> G["逐层设备分配 get_layer_buft_list<br/>src/llama-model.cpp:1925"]
    G --> H["后端 Buffer 分配<br/>src/llama-model.cpp:2098"]
    H --> I["llama_context 创建 + sched_new<br/>src/llama-context.cpp:781"]
    I --> J["tokenize / batch 提交"]
    J --> K["llama_process(LLAMA_PROCESS_TYPE_DECODE)<br/>src/llama-context.cpp:5161"]
    K --> L["llama_context::decode<br/>src/llama-context.cpp:2147"]
    L --> M["process_ubatch + 图构建<br/>src/llama-context.cpp:1827"]
    M --> N["Qwen3 图 build_backbone<br/>src/models/qwen3.cpp:67"]
    N --> O["ggml_backend_sched_graph_compute_async<br/>src/llama-context.cpp:3130"]
    O --> P["sched 切分 CPU/GPU splits<br/>ggml/src/ggml-backend.cpp:1497"]
    P --> Q["CPU 后端 / CUDA 后端执行"]
    Q --> R["logits -> Sampling -> token"]
```

## 2. 关键源码结论表

| 源码路径 | 函数或类 | 行号 | 输入 | 输出 | 调用关系 | 体系结构意义 |
|---|---|---|---|---|---|---|
| src/llama.cpp | `llama_model_load_from_file_impl` | 379 | 模型路径、`llama_model_params` | `llama_model *` | 被 `llama_model_load_from_file` 等调用 | 模型加载总入口 |
| src/llama-model.cpp | `llama_model_base::load_hparams` | 1565 | `llama_model_loader` | `hparams` | 读取 `general.architecture`、`block_count` 等 | 架构参数与层数来源 |
| src/llama-arch.cpp | `LLM_ARCH_NAMES` | 38 | 架构枚举 | 字符串 `qwen3` | GGUF 元数据映射 | Qwen3 架构识别 |
| src/models/qwen3.cpp | `llama_model_qwen3::load_arch_hparams` | 3 | loader | RMSNorm eps、模型规模类型 | 仅读取 eps 与按层数/宽度判定 0.6B/1.7B | 证明两个 Qwen3 模型均为 28 层实现（0.6B 宽 1024） |
| src/models/qwen3.cpp | `load_arch_tensors` | 15 | loader | 权重 Tensor 描述 | 创建 tok_embd、q/k/v/o、q_norm/k_norm、ffn gate/up/down | Qwen3 的 QK-Norm 与 SwiGLU 结构 |
| src/llama-model.cpp | `llama_model_base::load_tensors` | 1834 | loader、设备列表 | 已分配权重的 Buffer | 计算 `i_gpu_start`、`act_gpu_layers` 后逐层分配 | offload 的实际层选择逻辑 |
| src/llama-model.cpp | `get_layer_buft_list` | 1925 | 层号 `il` | `layer_dev` | 被 1944/1948 调用 | 决定每层落在 CPU 还是 CUDA |
| src/llama-model.cpp | offload 日志 | 2109-2122 | `n_gpu_layers` | 日志 "offloaded X/Y layers to GPU" | 仅信息输出 | P1 中 `8/29`、`29/29` 的来源 |
| src/llama-context.cpp | `llama_context::sched_new` | 781 | backend 列表、max_nodes | `ggml_backend_sched_t` | 被 `sched_reserve` 调用 | 构建跨后端调度器 |
| src/llama-context.cpp | `llama_process` | 5161 | ctx、process type、batch | 错误码 | server/bench 统一入口 | 新 API 将 decode/encode 统一 |
| src/llama-context.cpp | `llama_context::decode` | 2147 | `llama_batch_ext` | 0 / 错误码 | 被 `llama_process` 调用 | 单次前向的 C++ 实现 |
| src/llama-context.cpp | `llama_context::process_ubatch` | 1827 | ubatch、图类型、memory context | `llm_graph_result *` | 由 decode 内部调用 | 构图 + 计算的核心 |
| src/llama-context.cpp | `ggml_backend_sched_graph_compute_async` | 3130 | sched、graph | `ggml_status` | 在 process_ubatch 内 | 异步提交后端计算 |
| src/models/qwen3.cpp | `graph::build_backbone` | 67 | 输入 embedding/位置/KV | 最终 hidden state | 构造整张 Qwen3 图 | Transformer 计算图定义 |
| src/models/qwen3.cpp | `graph::graph`（lm_head） | 57 | hidden state | `t_logits` | 调用 `build_lora_mm(output, cur)` | 词表投影 |
| src/llama-graph.cpp | `llm_graph_context::build_inp_embd` | 2778 | token embedding 权重 | embedding 图节点 | qwen3.cpp:76 | Embedding 查表 |
| src/llama-graph.cpp | `build_norm` | 1985 | 输入、权重、norm 类型 | 归一化节点 | qwen3.cpp:91/128/151 | RMSNorm |
| src/llama-graph.cpp | `build_qkv` | 2035 | 当前层权重、输入 | Q/K/V 节点 | qwen3.cpp:99 | Q/K/V 投影 |
| src/llama-graph.cpp | `build_rope` | 1837 | Q 或 K、位置 | 旋转后节点 | qwen3.cpp:105/110 | RoPE |
| src/llama-graph.cpp | `build_attn`（KV cache 版） | 3478 | Q/K/V、输出投影、KV 输入 | attention 输出 | qwen3.cpp:116 | GQA + KV 读写 |
| src/llama-graph.cpp | `build_ffn` | 2150 | FFN 输入、三个权重 | FFN 输出 | qwen3.cpp:133 | SwiGLU（SILU + 并行 gate/up） |
| src/llama-kv-cache.cpp | `llama_kv_cache` 构造函数 | 65 | 类型、层数、offload 标志 | KV Tensor + Buffer | 由 memory 模块创建 | KV 容量与 CPU/GPU 放置 |
| src/llama-kv-cache.cpp | KV Tensor 创建 | 233-234 | `n_embd_k_gqa/v_gqa`、`kv_size` | K/V 3D Tensor | 构造函数内 | KV 显存 = 层数 × 容量 × GQA 宽度 × 类型字节 |
| src/llama-kv-cache.cpp | `seq_add` | 613 | 序列、位置区间 | 更新 cell 序列标记 | 由 apply_ubatch 调用 | KV 序列归属管理 |
| src/llama-kv-cache.cpp | `apply_ubatch` | 1134 | slot info、ubatch | 写入/复用 cell | decode 路径 | KV 写入时机 |
| ggml/src/ggml-backend.cpp | `ggml_backend_sched_split_graph` | 1497 | sched、graph | 多个 backend split | graph compute 前 | 决定哪些算子在哪后端执行 |
| ggml/src/ggml-backend.cpp | `ggml_backend_sched_compute_splits` | 2283 | sched | `ggml_status` | 异步计算内 | 串行执行各 split，跨设备拷贝 |
| ggml/src/ggml-backend.cpp | `ggml_backend_sched_get_tensor_backend` | 1450 | sched、tensor | backend | split 判定时 | 权重所在后端优先 |
| ggml/src/ggml-cpu/ggml-cpu.c | `ggml_compute_forward_mul_mat` | 1341 | `ggml_compute_params` | 矩阵乘结果 | CPU 图执行 | 量化 matmul 的 CPU 主路径 |
| ggml/src/ggml-cpu/ggml-cpu.c | `ggml_graph_compute_thread` | 3258 | 线程参数 | 执行图节点 | 线程池 worker | 多线程任务划分 |
| ggml/src/ggml-cpu/arch/x86/quants.c | `ggml_vec_dot_q4_K_q8_K` | 2120 | Q4_K 权重块、Q8_K 激活 | 点积结果 | 被 mul_mat 调用 | x86 量化点积实现（运行期分派） |
| ggml/src/ggml-cuda/ggml-cuda.cu | `ggml_backend_cuda_graph_compute` | 3523 | CUDA backend、cgraph | `ggml_status` | CUDA split 执行 | CUDA 图执行入口 |
| ggml/src/ggml-cuda/mmq.cu | `ggml_cuda_mul_mat_q_switch_type` | 8 | 量化类型、参数 | kernel 启动 | 大 batch 矩阵乘 | Prefill 量化 matmul |
| ggml/src/ggml-cuda/mmvq.cu | `mul_mat_vec_q` | 706 | 单/少 token、量化权重 | 向量结果 | 小 batch 矩阵乘 | Decode 量化 matmul |

## 3. 模型加载与 offload

1. GGUF 读取与架构识别：`load_hparams` 读取 `LLM_KV_BLOCK_COUNT`（`src/llama-model.cpp:1617`）等元数据；`general.architecture=qwen3` 映射到 `LLM_ARCH_QWEN3`（`src/llama-arch.cpp:38`），实例化 `llama_model_qwen3`。
2. Qwen3 权重创建：`src/models/qwen3.cpp:15-50` 创建 `token_embd`、`output_norm`、`output`、每层 `attn_norm`、融合或分离的 QKV、`attn_out`、`attn_q_norm`、`attn_k_norm`、`ffn_norm`、`ffn_gate`、`ffn_down`、`ffn_up`。
3. 设备分配：`load_tensors` 计算
   - `i_gpu_start = max(n_layer_all + 1 - n_gpu_layers, 0)`
   - `act_gpu_layers = min(n_gpu_layers, n_layer_all + 1)`
   （`src/llama-model.cpp:1923-1924`）
   层号 `il ∈ [0, n_layer_all]`，其中 `n_layer_all` 是输出层。只有 `i_gpu_start ≤ il < i_gpu_start + act_gpu_layers` 的层进入 GPU（`src/llama-model.cpp:1927`）。
4. 重要结论：offload 计数单位是"重复层 + 输出层"。28 层模型的总可 offload 单位为 29。`-ngl 8` 实际是 7 个 Transformer 层 + 输出层；`-ngl 28` 时第 0 层仍在 CPU；`-ngl 29` 及以上才是全部 29 个单位。P1 中 `-ngl 99` 的日志 `29/29` 与此一致。
5. 输入层始终在 CPU（`src/llama-model.cpp:1938-1939` 注释与赋值），因此 `8/29` 不代表 8/29 的计算量，也不代表 8/29 的权重字节；设备上的层权重才决定计算位置，embedding 与跨设备激活拷贝仍发生。
6. KV Cache 放置：`llama_kv_cache` 构造函数在 `offload=true` 时用 `model.dev_layer(il)` 的 buffer type（`src/llama-kv-cache.cpp:214-218`）。若层在 GPU，则该层 KV 也在 GPU；部分 offload 时 KV 分布与层分布一致。
7. 日志 `offloaded X/Y layers to GPU` 位于 `src/llama-model.cpp:2122`，只是显示值；真实分配以 `get_layer_buft_list` 为准。

## 4. Prefill / Decode 路径

### 4.1 Prefill

- llama-bench：`test_prompt`（`tools/llama-bench/llama-bench.cpp:2139`）以 `n_batch` 为块，把随机 token（首 token 可为 BOS）按块提交 `llama_process(ctx, LLAMA_PROCESS_TYPE_DECODE, ...)`，全部 token 处理完后 `llama_synchronize`（2165）。
- 交互式：server `update_slots` 组 batch 后调用 `decode(int32_t &, int32_t)`（`tools/server/server-context.cpp:4629`），内部 `llama_process(..., LLAMA_PROCESS_TYPE_DECODE, batch)`（4659），再进入 `llama_context::decode`。
- 图中 `build_attn` 消费整段 Q/K/V，KV 写入由 memory context 在 `process_ubatch` 中完成（`src/llama-context.cpp:1827`）。
- GPU 侧大 batch 走 `mmq.cu` 的量化矩阵乘，CPU 侧走 `ggml_compute_forward_mul_mat`（`ggml-cpu.c:1341`）加多线程分块。

### 4.2 Decode

- llama-bench：`test_gen`（`llama-bench.cpp:2169`）从 `pos = seq_pos_max + 1` 开始，每次构造 1 个 token 的 batch，调用 `llama_process` 后立即 `llama_synchronize`（2189），共 `n_gen` 次。
- 指定 `-d D` 时，`llama-bench.cpp:2434-2469` 先用 `test_prompt(ctx, D, ...)` 建立深度为 D 的真实 KV，并缓存/复用 `llama_state_seq`，随后 `test_gen` 在该上下文上继续生成。
- 每步只处理 1 token，GPU 侧通常走 `mmvq.cu` 的 `mul_mat_vec_q`（706）；CPU 侧功耗/带宽受限，权重逐层流式读取。
- logits 仅对输出位置计算；llama-bench 不采样，token 用 `std::rand()` 代替（`llama-bench.cpp:2190`）。

## 5. llama-bench 计时语义

| 项目 | 实现 | 含义 |
|---|---|---|
| PP 计时 | `test_prompt` 整个 prompt 处理 + 同步（2471-2484） | 不含模型加载、不含采样 |
| TG 计时 | `test_gen` 连续 n_gen 次单 token + 每次同步（2486-2497） | 不含采样；含每次同步开销 |
| Warmup | PP 完整 prompt 一次；TG 1 token（2402-2429） | 默认开启，可通过 `--no-warmup` 关闭；warmup 不计入样本 |
| 重复 | `-r` 次，每次 `llama_memory_clear`（2431-2432） | 每次独立；`-d` 时复用已建深度的状态 |
| 吞吐 | `1e9 * (n_prompt + n_gen) / t_ns`（1535-1541） | PP/TG 分开时只有一个非零 |
| 统计 | 对 `samples_ns` 求均值/标准差（1531-1533） | `avg_ns`、`stddev_ns`；`avg_ts` 由逐次换算后统计 |
| 是否含加载 | 否 | 模型加载在测试循环之前 |
| 是否含采样 | 否 | 无 sampler，随机 token |
| 上下文深度 | 支持 `-d` | 真实建 KV 后测试 TG；`-p` 与 `-n` 是独立测试 |

因此：

- `-p 4096 -n 128` 是 4096-token PP 与"空上下文起步"的 128-token TG 两个独立测试，不是"4096 上下文上的 TG"。
- 要做"已有上下文 D 上的 Decode"，必须使用 `-p 0 -n 128 -d D`。
- llama-bench 与交互式 llama-cli 的差异：CLI 经本地 server 路径（`cli-context.cpp:350` → `server-context.cpp:4629`），包含 tokenizer、sampling、SSE 输出，计时由 server 统计（`server-context.cpp:2368-2369`）；llama-bench 是纯前向吞吐测量。

## 6. 交互式 CLI 的实际生成路径

1. `tools/cli/cli-context.cpp:350` `generate_completion` 构造 `/v1/chat/completions` 请求，通过 SSE 接收流式结果。
2. 内置 server 的 `update_slots`（`tools/server/server-context.cpp:3522`）在 `decode()`（4629）中调用 `llama_process(LLAMA_PROCESS_TYPE_DECODE, batch)`。
3. `llama_process`（`src/llama-context.cpp:5161`）转入 `llama_context::decode`（2147）→ `process_ubatch`（1827）→ `ggml_backend_sched_graph_compute_async`（3130）。
4. 采样：`common_sampler_sample`（`common/sampling.cpp:614`）在 server 侧选择 token；CLI 仅显示 `[ Prompt: X t/s | Generation: Y t/s ]`（`tools/cli/cli-context.cpp:657`）。
5. P1 的 `load_tensors: offloaded X/Y` 与 `slot print_timing` 日志正是该路径的产物。
