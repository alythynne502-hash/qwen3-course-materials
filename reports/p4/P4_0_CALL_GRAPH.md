# P4-0 调用链审计

- 对象：llama.cpp b12855（`9a278b02b83d476d7c9758c8c91e32392f896e66`）
- 目的：确认 Prefill、Decode、CPU 线程、GPU 卸载四条真实调用链，为 P4-A/B 的测量与后续源码优化提供可核对路径。
- 说明：以下行号均指 b12855 源码；本阶段未修改任何源码。

## 1. Prefill 调用链

```mermaid
flowchart TD
    A["llama-server update_slots<br/>server-context.cpp:3613-3633<br/>按 n_batch 切块"] --> B["llama_process<br/>llama.h:1110 / llama-context.cpp:5161"]
    B --> C["llama_context::decode<br/>llama-context.cpp:2147"]
    C --> D["memory->init_batch<br/>llama-context.cpp:2262<br/>kv-cache.cpp:738-770"]
    D --> E["split_simple / split_equal<br/>llama-batch.cpp:631 / 665<br/>每片 <= n_ubatch"]
    E --> F["ubatch 循环<br/>llama-context.cpp:2349-2375"]
    F --> G["process_ubatch<br/>llama-context.cpp:1827<br/>构图"]
    G --> H["graph_compute(gf, n_tokens > 1)<br/>llama-context.cpp:1883"]
    H --> I["batched=true：n_threads_batch + threadpool_batch<br/>llama-context.cpp:3106-3110"]
    I --> J["ggml_backend_cpu_set_threadpool<br/>llama-context.cpp:3116 / ggml-cpu.cpp:260"]
    J --> K["ggml_backend_sched_graph_compute_async<br/>llama-context.cpp:3136 / ggml-backend.cpp:2554"]
    K --> L["compute_splits：CPU/CUDA 切分<br/>ggml-backend.cpp:2283"]
    L --> M["CPU: ggml_graph_compute (OpenMP)<br/>ggml-cpu.c:3555+"]
    L --> N["CUDA: ggml_backend_cuda_graph_compute<br/>ggml-cuda.cu:3523"]
```

关键事实：

- 调用方（server）以 `n_batch` 为上限把提示词分块提交（`tools/server/server-context.cpp:3613-3633`）；llama-bench 的 prompt 测试同样经 `llama_process(..., LLAMA_PROCESS_TYPE_DECODE, ...)`（`tools/llama-bench/llama-bench.cpp:2139-2167`）。因此 ENCODE/DECODE 类型不区分预填与生成。
- ubatch 切分在 KV 初始化阶段完成：单序列 `split_simple`，多序列 `split_equal`（`src/llama-kv-cache.cpp:738-770`）。
- `process_ubatch` 内唯一阶段判定是 `ubatch.n_tokens > 1`（`src/llama-context.cpp:1883`），Prefill ubatch 通常 >1，故走 batch 线程池。
- 若 `-tb` 未设置或参数与 `-t` 相同，batch 池回退为 decode 池（`common/common.cpp:1813-1855`；`src/llama-context.cpp:1377-1381`），Prefill 仍使用 `n_threads_batch`（其值等于 `n_threads`）。
- OpenMP 构建下，真正执行计算的是每次图执行的并行区，线程池提供掩码/参数；亲和性按 OpenMP 线程序号施加（`ggml-cpu.c:3555+`）。

对 P4 的含义：Prefill 的线程数与亲和性已完全可配置，P4-A 只需测量；不能把“增加 `-tb`”视为创新。

## 2. Decode 调用链

```mermaid
flowchart TD
    A["llama-server decode<br/>server-context.cpp:4629<br/>（或 llama-bench test_gen:2169）"] --> B["llama_process<br/>llama-context.cpp:5161"]
    B --> C["llama_context::decode<br/>llama-context.cpp:2147<br/>单序列 1 token / 并发 N token"]
    C --> D["init_batch 切分<br/>kv-cache.cpp:738-770<br/>split_simple 或 split_equal"]
    D --> E["process_ubatch<br/>llama-context.cpp:1827"]
    E --> F["graph_compute(gf, n_tokens > 1)<br/>llama-context.cpp:1883"]
    F --> G{"n_tokens == 1 ?"}
    G -->|"是：单序列解码"| H["n_threads + threadpool<br/>llama-context.cpp:3106-3110"]
    G -->|"否：多序列并发解码"| I["n_threads_batch + threadpool_batch<br/>同样是 batched=true"]
    H --> J["backend sched / CPU/CUDA 计算"]
    I --> J
```

关键事实：

- 单序列生成每步只提交 1 个 token（`tools/llama-bench/llama-bench.cpp:2169-2195`；server 的 slot 解码同样按步聚合）。
- 并发槽位（`-np N`）下，一个解码步会包含 N 个序列各 1 个 token，`ubatch.n_tokens = N > 1`，因此被判为 batched，使用 `n_threads_batch` 与 batch 掩码。
- 这是候选 C1 的来源：阶段选择基于 token 数而非“是否生成”。其性能影响必须通过 E5 实测确认，不能凭源码直接断言缺陷。
- Decode 与 Prefill 共用 `decode()`、`init_batch()`、`process_ubatch()` 与 `graph_compute()`，唯一分叉在 `n_threads/threadpool` 选择。

