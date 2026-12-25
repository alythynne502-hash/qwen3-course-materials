<div class="cover">
  <div class="cover-course">课程设计报告</div>
  <div class="cover-title">基于CPU-GPU异构架构的Qwen3大语言模型<br/>推理性能分析与优化</div>
  <div class="cover-title-en">Performance Analysis and Optimization of Qwen3 Large Language Model Inference on Heterogeneous CPU-GPU Architectures</div>
  <table class="cover-meta">
    <tr><td>课程名称</td><td>计算机组成与体系结构</td></tr>
    <tr><td>学生姓名</td><td>安玲玉 熊可昕</td></tr>
    <tr><td>学　　号</td><td>2024141530124 2024141530097</td></tr>
    <tr><td>完成日期</td><td>2026年12月</td></tr>
  </table>
</div>

<div class="frontmatter">

# 摘要

大语言模型在个人计算机上的推理性能，受限于CPU核间异构、GPU显存容量、PCIe带宽与运行时线程调度等多重因素。本文以Qwen3-0.6B与Qwen3-1.7B为对象，在Intel i7-13620H与NVIDIA GeForce RTX 4060 Laptop组成的单机异构平台上，围绕“架构性能分析—配置优化—源码级优化”三个层次开展可复现实验。架构层面测量CPU/CUDA后端、线程数、P核/E核亲和性、GPU offload层数与上下文深度的交互，并用内存与PCIe微基准解释吞吐边界；配置层面系统评估7档权重量化与4种KV Cache组合在体积、困惑度、容量和吞吐上的权衡；源码层面从llama.cpp的ubatch线程池选择出发，定位原始判据`n_tokens > 1`把多序列纯解码误判为batch的缺陷，先以候选判据`n_tokens > n_seqs_unq`开展正式配对实验，再针对共享token反例改为`n_seq_tokens_total > n_seqs_unq`，形成5文件、+136/−6行的最小补丁。正式配对实验（候选修复版本）表明，在CPU、512输入、4并发条件下，优化版吞吐中位数由23.09提升至23.93 tokens/s，比值1.042，10,000次bootstrap 95%置信区间[1.012, 1.074]，10/10对同向，精确Wilcoxon p=0.002，TPOT下降7.2%，E2E下降4.0%；CUDA条件未检测到明确差异。最终语义补丁的独立复现方向为正，但样本仅3对（PM1比值1.012，95% CI [0.976, 1.043]），且使用不同的预构建GGUF工件，未确认候选配对实验同量级收益。本文同时保留Q5/Q3权重量化负向结果、KV Q4质量损失与上游未合并等边界，强调结论的条件性与证据等级。

**关键词：** 大语言模型推理；CPU-GPU异构；Qwen3；量化；KV Cache；线程池；llama.cpp；性能可复现性

# Abstract

Large language model (LLM) inference on personal computers is jointly constrained by heterogeneous CPU cores, GPU memory capacity, PCIe bandwidth, and runtime thread scheduling. This report studies Qwen3-0.6B and Qwen3-1.7B on a single-node heterogeneous platform consisting of an Intel Core i7-13620H CPU and an NVIDIA GeForce RTX 4060 Laptop GPU. The work follows a three-level methodology: architectural performance characterization, configuration optimization with existing weight and KV-cache quantization, and a source-level fix. At the architectural level, we measure CPU/CUDA backends, thread counts, P-core/E-core affinity, GPU offload depth, and context depth, and explain the observed ceilings with memory and PCIe microbenchmarks. At the configuration level, seven weight-quantization levels and four KV-cache combinations are evaluated for model size, perplexity, KV capacity, and throughput. At the source level, we identify the upstream predicate `n_tokens > 1` that misclassifies multi-sequence decode ubatches as batch work. We first evaluate a candidate fix `n_tokens > n_seqs_unq` in the paired validation experiment, then replace it with `n_seq_tokens_total > n_seqs_unq` after constructing a shared-token counterexample, yielding a minimal five-file patch (+136/−6 lines). In the formal paired experiment on CPU with 512-token inputs and four concurrent requests, median throughput of the candidate version increases from 23.09 to 23.93 tokens/s (ratio 1.042, 10,000-sample bootstrap 95% CI [1.012, 1.074], 10/10 pairs positive, exact Wilcoxon p=0.002), TPOT decreases by 7.2%, and end-to-end latency decreases by 4.0%. No clear difference is detected on CUDA. An independent reproduction of the final patch shows a positive direction but uses only three pairs and a different prebuilt GGUF artifact (PM1 ratio 1.012, 95% CI [0.976, 1.043]); it does not confirm a gain of the same magnitude as the candidate version. Negative results for Q5/Q3 weight quantization, KV-cache Q4 quality loss, and the unmerged upstream status are retained. All conclusions are reported with explicit evidence levels and boundary conditions.

**Keywords:** LLM inference; CPU-GPU heterogeneity; Qwen3; quantization; KV cache; thread pool; llama.cpp; performance reproducibility

<div class="toc-page">

# 目录

<!--TOC-->

</div>

</div>

<div class="body">

# 第1章 绪论

## 1.1 研究背景

大语言模型（Large Language Model, LLM）的推理已从数据中心扩展到个人计算机和工作站。与服务器环境不同，单机异构平台同时受到四类约束：CPU性能核与能效核的调度差异、GPU显存容量与带宽、CPU-GPU之间的PCIe传输瓶颈，以及推理运行时内部的线程池与批处理策略。对于参数量较小的Qwen3-0.6B与Qwen3-1.7B，模型权重可以部分或全部放入8 GB显存，但长上下文、多并发与量化组合仍会改变计算与访存的平衡[1,2]。因此，单纯报告一个“tokens/s”数值不足以说明优化是否有效，必须回答“在什么硬件、什么配置、什么负载、以什么统计证据成立”。

课程项目要求在一台机器上完成基线复现、性能剖析、优化实现与可复现实验，并区分个人贡献与上游代码。本文选择llama.cpp作为运行时[8]，原因是它同时提供CPU与CUDA后端、GGUF量化格式[9]、连续批处理（continuous batching）与可读的线程调度代码，适合把“配置层优化”和“源码层优化”放在同一实验框架内比较。

本研究的核心现象来自一个具体的调度缺陷：原始实现在提交计算图时使用`ubatch.n_tokens > 1`判断是否启用batch线程池。多序列纯解码时，每个序列各贡献一个token，ubatch的token总数大于1，于是被误判为Prefill式batch工作，转而使用`-tb`指定的较大线程池。该误判不一定造成崩溃，却可能引入额外的线程同步与调度开销。正式配对实验采用候选修复`n_tokens > n_seqs_unq`，它在普通多序列解码上能区分“多个单token序列”与“多token序列”；但当若干序列共享同一个token时，`n_tokens`会小于序列-token对总数，候选判据仍会漏判。最终语义补丁以`n_seq_tokens_total > n_seqs_unq`修正该共享序列边界。本文将该问题拆解为可证伪的假设，并通过配对实验、消融、泛化与独立复现逐步收窄结论。

## 1.2 国内外研究现状

围绕LLM推理性能，已有研究大致可分为四条主线。

第一是**模型结构与注意力效率**。Transformer的自注意力[2]是推理的主要计算来源；分组查询注意力（GQA）[3]通过共享KV头降低KV Cache体积与带宽；旋转位置编码（RoPE）[4]支撑长上下文外推；RMSNorm[5]与SwiGLU类结构降低了归一化与前馈层的开销。FlashAttention-2[6]通过分块与工作划分提升GPU注意力效率。这些工作解释了“为什么decode阶段往往受显存带宽限制”，也为本文的KV Cache分析提供理论基础。

第二是**量化与压缩**。LLM.int8()[10]、GPTQ[11]、AWQ[12]与k-bit缩放律研究[13]分别从激活异常值、后训练量化、激活感知与比特宽度角度降低权重成本；KVQuant[14]针对KV Cache的离群值与长上下文进行低比特量化。GGUF[9]则把多种量化类型固化为可部署的文件格式。本文不重新发明量化算法，而是利用llama.cpp已有的F16、Q8_0、Q6_K、Q5_K_M、Q4_K_M、Q3_K_M、Q2_K与KV Cache量化选项，测量它们在Qwen3上的实际权衡。

第三是**系统与运行时优化**。Pope等[15]系统分析了Transformer推理的并行化、批处理与内存布局；连续批处理、PagedAttention类技术通过动态组批提高吞吐。llama.cpp[8]以C/C++实现CPU/CUDA/Metal等多后端，其`ubatch`、线程池与`n_tokens`/`n_seqs_unq`语义是本文源码分析的直接对象。OpenMP[16]提供了CPU共享内存并行的事实标准，但线程池的收益高度依赖任务粒度与同步成本。

第四是**性能测量方法学**。Georges等[18]与Hoefler等[19]指出，性能实验必须控制随机性、报告变异来源并使用统计推断；STABILIZER[17]强调用重复测量与稳健统计对抗噪声；Pineau等[20]给出了机器学习可复现性的报告规范。本文采用配对窗口、bootstrap置信区间、精确Wilcoxon检验与方向计数，并明确区分正式实验、探索性实验与单配对复现。

现有研究多聚焦于单一层面的算法或系统优化，较少在同一台个人计算机上同时回答“硬件/线程/offload如何影响”“量化如何权衡”“运行时谓词缺陷是否值得修复”三个层次的问题。本文的增量不在于提出全新的量化算法，而在于用一个可审计的实验链，把架构分析、配置选择与源码修复连接起来，并保留负结果与适用边界。

## 1.3 研究目标与问题

本文的目标是：在固定硬件与软件版本下，建立Qwen3单机推理的可复现性能基线，识别主要瓶颈，评估现有量化配置的收益与代价，并对ubatch线程池缺陷实现最小修复、量化其效果与不确定性。具体研究问题如下。

**RQ1（架构层）：** CPU与CUDA后端、线程数、P/E核亲和性、GPU offload层数与上下文深度如何影响Prefill与Decode吞吐？实测带宽能否解释观察到的上限？

**RQ2（配置层）：** 权重量化与KV Cache量化在模型体积、困惑度（PPL）、KV容量与吞吐之间形成怎样的权衡？在给定质量预算下应如何选择？

**RQ3（源码层）：** llama.cpp的ubatch线程池选择是否存在语义缺陷？能否用最小补丁修复，并在不改变数值结果的前提下降低多序列解码开销？

**RQ4（稳定性与可复现性）：** 修复带来的收益是否在重复实验、消融、泛化条件与独立复现中保持方向一致？其置信区间、效应量与适用边界如何？

四个问题对应“测量—选择—修复—验证”的闭环。本文不试图给出跨硬件的普适结论，而是给出在特定平台、特定版本、特定负载下的条件性结论，并把不能支持的强主张明确列为未成立。

## 1.4 实验平台与术语约定

本文中的“基线”指课程上游提交`9a278b02b83d476d7c9758c8c91e32392f896e66`（llama.cpp b12855，版本1.1.0-dev）构建的`llama-server`；“优化版”特指修复ubatch线程池谓词后的最终语义补丁版本`8f85082d29315553268693c570473cdf52484570`，其父提交为`51b2562cd0db941d14dd58b39ccdd84c3ecd1086`。正式配对实验使用的则是候选修复版本`8326f614d1b0c48e64872dface44e1c115128d3a`，其判据为`n_tokens > n_seqs_unq`；该候选版本在普通多序列解码上与最终版行为一致，但在共享token边界上仍会漏判，因此候选修复版的4.2%结果只归属于候选判据，不能直接写成最终语义补丁的收益。最终补丁复现随后在最终提交中以`n_seq_tokens_total > n_seqs_unq`替代候选判据，并单独进行了小样本复现。所有版本号、提交号与构建参数均记录在实验材料中。

术语约定如下。**Prefill**指对输入提示进行并行计算、填充KV Cache的阶段；**Decode**指逐token自回归生成阶段；**TTFT**为首token时延；**TPOT**为每输出token时延；**E2E**为端到端时延；**tokens/s**在本文中除非特别说明，均指聚合输出吞吐（所有并发请求的输出token数除以墙钟时间）。**n=5**表示5对配对窗口；**10/10**表示10对窗口中优化版均不低于基线；置信区间均为10,000次bootstrap中位数95%区间，未做多重比较校正，探索性条件不声称确证。

“证据等级”分为三类：**正式配对实验**（主配对条件与最终补丁复现，具备配对、区间与方向计数）、**消融/泛化实验**（消融与泛化实验，样本较少，用于边界探测）、**探索性测量**（架构/量化与并发探索实验的单批次或少量重复，用于机制解释与配置筛选，不作为正式收益声明）。这一分级在后续表格与结论中始终保留。

## 1.5 研究流程与报告组织

研究流程分为七个阶段。基础部署实验完成环境、模型与工具链准备；架构基线实验进行架构层性能剖析；量化权衡实验评估权重量化与KV Cache；并发探索实验定位线程池问题并进行探索性验证；候选配对实验实施正式配对实验、消融与泛化；最终补丁复现形成最小补丁、测试与独立复现；报告整理进行数据核验、图表整理与报告撰写。各阶段的证据边界与依赖关系如图1所示。

<figure>
<img src="figures/Mech06_research_flow.png" alt="P1-P7研究流程" />
<figcaption>图1 端到端研究流程、实验证据与工程边界（机制图）</figcaption>
</figure>

本文其余部分组织如下。第2章介绍Transformer解码、量化、Roofline与线程池语义，并说明统计协议；第3章给出硬件、软件、模型、指标与实验设计；第4章回答RQ1；第5章回答RQ2；第6章给出问题定位与补丁；第7章给出RQ4的效果、消融、泛化、复现与稳定性；第8章讨论适用边界与效度威胁；第9章总结并给出展望。附录给出补充图、复现命令与15条论文主张的核对摘要。

# 第2章 理论基础与性能模型

## 2.1 Qwen3模型结构与推理路径

Qwen3是稠密解码器架构的语言模型系列[1]。本文使用两个规模：Qwen3-0.6B与Qwen3-1.7B。两者均为28层，隐藏维度分别为1024与2048，前馈维度分别为3072与6144，注意力头数为16，KV头数为8，头维度128，词表大小151936；0.6B与1.7B的上下文长度分别为40960与32768。按存储元素计，1.7B模型包含2,031,739,904个元素，逻辑参数量为1,720,574,976；0.6B包含751,632,384个元素，逻辑参数量为596,049,920。逻辑参数量小于存储元素数，主要来自词表嵌入与输出层的共享/绑定以及量化元数据带来的计数差异，报告表格中统一以GGUF文件字节数与PPL为准。

Qwen3使用RMSNorm[5]进行归一化，使用SwiGLU类门控前馈结构，使用RoPE[4]注入位置信息，并采用GQA[3]降低KV头数。GQA使KV Cache的规模由“头数×头维度”降为“KV头数×头维度”，在本文模型中即为16→8，理论上是KV体积减半的重要因素。理解这一点对第5章的KV容量与吞吐分析至关重要。

## 2.2 Prefill与Decode的计算/访存形态

LLM推理分为两个形态迥异的阶段，如图2所示。

<figure>
<img src="figures/Mech02_prefill_decode.png" alt="Prefill与Decode" />
<figcaption>图2 Prefill与Decode阶段的权重读取和KV Cache访问形态（机制图）</figcaption>
</figure>

**Prefill**一次处理整个输入序列。矩阵乘的批维度为序列长度，权重与激活的复用率高，GPU的并行计算单元容易饱和；在CPU上，Prefill受限于核心数、SIMD宽度与内存带宽，但仍具有较高的算术强度。**Decode**每次只处理一个新token，却需要读取全部权重与不断增长的KV Cache。其算术强度低，性能通常由显存/内存带宽决定，而不是由浮点峰值决定。随着上下文深度增加，KV Cache读取量线性增长，decode吞吐下降。

这一区分解释了三类实验现象：第一，GPU在Prefill上的优势远大于Decode；第二，权重量化对Decode的收益通常大于对Prefill的收益，因为Decode是带宽受限；第三，KV Cache量化在长上下文下更有价值，但可能带来质量损失。第4、5章将分别用实测数据检验这些推论。

## 2.3 量化与GGUF格式

量化把浮点权重或KV Cache映射到更低比特的表示。按对象可分为**权重量化**与**KV Cache量化**，按时机可分为训练后量化与量化感知训练。本文只使用llama.cpp/GGUF已支持的训练后量化格式[8,9]。

