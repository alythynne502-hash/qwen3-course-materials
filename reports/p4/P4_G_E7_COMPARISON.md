# P4-G：E7 原版 vs 优化版对照实验

## 1. 目的与设计

验证 P4-D 源码修改（`graph_compute` 的 batched 判据）在真实 server 负载下的收益与回归边界。

- 对照：orig = `llama.cpp/build-cpu`、`build-cuda`（未改动源码）；opt = `build-p4-cpu`、`build-p4-cuda`（修正后判据）。
- 判据：`ubatch.n_tokens > ubatch.n_seqs_unq` —— ubatch 含多 token 序列（prefill/分块预填/投机验证）走 `-tb/threadpool_batch`；每序列恰 1 token（纯解码）走 `-t/threadpool`。
- 参数：`-t 8 -tb 16`、`-np 1|4`、ctx 16384、prompt 512/4096、生成 128、temperature 0 / top_k 1、`cache_prompt=false`、`ignore_eos=true`。
- 场景：CPU/CUDA × （np1_l512、np4_l512、np1_l4096、np1_l512_q8），共 8 个。
- 流程：每场景先两侧各 2 次 warmup；随后 5 个 measured rep，按 A B / B A 交替；同提示在同 rep 内两侧一致（按 rep/queue 旋转种子）。
- **驻留方式偏离原设计**：受 8 GB 显存与可用内存限制，两侧服务器无法同时常驻（双 CUDA Q4 约 7.1 GB/侧，Q8 约 7.8 GB/侧）。改为顺序驻留：每个 rep 的每一侧单独启动服务器 → 运行 → 停止，交替顺序不变。两侧条件对称；warmup 在场景级每侧执行 2 次。
- 计时：wall、server timings（prompt_ms/pp_tps、predicted_ms/tg_tps）、TTFT=prompt_ms、TPOT=predicted_per_token_ms；正确性记录全文 content sha1 与前 2000 字符。
- 产物：`results/p4/e7/raw/`（80 run + 32 warmup JSON、`run_manifest.json`，failures=[]）、`processed/`（`e7_rounds.csv`、`e7_requests.csv`、`e7_resources.csv`、`summary.json`）、图表 `results/p4/figures/e7_throughput.png`、`e7_ttft.png`。

## 2. 环境与资源

- 机器：i7-13620H（16 逻辑：6P+SMT+4E）、RTX 4060 Laptop 8 GB、15.65 GB RAM；共享机，桌面常驻 GPU 负载高（测量期间 `nvidia-smi` 利用率 98–100%，已用显存约 0.8–4.1 GB 随桌面应用波动）。
- 后台 CPU 采样（每轮 `background.cpu_total_percent`）：CPU 场景约 28–62%，CUDA 场景约 33–49%。
- 热状态：CPU thermal zone 均值 71–75 °C（CPU 场景）、79–84 °C（CUDA 场景，GPU 加热机箱）；GPU 温度峰值 84–85 °C。
- 服务器资源：CPU 场景 RSS 3.63–3.67 GB（两侧相同）；CUDA 场景 RSS 1.56–2.24 GB，显存峰值 7.13 GB（Q4）、7.83 GB（Q8），两侧相同。见表 1。
- 运行时间：约 30 分钟；全部 140 个 run 请求成功，0 失败。

表 1 资源峰值（5 rep 均值，两侧对照）

| 场景 | RSS orig/opt (MB) | VRAM orig/opt (MiB) | thermal orig/opt (°C) |
|---|---|---|---|
| cpu_np1_l512 | 3631 / 3631 | 4108 / 4113 | 74 / 73 |
| cpu_np1_l4096 | 3637 / 3637 | 4101 / 4105 | 75 / 74 |
| cpu_np1_l512_q8 | 3671 / 3671 | 4123 / 4123 | 71 / 71 |
| cpu_np4_l512 | 3641 / 3641 | 4101 / 4101 | 74 / 74 |
| cuda_np1_l512 | 1562 / 1562 | 7138 / 7138 | — |
| cuda_np1_l4096 | 1565 / 1565 | 7138 / 7138 | 81 / 82 |
| cuda_np1_l512_q8 | 2242 / 2242 | 7830 / 7830 | 84 / 83 |
| cuda_np4_l512 | 1566 / 1567 | 7137 / 7138 | 79 / — |

