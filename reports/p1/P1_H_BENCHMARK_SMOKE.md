# P1-H llama-bench 冒烟基准报告

## 1. 目标

用真实 `llama-bench` 对 6 个配置做冒烟级测量，验证 CPU/CUDA 产物在固定参数下可重复运行、原始 JSON 可解析、提示处理（PP）与 token 生成（TG）可区分；不把本阶段数据当作正式性能基线。

## 2. 参数与命令

```powershell
"D:\Program Files\Python311\python.exe" qwen3-course-materials\scripts\p1\run_benchmark_smoke.py
```

统一参数：`-p 128 -n 32 -t 6 -r 3 -o json`；`-ngl` 按用例取 0/8/99。模型为 Qwen3-1.7B/0.6B Q4_K_M。

用例：

| 用例 | 模型 | 构建 | 请求 ngl |
| --- | --- | --- | ---: |
| H1 | 1.7B | CPU | 0 |
| H2 | 1.7B | CUDA | 0 |
| H3 | 1.7B | CUDA | 8 |
| H4 | 1.7B | CUDA | 99 |
| H5 | 0.6B | CPU | 0 |
| H6 | 0.6B | CUDA | 99 |

## 3. 实测结果（2026-12-07，每用例 3 次重复的均值）

| 用例 | 后端 | 请求/报告 ngl | 测试类型 | tokens | 均值 t/s | 标准差 t/s | 墙钟 s |
| --- | --- | ---: | --- | ---: | ---: | ---: | ---: |
| H1 | CPU | 0 / 0 | PP | 128 | 186.40 | 4.74 | 7.384 |
| H1 | CPU | 0 / 0 | TG | 32 | 27.08 | 0.75 | 7.384 |
| H2 | CUDA | 0 / 0 | PP | 128 | 415.17 | 31.54 | 5.632 |
| H2 | CUDA | 0 / 0 | TG | 32 | 27.95 | 0.53 | 5.632 |
| H3 | CUDA | 8 / 8 | PP | 128 | 492.29 | 42.15 | 4.801 |
| H3 | CUDA | 8 / 8 | TG | 32 | 36.90 | 0.88 | 4.801 |
| H4 | CUDA | 99 / 99 | PP | 128 | 2542.75 | 117.68 | 2.989 |
| H4 | CUDA | 99 / 99 | TG | 32 | 59.13 | 1.21 | 2.989 |
| H5 | CPU | 0 / 0 | PP | 128 | 505.61 | 10.02 | 2.982 |
| H5 | CPU | 0 / 0 | TG | 32 | 68.90 | 5.03 | 2.982 |
| H6 | CUDA | 99 / 99 | PP | 128 | 4881.89 | 485.33 | 1.699 |
| H6 | CUDA | 99 / 99 | TG | 32 | 121.05 | 0.81 | 1.699 |

12 条归一化记录全部 `status=success`，原始 JSON 均解析成功（每用例 2 条记录，对应 PP 与 TG）。

## 4. 相对比值（同模型、同测试类型、同线程）

| 对比 | PP 比值 | TG 比值 |
| --- | ---: | ---: |
| H2 / H1（1.7B CUDA ngl0 / CPU） | 2.23 | 1.03 |
| H3 / H1（1.7B 部分 offload 8 层 / CPU） | 2.64 | 1.36 |
| H4 / H1（1.7B 全 offload / CPU） | 13.64 | 2.18 |
| H6 / H5（0.6B 全 offload / CPU） | 9.66 | 1.76 |

说明：

- 提示处理阶段收益远大于逐 token 生成，符合批处理矩阵运算更适合 GPU 的预期。
- H2/H1 的 PP 比值 2.23 且 TG 仅 1.03，存在 GPU 共享与预热/噪声影响；该行不用于正式结论。
- H4/H6 的 PP 标准差偏大（117.68、485.33 t/s），与桌面应用同时占用 GPU、显存/频率波动一致。

## 5. 字段语义

- `backend` 取自 llama-bench 原始 JSON 的 `backends` 字段（本机为 `CPU` 或 `CUDA`）。
- `reported_gpu_layers` 是 llama-bench 记录并报告给后端的 `n_gpu_layers`（即请求值，可能被后端裁剪），**不是**实际 offload 层数。
- llama-bench 的 JSON 不提供实际 offload 层数，脚本将 `actual_offloaded_layers` 置空，不用请求值顶替；实际层数由 P1-G 的 llama-cli 日志单独证明（G3 = 8/29）。
- 实测 `-ngl 99` 在 29 个可 offload 层上被裁剪为 29；llama-bench 的 `n_gpu_layers` 显示 99 是请求值。

## 6. 与 P1-G 的关系

P1-G 验证功能与真实 offload；本例验证固定参数下的吞吐量级。两者趋势一致：部分 offload（8 层）已带来明显提升，全量 offload 提升最大；0.6B 快于 1.7B。因 GPU 与桌面应用共享，绝对数值不能直接作为后续优化的正式基线。

## 7. 结果文件

- `results/p1/benchmark/benchmark_results.csv`（12 条归一化记录）
- `results/p1/benchmark/H*_raw.json`（原始 llama-bench JSON）
- `results/p1/benchmark/H*_stdout.txt` / `H*_stderr.txt`
- `results/p1/benchmark/H*_execution.json`（命令、退出码、墙钟、重复次数）
- `results/p1/benchmark/run_benchmark.log`

## 8. 验收对照

| 验收项 | 状态 | 证据 |
| --- | --- | --- |
| 6 个用例真实运行 | 通过 | 6× exit 0，12 条记录 |
| PP/TG 区分 | 通过 | n_prompt/n_gen 分别标记 |
| 原始 JSON 保留 | 通过 | `H*_raw.json` |
| 请求与实际 offload 未混淆 | 通过 | actual 为空，另有 P1-G 证据 |
| 速度对比可计算 | 通过 | 第 4 节同条件比值 |
| 噪声如实披露 | 通过 | 标准差与共享 GPU 说明 |

## 9. 结论

P1-H 冒烟基准完成：全部用例成功，量级关系合理（全量 offload > 部分 offload > CPU；0.6B > 1.7B）。正式基线需在 GPU 独占、空闲内存充足的条件下另行测量，属于 P2 范围。