权重量化格式包括：F16（16位浮点）、Q8_0（8位块量化）、Q6_K、Q5_K_M、Q4_K_M、Q3_K_M、Q2_K（K-quant系列，位数依次降低）。K-quant通过超级块与子块缩放降低量化误差；`_M`表示混合精度策略，对敏感层保留更高比特。KV Cache量化包括F16、Q8_0、Q4_0等，可分别设置K与V的类型，例如`q8_0/q8_0`、`q8_0/q4_0`、`q4_0/q4_0`。

量化的收益是减少模型体积与内存/显存占用、降低带宽需求；代价是数值误差，可能表现为困惑度上升、生成质量下降或长上下文退化。GGUF文件除权重外还包含元数据、对齐填充与量化尺度，因此文件字节数不等于“参数量×比特数/8”。本文在报告体积时使用实测文件字节数，并明确其包含元数据与对齐。

## 2.4 Roofline模型与带宽约束

Roofline模型[7]用“可达算力=min(峰值算力, 带宽×算术强度)”描述性能上限。对Decode阶段，算术强度约为每个权重元素参与的浮点运算数，通常远低于机器的拐点，因此性能近似等于“有效带宽/每token字节数”。对Prefill阶段，算术强度随序列长度增加，GPU更容易接近峰值算力。

在CPU-GPU异构系统中，带宽至少包括四级：CPU内存带宽、GPU设备内带宽、PCIe主机到设备（H2D）带宽、PCIe设备到主机（D2H）带宽。若模型全部放在GPU，Decode受GPU显存带宽约束；若部分层offload到CPU，则每token需要在CPU与GPU之间传输激活与KV，PCIe带宽成为新的瓶颈；若模型全部在CPU，则受内存带宽与核心间一致性约束。第4.6节的微基准将给出这四级的实测值，并据此解释offload的“先升后降”现象。

## 2.5 批处理、ubatch与线程池语义

llama.cpp把一次批处理拆分为若干ubatch。每个ubatch包含若干序列的token。设`n_tokens`为ubatch中的token总数，`n_seqs_unq`为其中唯一序列数，`n_seq_tokens_total`为各序列token数之和。对于“每个序列恰好一个token”的纯解码ubatch，三者满足：

<div class="formula">n_tokens = n_seqs_unq = n_seq_tokens_total</div>

对于包含多token序列的batch（例如Prefill或多个token的草稿），通常有`n_seq_tokens_total > n_seqs_unq`。上游代码在选择线程池时使用的是：

<div class="formula">graph_compute(..., ubatch.n_tokens &gt; 1)</div>

其隐含假设是“token数大于1即Prefill”。问题在于，多序列纯解码同样满足`n_tokens > 1`，于是被误判为batch工作并使用`-tb`线程池；但从语义上看，只有“某个序列贡献了多个token”才需要batch线程池。候选修复版的候选修复改用：

<div class="formula">n_tokens &gt; n_seqs_unq</div>

该判据在“每个序列各一个token”时可正确判为解码，但它仍以token行数为分子。若多个序列共享同一token，例如两行token关联的序列分别为`{0,1}`与`{0}`，则`n_tokens=2`、`n_seqs_unq=2`，候选判据为假，而序列0实际贡献了两个token，仍应启用batch线程。最终补丁复现因此记录`n_seq_tokens_total = Σ n_seq_id[i]`，并定义：

<div class="formula">needs_batch_threads() = (n_seq_tokens_total &gt; n_seqs_unq)</div>

这样纯多序列解码为假，使用`-t`；真正的Prefill以及共享token的ubatch为真，使用`-tb`。本文第6章将给出完整补丁、调用点与测试，避免仅凭名称推断。

线程池的收益来自并行，但并行有固定成本：任务分发、原子计数、条件变量唤醒、缓存一致性流量与尾部等待。当每个线程分到的任务很小时，固定成本可能超过并行收益。多序列纯解码的ubatch虽包含多个序列，但每个序列只有一个token，单个token的矩阵乘工作量有限；此时使用16线程的`-tb`可能不如8线程的`-t`。这就是本文的核心性能假设。

## 2.6 统计协议与证据分级

本文的正式实验采用**配对窗口**设计：在同一负载下交替运行基线与优化版，形成同分布条件下的配对观测；每个窗口内包含固定数量的请求，窗口级聚合吞吐作为观测单位。对每个条件计算优化版/基线的吞吐比值，报告中位数、10,000次bootstrap中位数95%置信区间、方向计数（多少对大于1）、精确Wilcoxon双侧p值与rank-biserial效应量。

选择这一协议的理由是：单次运行受后台进程、温度、页缓存与调度噪声影响；配对设计消去部分共同漂移；bootstrap区间不依赖正态假设；Wilcoxon检验适合小样本且不假设具体分布[18,19]。同时，本文明确：n=5时区间与p值的功效有限，不能把“不显著”解释为“无差异”；候选修复版与最终补丁的基线批次不同，不能合并统计；PM2/PM3为单配对，只报告点估计，不构造区间。

多重比较方面，主配对条件为预先指定的12个条件，报告原始p值，不宣称家族错误率控制；消融与泛化实验为消融与泛化，属于探索性分析，结论以方向与区间位置为主。所有负结果（Q5/Q3、KV Q4、CUDA中性、H2未定论）均保留，不因叙事需要删除。

## 2.7 Roofline估算示例

以Qwen3-1.7B Q4_K_M为例，GGUF文件约1.282 GB。忽略激活与KV，Decode每生成一个token至少要读取一遍权重，因此若有效带宽为B GB/s，Decode吞吐的上界约为B/1.282 tokens/s。架构基线实验以51.2 GB/s作为理论参照，则上界约39.9 tokens/s；实测4线程triad为20.089 GB/s，对应上界约15.7 tokens/s；量化权衡实验在6线程下测得Q4_K_M CPU Decode为21.60 tokens/s，介于两者之间，说明有效带宽高于4线程triad，但仍远低于理论峰值。该估算不构成因果证明，因为实际Decode还受反量化、SIMD、缓存命中与线程同步影响；它的价值在于给出数量级：CPU Decode的21.6 t/s并非“算力不足”，而是“带宽与开销共同限制”的合理区间。

对Q2_K，文件约0.84 GB，按20.089 GB/s估算上界约23.9 t/s，而实测33.15 t/s，说明低比特下的有效带宽/缓存复用更高，或triad低估了实际读带宽。对F16，文件约3.88 GB，按20.089 GB/s估算上界约5.2 t/s，实测8.13 t/s，同样高于下界。两个方向的偏差提醒我们：Roofline是上界模型，不是精确预测；当实测高于“triad下界”时，不能反推“带宽不重要”，而应检查triad的线程数、访问模式与缓存效应是否与实际Decode一致。第4.6节的微基准因此只用于解释趋势，不作为定量归因。

# 第3章 实验系统与实验设计

## 3.1 硬件平台

实验在单台笔记本电脑上完成，硬件配置如表1所示。CPU为Intel Core i7-13620H，10个物理核（6个性能核P-core与4个能效核E-core），16个逻辑线程，24 MB缓存，最高频率4.90 GHz[21]。内存为15.65 GiB。GPU为NVIDIA GeForce RTX 4060 Laptop，8188 MiB显存，计算能力8.9，3072个CUDA核心，128位显存位宽[22]。操作系统为Windows 11（10.0.26300 x64），显卡驱动610.91，CUDA运行时13.2。

<p class="tabcap">表1 实验硬件平台</p>

| 组件 | 型号/规格 | 关键参数 |
|---|---|---|
| CPU | Intel Core i7-13620H | 10核（6P+4E）/16线程，24 MB缓存，最高4.90 GHz[21] |
| 内存 | 笔记本DDR（双通道） | 15.65 GiB可见 |
| GPU | NVIDIA GeForce RTX 4060 Laptop | 8188 MiB，CC 8.9，3072 CUDA核心，128-bit[22] |
| 存储 | 本地NVMe SSD | 用于GGUF与日志 |
| 操作系统 | Windows 11 | 10.0.26300 x64 |
| 驱动/运行时 | NVIDIA 610.91 / CUDA 13.2 | 与课程构建一致 |

需要强调，P-core与E-core的异构性使“线程数=性能”不成立：16个逻辑线程包含超线程，且E-core的微架构与频率低于P-core。第4.2与4.3节分别测量“线程数”和“核类型亲和性”，避免把两者混为一谈。

## 3.2 软件栈与构建

软件栈如表2所示。本项目并非所有阶段共用同一源码版本：初始框架与早期架构基线实验使用`9a278b02`（b12855）；候选修复实验使用课程开发分支`8326f614d`；最终补丁独立复现以`51b2562cd`为基线，并在其上应用最终补丁`8f85082d2`。各阶段实际使用版本以原始实验记录为准。所有版本均以Release模式构建，CPU后端使用MSVC 19.51与CMake 4.3.3；CUDA后端使用CUDA 13.2。Python 3.11.7用于实验编排、统计与绘图。为保证可比性，同一实验阶段内基线与优化版使用相同的编译选项、相同的模型文件、相同的服务参数与相同的请求脚本。

<p class="tabcap">表2 软件栈与版本</p>

| 软件 | 版本/提交 | 用途 |
|---|---|---|
| llama.cpp 初始框架 | 9a278b02b83d476d7c9758c8c91e32392f896e66（b12855） | 初始构建、早期架构基线实验 |
| llama.cpp 课程开发分支 | 8326f614d1b0c48e64872dface44e1c115128d3a | 候选修复实验 候选判据版本 |
| llama.cpp 最新上游复现基线 | 51b2562cd0db941d14dd58b39ccdd84c3ecd1086 | 最终补丁复现 独立复现基线 |
| llama.cpp 最终语义补丁 | 8f85082d29315553268693c570473cdf52484570 | 最终补丁复现 最终判据版本 |
| CMake | 4.3.3 | 构建 |
| MSVC | 19.51 | CPU编译 |
| CUDA Toolkit | 13.2 | GPU编译与运行 |
| Python | 3.11.7 | 编排、统计、绘图 |
| PyMuPDF / Playwright | 2.1 / 当前稳定版 | PDF版面审计与HTML→PDF |

## 3.3 模型与数据

本文使用Qwen3-0.6B与Qwen3-1.7B的GGUF文件[1,9]。模型结构参数与文件清单如表3所示。需要区分“逻辑参数量”和“存储元素数”：前者按模型定义计算，后者是GGUF中实际存储的元素计数，包含词表嵌入、输出层与量化元数据等差异。报告在讨论体积时使用文件字节数，在讨论规模时使用逻辑参数量。

<p class="tabcap">表3 模型结构与量化文件</p>

| 项目 | Qwen3-1.7B | Qwen3-0.6B |
|---|---:|---:|
| 层数 | 28 | 28 |
| 隐藏维度 | 2048 | 1024 |
| 前馈维度 | 6144 | 3072 |
| 注意力头/KV头 | 16 / 8 | 16 / 8 |
| 头维度 | 128 | 128 |
| 词表大小 | 151936 | 151936 |
| 上下文长度 | 32768 | 40960 |
| 逻辑参数量 | 1,720,574,976 | 596,049,920 |
| 存储元素数 | 2,031,739,904 | 751,632,384 |
| 预构建GGUF（基线/架构与独立复现实验） | `6dbdb2e3…` | `c9563381…` |
| 自量化源模型（量化与正式配对验证实验） | `980712f…` | `d033240…` |

模型工件存在两条并行的来源链，不能把不同仓库的revision差异误判为同一工件的revision冲突。第一条是lmstudio-community发布的预构建Q4_K_M GGUF：初始下载并记录其仓库revision为1.7B `6dbdb2e3a34cb53d8da7f5b238643e24b2bb26d4`、0.6B `c9563381d1f8c417cbed52088e96fe687e75f20f`；架构基线实验架构测量与最终补丁独立复现继续使用该工件。第二条是官方源模型：量化权衡实验从Qwen/Qwen3-1.7B的`980712f58bdf09497308d37d0e30b535064cde04`与Qwen/Qwen3-0.6B的`d033240f3f8fbdda767f6c43ba6d856b6871eaa6`下载safetensors，转换为F16 GGUF后再一步量化为Q8_0至Q2_K等档位；候选配对实验主实验使用这条链上的Q4_K_M自量化工件。两条链的revision属于不同仓库、不同工件族，本身不构成矛盾；但它们的量化生产者与文件哈希不同，因此候选修复版与最终补丁的性能数值不能假定为“同一工件上的重复测量”。

质量评估使用WikiText-2困惑度（PPL）与固定提示的生成/并发一致性检查。PPL在固定上下文长度（c512、c2048、c4096等）下计算，数值越低越好。生成检查覆盖中文解释、英文摘要、代码排序、数学、事实与长文等7类提示；并发检查覆盖4个队列、每队列5次重复。所有提示与随机种子固定，基线与优化版使用相同输入。

## 3.4 系统架构与实验路径

llama.cpp在CPU-GPU异构平台上的推理系统架构如图3所示。请求进入`llama-server`后被分词并加入批处理队列；调度器把请求拆分为ubatch；`llama_context`为每个ubatch选择计算图与线程池；CPU后端通过ggml的线程池执行矩阵乘与注意力，CUDA后端把计算图提交到GPU；KV Cache按层分配，可在CPU与GPU之间迁移；输出经采样后返回客户端。

<figure>
<img src="figures/Mech01_cpu_gpu_architecture.png" alt="CPU-GPU推理架构" />
<figcaption>图3 llama.cpp在CPU-GPU异构平台上的推理系统架构（机制图）</figcaption>
</figure>

本文的实验路径对应图中的三个可干预点：其一，后端与offload层数（CPU/CUDA，`-ngl`）；其二，模型与KV的量化格式（权重量化、`--cache-type-k/v`）；其三，ubatch的线程池选择（`-t`/`-tb`与源码谓词）。前两者属于配置层，第三人属于源码层。三者的实验相互独立，但在同一服务框架内测量，以保证指标口径一致。

## 3.5 指标定义与测量口径

表4给出本文使用的指标。所有吞吐均为服务端聚合输出吞吐，除非明确标注为单请求。TTFT、TPOT与E2E由客户端记录请求时间戳并聚合。PPL由固定数据集计算。显存与内存使用由服务端日志与系统计数器采集。温度与可用内存用于稳定性分析，不作为性能结论的主要依据。

<p class="tabcap">表4 指标定义</p>

| 指标 | 定义 | 单位 | 备注 |
|---|---|---|---|
| Prefill吞吐 | 输入token数/预填充时间 | tokens/s | 架构基线实验/P3基准 |
| Decode吞吐 | 输出token数/解码时间 | tokens/s | 架构基线实验/P3基准 |
| 聚合吞吐 | 所有请求输出token数/墙钟 | tokens/s | 候选配对实验/P6主指标 |
| TTFT | 请求到首token | ms | 客户端时间戳 |
| TPOT | 首token后每token时间 | ms | 客户端时间戳 |
| E2E | 请求端到端时间 | ms | 客户端时间戳 |
| PPL | 每token负对数似然的指数 | — | WikiText-2 |
| KV容量 | 给定上下文可容纳的KV字节 | MiB | 服务端估算/实测 |
| CV | 标准差/均值 | % | 稳定性 |

## 3.6 实验阶段与证据等级

表5汇总基础部署实验–报告整理各阶段的任务、主要产物与证据等级。该表是阅读后续结果的“地图”：架构/量化与并发探索实验的数值用于解释机制与筛选配置，不直接作为正式收益；主配对条件与最终补丁复现才具备配对区间；消融与泛化实验为消融与泛化，样本较小。

<p class="tabcap">表5 实验阶段、产物与证据等级</p>

| 阶段 | 任务 | 主要产物 | 证据等级 |
|---|---|---|---|
| 基础部署实验 | 环境、模型、工具链 | 环境快照、模型清单 | 准备 |
| 架构基线实验 | 架构性能剖析 | CPU/CUDA、线程、亲和性、offload、深度、带宽 | 探索性（n=5） |
| 量化权衡实验 | 量化评估 | 7档权重、4种KV、PPL、容量、吞吐 | 探索性（3轮中位数） |
| 并发探索实验 | 问题定位 | 代码路径、E7探索实验 | 探索性（单批次） |
| 候选配对实验 | 正式实验 | 65对/130窗口/320请求、消融、泛化、稳定性 | 正式配对+探索 |
| 最终补丁复现 | 补丁与复现 | 5文件补丁、62→63测试、PM1–PM3 | 正式复现（样本有限） |
| 报告整理 | 核验与报告 | 数据一致性核验、图表与报告生成 | 审计与写作 |

