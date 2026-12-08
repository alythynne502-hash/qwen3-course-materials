# P3 指标与统计口径

## 1. 吞吐

- `avg_ts`：llama-bench JSON 中的平均 token 吞吐（tokens/s）。
- `stddev_ts`：同一次进程内多次 repetition 的标准差，只代表进程内波动。
- 每个条件跑 3 个独立进程（process pass）。**主描述值是 3 个进程均值的中位数**，不是把所有 repetition 混在一起。
- 不完整条件（少于 3 个成功进程）不补零，报告中注明实际进程数。

## 2. 重复性

```
cv = sd(process_means) / mean(process_means)
relative_range = (max - min) / mean
```

`cv` 为空表示只有一个成功进程。进程内 SD 单独保留，不冒充机器级重复性。

## 3. 加速比

- `speedup_vs_F16 = median_quant / median_F16`，同一模型、后端、工作负载下配对。
- `speedup_vs_Q4_K_M` 同理。
- 缺少配对基准时不计算，不用 0 或 1 代替。

## 4. 工作负载命名

- `ppN`：prefill N 个 token，`-p N -n 0`。
- `tg128_d0`：无 prompt 的独立 decode，`-p 0 -n 128 -d 0`。
- `tg128_dD`：在深度 D 处 decode，`-p 0 -n 128 -d D`。
- 所有 llama-bench 条件固定 `-b 2048 -ub 512 -t 6 -r 5 -nopo 1`；KV 条件固定 `-fa on`。

## 5. 质量

- PPL：`llama-perplexity -f <fixed corpus> -c <ctx> --chunks 32 -b 2048 -ub 512 -ngl 99 -fa on -s 42`。
- 语料：WikiText-2 raw test，固定 revision，UTF-8 文本，保留原始顺序，删除空行，保留文章标题。
- `evaluated_tokens = chunks_completed × (n_ctx - 1)`；不同模型/量化必须使用相同文本与 token 范围。
- `nll = ln(ppl)` 为平均 NLL。
- 质量预算（1%/3%/5%）是描述性场景：在测得 PPL 相对变化不超过预算的条件中选 decode 最快者，不是验收门槛。

## 6. KV 容量

- 理论值：`layers × kv_heads × (head_dim_k × bpe_k + head_dim_v × bpe_v) × cells`。
- 实际值：`llama-cli -v` 日志的 KV summary 总 MiB。
- 同时记录 CPU/CUDA buffer、峰值 RSS、峰值 GPU 显存。
- 实际值包含 allocator 与对齐开销，不能把差值全部归因于量化。

## 7. 共享机器

本机同时运行用户的训练任务，P3 不终止、不抢占、不强制独占 GPU。每个 benchmark 进程记录开始/结束时间、GPU 显存与利用率前后值；若内存不足或进程失败，失败行保留在 CSV 中。吞吐绝对值受共享负载影响，因此优先使用同批次内的相对比较。
