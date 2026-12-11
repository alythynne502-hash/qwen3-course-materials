# P5-E 质量与数值正确性报告

生成时间：2026-12-11
任务书：《P5 正式对比实验、消融实验与优化有效性验证开发任务书》
上游基线：llama.cpp b12855，commit `9a278b02b83d476d7c9758c8c91e32392f896e66`
P4 修复提交：`8326f614d1b0c48e64872dface44e1c115128d3a`

## 1. 目标与协议

验证 P4 选池修复不改变输出质量与数值语义：E1 单请求贪心生成的确定性与
逐 token 一致性；E2 并发解码下两版输出一致性（附固定提示词确定性对照）；
E3 并发解码路径的 top-k logprob 比较；E4 冻结 WikiText-2 语料上的困惑度
（3 个模型/后端条件）；E5 用带 `-v` 的真实日志核实请求的 KV 类型与
FlashAttention 状态确实生效。

统一生成参数：`temperature=0, top_k=1, top_p=1.0, min_p=0.0,
repeat_penalty=1.0`，`cache_prompt=false`，`ignore_eos=true`（E1 单请求除外，
按提示词自然停止），种子固定。线程配置 E1/E2/E3-np4 为 `-t 8 -tb 16`，
E3 np1 对照为 `-t 8 -tb 8`。E4/E5 的 PPL 使用整块口径（`ppl_stride` 默认 0、
`-c 512 --chunks 32` 与 `-c 2048 --chunks 8`），两版构建命令完全一致。
按 `configs/p5/quality_config.json` 的约定，logprob 差异只做描述性比较，
不人为设定通过/失败阈值。

## 2. E1 单请求确定性生成

7 个提示词（6 个 P3 质量提示 + 1 个合成长上下文）在 ORIG/OPT 各跑 2 次，
共 28 次生成。ORIG 自身两次、OPT 自身两次、ORIG 对 OPT 的 token 序列与
解码文本全部逐字一致；无空输出、无替换字符，最大重复 n-gram 为 2。

| 提示词 | 类别 | 生成长度 | ORIG 自身一致 | OPT 自身一致 | ORIG vs OPT | 文本一致 |
|---|---|---:|---|---|---|---|
| zh-explain-quant | explanation | 96 | 是 | 是 | 是 | 是 |
| en-summarize | summarization | 96 | 是 | 是 | 是 | 是 |
| en-code-sort | code | 96 | 是 | 是 | 是 | 是 |
| en-math | reasoning | 96 | 是 | 是 | 是 | 是 |
| en-factual | factual | 96 | 是 | 是 | 是 | 是 |
| en-longform | longform | 96 | 是 | 是 | 是 | 是 |
| synthetic-long-context | long-context | 128 | 是 | 是 | 是 | 是 |

结论：单请求贪心路径完全确定，修复未改变采样结果与文本。

## 3. E2 并发解码输出一致性

np4、每侧 5 轮、每轮 4 个队列（40 个请求/侧共 80 个），每轮提示词按
`7000 + 101k + 1000·rep` 轮换，两侧同一轮使用同一组 token id。ORIG 与
OPT 在**同一提示词、同一请求种子**下的输出 4 个队列全部 5/5 一致
（20/20 请求对，token 与文本均相同，长度 64）。

| 队列 | ORIG vs OPT 相等 | 长度（两版） |
|---|---|---:|
| q0 | 5/5 | 64 |
| q1 | 5/5 | 64 |
| q2 | 5/5 | 64 |
| q3 | 5/5 | 64 |

说明：官方协议每轮刻意更换提示词以避免前缀缓存与记忆效应，因此
`orig_within_equal`（同侧不同轮）按构造应为 0/4，首次分歧均在第 0 个
生成 token；它不是确定性检验。为补上这一点，另做固定提示词对照：
np4、4 个固定提示词（种子 4100–4103）、3 轮、每轮同提示词同请求种子。
两版各自 4/4 队列三轮输出完全相同（token 与文本），跨实现 3 轮×4 队列
12/12 相同。仅 1 个请求解码文本含 1 个 U+FFFD，但两版 token 与文本完全
相同，属分词/解码字节边界表现，不是并发不稳定。

