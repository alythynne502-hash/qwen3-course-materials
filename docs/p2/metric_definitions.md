# P2 指标定义

本文件定义 P2 所有 CSV/报告使用的指标。未实测的值一律为 `null`，不得用 0 代替。

## 1. 吞吐与延迟

| 指标 | 定义 | 单位 | 来源 |
|---|---|---|---|
| PP throughput | Prefill 阶段 token 数 / 该阶段耗时 | tokens/s | llama-bench `avg_ts`（测试类型 `prompt_processing`） |
| TG throughput | Decode 阶段生成 token 数 / 该阶段耗时 | tokens/s | llama-bench `avg_ts`（测试类型 `token_generation`） |
| PP latency | 处理整个 prompt 的墙钟时间 | ms | `samples_ns` / 1e6 |
| TG latency per token | 单 token 平均耗时 | ms/token | 1e3 / TG throughput |
| Total generation time | n_gen 个 token 的总耗时 | ms | `avg_ns` / 1e6（TG 记录） |
| Wall time | 一次 llama-bench 进程的总耗时（含加载） | s | 执行记录 |

llama-bench 的吞吐按 `1e9 * (n_prompt + n_gen) / t_ns` 计算（`tools/llama-bench/llama-bench.cpp:1535-1541`），PP/TG 分开测试时只有一个非零。计时不含模型加载、不含采样；每步 TG 在 `test_gen` 内同步（`llama-bench.cpp:2189`）。

## 2. 加速比与并行效率

- `Speedup(t) = Throughput(t) / Throughput(1)`：只允许同模型、同量化、同测试类型、同 prompt/generation、同线程语义的行相比。
- `Parallel efficiency(t) = Speedup(t) / t`。这里的 `t` 是逻辑线程数；在 P/E 异构与 SMT 条件下它只是线程扩展效率，不代表物理核心利用率。
- `PP_speedup(k) = PP(k) / PP(0)`，`TG_speedup(k) = TG(k) / TG(0)`：offload 实验用同一次 CUDA 构建的 `-ngl 0` 作为基准。
- 参考实验的 CPU→GPU 加速比只在模型、量化、线程数、prompt、generation 完全一致时计算。

## 3. 上下文与 KV Cache

| 指标 | 定义 | 说明 |
|---|---|---|
| configured_context_capacity | `-c` 指定的上下文容量 | 预分配上限，不等于使用量 |
| actual_prompt_tokens | tokenizer 后的 prompt token 数 | 不是字符数 |
| actual_generated_tokens | 实际生成 token 数 | 不是 `-n` 请求值（可能提前 EOS；bench 中等于 n_gen） |
| actual_context_depth | prompt + 已生成 token 的当前有效长度 | `-d` 实验的 D 为真实 prefill 深度 |
| theoretical_kv_bytes | `L × C × h_kv × (d_k × bytes_K + d_v × bytes_V)` | 理想值，不含 padding/对齐/元数据 |
| allocated_kv_bytes | llama.cpp 日志中的 KV buffer 大小 | 预分配容量，按实际 Tensor 类型计算 |
| used_kv_bytes | 当前有效 token 数对应的理论 KV 字节 | 由实际深度估算，不是分配值 |

P2 不把 `allocated_kv_bytes` 描述为当前 token 的实际使用量。

## 4. 计算量与带宽

| 指标 | 定义 | 单位 |
|---|---|---|
| FLOPs | 一次乘加计 2 FLOPs | FLOPs |
| Arithmetic intensity (AI) | 同一工作负载的估计 FLOPs / 估计字节数 | FLOP/byte |
| Effective bandwidth | 估计的**整个工作负载**字节数 / 实测工作负载时间 | GB/s |
| Estimated-to-microbenchmark ratio | 有效带宽 / 同一设备的微基准参考带宽 | 无量纲 |
| Roofline reference | 以微基准带宽画参考线 `FLOP/s = AI × BW`；计算峰值缺失时只画该线 | FLOP/s 或 tokens/s |
| Transfer time | 传输字节 / 实测有效带宽 | s |

- "Effective bandwidth" 是模型假设下的估计值，不是硬件计数器实测 DRAM/GDDR 流量。
- 不能把"每 token 字节 × 实测 tokens/s"简单套到 prefill：prefill 在 batch 内复用权重，应按整个 prompt 的估计字节与耗时计算。
- 微基准带宽是**经验参考**，不是严格上界或下界；比值 > 1 可能来自模型低估、缓存复用、访问模式/字节定义差异或运行状态差异，不能单独证明计算受限。
- Q4_K_M 不等于所有 Tensor 都是 4 bit；权重字节以 GGUF Tensor 的实际 storage bytes 为准。逻辑参数量与 GGUF 存储元素数不同（`tie_word_embeddings` 时需扣除 output 权重）。
- Roofline 使用适用的计算精度；缺少官方峰值时保留参数化形式，不编造峰值。

## 5. 硬件微基准

| 指标 | 定义 |
|---|---|
| CPU Copy/Scale/Add/Triad 有效带宽 | 每次重复的字节数 / 耗时，按操作定义读/写字节 |
| GPU D2D 有效带宽 | 拷贝字节数（读+写） / CUDA Event 时间 |
| H2D/D2H 有效带宽 | 传输字节数 / 对应计时（pinned 用 Event + 同步，pageable 同时记录主机墙钟） |
| 监测开销 | `(T_on - T_off) / T_off`，T 为同一条件的 wall time 或总耗时；报告中明确采用的定义 |

微基准结果不代表官方 STREAM 分数，也不等于硬件 DRAM 总线峰值。

## 6. 资源采样

| 指标 | 级别 | 说明 |
|---|---|---|
| process_cpu_percent | 进程 | psutil 进程 CPU 占用（可超过 100%，按单核百分比） |
| system_cpu_percent | 系统 | 整机 CPU 占用 |
| per_logical_cpu_percent | 系统 | 每个逻辑 CPU 的占用 |
| process_rss_bytes | 进程 | 进程常驻内存 |
| system_available_memory_bytes | 系统 | 可用物理内存 |
| gpu_utilization_percent | 设备 | nvidia-smi 的设备利用率；不等于 SM Occupancy |
| gpu_memory_used_mib / total_mib | 设备 | 设备级显存，不是进程独占 |
| gpu_temperature_c / power_w / clocks | 设备 | 可获取时记录 |

Windows WDDM 下 nvidia-smi 的设备利用率与显存是设备级采样，受桌面与其他进程影响；采样最大值不称为瞬时硬件峰值。

## 7. 证据分级

| 等级 | 含义 |
|---|---|
| 直接测量 | 本机真实实验/日志/微基准直接得到 |
| 间接证据 | 多个实测结果一致指向，但未直接观测硬件计数器 |
| 理论推测 | 由模型与公开参数推导，未在本机验证 |
| 当前无法确认 | 缺少工具或权限，明确保留 |
