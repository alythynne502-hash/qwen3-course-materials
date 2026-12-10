# P4-C 优化方向对比与源码优化设计

- 上游版本（固定）：`9a278b02b83d476d7c9758c8c91e32392f896e66`（b12855）
- 状态：方向对比已完成；C1 判定数据来自 E5（见第 6 节，E5 完成后回填）

## 1. 目标

在**不改变模型权重/架构/公式、不改变量化与 KV 精度、不改变采样与输出语义、不删除既有线程同步/内存安全/错误处理**的前提下，用独立实验证据回答：

1. 现有实现是否存在可被最小改动修正的线程池选择缺陷（C1 假设）；
2. 如果不成立或收益不可证，说明「不引入源码优化」的依据；
3. 明确本项目推荐的方向（线程/亲和、PP/TG 拆分、GPU offload、KV 量化）及各自证据来源。

## 2. 现状代码路径（b12855）

- `src/llama-context.cpp:1883`：`graph_compute(res->get_gf(), ubatch.n_tokens > 1)` —— 用 **ubatch 总 token 数** 判断是否「batched」。
- `src/llama-context.cpp:3106-3110`：`batched` 为真时选择 `cparams.n_threads_batch` 与 `threadpool_batch`，否则选择 `cparams.n_threads` 与 `threadpool`。
- 两个线程池仅在参数不匹配时分别创建（`common/common.cpp` 线程池初始化段）：batch 池立即运行，decode 池初始为 paused；batch 池为空时回退使用 decode 池（`src/llama-context.cpp:1381` 附近）。
- 全文件仅此一个 `graph_compute` 调用点（`scripts/p4/inspect_source.py` 探测结果存于 `results/p4/source_audit/source_probe.json`）。

推论：连续批处理（`-np N`）下，N 条序列各生成 1 token 的解码 ubatch 满足 `n_tokens = N > 1` 而 `n_seq_tokens = 1`，会被判为 batched，走 `-tb/threadpool_batch`，与 `-t`（"generation threads"）的文档语义和单序列解码路径（E2-A3 已验证单序列解码走 `-t`）不一致。

## 3. 候选方向对比

| 方向 | 证据 | 结论 | 是否需改源码 |
|---|---|---|---|
| 线程数扩展 | E2-A1：PP 在 12–16 线程饱和（188 t/s），TG 在 8–10 物理核见顶（21.6 t/s），16 线程超订 TG 降至 17.5 | 单请求默认 10 线程已近最优；无需改默认 | 否 |
| P/E 亲和 | E2-A2 + GetThreadGroupAffinity 直接验证：E4 仅 54/10.5 t/s（灾难），P12 173.6/19.3，默认 188.4/21.7 | 不建议默认绑核；E 核参与 PP 有收益 | 否 |
| PP/TG 线程拆分 | E2-A3：tb16/t8 → PP 194.8 / TG 21.0，单请求最优组合 | 已由 `-tb/-t` 覆盖，不需改源码 | 否 |
| C1 多序列解码线程池 | E5-C1 判定（本文件第 6 节） | 待回填 | 视证据 |
| GPU offload | P2/P3：CUDA ngl99 在 d4096 下远高于 CPU（Q4_K_M+Q4 KV：47.2 vs 9.3 t/s，P3 联合表）；P2 CPU/CUDA 全量对比 | GPU 可用时优先 offload；由 `-ngl` 即可实现 | 否 |
| KV/权重量化 | P3：CPU 1.7B 6.36 → 13.54 t/s（F16/F16 → Q3_K_M+Q4_0，2.13×） | 属于 P3 已交付能力，P4 只复用不重复 | 否 |

即：四个方向中，仅 C1 可能指向源码缺陷；其余均有现成参数面覆盖。

## 4. C1 假设与判定规则

- 假设 H1（batch 池主导）：多序列解码 ubatch 实际使用 `-tb` 的线程池。
- 假设 H0（decode 池主导）：多序列解码 ubatch 实际使用 `-t` 的线程池（语义正确）。
- 判别配置（E5，c=4，l=512，CPU）：
  - X = `-t 8 -tb 16`
  - Y = `-t 16 -tb 8`
  - NONE = `-t 8 -tb 8`
  - BOTH16 = `-t 16 -tb 16`