## 3.7 可复现性与效度控制

统计协议如表6所示。正式条件使用配对窗口，窗口内请求数与并发数固定；每个条件报告比值中位数、bootstrap区间、方向计数、Wilcoxon p值与效应量。候选修复版与最终补丁的基线批次不同，不合并；PM2/PM3为单配对，只报告点估计。

<p class="tabcap">表6 统计协议与报告口径</p>

| 项目 | 设定 | 说明 |
|---|---|---|
| 配对方式 | 基线与优化版交替窗口 | 消去共同漂移 |
| 观测单位 | 窗口级聚合吞吐 | 非单请求 |
| 区间 | 10,000次bootstrap中位数95% CI | 不假设正态 |
| 检验 | 精确Wilcoxon双侧 | 小样本 |
| 效应量 | rank-biserial | 方向与强度 |
| 多重比较 | 主条件报告原始p值 | 不宣称FWER控制 |
| 合并 | 候选修复版与最终补丁不合并 | 基线批次不同 |

可复现性控制包括：固定提交与构建参数；固定模型文件与量化格式；固定提示、生成长度、并发数与随机种子；实验前清理后台负载；每个条件内交替运行基线与优化版；记录原始日志、请求级指标与窗口级聚合；对异常窗口保留而非删除。候选配对实验共完成65对配对、130个窗口、320个请求；最终补丁独立复现3个场景。所有原始数据与派生表均保存在`results/`下，报告中的每个数值都可追溯到CSV。

效度威胁主要有四类。**内部效度**：后台进程、温度与页缓存可能造成漂移，配对设计只能部分消除；**外部效度**：单机、单型号GPU、Windows环境，结论不能直接外推到服务器或多GPU；**构念效度**：聚合吞吐不能完全代表交互体验，PPL也不能完全代表生成质量；**统计效度**：n=5的区间较宽，单配对无法估计不确定性。第8章将逐项讨论。

## 3.8 公平性控制与混杂因素

性能实验最容易犯的错误是“只改一个参数，却同时改变了其他条件”。本文在阶段间和阶段内分别控制以下混杂因素。**构建一致**：基线与优化版使用同一CMake选项、同一编译器、同一CUDA版本；候选修复版的优化侧为候选判据版本`8326f614`，最终补丁复现为最终判据版本`8f85082d`。两者在常规多序列解码路径上选择相同，但最终版额外修正了共享token边界；候选修复版与最终补丁不共享同一次构建，故不合并统计。**模型一致**：同一实验内使用同一GGUF文件与同一revision；量化实验只改量化档位，不改模型规模。**请求一致**：同一条件的提示、输入长度、生成长度、并发数、温度与随机种子固定；候选配对实验主实验的请求脚本与最终补丁复现脚本分开，避免脚本差异伪装成版本差异。**顺序控制**：正式条件采用基线与优化版交替窗口，而不是先跑完一侧再跑另一侧；这能抵消缓慢漂移，但不能抵消交替周期内的快速抖动，因此仍需报告CV。**环境控制**：实验前清理后台负载，固定电源模式，记录温度与可用内存；稳定性实验的稳定性阶段因持续时间长，采用顺序运行，其比值只作描述。**预热控制**：每个条件先进行预热请求，避免首次加载、页缓存与GPU上下文初始化进入测量窗口。**失败处理**：失败窗口保留在日志中，不替换、不重跑“直到显著”；候选修复版的有效窗口为130/130，失败0，但这不意味着其他阶段没有失败，最终补丁的构建与测试日志同样保留。

这些控制不能消除所有偏差。例如，Windows的调度与后台更新无法完全关闭；CPU的P/E核迁移可能在同一进程内发生；GPU的时钟与温度会随相邻条件变化。本文的对策是“配对+重复+报告变异”，而不是声称“完全受控”。这也是第8.5节把内部效度列为威胁的原因。

# 第4章 架构层面的性能分析（RQ1）

本章回答RQ1：在固定模型与量化格式下，CPU/CUDA后端、线程数、P/E核亲和性、GPU offload层数与上下文深度如何影响Prefill与Decode吞吐；实测带宽能否解释这些现象。本章数据来自架构基线实验，属于探索性测量（n=5），用于机制解释与后续配置选择，不作为正式收益声明。

## 4.1 CPU与CUDA后端的基础差异

图4与表7给出1.7B与0.6B在CPU、CUDA ngl0（不offload）、CUDA ngl8、CUDA ngl99（全部offload）下的Prefill与Decode吞吐。所有模型使用Q4_K_M，输入长度512，生成长度128，n=5取中位数。

<figure>
<img src="figures/Fig01_cpu_cuda_prefill_decode.png" alt="CPU与CUDA基础吞吐" />
<figcaption>图4 CPU与CUDA后端的基础Prefill/Decode吞吐对比（架构基线实验，n=5）</figcaption>
</figure>

<p class="tabcap">表7 CPU/CUDA基础吞吐（Q4_K_M，n=5中位数）</p>

| 模型 | 后端 | Prefill (tokens/s) | Decode (tokens/s) |
|---|---|---:|---:|
| 1.7B | CPU | 134.18 | 18.26 |
| 1.7B | CUDA ngl0 | 114.73 | 18.79 |
| 1.7B | CUDA ngl8 | 141.14 | 22.73 |
| 1.7B | CUDA ngl99 | 8058.35 | 150.90 |
| 0.6B | CPU | 344.91 | 45.94 |
| 0.6B | CUDA ngl0 | 304.26 | 48.46 |
| 0.6B | CUDA ngl99 | 18722.68 | 316.49 |

三个现象值得注意。第一，**Prefill的GPU收益远大于Decode**：1.7B全offload的Prefill为CPU的60倍，Decode仅为8.3倍；0.6B分别为54倍与6.9倍。这与2.2节的算术强度分析一致：Prefill是计算密集，GPU的并行算力得以发挥；Decode是带宽密集，GPU的带宽优势有限。第二，**CUDA ngl0与CPU接近**：当`-ngl 0`时，CUDA后端仍需在CPU上计算，GPU只参与少量传输，因此Prefill甚至略低于纯CPU；这说明“启用CUDA”本身不等于加速，offload层数才是关键。第三，**小模型更受益于GPU**：0.6B的Decode在ngl99下达到316.49 tokens/s，是CPU的6.9倍；但其绝对计算量小，CPU也能达到45.94 tokens/s，适合低功耗或显存受限场景。

## 4.2 CPU线程数扩展

图5与表8给出1.7B Q4_K_M在CPU上的线程数扩展。`-t`从1增加到16，Prefill在8线程后接近饱和，Decode在6–8线程达到较高值，继续增加线程不再提升，甚至在10–12线程出现回落，16线程又略有回升。这一“平台—回落—回升”的形状与P/E核异构、超线程竞争和任务粒度有关。

<figure>
<img src="figures/Fig02_cpu_thread_scaling.png" alt="CPU线程扩展" />
<figcaption>图5 CPU线程数与Prefill/Decode吞吐（架构基线实验，n=5）</figcaption>
</figure>

<p class="tabcap">表8 CPU线程数与吞吐（1.7B Q4_K_M，n=5中位数）</p>

| 线程数 | Prefill (tokens/s) | Decode (tokens/s) |
|---:|---:|---:|
| 1 | 38.56 | 8.50 |
| 2 | 76.14 | 12.96 |
| 4 | 111.71 | 18.33 |
| 6 | 133.79 | 18.81 |
| 8 | 142.43 | 19.60 |
| 10 | 143.34 | 16.89 |
| 12 | 139.17 | 13.91 |
| 16 | 159.04 | 15.02 |

从1到8线程，Prefill提升约3.7倍，Decode提升约2.3倍；8到16线程，Prefill仅提升11.7%，Decode反而下降23.4%。这说明Decode的并行收益在8线程附近已被同步成本抵消。该结果为第6章的“多序列解码不应使用过大线程池”提供了直接动机：若ubatch的单个token工作量有限，16线程的batch池可能不如8线程的解码池。需要说明，本表是单请求测量，不能直接等同于候选修复版的4并发场景；它只说明“线程数存在最优点”，而非“8线程一定最优”。

## 4.3 P核、E核与混合亲和性

图6与表9比较P-core、E-core与混合亲和性。基础部署实验表示仅使用1个P核，E1仅使用1个E核，并发探索实验/E4为4个P核/4个E核，最终补丁复现/P12为6个P核/12个逻辑线程，M10/M16为混合亲和性。结果显示：单个P核的Prefill约为单个E核的2.9倍，Decode约为1.9倍；4个P核的Prefill是4个E核的2.4倍，Decode为1.37倍。混合亲和性M10/M16的吞吐高于纯P核的部分配置，说明合理利用E核可以提升总吞吐，但Decode的提升有限。

<figure>
<img src="figures/Fig03_core_type_comparison.png" alt="P核/E核对比" />
<figcaption>图6 P-core、E-core与混合亲和性条件下的吞吐（架构基线实验，n=5）</figcaption>
</figure>

<p class="tabcap">表9 P/E核与混合亲和性（1.7B Q4_K_M，n=5中位数）</p>

| 配置 | 含义 | Prefill (tokens/s) | Decode (tokens/s) |
|:---:|:---:|---:|---:|
| 基础部署实验 | 1个P核 | 38.74 | 8.83 |
| E1 | 1个E核 | 13.30 | 4.75 |
| 并发探索实验 | 4个P核 | 141.29 | 20.67 |
| E4 | 4个E核 | 57.84 | 15.09 |
| 最终补丁复现 | 6个P核 | 190.51 | 21.43 |
| P12 | 6P+6HT | 200.00 | 23.48 |
| M10 | 混合10线程 | 178.43 | 19.81 |
| M16 | 混合16线程 | 195.58 | 23.67 |

该结果对实验设计的启示是：线程数相同并不意味着算力相同。候选配对实验/最终补丁的所有正式条件均固定线程配置（`-t 8 -tb 16`或消融中的显式配置），并在同一机器上交替运行，避免亲和性漂移。对于部署，若追求Prefill吞吐，应优先使用P核；若追求能效，可把部分decode工作放到E核，但需要测量尾部时延。

## 4.4 GPU offload层数

图7与表10给出1.7B Q4_K_M在不同`-ngl`下的吞吐。offload从0增加到24层时，Prefill从146.8提升到772.4 tokens/s，Decode从23.0提升到95.3 tokens/s；当`-ngl 99`（全部层）时，Prefill进一步升至2825.6 tokens/s，但Decode略降至94.0 tokens/s。这一“Decode在24层见顶、Prefill继续上升”的现象，说明两个阶段的瓶颈不同：Prefill受益于GPU算力，Decode受限于KV/激活在CPU-GPU之间的传输与GPU带宽。

<figure>
<img src="figures/Fig04_gpu_offload.png" alt="GPU offload" />
<figcaption>图7 GPU offload层数与推理吞吐（架构基线实验 E1，1.7B Q4_K_M，n=5）</figcaption>
</figure>

<p class="tabcap">表10 GPU offload层数与吞吐（1.7B Q4_K_M，n=5中位数）</p>

| ngl | Prefill (tokens/s) | Decode (tokens/s) |
|---:|---:|---:|
| 0 | 146.8 | 23.0 |
| 8 | 180.8 | 35.0 |
| 24 | 772.4 | 95.3 |
| 99 | 2825.6 | 94.0 |

因此，“全部offload”并非对所有指标最优。若工作负载以长输入Prefill为主，`-ngl 99`明显更好；若以短输入、长输出Decode为主，24层offload可能已经足够，全部offload反而因KV传输略降。量化实验的CUDA实验使用`-ngl 99`，是为了在GPU上完整评估量化；候选配对实验/最终补丁的CUDA条件也使用全offload，以保持后端一致。

## 4.5 上下文深度

图8与表11给出上下文深度对Decode吞吐的影响。深度从128增加到4096，CPU Decode从24.77降至9.36 tokens/s（−62.2%）；CUDA ngl8从36.09降至11.70（−67.6%）；CUDA ngl99从85.48降至56.73（−33.6%）。全offload的下降最缓，因为KV完全在GPU显存中，避免了PCIe传输；部分offload的下降最陡，因为KV与激活需要跨PCIe搬运。

<figure>
<img src="figures/Fig05_context_depth_decode.png" alt="上下文深度" />
<figcaption>图8 上下文深度与Decode吞吐（架构基线实验 F2，1.7B Q4_K_M，n=5）</figcaption>
</figure>

<p class="tabcap">表11 上下文深度与Decode吞吐（1.7B Q4_K_M，n=5中位数）</p>

| 深度 | CPU | CUDA ngl8 | CUDA ngl99 |
|---:|---:|---:|---:|
| 128 | 24.77 | 36.09 | 85.48 |
| 512 | 20.73 | 32.64 | 86.11 |
| 1024 | 18.26 | 27.86 | 60.16 |
| 2048 | 15.05 | 14.34 | 71.97 |
| 4096 | 9.36 | 11.70 | 56.73 |

深度增加带来的吞吐下降不是线性的：CPU在1024→2048下降17.6%，2048→4096下降37.8%；CUDA ngl8在2048→4096下降18.4%，而1024→2048下降48.5%。这种非线性与KV Cache的分块、页表与批处理调度有关，也提示长上下文实验必须固定深度，否则不同条件不可比。量化实验的KV量化实验分别在depth 4096与8192下测量，正是为了把“容量收益”和“速度收益”分开。

## 4.6 内存与PCIe带宽

表12给出架构基线实验微基准的实测带宽。CPU三阵列（triad）在4线程下为20.089 GB/s，约为理论51.2 GB/s的39.2%；GPU设备内triad中位数为93.19 GB/s，copy为104.565 GB/s；H2D pinned为12.182 GB/s、pageable为8.369 GB/s；D2H pinned为12.385 GB/s、pageable为8.005 GB/s。PCIe有效带宽约为理论16 GB/s（PCIe Gen4 ×8）的50%–77%，且pageable明显低于pinned。

<p class="tabcap">表12 内存与PCIe实测带宽（架构基线实验微基准）</p>

| 路径 | 配置 | 中位数 (GB/s) | 说明 |
|---|---|---:|---|
| CPU triad | 4线程 | 20.089 | 约39.2%×51.2 GB/s |
| GPU d2d triad | 设备内 | 93.19 | 受显存带宽限制 |
| GPU d2d copy | 设备内 | 104.565 | 大块复制 |
| H2D | pinned | 12.182 | 主机到设备 |
| H2D | pageable | 8.369 | 页锁定缺失 |
| D2H | pinned | 12.385 | 设备到主机 |
| D2H | pageable | 8.005 | 页锁定缺失 |

<figure>
<img src="figures/Fig06_memory_pcie_bandwidth.png" alt="内存与PCIe带宽" />
<figcaption>图9 实测CPU内存、GPU设备内与PCIe有效带宽（架构基线实验微基准）</figcaption>
</figure>

带宽数据解释了4.4与4.5节的现象：部分offload时，每token需要在CPU与GPU之间传输激活/KV，H2D/D2H的有效带宽只有8–12 GB/s，远低于GPU设备内的93–105 GB/s；因此Decode在24层后不再提升，深度增加时下降更陡。全offload把KV留在GPU，虽然仍有少量传输，但主瓶颈转为GPU显存带宽，下降相对平缓。

pinned与pageable的差距（H2D 12.182 vs 8.369 GB/s，D2H 12.385 vs 8.005 GB/s）说明主机端缓冲区是否页锁定会直接影响传输效率。llama.cpp在可能的情况下使用固定缓冲区，但并非所有路径都能避免pageable拷贝；这为“部分offload的Decode不稳定”提供了另一个解释：当KV/激活在pageable内存与显存之间往返时，有效带宽下降约30%，且CPU参与拷贝会占用本已紧张的线程。本文没有对每条拷贝路径做逐层计数，因此该解释只作为机制假设，不作为定量结论。CPU triad的20.089 GB/s是4线程测量，而量化权衡实验 Decode使用6线程，二者线程数不同；这也是2.7节Roofline估算只能给出数量级、不能精确预测的原因。

## 4.7 小结