对 P4 的含义：E2-A3 需要在单序列 Decode 下测 `-t/-tb` 组合；E5 需要并发 Decode 下单独观察 `-t/-tb` 差异，才能量化 C1。

## 3. CPU 线程调用链

```mermaid
flowchart TD
    A["-t / -tb<br/>arg.cpp:1508 / 1515"] --> B["postprocess_cpu_params<br/>arg.cpp:907-911 / common.cpp:309-329"]
    B --> C["common_context_params_to_llama<br/>common.cpp:1740-1760"]
    C --> D["ggml_threadpool_params_from_cpu_params<br/>common.cpp:1789-1803"]
    D --> E["common_threadpools::init<br/>common.cpp:1813-1855<br/>参数不同才建第二池"]
    E --> F["ggml_threadpool_new_impl<br/>ggml-cpu.c:3471-3552"]
    F --> G["llama_attach_threadpool<br/>common.cpp:1854 / llama-context.cpp:1377"]
    G --> H["graph_compute 选择池 + 线程数<br/>llama-context.cpp:3106-3110"]
    H --> I["ggml_graph_compute OpenMP 并行区<br/>ggml-cpu.c:3555+"]
    I --> J["每线程亲和性/优先级<br/>ggml-cpu.c:2683-2763, 3400-3412"]
```

要点：

- `-t` 与 `-tb` 都已存在；`-tb` 缺省继承 `-t`（`common/arg.cpp:907-911`）。
- 两个池是否真正分离取决于参数是否不同（线程数、掩码、strict、prio、poll 任一不同都会创建第二池）。
- Windows 掩码通过 `SetThreadAffinityMask` 施加，64 位限制；strict 模式每 worker 绑一个 CPU，非 strict 给整掩码。
- OpenMP 开启意味着“线程池 worker”不是持久线程；测量线程数效应时应关注 OpenMP 并行区行为。
- llama-bench 强制两阶段同线程数并只挂一个池（`tools/llama-bench/llama-bench.cpp:2153,2175,2381-2397`），这是 P2 数据无法覆盖 A3 的根本原因。

## 4. GPU 卸载调用链

```mermaid
flowchart TD
    A["-ngl / --n-gpu-layers<br/>arg.cpp:2795"] --> B["common_model_params_to_llama<br/>common.cpp:1694-1698"]
    B --> C["llama_model_load_from_file ≈ load_tensors<br/>llama-model.cpp:1840"]
    C --> D["设备切分：按可用显存或 tensor_split<br/>llama-model.cpp:1836-1930"]
    D --> E["i_gpu_start / act_gpu_layers<br/>最后 ngl 个层单元含输出层<br/>llama-model.cpp:1923-1930"]
    E --> F["get_layer_buft_list 决定每层 buffer<br/>llama-model.cpp:1930+；输入层强制 CPU"]
    F --> G["构图回调：小 ubatch/全卸载钉层<br/>llama-context.cpp:3247-3259"]
    G --> H["sched 切分与跨后端拷贝<br/>ggml-backend.cpp:2283-2360"]
    H --> I["CUDA 计算<br/>ggml-cuda.cu:3523"]
```

要点：

- `-ngl` 是层单元数量，不是权重比例；`n_gpu_layers >= n_layer_all + 1` 才会包含输出层。
- 输入层始终在 CPU；其余层按 `get_layer_buft_list` 决定后端。
- 多 GPU 默认按可用显存切分，可用 `tensor_split` 覆盖；本机单 GPU，不涉及。
- 小 ubatch（<32）或全量卸载时，`norm/l_last` 会被钉到层设备，属于既有启发式，改动需 A4/E5 证据。
- 卸载与线程链在 `graph_compute` 处汇合：线程池只影响 CPU 后端执行的图分片，GPU 分片由 CUDA 后端执行。

## 5. 四条链的关系与测量切入点

| 链 | 入口 | 关键分叉 | P4 测量切入点 |
|---|---|---|---|
| Prefill | server 批量提交 / llama-bench prompt | `n_tokens>1` → batch 池 | `-tb/-Cb`、`-ub`、深度（A3/A4） |
| Decode | server 每步 token / llama-bench gen | 单序列 1 token vs 并发 N token | `-t/-C`、并发（A1/A3/E5） |
| CPU 线程 | `-t/-tb/-C/-Cb` | 池是否分离；OpenMP 并行区 | 线程数、掩码、strict/prio/poll（A1/A2/A3） |
| GPU 卸载 | `-ngl/-ts/-dev` | 层放置；sched 切分 | 卸载比例、CPU-GPU 边界（A4/E5） |

- 四条链最终都汇聚到 `ggml_backend_sched_graph_compute_async`（`src/llama-context.cpp:3136`；`ggml/src/ggml-backend.cpp:2554`）。
- CPU 线程配置只作用于 CPU 后端的图分片；GPU 卸载比例决定分片边界。因此 E2 的线程/亲和性实验应在固定 `-ngl` 下比较，E5 的并发实验需分别固定 CPU-only 与 CUDA 最大卸载。
- 并发场景下，Decode 的 token 数等于活跃槽位数，直接触发 Prefill 链的线程选择规则（C1）；这是 E5 与 E2 的关键交叉点。

## 6. 调用链证据索引

完整逐步骤表（含输入/输出/备注）见 `results/p4/source_audit/call_chains.csv`；源码文件职责清单见 `results/p4/source_audit/source_inventory.csv`。
