# Qwen3 推理体系结构分析（llama.cpp b12855）

## 1. Qwen3 计算图

源码：`src/models/qwen3.cpp`（b12855）。

| 步骤 | 源码位置 | 实际实现 | 说明 |
|---|---|---|---|
| Embedding | qwen3.cpp:76 → llama-graph.cpp:2778 | `build_inp_embd(model.tok_embd)` | token → hidden |
| 位置编码 | qwen3.cpp:79,105,110 → llama-graph.cpp:1837 | `build_rope` | Q/K 旋转位置编码 |
| KV 输入 | qwen3.cpp:81 → llama-graph.cpp:3451 | `build_attn_inp_kv()` | 绑定当前 KV cache |
| 每层 RMSNorm | qwen3.cpp:91 → llama-graph.cpp:1985 | `LLM_NORM_RMS` | attention 前归一化 |
| Q/K/V 投影 | qwen3.cpp:99 → llama-graph.cpp:2035 | `build_qkv` | 支持融合或分离 QKV |
| QK-Norm | qwen3.cpp:102,107 | `attn_q_norm` / `attn_k_norm`，`LLM_NORM_RMS` | Qwen3 特有，逐 head 维度归一化 |
| RoPE | qwen3.cpp:105,110 | `build_rope` | 作用于 Q 与 K |
| GQA Attention | qwen3.cpp:116 → llama-graph.cpp:3478 | `build_attn(..., wo, Q, K, V, ...)` | `n_head_kv < n_head` 时共享 KV |
| 输出投影 | qwen3.cpp:116 | `wo` | attention 输出 → hidden |
| 残差 | qwen3.cpp:124 | `ggml_add(cur, inpSA)` | attention 残差 |
| FFN Norm | qwen3.cpp:128 | `LLM_NORM_RMS` | FFN 前归一化 |
| SwiGLU FFN | qwen3.cpp:133 → llama-graph.cpp:2150 | `build_ffn(up, gate, down, LLM_FFN_SILU, LLM_FFN_PAR)` | gate/up 并行，SILU 门控 |
| 残差 | qwen3.cpp:141 | `ggml_add(cur, ffn_inp)` | FFN 残差 |
| Final Norm | qwen3.cpp:151 | `output_norm` + RMSNorm | 最终归一化 |
| lm_head | qwen3.cpp:61 | `build_lora_mm(model.output, cur)` | hidden → vocab logits |

要点：

- 两个 Qwen3 模型都由同一实现加载：`load_arch_hparams`（qwen3.cpp:3）按 `n_layer=28` 与 `n_embd` 区分 0.6B（1024）和 1.7B（2048），因此两者的层数与图结构一致，宽度与 GQA 头数不同。
- Qwen3 在 Q/K 上各有一个 RMSNorm（qwen3.cpp:43-44、102、107），这是与 Llama 类模型的重要结构差异，增加少量逐元素计算与权重读取。
- FFN 为 SwiGLU 三投影：gate 与 up 从同一输入并行计算，down 再降维（qwen3.cpp:47-49、133-138）。
- 输出层权重若 GGUF 未单独提供，会复用 `token_embd`（qwen3.cpp:22-26，`TENSOR_DUPLICATED`）；两个实测 Q4_K_M 文件均带独立 output 权重，已由 tensor inventory 验证。

## 2. Prefill 与 Decode 的结构差异

| 维度 | Prefill | Decode |
|---|---|---|
| 输入 batch | S 个 token（按 `-b/-ub` 分块） | 1 token/步（llama-bench）；server 可并行多序列 |
| QKV 投影 | 大矩阵乘（S × d × 权重） | 矩阵-向量（1 × d × 权重） |
| Attention | 因果 S×S（按 KV 分块） | 1×C（C = 已有上下文 + 当前 token） |
| KV 写入 | 整段写入 | 每步追加 1 token |
| 计算/访存 | 计算密集度较高，GPU 易受益 | 访存受限，权重逐层流式读取 |
| 量化 kernel | `mmq`（mmq.cu:8 起的分派） | `mmvq`（mmvq.cu:706 `mul_mat_vec_q`） |

- Prefill 的 GPU 收益通常大于 Decode：前者有足够并行度摊薄 kernel 启动与权重读取；后者每步只做向量乘，GPU 大部分时间在等权重从显存读出。P1 观察到的 "PP 加速比 > TG 加速比" 与此一致，但 P2 不以复现具体倍数为目标。
- `-d D` 建深度时，llama-bench 执行的是 D 个真实 token 的 prefill，并保留 KV；随后 `-n N` 的每一步都读取这段 KV。因此 F2 的 `-d` 实验才是真正的"已有上下文深度上的 Decode"。
- llama-bench 的 PP 与 TG 是独立测试：`-p S -n N` 中 TG 从空上下文（或 `-d` 指定深度）开始，并不自动继承同一轮的 S-token 上下文。

## 3. CPU Backend