RQ1的结论可归纳为四点。第一，Prefill与Decode的最优后端不同：Prefill应尽量offload到GPU，Decode的收益取决于KV/激活传输成本。第二，CPU线程数存在最优点，Decode在8线程附近饱和，继续增加线程可能回退。第三，P核与E核差异显著，实验必须固定亲和性或用线程配置显式控制。第四，上下文深度通过KV Cache放大带宽约束，长上下文实验必须单独分层。上述结论均为探索性测量，用于指导后续配置与补丁实验，不构成跨硬件保证。

## 4.8 架构结论对后续实验的约束

本章结果对第5–7章形成三条约束。第一，**所有Decode实验必须固定上下文深度**。4.5节显示深度从128到4096可使CPU Decode下降62%，若不固定深度，量化或线程池的效应会被深度差异淹没。第二，**所有CPU实验必须固定线程配置与亲和性**。4.2与4.3节显示8→16线程与P/E核差异都能造成10%以上的变化，足以覆盖本文要检测的4%效应。第三，**CUDA实验必须区分全offload与部分offload**。4.4节显示`-ngl 24`与`-ngl 99`的Prefill差3.7倍、Decode却几乎相同；若混用，会把offload差异误读为修复效果。

因此，候选配对实验主实验选择“1.7B Q4_K_M、输入512/4096、并发1/2/4、`-t 8 -tb 16`、CPU ngl0或CUDA ngl99、F16 KV”。这一组合不是“最优配置”，而是“把架构混杂降到可控”的实验配置。第5章的量化推荐则独立于线程池实验：量化决定每token字节数，线程池决定调度开销，两者在泛化实验中交叉验证，而不是在主实验中混合。

## 4.9 异常值与数据质量说明

架构基线实验数据中存在少数非单调点，本文保留原值，不做平滑或删除。例如，1.7B CPU Prefill在Q8_0为77.38，低于F16的106.17，而在Q4_K_M为161.05；CUDA ngl99的Decode在ngl24为95.3、ngl99为94.0，全offload反而略低；CUDA ngl99的上下文Decode在128为85.48、512为86.11、2048为71.97、4096为56.73，512略高于128。这些点可能来自内核选择、时钟波动、后台负载或缓存状态，也可能反映真实的非单调行为。由于每个点是5次中位数而非单次，本文倾向于认为它们是“条件相关的真实波动”，而不是录入错误；但没有原始perf计数器，无法进一步归因。

处理方式是：表格报告原始中位数，正文在解释趋势时避免“每增加一档必然更快/更慢”的强断言；图件保留所有点，不用拟合曲线掩盖拐点；对用于后续实验的配置（Q4_K_M、`-t 8 -tb 16`、ngl99/ngl0），单独做配对实验，而不是依赖架构测量实验的单点绝对值。这一做法牺牲了“曲线漂亮”，换取了可审计性。

# 第5章 配置层面的性能优化：权重量化与KV Cache（RQ2）

本章回答RQ2：在Qwen3-1.7B与0.6B上，权重量化与KV Cache量化如何影响模型体积、困惑度、KV容量与吞吐；在给定质量预算下应如何选择。本章数据来自量化权衡实验，权重量化吞吐为3轮中位数，PPL在固定上下文长度下计算，属于配置筛选与机制分析，不作为源码修复的收益声明。

## 5.1 权重量化：体积与质量的权衡

图10与表13给出1.7B在7个权重量化档位下的GGUF文件大小与WikiText-2 PPL。F16为3881 MiB，Q8_0降至2065 MiB（−46.8%），Q6_K为1596 MiB（−58.9%），Q5_K_M为1404 MiB（−63.8%），Q4_K_M为1223 MiB（−68.5%），Q3_K_M为1024 MiB（−73.6%），Q2_K为839 MiB（−78.4%）。

<figure>
<img src="figures/Fig07_weight_quantization_size.png" alt="权重量化体积" />
<figcaption>图10 Qwen3-1.7B各权重量化档位的GGUF文件大小（量化权衡实验存储清单）</figcaption>
</figure>

<p class="tabcap">表13 权重量化：体积与PPL（Qwen3-1.7B，c512）</p>

| 量化 | 文件大小 (MiB) | 相对F16 | PPL | PPL变化 |
|---|---:|---:|---:|---:|
| F16 | 3881 | 0.0% | 14.8069 | — |
| Q8_0 | 2065 | −46.8% | 14.7999 | −0.05% |
| Q6_K | 1596 | −58.9% | 14.7906 | −0.11% |
| Q5_K_M | 1404 | −63.8% | 14.9155 | +0.73% |
| Q4_K_M | 1223 | −68.5% | 16.4878 | +11.35% |
| Q3_K_M | 1024 | −73.6% | 19.3372 | +30.60% |
| Q2_K | 839 | −78.4% | 122.23 | +725.49% |

质量曲线在Q5与Q4之间出现明显拐点：Q6_K与Q5_K_M的PPL变化仅为−0.11%与+0.73%，而Q4_K_M升至+11.35%，Q3_K_M升至+30.60%，Q2_K完全失真（+725.49%）。这与k-bit缩放律研究的观察一致[13]：4-bit附近存在质量敏感区，低于4-bit后误差快速累积。AWQ/GPTQ等方法通过激活感知或误差补偿改善4-bit质量[11,12]，但本文使用的是GGUF内置量化，不额外调参，因此Q4_K_M的+11.35%应视为该格式在该模型上的实测代价，而非4-bit的理论下限。

需要补充一项绘图口径：量化权衡实验存储与PPL的CSV同时包含0.6B与1.7B行。早期绘图脚本按量化档位建立字典时未显式筛选模型，输出依赖CSV行序；在当前文件中1.7B行恰好位于0.6B之后，因此图10、图12与图15恰好显示1.7B，但该逻辑本身不稳健。本文已将绘图代码改为显式筛选`model_id == "qwen3-1.7b"`，并重新生成图件；该问题只影响绘图索引，不涉及CSV中的原始测量值。

## 5.2 权重量化：吞吐

图11与表14给出各档位在CPU与CUDA ngl99上的Prefill/Decode吞吐。Decode随比特数下降而显著提升：CPU从F16的8.13升至Q4的21.60、Q2的33.15 tokens/s；CUDA从49.45升至120.65与126.72 tokens/s。Q4_K_M相对F16的Decode提升为CPU 2.66倍、CUDA 2.44倍。

<figure>
<img src="figures/Fig08_weight_quantization_performance.png" alt="权重量化吞吐" />
<figcaption>图11 权重量化档位与CPU/CUDA Decode吞吐（量化权衡实验 D1，3轮中位数）</figcaption>
</figure>

<p class="tabcap">表14 权重量化：Prefill/Decode吞吐（1.7B，3轮中位数）</p>

| 量化 | CPU PP | CPU TG | CUDA PP | CUDA TG |
|---|---:|---:|---:|---:|
| F16 | 106.17 | 8.13 | 3852.27 | 49.45 |
| Q8_0 | 77.38 | 16.70 | 4251.08 | 92.90 |
| Q6_K | 152.26 | 18.68 | 3636.20 | 108.64 |
| Q5_K_M | 148.79 | 20.13 | 3751.42 | 110.38 |
| Q4_K_M | 161.05 | 21.60 | 3852.62 | 120.65 |
| Q3_K_M | 153.38 | 27.86 | 3582.54 | 107.92 |
| Q2_K | 139.98 | 33.15 | 3135.70 | 126.72 |

Prefill的变化不像Decode那样单调。CPU Prefill在Q4_K_M达到最高（161.05），Q8_0反而最低（77.38）；CUDA Prefill在Q8_0最高（4251.08），Q2_K最低（3135.70）。这说明Prefill同时受计算格式、反量化开销与内核选择影响，不能简单用“比特越低越快”概括。对本文的优化目标（多序列Decode），Decode趋势才是主要依据；对长输入场景，则应单独测量Prefill。

Q8_0在CPU上的异常（Prefill低于F16、Decode仅16.70）值得说明。Q8_0的解包/反量化路径与CPU SIMD的匹配不如K-quant，且8位块的元数据开销在小矩阵上更明显；在GPU上Q8_0则表现良好（92.90）。这提醒我们：量化格式的“理论比特数”不能替代目标后端上的实测。

## 5.3 权重量化：PPL与质量

图12把PPL放在对数坐标上，以同时显示Q5以上的小幅变化与Q2的剧烈失真。Q6_K与Q5_K_M的PPL分别为14.7906与14.9155，相对F16的14.8069变化为−0.11%与+0.73%，在PPL的单次测量噪声范围内；Q4_K_M升至16.4878（+11.35%），Q3_K_M升至19.3372（+30.60%），Q2_K升至122.23（+725.49%）。从Q5到Q4，PPL增加约1.57；从Q4到Q3再增加约2.85；从Q3到Q2增加约102.9。质量代价不是线性的，而是在低比特端加速恶化。

<figure>
<img src="figures/Fig09_weight_quantization_ppl.png" alt="权重量化PPL" />
<figcaption>图12 Qwen3-1.7B权重量化档位的WikiText-2 PPL（量化权衡实验 F1，c512）</figcaption>
</figure>

这一形状对配置选择有直接含义：若把“PPL退化≤1%”作为硬约束，只有Q8_0、Q6_K、Q5_K_M合格；若放宽到12%，Q4_K_M进入；若放宽到30%，Q3_K_M进入，但已经接近“任务级可用性”的边缘；Q2_K在任何合理预算内都不可用。需要强调，PPL是平均损失，不是任务准确率；Q4_K_M的+11.35%对通用对话可能可接受，对代码、数学或长链推理则可能被放大。因此，表17的推荐必须与任务级评测结合，而不能只看PPL。

## 5.4 KV Cache容量

图13与表15给出1.7B Q4_K_M在上下文4096时的KV Cache容量。F16为448 MiB，Q8/Q8为238 MiB（−46.9%），Q8/Q4为182 MiB（−59.4%），Q4/Q4为126 MiB（−71.9%）。容量下降意味着同样显存可支持更长上下文或更多并发序列，这是KV量化的主要收益。

<figure>
<img src="figures/Fig10_kv_capacity.png" alt="KV容量" />
<figcaption>图13 KV Cache实际容量随上下文长度的变化（量化权衡实验 E1，1.7B Q4_K_M，CPU）</figcaption>
</figure>

<p class="tabcap">表15 KV Cache容量（1.7B Q4_K_M，c4096）</p>

| KV类型（K/V） | 容量 (MiB) | 相对F16 |
|---|---:|---:|
| F16/F16 | 448 | 0.0% |
| Q8_0/Q8_0 | 238 | −46.9% |
| Q8_0/Q4_0 | 182 | −59.4% |
| Q4_0/Q4_0 | 126 | −71.9% |

KV容量与上下文长度近似线性：上下文翻倍，KV字节翻倍。因此，长上下文场景的显存压力主要来自KV，而不是权重（尤其当权重已Q4量化时）。这也解释了为什么KV量化在长上下文下更有价值：它直接决定了“能否放下”与“能放多少并发”。

## 5.5 KV Cache量化：吞吐与质量

图14与表16给出四种KV组合在depth 4096与8192下的Decode吞吐，以及c2048/c4096下的PPL。depth 4096时，F16为8.58 tokens/s，Q8为10.01（+16.7%），Q8/Q4为10.20（+18.9%），Q4/Q4为9.29（+8.3%）；depth 8192时，分别为4.77、6.30（+32.1%）、7.08（+48.4%）、6.22（+30.4%）。Q8/Q4在长上下文下的速度收益最大，但PPL与F16相当（c4096为15.2678 vs 15.2961），说明在该模型与数据上，K=Q8、V=Q4组合没有造成可测的PPL退化；Q4/Q4则升至20.0289（+30.94%），不可默认使用。

<figure>
<img src="figures/Fig11_kv_quantization_performance.png" alt="KV量化吞吐" />
<figcaption>图14 KV Cache量化组合与Decode吞吐（量化权衡实验 E2，depth 4096，3轮中位数）</figcaption>
</figure>

<p class="tabcap">表16 KV量化：吞吐与PPL（1.7B Q4_K_M）</p>

| KV类型 | TG d4096 | TG d8192 | PPL c2048 | PPL c4096 |
|---|---:|---:|---:|---:|
| F16/F16 | 8.58 | 4.77 | 16.0005 | 15.2961 |
| Q8/Q8 | 10.01 | 6.30 | 16.0125 | 15.3004 |
| Q8/Q4 | 10.20 | 7.08 | 15.9764 | 15.2678 |
| Q4/Q4 | 9.29 | 6.22 | 20.8381 | 20.0289 |

需要区分“PPL相当”与“生成质量相当”。PPL是平均语言建模损失，不能覆盖所有任务；Q8/Q4的V端4-bit量化可能在高熵采样、长链推理或代码任务上暴露差异。本文的质量检查（第7.10节）在候选配对实验条件下使用了KV Q8/Q4，并报告了PPL一致与logprob差异；但任务级质量仍需更大规模评测。因此，Q8/Q4的推荐条件是“需要KV容量/长上下文且经过任务验证”，而不是无条件默认。

## 5.6 推荐配置

综合体积、PPL、吞吐与容量，表17给出本文条件下的配置建议。推荐分为三档：**质量优先**（PPL退化≤1%）、**均衡**（PPL退化≤12%）、**容量/速度优先**（接受更大质量代价）。所有推荐都以本文实测为边界，不外推到其他模型或硬件，也不把单次PPL测量当作质量保证。

<p class="tabcap">表17 配置推荐（本文平台与模型）</p>

| 场景 | 权重量化 | KV类型 | 依据 | 风险 |
|---|---|---|---|---|
| 1.7B质量优先 | Q5_K_M | F16或Q8 | PPL+0.73%，体积−63.8% | Decode略低于Q4 |
| 1.7B均衡 | Q4_K_M | Q8 | PPL+11.35%，体积−68.5%，TG 2.66× | 质量敏感任务需复核 |
| 1.7B长上下文 | Q4_K_M | Q8/Q4 | KV容量−59.4%，d8192 TG+48.4% | V端4-bit需任务验证 |
| 0.6B质量优先 | Q8_0 | Q8 | PPL−0.24%，体积−46.7% | 体积仍较大 |
| 显存极度受限 | Q3_K_M | Q8 | 体积−73.6% | PPL+30.6%，不推荐默认 |
| 不推荐 | Q2_K | Q4/Q4 | — | PPL+725.5%/+30.9% |

图15把文件大小与Decode吞吐放在同一平面。CPU上，Q2_K以839 MiB获得33.15 tokens/s，Q3_K_M以1024 MiB获得27.86，Q4_K_M以1223 MiB获得21.60，Q5_K_M以1404 MiB获得20.13，Q6_K以1596 MiB获得18.68；CUDA上，Q4_K_M以1223 MiB获得120.65，Q5_K_M以1404 MiB获得110.38，Q6_K以1596 MiB获得108.64。曲线的“膝点”在Q4_K_M附近：再降低比特，吞吐增益变小而质量代价急剧上升。量化实验的Pareto分析在质量完整的28行中识别出24个非支配点；在“PPL退化不超过1%”的预算下，1.7B推荐Q5_K_M，0.6B推荐Q8_0。Q4_K_M 的 PPL 增幅为 11.35%，超过 10% 的预算。Q3_K_M 增幅为 30.60%，超过 30% 的预算，是否可用需任务级验证。Q2_K 在本次语料上的 PPL 为 122.23。

<figure>
<img src="figures/Fig12_quantization_tradeoff.png" alt="量化性能体积权衡" />
<figcaption>图15 Qwen3-1.7B量化档位的性能—体积权衡（量化权衡实验 D1与存储清单）</figcaption>
</figure>

对本文的源码修复实验，选择**1.7B Q4_K_M + KV F16**作为主条件，原因是：Q4_K_M在质量与速度之间较均衡，KV F16避免把KV量化误差混入线程池效应；同时保留Q5/Q3与KV Q8/Q4作为泛化条件，以检验修复是否依赖特定量化。这样，第7章的性能结论可以归因于线程池选择，而不是量化格式变化。

## 5.7 小结

RQ2的结论是：权重量化的质量拐点在Q5/Q4之间，Q5_K_M适合1%质量预算，Q4_K_M适合均衡场景，Q3_K_M与Q2_K不适合默认部署；KV Q8几乎无质量代价并显著降容量，Q8/Q4在长上下文下有速度与容量优势但需任务验证，Q4/Q4有明确PPL损失。量化能显著降低Decode的带宽压力，但它与线程池优化是正交的：前者减少每token字节数，后者减少调度开销。正交不等于可加，第5.8节已指出低比特权重与KV Q8/Q4下修复可能出现负向；因此，部署时应把“量化选择”和“线程池选择”作为两个需要联合验证的维度，而不是先选量化再套用固定线程配置。第6章将转向后者，并在第7章用配对实验检验其效果边界。