## 4. E3 并发解码 top-k logprob 比较

np4、`-t 8 -tb 16`、每请求 32 个生成步、`n_probs=10`，4 个队列两侧各
一次。4 个队列的 token 序列全部相同，top-1 一致率 1.0；top-10 集合的
平均 Jaccard 重叠为 0.873–0.926，被选 token 的 logprob 绝对差均值
4.6×10⁻⁵–1.13×10⁻³、最大 0.0341；共同候选的最大 logprob 差最高 3.445；
无 NaN/Inf。np1、`-t 8 -tb 8` 对照（两版解码线程数相同）为**精确零差异**
（8 步，top-10 重叠 1.0，所有 logprob 差为 0）。

| 队列 | token 序列相等 | top-1 一致 | top-10 重叠 | 被选 logprob 差均值 | 被选差最大 |
|---|---|---:|---:|---:|---:|
| q0 | 是 | 1.0 | 0.926 | 4.71×10⁻⁴ | 0.0137 |
| q1 | 是 | 1.0 | 0.880 | 4.63×10⁻⁵ | 0.0013 |
| q2 | 是 | 1.0 | 0.873 | 1.13×10⁻³ | 0.0341 |
| q3 | 是 | 1.0 | 0.916 | 3.19×10⁻⁴ | 0.0097 |
| np1 对照 | 是 | 1.0 | 1.000 | 0 | 0 |

解释：np4 下 ORIG 的多序列纯解码走 batch 线程池（16 线程），OPT 走
decode 线程池（8 线程），线程数不同改变了浮点归约顺序，因而 top-k
logprob 出现 10⁻³ 量级差异，但贪心 top-1 全部相同；np1 对照把两版线程
数固定为 8 后差异精确为零。这与"修复只改选池、不改数学"的预期一致。

## 5. E4 困惑度（冻结语料）

条件：Qwen3-1.7B Q4_K_M CPU ngl0、1.7B Q4_K_M CUDA ngl99、
0.6B Q4_K_M CPU ngl0；WikiText-2 raw test，`-c 512 --chunks 32 -t 8
-fa on -ctk f16 -ctv f16 -s 42`，整块口径。6 次运行全部 `ok`。

| 条件 | ORIG PPL | OPT PPL | 标准误 | 日志 KV | FA | chunks/ctx |
|---|---:|---:|---:|---|---|---|
| 1.7B Q4 CPU | 16.3627 | 16.3627 | 0.67263 | f16/f16 | enabled | 32/512 |
| 1.7B Q4 CUDA ngl99 | 16.4878 | 16.4878 | 0.68112 | f16/f16 | enabled | 32/512 |
| 0.6B Q4 CPU | 20.3171 | 20.3171 | 0.75364 | f16/f16 | enabled | 32/512 |

两版在打印精度（4 位小数）下 PPL 与标准误完全相同，NLL 因而相同。
`-v` 日志直接给出一致证据，例如 CPU 条件：
`llama_kv_cache: size = 224.00 MiB (512 cells, 28 layers, 4/4 seqs),
K (f16): 112.00 MiB, V (f16): 112.00 MiB` 与
`llama_context: flash_attn = enabled`。

## 6. E5 KV 类型与 FA 生效证据

CUDA ngl99、`-c 2048 --chunks 8`，4 种 KV 组合×2 版，全部 `ok`。
日志中的 K/V 类型与请求值逐项吻合，FA 均为 enabled；两版 PPL 完全相同。

| 请求 KV | 日志 KV | KV 容量（日志 2048 cells/seq 口径） | FA | ORIG PPL | OPT PPL |
|---|---|---|---:|---:|---:|
| f16/f16 | f16/f16 | 224.00 MiB（K 112.00 + V 112.00） | enabled | 13.8743 | 13.8743 |
| q8_0/q8_0 | q8_0/q8_0 | 119.00 MiB（K 59.50 + V 59.50） | enabled | 13.8749 | 13.8749 |
| q8_0/q4_0 | q8_0/q4_0 | 91.00 MiB（K 59.50 + V 31.50） | enabled | 13.8264 | 13.8264 |
| q4_0/q4_0 | q4_0/q4_0 | 63.00 MiB（K 31.50 + V 31.50） | enabled | 17.4508 | 17.4508 |