- 判定：以**线程池归属的匹配模式**为准——H1 要求 X≈BOTH16 且 Y≈NONE；H0 要求 X≈NONE 且 Y≈BOTH16；同时 |X−Y|≥5% 且每周期一致。若四者接近无法区分则 INCONCLUSIVE（不实施源码修改）。
- 说明：E5 原计划的「Y>X 符号规则」预设 16 线程在批解码下更慢；实测 4 序列并发的计算量是单序列的 4 倍，8 线程反而更快（见第 6 节），因此最终改用「锚点匹配 + 配对周期」判别，避免把符号假设带入结论。

## 5. 最小修改方案（仅在 H1 成立时实施）

```diff
-    const auto status = graph_compute(res->get_gf(), ubatch.n_tokens > 1);
+    const auto status = graph_compute(res->get_gf(), ubatch.n_tokens > ubatch.n_seqs_unq);
```

- 仅 1 行判定 + 1 行说明注释，`src/llama-context.cpp`。
- 语义：若一个 ubatch 内任一条序列携带多个 token（预填充/分块预填充/投机解码验证），`n_tokens > n_seqs_unq`，仍走 batch 池；仅当每条序列都只有 1 token（纯解码）时走 decode 池。
- 判据为何不用 `n_seq_tokens > 1`：`split_simple`（`n_stream == 1` 的单流路径）会把预填充 ubatch 的 `n_seq_tokens` 也置为 1（`src/llama-batch.cpp:662` → `ubatch_add(idxs, idxs.size(), false)`），从而把单序列 prefill 误切到解码池。E7 首版已实测该回退（PP −10%）并归档（`results/p4/e7/V1_PREDICATE_NOTE.json`）。
- 默认配置（`-t == -tb`，且未显式区分）下两池参数一致、行为等价，因此默认路径零语义变化；只有显式设置 `-tb ≠ -t` 且并发解码时才改变线程池选择。
- 不改 API、不改数据结构、不改线程池创建逻辑、不新增配置项。

## 6. C1 判定结果（已完成）

**E5 首轮（顺序执行）**：`results/p4/e5/processed/c1_verdict.json` → INCONCLUSIVE。
- X(t8/tb16)=24.60 t/s（CV 2.1%），Y(t16/tb8)=24.34（CV 3.1%），BOTH16=24.68（CV 2.4%），NONE(8/8)=18.24（CV 13.1%）。
- NONE 块运行期间后台 CPU 45%→74% 且 PP/TG 同步下降约 27%，属时段漂移，锚点不可用；X、Y 差值仅 −1%，无法判定。

**C1 配对实验（X/Y/N/Z 每周期交错，3 周期 × 3 reps，同端口连续重启）**：
`results/p4/e5/c1_ab/summary.json`

| 配置 | 线程 | 解码 TG t/s | CV | 周期 0/1/2 TG |
|---|---|---|---|---|
| X | t8/tb16 | 7.68 | 16.0% | 7.85 / 6.77 / 8.41 |
| Z | 16/16 | 7.43 | 14.9% | 6.96 / 6.67 / 8.65 |
| Y | t16/tb8 | 10.81 | 9.4% | 9.89 / 10.88 / 11.65 |
| N | 8/8 | 10.95 | 7.0% | 10.00 / 11.20 / 11.65 |

- X−Z=+3.4%，Y−N=−1.3%，X−N=−29.9%，Y−Z=+45.5%，X−Y=−28.9%；
- 三个周期均满足「X≈Z、Y≈N」（h1 匹配 3/3，h0 匹配 0/3）。

**判定：BATCH_POOL_GOVERNS（H1 成立）**。并发解码 ubatch 实际使用 `-tb` 线程池；`-t` 在并发解码中完全未生效。4 序列批解码下 8 线程比 16 线程快约 29%，因此常用调优组合 `-t 8 -tb 16` 的解码吞吐被错误地压低约 29%。

决策：实施第 5 节的一行修改，并进入 P4-D 构建与 E7 对照。

## 7. 影响面

- 服务器：`llama-server` 连续批处理路径（`-np > 1`）与 `llama-cli` 并发解码。
- 后端：仅涉及 CPU 线程池选择；CUDA 图计算线程数同样由 `set_n_threads_fns` 设置，但阈值修复不影响 kernel 语义与结果。
- 正确性：不改变计算图、算子、精度与采样；输出应逐 token 一致（E7 以 content sha1 验证）。
- 性能：单请求解码与纯预填充不受影响（最终判据下 np1 预填充仍随 `-tb`，v2 探针 tb16 165 vs tb4 114 t/s）；预期的收益仅出现在「多序列并发解码 + 显式 tb≠t」场景。