| 组件 | 源码 | 实际行为 |
|---|---|---|
| 线程池 | ggml/src/ggml-cpu/ggml-cpu.c:490 | 固定 n_threads，barrier 同步 |
| 线程入口 | ggml-cpu.c:3258 `ggml_graph_compute_thread` | 每个 worker 按图节点执行 |
| matmul | ggml-cpu.c:1341 `ggml_compute_forward_mul_mat` | 行/列分块，按 `n_threads` 切分 |
| 量化点积 | ggml/src/ggml-cpu/arch/x86/quants.c:2120 `ggml_vec_dot_q4_K_q8_K` | Q4_K × Q8_K 点积 |
| 运行期分派 | ggml-cpu.c / cpu-feats.cpp | 按编译与运行期 CPU 特性选择实现 |

注意事项：

- 本机 i7-13620H 支持 AVX2，但"支持 AVX2"不等于每个算子都走 AVX2 路径。`ggml` 会在初始化时打印 backends/CPU 特性，P2 会保存该日志作为证据；量化点积的具体分派还取决于 Tensor 类型与 kernel 选择。
- `-t` 只控制工作线程；异构 P/E 核的调度由 Windows 与线程亲和性决定。llama-bench 支持 `-C/--cpu-mask`（`tools/llama-bench/llama-bench.cpp:2381-2392` 设置 `ggml_threadpool_params` 的 `cpumask`），可用于 D3 的核心类型实验；本报告不假定任何逻辑 CPU 编号与 P/E 核的静态映射。

## 4. CUDA Backend 与调度器

| 组件 | 源码 | 实际行为 |
|---|---|---|
| 设备注册 | ggml/src/ggml-cuda/ggml-cuda.cu:3523 | `ggml_backend_cuda_graph_compute` 执行 CUDA split |
| 量化 matmul（大 batch） | mmq.cu:8 | 按量化类型选择 `mul_mat_q_case` |
| 量化 matmul-vector（Decode） | mmvq.cu:706 | `mul_mat_vec_q` |
| 图切分 | ggml/src/ggml-backend.cpp:1497 | 按张量所在后端切成多个 split |
| split 执行 | ggml-backend.cpp:2283 | 串行执行 split，跨后端插入拷贝 |
| 权重优先 | ggml-backend.cpp:1450 | 使用权重的算子优先放到权重所在后端 |
| 算子 offload | ggml-backend.cpp:831 | `ggml_backend_offload_op` 判定能否迁移 |

- 混合 offload 时，CPU split 与 GPU split 之间存在激活、logits 或 KV 相关的拷贝，触发点由 scheduler 在切分时决定。P2 不做逐算子 tracing，只依据真实吞吐、资源采样和微基准区分"传输/调度"与"计算"因素。
- 不要把 PCIe 微基准带宽直接当作推理时的实际 PCIe 流量；实际流量取决于 split 边界、batch 大小和是否 overlap。

## 5. KV Cache

源码：`src/llama-kv-cache.cpp`。

- 容量：构造参数 `kv_size`（context 容量）与 `type_k/type_v`（qwen3 默认 f16），每层创建 K/V 两个 3D Tensor（233-234）。
- 放置：`offload=true` 时，KV 使用该层权重所在设备的 buffer type（214-218）；`--no-kv-offload` 可强制在 CPU。
- 分配：每个 buffer type 一个 ggml context，统一分配（277-278），因此日志中的 KV 大小是预分配容量，不是当前 token 的实际占用量。
- 写入：`apply_ubatch`（1134）按 slot 写入新 token；`seq_add`（613）更新序列归属。
- 因此 P2 必须区分：`configured_context_capacity`（`-c`）、`actual_context_depth`（prompt + 已生成）、`allocated_kv_bytes`（预分配）、`used_kv_bytes`（当前有效 token 的估计值）。

## 6. Offload 的实际语义

- `n_gpu_layers` 的单位是"重复层 + 输出层"（28 层模型共 29 个单位，`src/llama-model.cpp:1923-1924`）。
- 分配窗口：`[n_layer_all + 1 - ngl, n_layer_all]`，从最后一层向前装 GPU；输入层固定在 CPU（1938-1939）。
- 因此：
  - `-ngl 8`：7 个 Transformer 层 + 输出层在 GPU，第 0–20 层在 CPU。
  - `-ngl 28`：第 1–27 层 + 输出层在 GPU，第 0 层在 CPU。
  - `-ngl 29`（或 99）：全部 29 个单位在 GPU。
- `8/29` 不等于 8/29 的计算量或字节数：每层权重大小不同（attention 与 FFN），且 embedding/lm_head 的字节占比与层不同。P2-B 会用 tensor inventory 计算真实权重字节比例。
- 部分 offload 时 KV 随层分布：GPU 层的 KV 在显存，CPU 层的 KV 在内存。

## 7. llama-bench 与交互式推理的区别

| 项目 | llama-bench | llama-cli（交互） |
|---|---|---|
| 入口 | 直接 `llama_process` | cli-context → 内部 HTTP server → `llama_process` |
| 输入 token | 随机 token（BOS 可选） | tokenizer 后的真实文本 |
| 采样 | 无，随机 token | `common_sampler_sample` |
| 计时范围 | 单次 PP 或 TG 前向 | server 统计 TTFT/生成速度，前端显示 |
| 上下文深度 | `-d` 显式支持 | 自然累积 |
| 模型加载 | 不计时 | 不计入生成阶段 |

P2 的正式性能数据以 llama-bench 为主（可重复、定义清晰），交互式路径仅用于 offload 证据与资源测量。