E5 的作用是"请求参数确实生效"的日志核实，不是重新做质量推荐。该小样本
上 Q8 与 Q8/Q4 相对 F16 的变化在噪声内，而 V 用 q4_0 时 PPL 明显升高
（+25.8%），与 P3 的 KV 量化质量结论方向一致；P5 不据此新增推荐。
E5 与 E4 的 PPL 绝对值不可直接比较（上下文 2048 vs 512、chunks 8 vs 32）。

## 7. 结论与证据等级

| 结论 | 等级 | 证据 |
|---|---|---|
| 单请求贪心输出逐 token 不变 | 直接测量 | E1 28/28 一致，含文本 |
| 并发 np4 输出逐 token 不变 | 直接测量 | E2 20/20 请求对一致；固定提示词对照 12/12 |
| 并发解码 top-1 不变，top-k logprob 仅有归约顺序差 | 直接测量 + 机制对照 | E3 np4 4/4 序列相同；np1 同线程数精确为零差 |
| PPL 在两版间不变 | 直接测量 | E4 3 条件下 4 位小数相同，KV/FA 日志一致 |
| 请求的 KV 量化与 FA 确实生效 | 直接观测 | E5 8 次运行日志 K/V 类型逐项吻合，FA enabled |
| 修复未降低输出质量 | 支持性 | 上述 E1–E4 组合；不替代更大规模质量评测 |

未发现任何单请求或并发质量回退；未出现空输出、NaN/Inf 或崩溃。

## 8. 执行台账

| 阶段 | server/进程 | HTTP 请求 | 耗时 |
|---|---:|---:|---:|
| E1 | 2 个 server | 28 | 226 s |
| E2 | 2 个 server | 40 | 171 s |
| E2 固定提示词对照 | 2 个 server | 24 | 约 2 min |
| E3 | 4 个 server（np4×2、np1×2） | 10 | 44 s |
| E4 | 6 个 perplexity 进程 | — | 366 s |
| E5 | 8 个 perplexity 进程 | — | 64 s |

- 全部阶段 `ok`，0 失败、0 超时、0 无效响应。
- E4/E5 首轮未加 `-v`，KV/FA 字段为空；补采时仅重跑 E4/E5（`--only`），
  E1–E3 原始产物未改动，汇总由首轮 E1–E3 与补采 E4/E5 合并。
- 质量实验是数值/文本一致性检验，不依赖墙钟，后台负载只影响耗时。

## 9. 局限

- 贪心、单种子、7 个提示词；不构成采样多样性或长文质量的完整评测。
- E2 官方协议的轮换提示词使"同侧跨轮相等"不适用，已用固定提示词对照
  补充；对照仍为 3 轮、4 队列，非大规模重复。
- E3 的 logprob 差异来自线程数（16 vs 8）导致的归约顺序，未穷举其他
  线程组合；按任务书要求仅描述，不设阈值。
- E4 为整块 PPL（非滑窗），上下文 512、32 块；E5 为 2048/8 块，两者
  数值不可互比。
- E5 的 q4_0/V 质量下降只作方向性旁证，样本小，不进入推荐配置。

## 10. 交付物

- `results/p5/quality/summary.json`（E1–E5 状态、耗时与汇总）
- `results/p5/quality/generation/{generation_raw.json,comparisons.json}`
- `results/p5/quality/concurrent/{orig,opt}_raw.json,comparisons.json,
  determinism_supplementary.json`
- `results/p5/quality/logits/{orig,opt}_np4_raw.json,logits_compare.json`
- `results/p5/quality/ppl/ppl_compare.csv`、`ppl/raw/*.log`、
  `ppl/kv_effectiveness.json`、`ppl/kv_evidence_raw/*.log`
- 日志：`logs/p5_quality.log`、`logs/p5_quality_e4e5.log`、
  `logs/p5_e2_determinism.log`
- 脚本：`scripts/p5/run_quality_regression.py`、
  `scripts/p5/diag_concurrent_determinism.py`（补充对照）