## 8. 风险与缓解

| 风险 | 说明 | 缓解 |
|---|---|---|
| 线程池争用 | decode 池此前可能长时间 paused，唤醒开销 | llama.cpp 已有 pause/resume 机制；E7 度量 TTFT/TG 验证无退化 |
| 混合批次 | 批内既有预填充又有解码序列时 `n_tokens > n_seqs_unq`，仍走 batch 池（保守） | 语义上更合理；预填充本就该用 batch 线程 |
| prefill 误路由 | `split_simple` 下 `n_seq_tokens == 1`，若以其为判据会把单流 prefill 切到解码池（E7 v1 实测 PP −10%） | 改用 `n_tokens > n_seqs_unq`；探针与 v2 E7 验证 np1 PP 随 `-tb` |
| 超订回归 | 若某用户依赖 tb 控制并发解码线程数，行为会变化 | 文档说明；默认 t==tb 不受影响；E5/E7 量化前后差异 |
| 投机解码 | 验证阶段 ubatch 含多 token 序列 | `n_tokens > n_seqs_unq` 仍走 batch 池，与修复前一致 |
| 不可复现 | 后台负载导致吞吐漂移 | 交错 A/B、5+ reps、报告 CV；不宣称小于噪声的收益 |

## 9. 回滚方案

- 恢复该行为 `ubatch.n_tokens > ubatch.n_seqs_unq` → `ubatch.n_tokens > 1` 即可（1 行判定 + 注释）；
- 不涉及数据/配置迁移，回滚无状态残留。

## 10. 验证计划

1. E5-C1：吞吐判别（本文件第 4 节规则）。
2. E7：同提交、同工具链、同编译选项，构建 `build-p4-cpu/build-p4-cuda`，与原 `build-cpu/build-cuda` 交错 A/B（A B / B A），2 warmup + ≥5 reps；覆盖 CPU/CUDA、np1/np4、l512/l4096、Q4/Q8；记录 PP/TG/TTFT/TPOT/RSS/VRAM/util 与 content sha1。
3. 上游 ctest：`test-thread-safety`、`test-llama-context`、`test-llama-context-model` 及相关测试。
4. 课程 P1–P3 回归：CPU/CUDA、1.7B/0.6B、F16/Q8_0/Q4_K_M、KV 默认、offload 基本路径。
5. 正确性：np1 场景 sha1 两侧逐字节一致；np4 场景受并发批处理固有非确定性影响（同构建同提示亦分歧），以 token 计数、文本非退化与 np1 一致性作为语义判据；失败/超时/OOM 全部保留。

执行结果（已收口，详见 `P4_G_E7_COMPARISON.md`、`P4_H_REGRESSION.md`）：判据修正后 E7 达到预期（CPU np4 TG +57.3%、TPOT −36.1%；np1/CUDA 无回归）；ctest 相关项通过（模型下载 fixture 以本地模型替代）；P1–P4 共 217 项课程测试通过；16 组原版/优化版输出逐字节一致。

## 11. 预期收益与边界

- 若 H1 成立：并发解码在「t 小、tb 大」的常用调优组合下应接近「t 大」的吞吐（Y≈NONE 模式），即把 `-tb` 从解码路径移除；量化收益以 E7 实测为准。
- 不宣称：超过噪声下限的通用加速；对默认配置的加速；改变单请求性能；改变精度或输出。

## 12. 与任务约束的符合性

- 上游提交固定，不升级、不替换依赖；
- 不改权重/量化/KV/采样/分词/输出语义；
- 不删除既有同步、内存安全、错误处理、资源释放与测试；
- 改动最小（1 行）且有独立证据门槛，达不到门槛则不实施；
- 不新增框架/门禁；重负载串行执行并记录后台负载。

## 13. 工作量与里程碑

| 步骤 | 内容 | 前置 |
|---|---|---|
| C1 | E5 判定 | E5 完成 |
| D | 若成立：1 行修改 + 报告 | C1 |
| E | 仅在独立证据支持时追加第二个优化，否则记录「无」 | D |
| F | offload 扩展研究（复用 P2/P3） | 并行 |
| G | 双构建 + E7 交错 A/B | D |
| H | ctest、课程回归、最终报告 | G |