## 5.8 量化与线程池的交互假设

量化与线程池优化在理论上正交，但实测并非总是可加。泛化实验中，Q5_K_M与Q3_K_M条件下的OPT/ORIG比值分别为0.953与0.926（均0/5），即修复反而使吞吐下降4.7%与7.4%；而Q4_K_M主条件为+4.2%，KV Q8为+4.2%，KV Q8/Q4为−1.9%。这说明“修复的收益”依赖每token字节数与KV读取模式。一个可检验的假设是：低比特权重使Decode更接近带宽上限，8线程解码池的内存级并行（MLP）低于16线程batch池，因而在Q5/Q3下损失吞吐；Q4_K_M尚未触及该边界，所以修复的调度收益占优。该假设需要硬件计数器或线程级带宽测量才能证实，本文不把它写成结论。

这一交互对部署的含义是：不能把“Q4_K_M上+4.2%”直接套到Q5/Q3。若生产环境使用Q5_K_M以保质量，应重新做配对实验，或考虑“按量化档位选择线程池”的自适应策略；后者超出了本文的最小补丁范围，但为第9.2节的展望提供了具体方向。另一方面，KV Q8的+4.2%（3/3）与KV Q8/Q4的−1.9%（0/3）提示：KV量化改变的是长上下文的读取模式，修复的效果可能随上下文长度与KV类型变化；本文的l8192 CPU条件为0.973（1/4），与这一方向一致但区间跨1，不能进一步断言。

# 第6章 源码级优化：ubatch线程池选择（RQ3）

本章回答RQ3：llama.cpp的ubatch线程池选择是否存在语义缺陷；能否用最小补丁修复；修复是否改变数值结果。与第4、5章的“调参”不同，本章修改的是运行时源码，因此必须同时给出问题定位、补丁、调用路径、并发安全与回归测试。

## 6.1 问题现象与代码定位

并发探索实验在分析多并发Decode时观察到：当`-t 8 -tb 16`时，4并发纯解码的CPU吞吐低于预期；而将`-tb`调小或在某些配置下改变线程池，吞吐会变化。进一步检查发现，`llama_context::process_ubatch`在提交计算图时使用`ubatch.n_tokens > 1`作为“是否需要batch线程池”的判据：

<div class="formula">graph_compute(res-&gt;get_gf(), ubatch.n_tokens &gt; 1);</div>

对于4个序列、每个序列1个token的纯解码ubatch，`n_tokens = 4 > 1`，于是被判为batch工作，使用`-tb`线程池（16线程）；而从任务粒度看，每个序列只有1个token，解码应使用`-t`线程池（8线程）。这就形成了“语义上应走解码池、实际上走了batch池”的错配。图16给出原始选择逻辑与候选修复判据的关系。

<figure>
<img src="figures/Mech03_threadpool_selection.png" alt="线程池选择" />
<figcaption>图16 原始线程池选择与候选修复判据（机制图，对应llama-context.cpp调用点）</figcaption>
</figure>

该缺陷的特点是：不导致错误结果，也不一定导致性能回退；当Decode与Batch线程池配置存在差异时，错误的线程池选择可能产生更明显的性能影响。若`-t == -tb`，两池相同，缺陷不可见；若并发为1，`n_tokens = 1`，走解码池；若ubatch包含多token序列（Prefill），`n_tokens > 1`且确实需要batch池。因此，问题被精确定位在“多序列纯解码”这一窄场景。

## 6.2 根因假设

根因假设是：`n_tokens > 1`不是“需要batch线程”的充分条件。它把“ubatch有多少token”与“是否存在多token序列”混为一谈。正确的判据应问：**是否存在某个序列在一个ubatch中贡献了多个token？** 若是，则需要batch线程来并行处理序列内token；若否（每个序列最多1个token），则纯解码应使用解码线程池。

形式化地，设`n_seq_id[i]`为第i个token所属的序列数（共享token可属于多个序列），定义：

<div class="formula">n_seq_tokens_total = Σ n_seq_id[i]</div>

当`n_seq_tokens_total > n_seqs_unq`时，说明至少有一个序列贡献了多个token（或存在共享token导致序列-token对多于唯一序列），需要batch线程；否则为纯解码。该定义还能正确处理“共享token”：一个token可同时属于多个序列，此时`n_tokens`不增加，但`n_seq_tokens_total`增加，batch线程仍被正确启用。

假设的可证伪预测是：修复后，多序列纯解码应使用`-t`，其吞吐不低于原实现；单序列解码与Prefill路径不变；数值结果（PPL、生成token）不变。若修复后出现回退或数值变化，则假设不成立。

## 6.3 并发探索实验性验证

并发探索实验 E7在8个场景上比较了“原始”与“候选修复”的吞吐。结果如图17所示：总吞吐从16.79提升到21.47（+27.9%），Decode吞吐从26.74提升到42.07（+57.3%），TPOT从152.23 ms降至97.35 ms（−36.1%），E2E下降22.1%。这些数字看起来很大，但E7是**单批次探索性实验**，没有配对窗口、没有置信区间、没有重复轮次，不能作为正式收益。它的作用只是证明“方向值得进一步做正式实验”，而不是“修复已获得27.9%的收益”。

<figure>
<img src="figures/Fig13_p4_e7_exploratory.png" alt="P4 E7探索性结果" />
<figcaption>图17 并发探索实验 E7八场景探索性吞吐比（单批次、无置信区间，不得作为正式收益）</figcaption>
</figure>

并发探索实验还完成了代码路径审计：确认多序列纯解码在`llama_batch_allocr::init`与`ubatch_add`中构造，`n_tokens`等于序列数，`n_seqs_unq`也等于序列数；确认调用点使用`n_tokens > 1`；确认`-t`与`-tb`分别对应解码池与batch池。没有发现其他路径会在纯解码时强制使用batch池。因此，修复点可以收敛到“新增序列-token对计数 + 替换判据”。

## 6.4 候选修复与正式配对实验设计

候选配对实验把修复方案与线程配置放在一个2×2×2的消融框架中：线程配置`(t, tb)`取`(8,8)`、`(8,16)`、`(16,8)`、`(16,16)`，每个配置有ORIG与OPT两侧，共16个单元C1–C8（奇数ORIG、偶数OPT），每单元在np1与np4下各5对。主实验则固定`-t 8 -tb 16`，在6个CPU条件与6个CUDA条件上做配对窗口。

候选配对实验所测的“OPT”是候选修复版本`8326f614d`，其判据为`n_tokens > n_seqs_unq`，而不是最终语义补丁的`n_seq_tokens_total > n_seqs_unq`。在候选修复版的多序列纯解码负载中，每个序列各有一个token且没有共享token，两个判据给出相同的线程池选择；因此候选配对实验测到的是候选判据在常规解码路径上的效果。最终补丁复现后来发现共享token反例：两行token的序列id为`{0,1}`与`{0}`时，`n_tokens=2`、`n_seqs_unq=2`、`n_seq_tokens_total=3`，候选判据为假而最终判据为真。该边界由最终补丁复现原生测试构造覆盖，但没有进入候选修复版的端到端性能实验，故候选修复版的4.2%不能外推为“最终判据在所有ubatch形态上的收益”。

需要特别说明条件标签。按单元定义：C1/C2=(8,8)、C3/C4=(8,16)、C5/C6=(16,8)、C7/C8=(16,16)。因此H2=C4/C3是`t8/tb16`下的修复效果，H3=C6/C5是`t16/tb8`下的修复效果。候选配对实验报告表格中的H2/H3行标签曾出现互换笔误；本文以单元定义为准，并在内容审计中记录该笔误，不修改候选配对实验原始数据。

主实验的负载为1.7B Q4_K_M、输入512或4096、并发1/2/4、输出固定；每个条件5对，CPU l512 np4因稳定性和代表性追加到10对。CUDA条件使用`-ngl 99`，以评估全offload下的修复效果；由于CUDA主计算不在CPU线程池，预期接近中性。

## 6.5 语义分析与边界

修复的语义边界有三个。第一，**不主动修改计算图**：补丁只改变线程池选择，不修改算子数学定义、量化算法或采样逻辑；在相同后端、线程数、模型与采样参数的已测条件下，数值一致性检查通过。第二，**不改变Prefill**：Prefill的ubatch通常有`n_seq_tokens_total > n_seqs_unq`，仍使用batch池；单序列Decode的`n_tokens=1`，仍使用解码池。第三，**共享token**：当一个token属于多个序列时，`n_tokens`可能小于序列-token对总数；新判据用`n_seq_tokens_total`而非`n_tokens`，可以正确识别“需要batch线程”的情况。最终补丁复现测试专门覆盖了该边界。

另一个边界是**线程数相同**：当`-t == -tb`时，修复不改变实际线程池，因此性能差异应接近零。候选修复版的H1空对照（C2/C1与C8/C7）正是为此设计：若在`t==tb`时仍观察到显著差异，则说明实验噪声或实现有其他副作用。实测H1的CI均跨1，支持“修复只在两池不同时生效”的机制解释。

## 6.6 最终补丁

最终语义补丁提交为`8f85082d29315553268693c570473cdf52484570`，父提交`51b2562cd0db941d14dd58b39ccdd84c3ecd1086`，共修改5个文件，+136/−6行：

- `src/llama-batch.h`：在`llama_ubatch`中新增`n_seq_tokens_total`字段与`needs_batch_threads()`谓词；
- `src/llama-batch.cpp`：在`init`、`ubatch_reserve`、`ubatch_add`三条构造路径中计算并填充`n_seq_tokens_total`；
- `src/llama-context.cpp`：把`graph_compute(..., ubatch.n_tokens > 1)`替换为`graph_compute(..., ubatch.needs_batch_threads())`；
- `src/llama-kv-cache-dsv4.cpp`：为DSV4的raw write ubatch补填该字段，保持结构体初始化完整；
- `tests/test-batch-alloc.cpp`：新增谓词测试，覆盖单token解码、单序列Prefill、多序列解码、4序列解码、多序列Prefill与共享token等情形。

最终谓词与共享序列边界如图18所示。

<figure>
<img src="figures/Mech04_p6_predicate.png" alt="P6谓词" />
<figcaption>图18 最终语义补丁谓词与共享序列边界的三个ubatch实例（机制图）</figcaption>
</figure>

补丁的设计原则是“最小语义修正”：不引入新的调度器、不改变API、不增加可配置开关，也不主动修改算子数学定义或量化算法。新增字段是`uint32_t`，在每个ubatch构造点线性累加`n_seq_id`，复杂度为O(n_tokens)，相对于后续矩阵计算可忽略。谓词为一次整数比较，无锁、无分配、无异常路径。

## 6.7 调用路径与并发安全

图19给出补丁在生产代码中的调用路径与关键行号。请求进入`llama_context::process_ubatch`后，ubatch由`llama_batch_allocr`构造；`needs_batch_threads()`在`graph_compute`调用点被求值；`graph_compute`根据布尔值选择解码池或batch池。新增字段在ubatch构造时写入，之后只读，因而没有数据竞争：每个ubatch由单线程构造，计算图提交后再由线程池消费；不存在跨ubatch共享的可变状态。

<figure>
<img src="figures/Mech05_p6_call_path.png" alt="P6调用路径" />
<figcaption>图19 最终语义补丁在生产代码中的调用路径与行号（机制图）</figcaption>
</figure>

并发安全还需要考虑“共享序列”与“KV Cache写入”。修复只改线程池选择，不改KV写入顺序与同步；共享token的`n_seq_id`在批次构造时已确定，`n_seq_tokens_total`只是对其求和，不引入新的共享状态。因此，原有对KV Cache的并发保护仍然有效。最终补丁的测试与候选修复版的质量检查没有发现数值差异，支持这一判断。

## 6.8 测试与回归

最终补丁复现在补丁前后运行了`test-batch-alloc`。基线为62个测试、412个断言；补丁后为63个测试、456个断言、0失败。新增测试覆盖：

1. 单token解码：`n_seq_tokens_total=1`，`needs_batch_threads()`为假；
2. 单序列3-token Prefill：`n_seq_tokens_total=3`，为真；
3. 两序列各1-token解码：`n_tokens=2`、`n_seqs_unq=2`、`n_seq_tokens_total=2`，为假；
4. 4序列各1-token解码：为假；
5. 两序列各2-token Prefill：`n_seq_tokens_total=4`，为真；
6. 共享token：同一token属于多个序列，`n_seq_tokens_total`大于`n_tokens`，为真。

此外，最终补丁复现构建了CPU与CUDA版本，运行了`llama-cli`与`llama-batched-bench`冒烟测试，确认服务可启动、请求可完成、无断言失败。早期全仓测试有同名模块收集冲突，分阶段运行曾通过 235 项。现有 pytest 配置统一收集，资料库单独运行预期 227 通过、9 项依赖真实 GGUF 的测试跳过，配套源码和模型就位时预期 236 通过。

## 6.9 小结

RQ3的结论是：上游确实存在“多序列纯解码被`n_tokens > 1`误判为batch”的语义缺陷；最小修复是新增`n_seq_tokens_total`并改用“是否存在多token序列”的谓词；补丁不主动修改计算图、算子数学定义或量化算法，测试覆盖了纯解码、Prefill与共享token边界。修复是否带来稳定收益，需要第7章的正式配对实验与复现来回答。

## 6.10 补丁的可维护性与上游适配

最小补丁的价值不仅在于“改动少”，还在于“容易审查、容易回退、容易适配上游”。本补丁没有新增公开API、没有改变`llama_ubatch`的内存布局顺序（新字段放在`n_seqs_unq`之后、`n_pos`之前），也没有引入动态分配；所有构造点都显式初始化新字段，避免未初始化值。对上游而言，审查者可以逐点检查：`init`、`ubatch_reserve`、`ubatch_add`与DSV4 raw write四条路径是否都填入正确的`n_seq_tokens_total`；`needs_batch_threads()`是否只在`process_ubatch`调用；测试是否覆盖共享token。若上游后续重构ubatch构造，最可能的风险是“新增构造点忘记填字段”，因此测试应随构造点增加而扩展，而不是只测当前路径。

补丁不包含性能调优、日志格式变更或线程池实现改动，这降低了合并冲突的概率。它也不依赖候选配对实验/最终补丁的实验脚本，因而可以在上游独立构建与测试。需要说明：最终语义补丁尚未上游合并，最新上游`d3178706…`没有该修复；本文不能把本地提交描述为“已被接受”。若未来上游采用不同谓词（例如直接检查`n_seq_tokens > 1`），语义上可能等价，但仍需验证共享token与多序列Prefill边界；这也是第9.2节建议补充跨平台CI的原因。

## 6.11 替代方案与取舍

在确定最终补丁前，候选配对实验评估过几种更简单的替代方案。**方案A：全局调小`-tb`**。把`-tb`从16降到8，可让多序列解码少用线程，但也会让Prefill与真正的batch工作失去16线程并行；H4 C1/C3显示`tb 8→16`本身有约+4.8%的配置收益，全局降`tb`会抵消这部分收益。**方案B：所有ubatch都用解码池**。这会让Prefill明显变慢，因为Prefill需要batch池并行处理序列内多token；架构测量实验的Prefill对线程数敏感，方案B不可取。**方案C：用`n_seqs_unq > 1`判断**。多序列解码的`n_seqs_unq > 1`，会被误判为batch；多序列Prefill也满足该条件，无法区分两者。**方案D：用`n_seq_tokens > 1`判断**。`n_seq_tokens`是“每序列token数”，在等长序列上可区分，但共享token或不等长序列可能失真；最终补丁复现测试中的共享行正是一个反例。**方案E：在server层按请求并发数选择线程池**。这只覆盖HTTP路径，覆盖不了库调用与其他前端，且把调度语义上移会重复运行时逻辑。

最终选择“在ubatch结构体内记录`n_seq_tokens_total`，用`> n_seqs_unq`判断”，原因是它在语义上精确、在实现上局部、在测试上可构造、在性能上只需一次O(n)累加。代价是每个ubatch多4字节，以及所有构造点都必须初始化新字段；后者由编译器的结构体初始化检查与测试覆盖共同兜底。该取舍体现了一个原则：**优先修正语义，而不是用参数或外部策略绕过语义**。

