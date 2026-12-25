# 课程项目最终提交

复制分隔线后的内容到学习通答题框，附件选用 `report/course_project_report.pdf`。

---

【一、队员信息】

题目编号与名称：#04（Qwen / Gemma（基于 CPU-GPU 异构架构的 Qwen3 推理性能分析与优化））
组长：安玲玉（2024141530124）
组员 1：熊可昕（2024141530097）
组员 2：无

【二、仓库信息】

上游原始仓库（fork 来源）：https://github.com/ggml-org/llama.cpp
核心仓库（代码 + commit 历史）：https://github.com/alythynne502-hash/llama.cpp
课程实验分支：https://github.com/alythynne502-hash/llama.cpp/tree/course/qwen3-inference-optimization
资料仓库（文档 / 资料 / 日志）：https://github.com/alythynne502-hash/qwen3-course-materials
向上游 PR：https://github.com/ggml-org/llama.cpp/pull/34649。关联 Issue：https://github.com/ggml-org/llama.cpp/issues/34648。截至 2026-12-25，PR 开放，已请求代码所有者审阅。

【三、报告正文】

1. 背景与选题

   本项目研究单台 CPU/GPU 异构笔记本怎样运行 Qwen3 本地推理，并兼顾并发吞吐、延迟、占用和模型质量。基础版测量 llama.cpp 的 CPU/CUDA 后端、线程、卸载层数、上下文、权重量化和 KV 量化。进阶版定位多序列 Decode 的线程池选择问题，补充反例和原生测试，并提交上游 PR。

2. 方法与系统结构

   使用 `llama-bench` 测 Prefill 与 Decode，使用 `llama-perplexity` 测 WikiText-2 PPL，用流式 HTTP 窗口测 `llama-server` 并发。权重和 KV 量化复用上游 GGML。源码修改位于 `process_ubatch`：旧判据 `n_tokens > 1` 会把每序列只有一行的并发解码送入 batch 池。经共享行 `{0,1} + {0}` 反例验证后，最终判据比较序列与 token 的归属总数和唯一序列数，保留每序列多行时的 batch 行为。系统图及调用路径见附件图 1–3。

3. 实验设置

   Windows 11，Intel i7-13620H（6P+4E / 16T），15.65 GiB RAM，RTX 4060 Laptop（8,188 MiB）。使用 MSVC 19.51、CMake 4.3.3、CUDA 13.2，Release 构建。CUDA 使用 `-DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=89`，原生测试使用 `-DBUILD_SHARED_LIBS=OFF -DLLAMA_BUILD_TESTS=ON`。模型为 Qwen3-1.7B/0.6B（Apache-2.0），质量语料为经 ModelScope 获取的 WikiText-2 raw test（CC BY-SA 3.0），PPL 使用前 32 个分块。

   架构和量化微基准报告 3–5 轮中位数。候选服务实验按窗口交替，每窗用不同提示预热 32 个输出 token。候选主矩阵 CPU 与 CUDA 各 6 个条件，先各做 5 对，对 CPU l512 np4 再追加 5 对。该条件每侧 40 个有效请求，两侧合计 80 个。统计单位为窗口对。窗口聚合输出吞吐包含 Prefill 与服务时间，配对比值使用 Bootstrap 95% 区间和精确双侧 Wilcoxon 检验。

4. 结果与分析

   - 1.7B Q4_K_M 全量 GPU 卸载后，Prefill 从 134.2 到 8058.4 t/s（60.0×），Decode 从 18.3 到 150.9 t/s（8.3×）。估算的 PP512 与单步 Decode 算术强度分别为约 1270 与 3.07 FLOP/B。带宽微基准用于量级对照，报告给出有效带宽与推理估算偏离的原因。
   - 权重从 F16 改为 Q4_K_M，文件体积减少 68.5%，CPU/CUDA Decode 分别达到基线的 2.66×/2.44×，PPL 增加 11.35%。Q8/Q4 将 c4096 的 GPU KV 缓冲区从 448 降到 182 MiB（−59.4%），容量实验记录的 GPU 峰值显存从 4814 降到 4552 MiB（约 −5.4%）。CUDA PPL 为 15.2961→15.2678，CPU Decode 增加 18.9%。
   - 候选版 `8326f614d` 的 CPU l512 np4 窗口聚合输出吞吐中位数为 23.09→23.93 t/s，配对比值中位数 1.0417（+4.17%，校正后 CI [1.0118, 1.0660]，10/10 正，p=0.001953）。TPOT、E2E 的配对变化中位数为 −7.2% 和 −4.0%，TTFT 约 +0.6%。独立消融 H2 的 5 对结果区间跨 1，CUDA 共 6 个主条件也未检出明确差异。Q5_K_M 与 Q3_K_M 的负向泛化结果保留。
   - 历史最终补丁 `8f85082d2` 的预构建 GGUF PM1 为 1.0120（CI [0.9763, 1.0435]，n=3）。当前 PR `237d04487→8c11ad2b9` 的 Windows 原生测试为 64 用例、486 断言、0 失败。同源 GGUF 的当前 PR 复测为 10 对，窗口聚合吞吐配对比值 1.0456（+4.56%，CI [0.9998, 1.0560]，p=0.083984）。7 对为正、3 对为负。区间跨 1，当前样本未确认收益。原版与补丁版窗口起始背景 CPU 中位数为 67.5%、49.3%。各版本的证据见附件表 7。

5. 结论

   项目完成单机基线测量、量化权衡和并发线程池判据修复。候选版性能收益限于实测条件，历史最终补丁的小样本尚不足以确认幅度。当前 PR #34649 开放，合并加分为 0。后台负载、调度机制、跨框架及多机效度仍有验证空间。

6. AI 使用说明

   研发记录列出的工具包括 Codex、Qoder、Antigravity，用于源码与资料梳理、辅助测试和实验脚本、排查 Windows 构建问题及整理文档。提交前也使用 Codex 核对数据、修复复现入口并修订报告。验证包括早期判据的单序列 Prefill 反例和共享行反例、重跑本地 C++ 与 Python 测试、从原始窗口及请求数据复算关键结论，并核对 Word、PDF 与学习通摘要。