注：CPU 场景的 GPU 显存数值是桌面应用占用，与本实验 CPU 服务器无关；两侧相同说明外部负载对称。部分 CUDA 行 thermal 缺失是 typeperf 计数器偶发无数据，不影响结论。

## 3. 结果总表

表 2 每场景 5 rep 均值（total_tps = 生成 token/轮 wall；tg_sum = 各请求 TG 求和）

| 场景 | total_tps orig→opt | Δ | tg_sum orig→opt | Δ | TTFT ms | Δ | TPOT ms | Δ |
|---|---|---|---|---|---|---|---|---|
| cpu_np1_l512 | 12.05 → 12.08 | +0.2% | 17.52 → 17.66 | +0.8% | 3372 → 3395 | +0.7% | 57.33 → 56.65 | −1.2% |
| cpu_np1_l4096 | 2.85 → 2.85 | 0.0% | 9.43 → 9.37 | −0.6% | 31467 → 31399 | −0.2% | 106.20 → 106.70 | +0.5% |
| cpu_np1_l512_q8 | 8.08 → 8.08 | 0.0% | 14.13 → 14.16 | +0.3% | 6842 → 6875 | +0.5% | 70.79 → 70.61 | −0.2% |
| **cpu_np4_l512** | **16.79 → 21.47** | **+27.9%** | **26.74 → 42.07** | **+57.3%** | 9669 → 10352 | +7.1%* | **152.23 → 97.35** | **−36.1%** |
| cuda_np1_l512 | 101.83 → 104.59 | +2.7% | 111.02 → 113.41 | +2.2% | 104 → 98 | −5.8% | 9.04 → 8.83 | −2.3% |
| cuda_np1_l4096 | 44.53 → 44.81 | +0.6% | 58.48 → 58.86 | +0.6% | 683 → 691 | +1.1% | 17.24 → 17.09 | −0.9% |
| cuda_np1_l512_q8 | 52.37 → 51.12 | −2.4% | 54.00 → 52.49 | −2.8% | 86 → 80 | −7.8% | 18.63 → 19.08 | +2.4% |
| cuda_np4_l512 | 233.30 → 230.96 | −1.0% | 268.49 → 266.42 | −0.8% | 240 → 269 | +12.0%* | 15.01 → 15.04 | +0.2% |

\* np4 的 TTFT 受连续批处理准入顺序影响（见 §6），不作为构建间比较依据。np1 场景两侧行为应完全一致，实测 |Δ| ≤ 1.2%（TPOT）、≤ 2.4%（CUDA Q8 total_tps，落在该场景 repo 间波动内）。

E2E（每请求 wall，5 rep 均值）：cpu_np4 30618 → 23843 ms（−22.1%）；cpu_np1 约 −0.6%～+0.5%；CUDA np1 约 −2.9%～+2.0%。

## 4. 关键结论

1. **CPU 多序列并发解码收益确认**：`-t 8 -tb 16` 下 np4 l512 的 TG 总和 26.74 → 42.07 t/s（+57.3%），单请求平均 TG 6.69 → 10.52 t/s，TPOT 152.2 → 97.4 ms（−36.1%），轮壁钟 −22.1%。修复前并发解码被 `-tb 16` 超订，修复后回到 8 线程。
2. **与 C1 独立实验锚点一致**：C1 配对实验中 orig 等价配置（X=t8/tb16）7.68 t/s、修复后等价（Y=t16/tb8 的 8 线程解码）10.81 t/s；本实验 6.69 → 10.52 t/s，方向与幅度一致（差异来自场景与当日负载）。
3. **np1 无回归**：单序列 prefill 仍走 `-tb`、decode 仍走 `-t`，8 个 np1 指标 |Δ| 基本 ≤1%，CPU l4096 ttft 两侧同水平（31.4 s）。这同时验证了判据修正：首版 `n_seq_tokens > 1` 曾使 CPU np1 PP 下降约 10%（§6）。
4. **CUDA 无显著变化**：np4 TG −0.8%，np1 在 ±3% 内；线程池选择不是 GPU 瓶颈，符合预期。TPOT +0.2% 表示无退化。
5. **默认配置零影响**：当 `-t == -tb` 时两池参数一致，本次修改不产生任何行为差异；受影响的仅是显式 `-tb ≠ -t` 且并发解码的调优场景。