# 第7章 优化效果、稳定性与可复现性（RQ4）

本章历史图表保留当时的统计输出。提交复核发现旧 Bootstrap 在偶数样本下使用了上中位数。按标准中位数重算后，候选版 CPU l512 np4 的 95% 区间为 [1.0118, 1.0660]，配对比值 1.0417、正向 10/10 和 p=0.001953 保持一致。正式模板报告使用校正后的区间。

当前 PR 另做了同源 GGUF 复测，比对 `237d04487` 与 `8c11ad2b9`，沿用 CPU l512 np4、`-t 8 -tb 16` 和 P5 自量化权重。10 对的窗口聚合输出吞吐从 23.1563 到 24.1254 t/s（分别取中位数），对内比值中位数 1.0456（+4.56%，95% CI [0.9998, 1.0560]，精确双侧 p=0.083984，7 正 3 负）。TTFT、TPOT 和 E2E 的对内变化中位数分别为 +1.30%、−8.39% 和 −4.36%。两侧起始背景 CPU 中位数为 67.5%、49.3%，估计受共享机负载影响，当前样本尚未确认收益。测量计划、模型及二进制哈希、20 个原始窗口和两侧各 40 个请求见 `results/p8/PR34649_cpu_l512_np4/`。

本章回答RQ4：修复带来的收益是否在重复实验、消融、泛化与独立复现中保持方向一致；其置信区间、效应量与适用边界如何。本章的主证据是候选修复版正式配对实验（65对、130窗口、320请求）与最终补丁独立复现（3个场景），辅以消融实验消融、泛化实验泛化与稳定性实验稳定性。所有结果均保留负向与未定论项。

## 7.1 正式实验设计

候选配对实验主实验固定1.7B Q4_K_M、`-t 8 -tb 16`，在CPU与CUDA各6个条件上测量：输入长度512/4096 × 并发1/2/4。每个条件先测 5 对，之后 CPU l512 np4 追加 5 对。主条件每窗 4 个请求，每侧 40 个有效请求，两侧合计 80 个。每对由基线与优化版交替运行，窗口聚合输出吞吐以窗口生成 token 总数除以整窗墙钟时间，包含 Prefill 和服务开销。主指标为OPT/ORIG吞吐比值；同时记录TTFT、TPOT、E2E、RSS与显存。

这里的“优化版”是候选修复版本`8326f614d`（`n_tokens > n_seqs_unq`），不是最终语义补丁版本`8f85082d`（`n_seq_tokens_total > n_seqs_unq`）。候选修复版的全部端到端性能数字都属于候选判据版本；最终补丁复现只对最终版本做了3个场景的独立复现，两者不合并统计。模型工件也不同：候选配对实验使用量化权衡实验从官方源模型`980712f…`自行转换并量化的Q4_K_M，最终补丁复现使用基础部署实验/P2记录的预构建GGUF（`6dbdb2e3…`）。因此，候选修复版与最终补丁的差异同时包含判据版本、运行时基线和GGUF生产者三方面因素，不能把最终补丁的未复现单独归因于判据变化。

为减少漂移，实验前清理后台负载，固定电源模式与散热条件，记录温度与可用内存；所有请求使用相同提示与生成长度；失败窗口保留在日志中，不替换。CUDA条件使用`-ngl 99`，CPU条件使用`-ngl 0`。

## 7.2 CPU正式结果：吞吐与时延

图20给出CPU四个条件（l512/l4096 × np1/np4）的配对吞吐。为便于观察，左右面板量纲不同：l512的吞吐约为13–24 tokens/s，l4096约为3.1–3.7 tokens/s；不能跨面板比较绝对值。

<figure>
<img src="figures/Fig14_p5_cpu_throughput.png" alt="P5 CPU吞吐" />
<figcaption>图20 候选配对实验正式实验CPU吞吐：ORIG与OPT配对窗口（注意面板量纲不同）</figcaption>
</figure>

图21给出TPOT与E2E的降幅。CPU l512 np4的TPOT下降7.2%，E2E下降4.0%，TTFT基本持平；l512 np2的TPOT下降8.4%。l4096 np2的吞吐比值虽为1.052，但置信区间跨1，TPOT下降7.9%（5/5），说明Decode层收益仍在，只是被Prefill主导的墙钟稀释。

<figure>
<img src="figures/Fig15_p5_tpot_e2e.png" alt="P5 TPOT与E2E" />
<figcaption>图21 候选配对实验正式实验TPOT与E2E时延降幅（配对窗口中位数）</figcaption>
</figure>

主结果可概括为：**CPU l512 np4是唯一在正式主条件中同时满足“区间排除1、方向10/10、精确Wilcoxon p<0.01”的条件**；l512 np2方向5/5但p=0.063；其余CPU条件区间跨1；CUDA全部条件区间跨1。因此，本文的正式收益声明只针对CPU l512 np4，其他条件作为方向性证据或中性证据。

TTFT、TPOT与E2E的相对变化进一步限定了收益的位置。TTFT基本持平，说明排队与Prefill没有被修复影响；TPOT下降7.2%，说明收益集中在逐token解码；E2E只下降4.0%，因为E2E还包含TTFT与请求调度，Decode只占端到端时间的一部分。对交互式应用，TPOT下降7.2%意味着流式输出的“字速”更稳；对批处理任务，聚合吞吐的4.2%更直接。两类指标不能互相替代，也不能把TPOT的百分比当作E2E的百分比。类似的，l4096 np2的TPOT下降7.9%（5/5）但聚合吞吐区间跨1，说明长输入条件下Prefill时间占比更高，Decode收益被稀释；这不是“修复失效”，而是“指标口径不同”。

## 7.3 十二个主条件的置信区间

图22以森林图展示12个主条件的吞吐比值与95%置信区间。左侧为CPU，右侧为CUDA；虚线为1。可以看到：CPU l512 np4的区间整体位于1右侧；l512 np2的下界略高于1；l4096 np2跨1；np1条件接近1；CUDA条件全部跨1。

<figure>
<img src="figures/Fig16_p5_ratio_forest.png" alt="P5森林图" />
<figcaption>图22 候选配对实验十二个主条件的吞吐比值与95% bootstrap置信区间</figcaption>
</figure>

<p class="tabcap">表18 主配对条件：吞吐比值、区间与方向（OPT/ORIG）</p>

| 条件 | n | 比值 | 95% CI | 正/负 | Wilcoxon p |
|---|---:|---:|---|---:|---:|
| CPU l4096 np1 | 5 | 0.993 | [0.979, 1.019] | 2/3 | 0.813 |
| CPU l4096 np2 | 5 | 1.052 | [0.996, 1.121] | 4/1 | 0.125 |
| CPU l4096 np4 | 5 | 0.996 | [0.931, 1.093] | 1/4 | 0.625 |
| CPU l512 np1 | 5 | 0.992 | [0.942, 1.013] | 2/3 | 0.625 |
| CPU l512 np2 | 5 | 1.057 | [1.004, 1.098] | 5/0 | 0.063 |
| CPU l512 np4 | 10 | **1.042** | **[1.012, 1.074]** | **10/0** | **0.002** |
| CUDA l4096 np1 | 5 | 1.002 | [0.987, 1.041] | 3/2 | 0.625 |
| CUDA l4096 np2 | 5 | 1.001 | [0.925, 1.003] | 3/2 | 0.813 |
| CUDA l4096 np4 | 5 | 0.999 | [0.992, 1.004] | 2/3 | 0.625 |
| CUDA l512 np1 | 5 | 1.062 | [0.986, 1.106] | 3/2 | 0.313 |
| CUDA l512 np2 | 5 | 1.003 | [0.983, 1.050] | 3/2 | 0.625 |
| CUDA l512 np4 | 5 | 1.007 | [0.966, 1.069] | 3/2 | 1.000 |

表18的读法是：比值大于1表示优化版吞吐更高；区间跨1表示在n=5（或10）下无法排除“无差异”；方向计数只描述符号，不代替效应量。CPU l512 np4的区间下界1.012、上界1.074，方向10/0，p=0.002，是本文最强的主条件证据；但其绝对增益只有4.2%，不能外推为“大幅加速”。

## 7.4 线程配置消融

图23与表19给出16单元消融。按单元定义，C1/C2=(8,8)、C3/C4=(8,16)、C5/C6=(16,8)、C7/C8=(16,16)，奇数ORIG、偶数OPT。H1为`t==tb`的空对照，H2为`t8/tb16`下的修复效果，H3为`t16/tb8`下的修复效果，H4为配置效应。

<figure>
<img src="figures/Fig17_p5_ablation.png" alt="P5消融" />
<figcaption>图23 候选配对实验线程配置消融（H2=C4/C3=8/16，H3=C6/C5=16/8）</figcaption>
</figure>

<p class="tabcap">表19 候选配对实验线程配置消融（比值，[95% CI]）</p>

| 对比 | 单元含义 | np1 | np4 |
|---|---|---|---:|
| H1 C2/C1 | (8,8) OPT/ORIG，空对照 | 0.950 [0.612, 1.075] | 1.002 [0.872, 1.054] |
| H1 C8/C7 | (16,16) OPT/ORIG，空对照 | 0.990 [0.961, 1.238] | 1.031 [0.975, 1.084] |
| H2 C4/C3 | (8,16) OPT/ORIG，修复效果 | 0.994 [0.958, 1.015] | 0.972 [0.791, 1.132] |
| H3 C6/C5 | (16,8) OPT/ORIG，修复效果 | 1.006 [0.883, 1.208] | 0.991 [0.794, 1.174] |
| H4 C1/C3 | ORIG (8,8) vs (8,16)，配置效应 | 0.989 [0.902, 1.052] | **0.954 [0.919, 0.995]** |
| H4 C4/C1 | OPT (8,16) vs ORIG (8,8) | 0.969 [0.937, 1.103] | 1.042 [0.825, 1.138] |
| H4 C4/C7 | OPT (8,16) vs ORIG (16,16) | 0.996 [0.883, 1.253] | 0.985 [0.710, 1.072] |
| 交互 | (C4/C2)×(C1/C3) | 1.015 | 1.051 |

消融给出三点信息。第一，H1空对照的区间均跨1，说明当两池相同时修复没有可测影响，协议没有明显偏置。第二，H2在np4的点估计为0.972、区间[0.791,1.132]，5对样本下无法确认；这与主配对实验 10对直接测量（+4.2%）并不矛盾，而是功效不足。第三，H4 C1/C3在np4为0.954、区间[0.919,0.995]、方向0/5，说明在ORIG下把`tb`从8调到16本身带来约+4.8%的配置收益。将两者结合：主配置`-t 8 -tb 16`让Prefill继续用16线程batch池，而修复让纯解码改用8线程解码池，理论上可同时获得配置与修复的收益；但消融的5对样本不足以独立证明“可加”，交互比1.015/1.051只作描述。

## 7.5 作用机制

修复的机制是“选对线程池”，而不是“算得更快”。稳定性实验的动态错峰诊断直接观测了ubatch流向：在4请求、128/1024输入、32/128生成的负载下，共记录138个ubatch；其中纯解码131个，ORIG有129个走batch池，OPT为0个；prefill 7个，两版均走batch池。也就是说，修复几乎把所有纯解码ubatch从`-tb`切到了`-t`，而Prefill路径保持不变。这一观测与谓词语义完全一致，是比吞吐数字更直接的机制证据。

线程池切换为什么能带来约4%的吞吐？多序列纯解码的每个序列只有1个token，单个ubatch的矩阵乘规模小；16线程的batch池需要更多的任务分发、同步与尾部等待，而8线程解码池的固定开销更低。TPOT下降7.2%而TTFT持平，说明收益集中在Decode阶段；E2E只下降4.0%，因为Prefill与排队时间未被优化。CUDA的主计算不在CPU线程池，故接近中性，这也符合机制。

## 7.6 泛化与负向结果

图24与表20给出15个泛化/敏感性条件。总体看，修复的方向在多数CPU条件为正，但并非普遍有效：0.6B CPU np4为+12.3%但区间跨1；KV Q8为+4.2%且区间排除1（3/3）；KV Q8/Q4为−1.9%（0/3）；Q5_K_M与Q3_K_M分别为−4.7%与−7.4%，方向0/5；offload与长上下文多为中性；CUDA全部跨1。

<figure>
<img src="figures/Fig18_p5_generalization_negative.png" alt="P5泛化与负向结果" />
<figcaption>图24 候选修复版泛化与敏感性条件，包括Q5_K_M/Q3_K_M负向结果</figcaption>
</figure>

<p class="tabcap">表20 候选修复版泛化与敏感性（OPT/ORIG，n与方向）</p>

| 条件 | n | 比值 | 95% CI | 正/负 |
|---|---:|---:|---|---:|
| 长上下文 CPU l8192 np2 | 5 | 0.973 | [0.946, 1.077] | 1/4 |
| 长上下文 CUDA l8192 np2 | 5 | 1.000 | [0.954, 1.026] | 2/3 |
| KV F16 CPU np4 | 3 | 0.973 | [0.931, 1.093] | 1/2 |
| KV Q8 CPU np4 | 3 | 1.042 | [1.023, 1.070] | 3/0 |
| KV Q8/Q4 CPU np4 | 3 | 0.981 | [0.940, 0.991] | 0/3 |
| 0.6B CPU np1 | 5 | 0.999 | [0.864, 1.149] | 2/3 |
| 0.6B CPU np4 | 5 | 1.123 | [0.977, 1.284] | 4/1 |
| 0.6B CUDA np4 | 5 | 0.997 | [0.989, 1.117] | 1/4 |
| offload ngl0 CPU np4 | 3 | 1.012 | [1.009, 1.058] | 3/0 |
| offload ngl8 CUDA np4 | 3 | 1.092 | [0.800, 1.328] | 2/1 |
| offload ngl16 CUDA np4 | 3 | 0.983 | [0.881, 1.099] | 1/2 |
| offload ngl99 CUDA np4 | 3 | 1.011 | [0.966, 1.069] | 2/1 |
| 权重Q8 CPU np4 | 5 | 0.980 | [0.968, 1.099] | 2/3 |
| 权重Q5_K_M CPU np4 | 5 | **0.953** | **[0.936, 0.964]** | **0/5** |
| 权重Q3_K_M CPU np4 | 5 | **0.926** | **[0.880, 0.976]** | **0/5** |

Q5/Q3的负向结果必须保留并解释。一个可能的机制是：低比特权重量化把Decode进一步推向带宽受限，8线程解码池的内存级并行低于16线程batch池，因而吞吐略降；但本文没有对这一机制做专门测量，不能把它当成已证实的因果解释。可以确定的是：修复并非“所有条件都更快”，在Q5/Q3权重下存在约5%–7%的回退。这一边界对部署很重要：若使用低比特权重，应重新做配对实验，而不是直接套用Q4_K_M的结论。

KV Q8/Q4的−1.9%（0/3）同样说明“修复+KV量化”不是无条件叠加。KV Q8单独为正（+4.2%，3/3），Q8/Q4为负；两者的线程池收益与KV读取模式交互，本文样本只有3对，不能进一步分解。长上下文l8192 CPU为0.973（1/4），与“KV读取量增大后解码池并行不足”的假设一致，但区间跨1。

## 7.7 独立复现

最终补丁复现在补丁提交上重新构建，独立运行PM1–PM3。PM1为CPU l512 np4，3对；PM2为CPU l512 np1，1对；PM3为CUDA l512 np4，1对。这里的补丁是最终判据版本`8f85082d`，与候选修复版本`8326f614`不同；最终补丁复现使用的模型也是基础部署实验/架构测量实验的预构建Q4_K_M GGUF（1.7B revision `6dbdb2e3…`），而非候选配对实验所用的量化权衡实验自量化工件。结果如表21与图25。

<figure>
<img src="figures/Fig20_p6_reproduction.png" alt="P6复现" />
<figcaption>图25 最终补丁独立复现PM1–PM3（PM1 n=3；PM2/PM3单配对，无置信区间）</figcaption>
</figure>

<p class="tabcap">表21 最终补丁独立复现（OPT/ORIG）</p>

| 场景 | n | ORIG (t/s) | OPT (t/s) | 比值 | 95% CI | 方向 |
|---|---:|---:|---:|---:|---|---:|
| PM1 CPU l512 np4 | 3 | 27.602 | 27.578 | 1.012 | [0.976, 1.043] | 2+/1− |
| PM2 CPU l512 np1 | 1 | 16.641 | 16.181 | 0.972 | — | 0/1 |
| PM3 CUDA l512 np4 | 1 | 345.072 | 348.275 | 1.009 | — | 1/0 |

PM1的比值1.012、区间[0.976,1.043]，方向2/1，未达到统计显著；它**没有复现候选修复版的+4.2%**，但也**没有否定小正效应**——区间包含1与1.04，样本只有3对。PM2为单配对0.972，说明单序列条件可能出现小幅回退（与线程池切换的预期中性不符，但单样本不能下结论）；PM3为单配对1.009，CUDA接近中性，与机制一致。

因此，RQ4的复现结论应表述为：“方向一致但证据有限；候选修复版的最强主条件在最终补丁复现中未能以统计显著的方式复现。”这比“修复已稳定获得4%收益”更准确，也更符合数据。最终补丁的贡献在于独立构建、测试与方向性复现，而不是重复候选修复版的显著性。

## 7.8 候选修复版与最终补丁证据并列

图26把候选修复版与最终补丁的CPU/CUDA结果并列。需要强调：两者的基线批次、构建时间与样本量不同，候选修复版的CPU l512 np4基线中位数为23.09 t/s，最终补丁复现为27.60 t/s；这不是同一基线，不能合并统计，也不能用最终补丁的绝对值去否定候选配对实验。并列的目的是看“方向是否一致”，而不是“数值是否相等”。

<figure>
<img src="figures/Fig21_p5_p6_evidence_comparison.png" alt="P5与P6证据并列" />
<figcaption>图26 候选修复版与最终补丁证据并列展示（不同基线、不同批次，不合并统计）</figcaption>
</figure>

从证据强度看，主配对条件提供了区间与p值，最终补丁复现提供了独立构建与方向性检查；两者结合的支持力度是“有条件的中等证据”，而不是“强证据”。这也是本文不把4.2%写成“普遍加速”的原因。

## 7.9 稳定性与资源

表22给出稳定性实验持续并发结果。CPU ORIG的20轮中位吞吐为26.34 t/s，CV 11.6%，范围18.66–31.96；CPU OPT为28.22 t/s，CV 2.1%，范围26.79–28.55。CUDA两侧分别为367.46与367.12 t/s，CV 0.8%与0.7%。CPU OPT的变异显著低于ORIG，说明修复后线程池选择更稳定；但这是顺序运行、非交错配对，稳定性比值只作描述，不作因果效应量。

<p class="tabcap">表22 候选修复版持续并发稳定性（CPU 20轮/侧，CUDA 5轮/侧）</p>

| 后端 | 实现 | 轮数 | 中位吞吐 (t/s) | CV | 最小–最大 |
|---|---|---:|---:|---:|---|
| CPU | ORIG | 20 | 26.34 | 11.6% | 18.66–31.96 |
| CPU | OPT | 20 | 28.22 | 2.1% | 26.79–28.55 |
| CUDA | ORIG | 5 | 367.46 | 0.8% | 364.02–371.41 |
| CUDA | OPT | 5 | 367.12 | 0.7% | 365.69–372.40 |

资源方面，RSS在两版、两后端均以约+280 MB/轮增长后平台化：CPU OPT峰值7.68 GB、ORIG 6.61 GB；CUDA均2.92 GB。该增长与修复无明确关联，本文未定位到具体分配来源，作为开放项披露。CPU阶段可用内存最低294 MB、热区峰值89.9°C；CUDA阶段可用内存5.63 GB、显存峰值3017 MiB、GPU温度峰值65°C。在15.65 GiB内存的机器上，CPU多并发+长上下文会逼近内存上限，部署时应预留余量。

附录图A-1给出稳定性曲线。CPU ORIG的波动明显大于OPT；CUDA两条曲线几乎重合。曲线与表22一致，不再重复解释。

## 7.10 数值与质量保持

修复只改线程池选择，理论上不应主动改变数值计算。质量回归的检查支持这一点，如表23；该结论的覆盖范围限于已测提示、采样参数与后端，不构成“所有输入逐位相同”的证明。E1单请求贪心在7个提示、2次重复、2个实现上共28/28逐token相同；E2并发4队列×5轮共20/20请求对相同，补充对照12/12跨侧相同；E3的top-1全一致，top-10平均重叠0.873–0.926，被选token logprob绝对差均值4.6e-5–1.13e-3、最大0.0341，属于浮点归约顺序量级；E4的PPL在CPU 16.3627、CUDA 16.4878、0.6B 20.3171上四位小数相同；E5的KV量化PPL在基线与优化版之间相同，Q4/Q4的PPL明显高于F16（17.4508 vs 13.8743），因此主线不使用Q4/Q4。

<p class="tabcap">表23 质量与数值一致性（质量回归）</p>

| 实验 | 检查 | 结果 | 解释 |
|---|---|---|---|
| E1 | 7提示×2重复×2实现 | 28/28逐token相同 | 无差异 |
| E2 | 4队列×5轮 | 20/20请求对相同；补充12/12 | 无差异 |
| E3 | np4 logits top-10 | top-1全一致；重叠0.873–0.926；logprob差≤0.0341 | 浮点归约顺序 |
| E4 | PPL CPU/CUDA/0.6B | 16.3627/16.4878/20.3171，四位相同 | 无差异 |
| E5 | KV量化PPL | F16 13.8743；Q8 13.8749；Q8/Q4 13.8264；Q4 17.4508 | Q4不可默认 |

“数值不变”与“质量不变”不是同一概念。逐token相同与PPL相同支持“修复未改变模型输出”；但PPL不能覆盖所有任务，E3的logprob微小差异也说明浮点归约顺序仍会影响概率。对本文的目标（性能优化），这已足够；对质量敏感应用，仍应做任务级评测。

## 7.11 小结

RQ4的结论是：候选修复判据在CPU l512 np4上获得+4.2%的正式吞吐收益（CI [1.012,1.074]，10/10，p=0.002），TPOT −7.2%、E2E −4.0%；CUDA接近中性；消融显示`tb 16`本身有配置收益，H2在5对下未定论；泛化中Q5/Q3与KV Q8/Q4出现负向或未定论；最终语义补丁判据的独立复现方向一致但未达显著，未确认同量级收益；稳定性与数值一致性良好，但存在RSS增长与内存余量风险。整体证据等级为“有条件的中等证据”，适用边界为：CPU、Q4_K_M、512输入、4并发、`-t 8 -tb 16`、F16 KV，且性能数字属于候选修复版本。

## 7.12 证据强度与结论映射

为避免“一个数字走天下”，本文把结论按证据强度分为四级。**A级（正式主条件）**：CPU l512 np4的+4.2%，有配对区间、方向计数与p值，支持“在该条件下有效”；**B级（正式但未定论）**：CPU l512 np2的+5.7%（p=0.063）与CPU l4096 np2的+5.2%（CI跨1），只能支持“方向为正、未达显著”；**C级（探索/泛化）**：0.6B CPU np4 +12.3%、KV Q8 +4.2%、ngl0 +1.2%（n=3）等，用于边界探测，不进入主结论；**D级（中性/负向/未成立）**：CUDA全部条件、Q5/Q3负向、KV Q8/Q4负向、最终补丁复现 PM1未显著、上游未合并，必须保留并写入限制。

这一分级与第1.4节的约定一致，也与表18–表21的n、CI、方向一一对应。它的作用是防止三种常见误读：把C级当A级（例如把0.6B的+12.3%说成“普遍提升”）；把D级的中性当“无效”（最终补丁复现 PM1的CI [0.976,1.043]既包含1也包含1.04，不能证明无效）；把不同基线的候选配对实验/P6数值直接比较（23.09 vs 27.60不是同一基线）。只有按证据强度映射，报告才能既不过度谦虚、也不过度承诺。

## 7.13 参数敏感性与结果稳健性

本文对统计参数做了两点敏感性检查。第一，**区间方法**：主条件使用10,000次bootstrap中位数区间；对n=10的CPU l512 np4，区间[1.012,1.074]不跨1，方向10/0；若改用均值的正态近似，均值为1.0417，标准差约0.02，结论方向不变，但区间略窄。报告选择中位数与bootstrap，是因为吞吐比值存在右偏与离群点，均值区间会高估精度。第二，**效应量**：主条件的rank-biserial为1.0（10/0），与p=0.002一致；PM1的rank-biserial为0.333（2/1），与CI跨1一致。没有发现“p显著但效应量接近0”或“效应量大但不显著”的矛盾。

结果对条件的敏感性已经在第5.8、7.6、7.12节展开：Q5/Q3负向、KV Q8/Q4负向、CUDA中性、np1中性、l4096稀释。本文没有做“去掉某个条件后重新算总平均”的事后选择，也没有把多个条件合并成“总体提升”。所有结论都以单条件为单位；这不是保守，而是因为不同条件的机制不同，合并会掩盖负向。若未来需要“总体效应”，应预先定义权重与分层，而不是在看到结果后选择。

# 第8章 讨论

## 8.1 三层优化的贡献与关系

本文的贡献不是单一算法的突破，而是一条可审计的“测量—选择—修复—验证”链路。**架构层**用同一套基准刻画了CPU/CUDA、线程、P/E核、offload与上下文深度的交互，并用带宽微基准解释了两个反直觉现象：全offload的Decode不一定优于部分offload，线程数增加不一定提升Decode。这些测量本身不新，但它们为后续配置与补丁提供了边界。**配置层**没有重新发明量化，而是把GGUF已有的7档权重与4种KV组合放在体积、PPL、容量与吞吐四个维度上系统比较，给出质量预算下的条件推荐。**源码层**定位并修复了一个具体的谓词缺陷，补丁只有5文件、+136/−6行，却改动在关键调用点；它的价值在于“语义正确 + 可测试 + 数值不变”，而不是代码规模。

三层之间存在耦合，但不能互相替代。量化减少了每token字节数，使Decode更接近带宽上限；线程池选择减少了调度开销，使同一量化下的Decode更稳定。本文的消融显示，`tb 16`本身有约+4.8%的配置收益，而修复让纯解码改用`t 8`；两者结合的理论收益大于单独一层，但5对消融不足以证明强可加性。第7章的交互比1.015/1.051只作描述，正是为了避免把“配置+修复”的混合效应误写成“修复单独贡献”。

## 8.2 适用边界

本文结论的适用边界可以写成一条“配置断言”：

> 在Intel i7-13620H + RTX 4060 Laptop、Windows 11、llama.cpp b12855 + 候选修复判据`8326f614d`、Qwen3-1.7B Q4_K_M、F16 KV、输入512、并发4、`-t 8 -tb 16`、CPU后端的条件下，候选判据带来约4.2%的吞吐提升（95% CI [1.012,1.074]，10/10，p=0.002），TPOT下降约7.2%，E2E下降约4.0%。最终语义补丁判据`8f85082d`在更小样本、不同GGUF工件上的复现未确认同量级收益。

离开这条断言中的任一关键条件，结论都可能变化：CUDA接近中性；np1中性；Q5/Q3权重出现负向；KV Q8/Q4出现小幅负向；长上下文CPU为0.973但区间跨1；0.6B CPU np4为+12.3%但区间跨1；最终补丁独立复现未达显著。把这些边界写清楚，比声称“普遍加速”更有用，也更符合课程项目对“真实数据、真实负结果”的要求。

## 8.3 与相关工作的关系

与GQA[3]、RoPE[4]、RMSNorm[5]、FlashAttention-2[6]等结构/算子工作相比，本文不修改模型结构，也不实现新的注意力内核；我们把这些工作视为“固定底座”，在其上测量量化与调度的交互。与GPTQ[11]、AWQ[12]、LLM.int8()[10]、KVQuant[14]等量化工作相比，本文不提出新的量化算法，而是使用GGUF内置格式做系统权衡；因此Q4_K_M的+11.35% PPL不能被解读为“4-bit的理论极限”，它只是该格式在该模型上的实测。与Pope等[15]的推理系统分析相比，本文的规模小得多，但胜在单机、可复现、保留原始日志与负结果。与Hoefler等[19]、Georges等[18]的统计方法学相比，本文的n=5/10并不算大，但配对、bootstrap、Wilcoxon与方向计数的组合，足以避免“单次运行+百分比”的常见误导。

## 8.4 工程启示

第一，**线程池选择是语义问题，不是调参问题**。`n_tokens > 1`看起来像“有多个token”，但对多序列纯解码，它只表示“有多个序列”；把“token数”当成“Prefill标志”会在特定并发下选错池。正确的判据应问“是否存在多token序列”，并在共享token场景使用序列-token对计数。这个教训可以推广到其他“用规模代理类型”的启发式：当规模与语义不一致时，应显式建模语义。

第二，**配置优化要先确定质量预算，再谈速度**。Q4_K_M的2.4–2.7倍Decode提升很诱人，但+11.35% PPL对某些任务是可接受的，对另一些不是；Q5_K_M只损失0.73% PPL，却仍有63.8%体积缩减与约2.5倍CPU Decode提升。把“质量预算”写成显式约束，比事后解释“效果还不错”更可靠。

第三，**测量协议决定结论的可信度**。并发探索实验 E7的+27.9%在正式配对中收缩为+4.2%，这不是数据造假，而是探索性单批次与正式配对的区别。若只报告E7，会严重高估；若只报告最终补丁的1.2%，又会低估候选修复版的条件效应。正确做法是同时报告两者，并说明基线、样本与证据等级。

第四，**稳定性与资源是部署的一部分**。CPU OPT的CV从11.6%降到2.1%，说明修复改善了可预测性；但RSS每轮+280 MB后平台化、可用内存最低294 MB、热区89.9°C，说明16 GB机器在多并发长上下文下仍有OOM/热降频风险。性能优化不能只看中位吞吐。

## 8.5 效度威胁

**内部效度**：实验在个人笔记本上运行，后台进程、Windows调度、温度与页缓存可能造成漂移。配对窗口与交替运行只能部分消除；稳定性实验的稳定性阶段是顺序运行而非交错配对，因此其比值只作描述。候选修复版与最终补丁的基线批次不同，不能合并；这也是本文反复强调“不合并统计”的原因。

**外部效度**：单机、单GPU、单操作系统、单模型系列。CPU的P/E核异构、GPU的8 GB显存与PCIe Gen4×8都是特定配置；服务器多核、多GPU、Linux与不同驱动下的结论可能不同。本文不声称跨硬件普适。

**构念效度**：聚合吞吐、TPOT、E2E与PPL都是代理指标。聚合吞吐高不一定代表交互体验好；PPL低不一定代表生成质量高；TTFT/TPOT由客户端时间戳计算，受网络与Python客户端影响。E1–E5的质量检查覆盖了逐token、并发、logits与PPL，但仍不能替代任务级评测。

**统计效度**：n=5的bootstrap区间较宽，p值功效有限；“不显著”不能解释为“无差异”。主条件报告原始p值，未做多重比较校正；消融与泛化实验为探索性，结论以方向与区间位置为主。PM2/PM3为单配对，不构造区间；PM1只有3对，区间跨1。所有这些都在表格中标注，避免过度解读。

## 8.6 不足与开放项

本文明确保留以下开放项。第一，**模型工件双轨**：基线/架构与独立复现实验使用lmstudio-community的预构建Q4_K_M GGUF（`6dbdb2e3…`/`c9563381…`），量化与正式配对验证实验使用官方源模型（`980712f…`/`d033240…`）自行转换并量化的Q4_K_M；两条工件链均有哈希与下载记录，但量化生产者不同，本文无法把候选修复版与最终补丁的差异拆分到“判据版本”与“工件差异”两个因素。第二，**H2未定论**：消融中`t8/tb16`的5对区间很宽（0.791–1.132），不能据此否定主配对实验的10对直接测量，也不能宣称已确认。第三，**历史测试布局兼容**：仓库已通过`pytest.ini`（`--import-mode=importlib`）与阶段模块隔离加载修复了历史同名测试文件冲突，现支持根目录单命令 `python run.py test` 在配套源码与模型就位时通过 236 项，资料库单独检出时为 227 通过、9 跳过。第四，**独立复现样本有限**：PM1 n=3，PM2/PM3单配对，独立复现只能提供方向性证据。第五，**RSS增长未定位**：约+280 MB/轮后平台化，未找到具体分配来源。第六，**上游状态**：最终语义补丁已完成本地与独立工作树验证，并于2026年12月14日基于最新`master`（`0f8f3d7b9`）重测提交上游可复现Issue `#34648` 与Pull Request `#34649`（初次 PR head `aaa19def6`）。2026 年 12 月 25 日，PR head 更新为 `8c11ad2b9`，父提交为 `237d04487`。本地原生测试 64 用例、486 断言、0 失败。PR 仍开放，已请求代码所有者审阅。