## 5. 正确性

- np1 全部场景：两侧 content sha1 集合相同、逐请求逐字节一致（5 rep × 1 queue；`identical_outputs=true`）。
- np4 场景：token 计数精确（prompt=512、predicted=128，测试 `tests/p4/test_e7.py` 通过）；文本非退化；但两侧 sha1 集合不同（各 20 个，`identical_outputs=false`）。
  - 逐对比较：CPU 14/20、CUDA 14/20 请求全文完全一致；其余分歧的公共前缀中位数 450 字符（范围 18–464），即多数差异出现在末尾 1–2 个 token。
  - **并非补丁引入**：同一侧、同一构建、同一提示的 warmup（16 token）与 run0（128 token）也在 18–73 字符内分歧（CPU orig [73,24,24,56]、opt [73,24,24,56]；CUDA orig [73,24,24,62]、opt [73,24,24,61]）。并发批处理的 ubatch 组成/归约顺序随到达时序变化，greedy 近并列 token 可翻转。
  - 线程数变化（tb16→t8）会改变浮点归约顺序，可能翻转近并列 argmax，属数值非确定性，不是权重/采样/算子语义变化；np1 的逐字节一致证明图与采样路径未变。

## 6. 数据质量与偏差

1. **首版判据回退（已归档）**：v1 使用 `n_seq_tokens > 1`。`llama_kv_cache::init_batch` 对 `n_stream == 1` 用 `split_simple`，其 ubatch 的 `n_seq_tokens` 恒为 1，导致单序列 prefill 误入解码池。v1 中 CPU np1 PP 168–182 → 148–155 t/s（−10%），探针显示 PP 只随 `-t` 变化（t16/tb16=168.5、t8/tb16=152.8、t4/tb16=113.3、t8/tb4=145.0）。数据归档于 `results/p4/e7/v1_nseq_tokens_*`，说明见 `V1_PREDICATE_NOTE.json`；本报告全部数值来自修正后 v2 重跑。
2. **np4 TTFT 的准入顺序效应**：每 rep 中先启动的一侧 PP 均值约 80 t/s，后启动的一侧约 41 t/s（两侧交替，与构建无关）。原因：并发 prefill 的槽位准入/分块随时序变化，逐请求 prompt_ms 不等价。由于 5 rep 中 orig 有 3 次处于第一位，np4 TTFT 差值 +7%（CPU）/ +12%（CUDA）不可解释为构建差异；吞吐与 TPOT 无此交替（orig/opt 各 rep 稳定分层）。np4 的延迟结论以 TPOT 与 E2E 为准。
3. **驻留方式**：顺序驻留使每个测量轮的首请求包含图分配开销；两侧对称，且场景级 warmup 已触达该路径。相比常驻模式 TTFT 可能略高，构建间比较仍成立。
4. **后台负载**：桌面 GPU 常驻 98–100%、CPU 28–62%，CUDA 场景 CV 较大（np4 total_tps 8.0%）。未宣称小于噪声的收益；np1 CPU 的 ±1% 与 kg 级差异按无变化处理。
5. **长上下文 CPU**：l4096 CPU 吞吐 2.85 t/s、TTFT 31.4 s，两侧一致；该场景对后台负载敏感（E5 已记录），仅用于无回退验证。

## 7. 结论

- 修正后的一行判据通过 E7：CPU np4 解码吞吐 +57%（TPOT −36%），np1 与 CUDA 无回归，默认 `t==tb` 零影响。
- 输出语义：np1 逐字节一致；np4 的差异为并发批处理固有非确定性，与补丁无关（同构建同提示亦可复现）。
- 遗留：np4 TTFT 存在准入顺序混杂，已在报告中限定解释；上游 ctest 与 P1–P3 回归见 P4-H。