这些开放项不影响本文主结论的成立，但限定了结论的可迁移性与可完全复现程度。把所有开放项写在正文而不是藏在附录，是为了让审阅者能够按同一证据标准复核，而不是只看到结论。

## 8.7 研究贡献与可复现性

本文的贡献可归纳为三点。第一，**分层证据链**：从环境与硬件测量，到量化配置比较，再到ubatch谓词的源码修复，每一层都有独立的对照与边界，而不是只展示“优化后更快”的单点。第二，**配置与源码的联动**：量化选择决定了每token的字节数与Decode的带宽压力，线程池判据决定了同一量化下的调度开销；本文把两者放在同一测量框架内，并明确它们不能互相替代。第三，**负结果与可复核性**：Q5/Q3权重量化回退、KV Q4质量损失、CUDA中性、最终补丁复现未达显著与上游未合并均保留在正文与数据中；这些结果不是失败，而是结论边界的一部分。

在个人贡献与上游关系上，最终语义补丁为本地独立提交（`8f85082d`），其源码差异、测试与构建日志均保留；课程上游与上游主线的代码归属见参考文献[8]与第6.6节，未把他人代码写成个人成果。该补丁尚未合并到上游，因此本文的性能结论只对文中固定版本、工件与实验条件成立，不构成对上游发行版的普遍声明。

可复现性方面，环境构建与量化基线的原始数据、并发优化与复现验证的实验脚本、统计协议与失败日志均保留，报告中的数值可追溯到CSV或JSON。模型权重不随仓库分发，需要按数据来源清单重新下载；构建与复现命令见附录B，运行环境与限制见`report/README.md`。

# 第9章 结论与展望

## 9.1 结论

本文围绕Qwen3在CPU-GPU异构个人计算机上的推理性能，完成了架构分析、配置优化与源码修复三层工作，主要结论如下。

**RQ1（架构层）：** Prefill与Decode的瓶颈不同。全offload CUDA的Prefill可达CPU的约54–60倍，但Decode仅约7–8倍；CPU线程数在8附近饱和，继续增加会使Decode回退；P核单核Prefill约为E核的2.9倍；部分offload的Decode在24层见顶，全offload的Prefill继续上升；上下文深度通过KV Cache放大带宽约束。实测CPU triad 20.09 GB/s、PCIe H2D/D2H 8.0–12.4 GB/s，能够解释上述趋势。

**RQ2（配置层）：** 权重量化的质量拐点在Q5/Q4之间。Q5_K_M的PPL仅+0.73%、体积−63.8%；Q4_K_M的PPL+11.35%、体积−68.5%、Decode约2.4–2.7倍；Q3_K_M+30.60%，Q2_K+725.49%不可用。KV Q8容量−46.9%且PPL基本中性；Q8/Q4容量−59.4%、长上下文Decode+48.4%但需任务验证；Q4/Q4 PPL+30.9%不默认使用。1%质量预算下，1.7B推荐Q5_K_M，0.6B推荐Q8_0。

**RQ3（源码层）：** 上游`ubatch.n_tokens > 1`把多序列纯解码误判为batch，导致使用`-tb`而非`-t`。候选配对实验以候选判据`n_tokens > n_seqs_unq`覆盖普通多序列解码；最终补丁复现进一步发现共享token反例，最终以5文件、+136/−6行新增`n_seq_tokens_total`与`needs_batch_threads()`，把判据改为`n_seq_tokens_total > n_seqs_unq`；测试从62/412增至63/456/0失败；补丁不主动修改计算图、算子数学定义或量化算法，并在已测条件下通过数值一致性检查。

**RQ4（效果与复现）：** 候选修复判据在CPU l512 np4的正式配对实验中得到吞吐比值1.042（95% CI [1.012,1.074]，10/10，p=0.002），TPOT−7.2%，E2E−4.0%；CUDA中性；消融显示`tb16`配置本身约+4.8%，H2在5对下未定论；泛化中Q5/Q3与KV Q8/Q4出现负向。最终语义补丁判据在3对复现中方向为正但未达显著（PM1 1.012，CI [0.976,1.043]，n=3），未确认候选配对实验同量级收益。因此，本文支持“候选修复版补丁在特定CPU多并发条件下取得可测的吞吐收益”；最终语义补丁进一步完善了线程池选择语义并通过相关测试，但其性能收益及具体调度机制仍需进一步验证。本文不支持“普遍加速”“CUDA同样受益”或“最终语义补丁判据已复现4.2%”，也不把吞吐测量结果解释为已经由硬件计数器证明调度开销降低；收益大小取决于并发、量化、上下文、模型工件与后端，必须逐条件验证。

## 9.2 展望

后续工作有五个方向。第一，**扩大样本与硬件范围**：在Linux、不同CPU/GPU、不同PCIe配置上重复主条件，使用更多配对与分层bootstrap，检验4.2%是否可迁移。第二，**硬件计数器与kernel级剖析**：用perf/NSight验证“带宽受限”与“线程池同步开销”的机制，而不只依赖吞吐与理论估算。第三，**上游协作**：在符合课程规范的前提下，把最小补丁整理为可审查的PR，补充跨平台CI与更多ubatch边界测试；在未合并前，本文继续如实标注“本地贡献”。第四，**KV量化的任务级评测**：Q8/Q4在PPL上中性，但需在高熵生成、长链推理、代码与多轮对话上评测，避免PPL掩盖质量差异。第五，**自适应线程池**：根据ubatch的序列数、token数与历史吞吐动态选择线程池，而不是固定`-t/-tb`；这需要在更多负载上验证，避免引入新的抖动。

## 9.3 复现说明

本报告使用完整实验记录与已核验资产；原始测量、统计协议与失败日志均保留，负结果未被删除或替换。最终语义补丁位于独立贡献工作树，未改动全部原始实验数据与历史manifest。报告中的图表由`scripts/p7/build_report_assets.py`从原始CSV与图资产生成；PDF由`scripts/p7/build_report.py`以Markdown→HTML→Playwright/Edge→PyMuPDF流程生成。复现命令、输入文件与依赖说明见附录B。

研发记录列出的 AI 助手包含 Codex、Qoder 与 Antigravity。主要用途为源码与资料梳理、实验脚本和测试辅助、构建排查与文档整理。提交前的实验口径复核与附件修订也使用了 Codex，具体核验见课程模板报告第六节。

# 参考文献

[1] Qwen Team. Qwen3 Technical Report[R/OL]. arXiv:2505.09388, 2025. https://arxiv.org/abs/2505.09388.

[2] VASWANI A, SHAZEER N, PARMAR N, et al. Attention Is All You Need[C]//Advances in Neural Information Processing Systems 30. 2017: 5998-6008.

[3] AINSLIE J, LEE-THORP J, DE JONG M, et al. GQA: Training Generalized Multi-Query Transformer Models from Multi-Head Checkpoints[C]//Proceedings of EMNLP 2023. arXiv:2305.13245.

[4] SU J, LU Y, PAN S, et al. RoFormer: Enhanced Transformer with Rotary Position Embedding[J]. Neurocomputing, 2024, 568: 127063. DOI:10.1016/j.neucom.2023.127063.

[5] ZHANG B, SENNRICH R. Root Mean Square Layer Normalization[C]//Advances in Neural Information Processing Systems 32. 2019: 12360-12371.

[6] DAO T. FlashAttention-2: Faster Attention with Better Parallelism and Work Partitioning[C]//International Conference on Learning Representations (ICLR). 2024. arXiv:2307.08691.

[7] WILLIAMS S, WATERMAN A, PATTERSON D. Roofline: An Insightful Visual Performance Model for Multicore Architectures[J]. Communications of the ACM, 2009, 52(4): 65-76. DOI:10.1145/1498765.1498785.

[8] GERGANOV G, llama.cpp contributors. llama.cpp: LLM Inference in C/C++[EB/OL]. GitHub. https://github.com/ggml-org/llama.cpp. 基线提交9a278b02b83d476d7c9758c8c91e32392f896e66.

[9] GGML Project. GGUF File Format Specification[EB/OL]. https://github.com/ggml-org/ggml/blob/master/docs/gguf.md.

[10] DETTMERS T, LEWIS M, BELKADA Y, et al. LLM.int8(): 8-bit Matrix Multiplication for Transformers at Scale[C]//Advances in Neural Information Processing Systems 35. 2022. arXiv:2208.07339.

[11] FRANTAR E, ASHKBOOS S, HOEFLER T, et al. GPTQ: Accurate Post-Training Quantization for Generative Pre-trained Transformers[C]//International Conference on Learning Representations (ICLR). 2023. arXiv:2210.17323.

[12] LIN J, TANG J, TANG H, et al. AWQ: Activation-aware Weight Quantization for LLM Compression and Acceleration[C]//Proceedings of Machine Learning and Systems (MLSys). 2024. arXiv:2306.00978.

[13] DETTMERS T, SVIRSCHEVSKI R, EGIAZARIAN V, et al. The Case for 4-bit Precision: k-bit Inference Scaling Laws[C]//International Conference on Machine Learning (ICML). 2023. arXiv:2212.09720.

[14] HOOPER C, KIM S, MOHAMMADZADEH H, et al. KVQuant: Towards 10 Million Context Length LLM Inference with KV Cache Quantization[C]//Advances in Neural Information Processing Systems 37. 2024. arXiv:2401.18079.

[15] POPE R, DOUGLAS S, CHOWDHERY A, et al. Efficiently Scaling Transformer Inference[C]//Proceedings of Machine Learning and Systems (MLSys). 2023. arXiv:2211.05102.

[16] DAGUM L, MENON R. OpenMP: An Industry Standard API for Shared-Memory Programming[J]. IEEE Computational Science and Engineering, 1998, 5(1): 46-55. DOI:10.1109/99.660313.

[17] CURTSINGER C, BERGER E D. STABILIZER: Statistically Sound Performance Evaluation[C]//Proceedings of ASPLOS. 2013: 219-228. DOI:10.1145/2451116.2451141.

[18] GEORGES A, BUYTAERT D, EECKHOUT L. Statistically Rigorous Java Performance Evaluation[C]//Proceedings of OOPSLA. 2007: 574-590. DOI:10.1145/1297027.1297033.

[19] HOEFLER T, BELLI R. Scientific Benchmarking of Parallel Computing Systems[C]//Proceedings of SC. 2015: Article 73. DOI:10.1145/2807591.2807644.

[20] PINEAU J, VINCENT-LAMARRE P, SINHA K, et al. Improving Reproducibility in Machine Learning Research: A Report from the NeurIPS 2019 Reproducibility Program[J]. Journal of Machine Learning Research, 2021, 22(132): 1-20.

[21] Intel Corporation. Intel Core i7-13620H Processor (24M Cache, up to 4.90 GHz) Specifications[EB/OL]. https://www.intel.com/content/www/us/en/products/sku/232130/intel-core-i713620h-processor-24m-cache-up-to-4-90-ghz/specifications.html.

[22] NVIDIA Corporation. GeForce RTX 4060 Laptop GPU Specifications[EB/OL]. https://www.nvidia.com/en-us/geforce/graphics-cards/40-series/rtx-4050-4050ti-4060-laptop/.

[23] NVIDIA Corporation. CUDA C++ Programming Guide[EB/OL]. https://docs.nvidia.com/cuda/cuda-c-programming-guide/.

# 附录A 补充图表

附录A给出候选修复版持续并发的稳定性曲线。正文第7.9节已给出表中数值，此处只补图，不重复结论。该图为正文图26之后的补充图，编号为附图A-1，不占用正文图号。

<figure>
<img src="figures/Fig19_p5_stability.png" alt="P5稳定性" />
<figcaption>附图A-1 候选修复版持续并发稳定性（CPU 20轮/侧，CUDA 5轮/侧）</figcaption>
</figure>

# 附录B 复现命令与文件清单

本报告的复现分为四步：生成图表资产、生成PDF、审计PDF版面、核对数据。以下命令在仓库根目录执行，Windows PowerShell与Git Bash均可；Python依赖见`report/README.md`。

<p class="tabcap">表24 复现命令</p>

| 步骤 | 统一入口命令（推荐） | 产物 |
|---|---|---|
| 1. 环境与测试 | `python run.py check-env` / `python run.py test` | 环境诊断、独立资料库 227 通过、9 跳过，配套模型和源码就位后 236 通过 |
| 2. 文档重建 | `python run.py build-docs --scope submission` 或 `--scope archive` | 模板 PDF、DOCX 与答题框稿，或扩展技术报告 |
| 3. 审计 | `python run.py audit` | 核对正式提交版、扩展技术报告、答辩和来源台账 |
| 4. 离线演示 | `python run.py demo` | 谓词 5 类边界验证与核心实验汇总输出 |

主要输入文件包括：`report/meta/final_experiment_summary.csv`（402行、25字段）、`report/meta/paper_claims_evidence.csv`（15条主张、11字段）、`report/meta/figure_index.csv`（27行）、`results/p7/reconciliation/*`、`figures/p7/`与`figures/p7/mechanism/`。主要输出文件包括：`report/report.md`、`report/report.pdf`、`report/references.bib`、`report/figures/`、`report/meta/report_figure_mapping.csv`、`report/meta/report_data_verification.csv`、`report/meta/pdf_layout_checks.csv`。

# 附录C 15条论文主张核对摘要

表25汇总15条主张的核对结论。完整证据、限制与推荐措辞见`report/meta/paper_claims_evidence.csv`与自动化数据核对脚本。该表的作用是防止“把有条件支持写成普遍成立”，并保留不成立与未验证项。

<p class="tabcap">表25 15条论文主张核对摘要</p>

| ID | 主张（缩写） | 结论 | 方向 | 关键边界 |
|---|---|---|---|---|
| C01 | CUDA吞吐显著高于CPU | 支持（全offload） | 正 | ngl0/部分offload差距小 |
| C02 | 增加CPU线程总能提高性能 | 不支持 | 负 | 8线程后Decode回退 |
| C03 | Decode受访存限制 | 有条件支持 | 条件 | 无硬件计数器；理论估算 |
| C04 | 权重量化减少存储 | 支持 | 正 | 单模型；文件大小≠峰值内存 |
| C05 | Q4_K_M性能质量折中较好 | 有条件支持 | 条件 | PPL+11.3%；非所有任务最优 |
| C06 | 比特越低速度越快 | 不支持 | 负 | 非单调；Q2_K不可用 |
| C07 | KV量化减少容量 | 支持 | 正 | 容量≠吞吐 |
| C08 | KV量化不损害质量 | 不支持 | 负 | Q4/Q4 PPL+30.9% |
| C09 | 候选修复谓词有共享序列缺陷 | 支持（源码/测试） | 负 | 构造ubatch，非端到端trace |
| C10 | 最终补丁谓词修复序列计数问题 | 支持（源码/测试） | 正 | 仅改线程池；非上游合并 |
| C11 | 候选修复版 CPU np4改善约4.2% | 支持（限定条件） | 正 | 单模型/单机/单负载 |
| C12 | 候选修复版在所有CPU场景有效 | 不支持 | 负 | np1中性；np2未达显著 |
| C13 | 候选修复版显著提升CUDA | 不支持（中性） | 中性 | CI跨1；不能平移CPU结论 |
| C14 | 最终补丁复现确认4.2% | 不支持 | 中性 | PM1 CI跨1；PM2/3单配对 |
| C15 | 最终补丁已被上游合并 | 不成立 | 未支持 | 已提交PR #34649（open，待审未合并） |

# 附录D 团队成员信息与贡献核定说明

按《计算机组成与体系结构》课程项目最终提交规范，各成员贡献份额无需自行填写，将由教师侧 AI 分析三仓库 commit / PR 历史客观核定。本小组成员基本信息如下：

| 角色 | 姓名 | 学号 |
|---|---|---|
| 组长 | 安玲玉 | 2024141530124 |
| 组员 1 | 熊可昕 | 2024141530097 |

说明：代码仓库采用双仓库管理（核心 `llama.cpp` Fork 与资料仓库在课程评分期间均保持 Public，评分结束后再按需转私有），完整提交与 PR 历史均保留在公开仓库中供评阅核查。
