# 课程项目最终提交（学习通答题框直接复制填写版）

> 使用说明：将下方虚线内的内容直接复制到学习通「课程项目报告提交（project）」答题框，并将 `report/course_project_report.pdf` 作为必交附件上传。
> 请在提交前确认题号 `#04` 与课程选题表一致，并确认三个仓库均已设为 **Public**。

---

【一、队员信息】
题目编号与名称：#04（Qwen / Gemma（基于 CPU-GPU 异构架构的 Qwen3 推理性能分析与优化））
组长：安玲玉（2024141530124）
组员 1：熊可昕（2024141530097）
组员 2：无

【二、仓库信息】（三仓库一律 public，评分结束后方可转私有）
上游原始仓库（fork 来源）：https://github.com/ggml-org/llama.cpp
核心仓库（代码 + commit 历史）：https://github.com/alythynne502-hash/llama.cpp
资料仓库（文档 / 资料 / 日志）：https://github.com/alythynne502-hash/qwen3-course-materials
向上游 PR：https://github.com/ggml-org/llama.cpp/pull/34649（关联可复现 Issue：https://github.com/ggml-org/llama.cpp/issues/34648，当前 open，待维护者审阅）

【三、报告正文】（排版版 PDF 已作为附件提交：`course_project_report.pdf`）

1. 背景与选题
单机异构平台（CPU 大小核 + 8 GiB 消费级 GPU）上运行小参数大语言模型（Qwen3-0.6B/1.7B）同时受限于核间异构、显存容量、PCIe 带宽与运行时线程池调度，且 Prefill（计算密集）与 Decode（访存带宽密集）特征截然不同。本项目选用阿里开源 Qwen3 与多后端推理引擎 llama.cpp：
- 基础版范围：完成 Windows 原生 CPU/CUDA 构建与 Qwen3-0.6B/1.7B 部署、线程/P-E 核/offload/上下文画像、自研 C++/CUDA 带宽微基准与 Roofline/KV 建模，以及 7 档权重量化（F16→Q2_K）和 4 组 KV Cache 精度与 WikiText-2 PPL 质量权衡。
- 进阶版范围：审计 llama.cpp 并发解码源码，定位并修复 `llama_context::process_ubatch` 的线程池选择缺陷（三阶段谓词演进覆盖共享 Token 反例，5 文件 +136/−6），补充 42 条原生 C++ 测试断言，完成 10 对交替窗口配对统计验证（Bootstrap 95% CI + 精确 Wilcoxon），并在最新 `upstream/master`（`0f8f3d7b9`）重测并正式提交上游 Issue #34648 与 PR #34649。

2. 方法与系统结构
- 基线与运行方式：使用 `llama-bench`（微基准）、`llama-perplexity`（WikiText-2 质量）与自研流式 HTTP 压测引擎驱动 `llama-server` 精确采集 TTFT/TPOT/E2E；仓库提供零硬编码路径适配层 `env_paths.py` 与统一入口 `python run.py`。
- 三层优化思路：（1）异构并行与 GPU 全量/部分 offload 调优；（2）复用上游 GGML 权重量化与 KV Cache 量化缓解带宽与显存压力；（3）自主源码修复：原 `process_ubatch` 用 `ubatch.n_tokens > 1` 选池，将多序列纯 Decode（如 4 并发各 1 Token）误送入 `-tb` batch 池；候选版（`8326f614d`）改为 `n_tokens > n_seqs_unq`，进一步针对共享行 `(0, 1) + 0` 漏判反例，最终补丁（`8f85082d2` / Rebase `aaa19def6`）引入 `n_seq_tokens_total = Σ n_seq_id[i]` 及 `needs_batch_threads() = (n_seq_tokens_total > n_seqs_unq)`，由抽屉原理保证语义完备（系统结构图与调用链图详见 PDF 附件图 1–图 3）。

3. 实验设置
- 软硬件环境：Intel Core i7-13620H（6P+4E / 16T）、15.65 GiB RAM、NVIDIA RTX 4060 Laptop（8,188 MiB, CC 8.9）、Windows 11 10.0.26300、驱动 610.91、CUDA 13.2、MSVC 19.51、CMake 4.3.3，Release 构建（CPU `/arch:AVX2`，CUDA `-DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=89`，原生测试 `-DBUILD_SHARED_LIBS=OFF -DLLAMA_BUILD_TESTS=ON`）。
- 数据与版本许可：llama.cpp（MIT，架构基线 `9a278b02b` / 候选 `8326f614d` / 最终补丁 `51b2562cd→8f85082d2` / 上游 Rebase `0f8f3d7b9→aaa19def6`）；Qwen3-1.7B/0.6B（Apache-2.0，严格区分官方自量化链与预构建 GGUF 链，不合并统计）；WikiText-2 raw test（CC BY-SA 3.0）；资料仓库 MIT（根目录 `LICENSE`，24 条来源登记于 `docs/data_sources.csv`，0 错 0 警）。
- 测法口径：固定贪心解码（`temperature=0`）、`seed=42`；微基准 3–5 轮中位数；源码优化采用预热 32 Token + 交替配对窗口（主条件 10 对），对配对比值做 10,000 次 Bootstrap 95% CI 与精确双侧 Wilcoxon 检验。

4. 结果与分析（完整数据表与 11 张精选图详见 PDF 附件）
- 异构架构与 Roofline 对照：1.7B `Q4_K_M` 全量 GPU offload 相对 CPU，Prefill `134.2 → 8058.4 t/s`（60.0×，计算密集），Decode `18.3 → 150.9 t/s`（8.3×，带宽密集）；CPU Decode 在 8 线程见顶 `19.60 t/s`，16 线程回落至 `15.02 t/s`（E 核拖尾、内存带宽饱和与同步开销），与自研带宽微基准及 Roofline 模型一致。
- 量化权衡：权重 `F16 → Q4_K_M` 体积减少 68.5%（`3881 → 1223 MiB`），CPU Decode `8.13 → 21.60 t/s`（2.66×），CUDA Decode `49.45 → 120.65 t/s`（2.44×），PPL `+11.35%`（`14.81 → 16.49`）；`Q2_K` PPL `+725%` 不可用；KV `Q8/Q4` 在 `c4096` 省显存 59.4% 且质量中性（CPU Decode `+18.9%`），`Q4/Q4` 容量 −71.9% 但 PPL `+30.9%`。
- 自主源码优化与边界：候选版（`8326f614d`）在 CPU `l512 np4`（`-t 8 -tb 16`）下吞吐中位数由 `23.09` 升至 `23.93 t/s`，配对比值 `1.0417`（`+4.17%`，95% CI `[1.0118, 1.0741]`，10/10 全正，`p=0.001953`），TPOT `−7.2%`，E2E `−4.0%`；CUDA 全部 12 条件中性（符合预期）；泛化中 `Q5_K_M`（0.953）、`Q3_K_M`（0.926）负向结果原样保留。最终补丁（`8f85082d2` / `aaa19def6`）在最新 `master` 原生 `test-batch-alloc` 全通过（63 用例 / 456 断言 / 0 失败，含 42 条新增谓词断言），独立小样本复现 PM1 比值 `1.0120`（CI `[0.9763, 1.0435]`, `n=3`，跨 1，不与候选版合并）。

5. 结论
项目完成了基础版全部目标与进阶版源码修复、配对验证、自动化复现与上游 PR 提交流程。未达成与不足之处：（1）上游 PR #34649 处于 `open` 待审状态（已分配 `ggerganov` 审阅），尚未合并，不申报 +10% 加分；（2）最终语义补丁仅在预构建 GGUF 上完成 3 对小样本复现，未在同源工件上补齐 10 对实验；（3）受 Windows 笔记本缺少硬件性能计数器权限限制，调度同步机制与每轮约 +280 MB RSS 增长尚未做硬件级归因，且未做多机/跨框架扩展。下一步将跟进 PR #34649 审阅意见并在 Linux 多核平台补充硬件计数器分析。

6. AI 使用说明
本项目在资料调研与源码调用链梳理、实验调度与压测/微基准/单元测试脚本编写、构建与谓词边界调试，以及文档图表与英文 PR 文案整理环节使用了 AI 编程助手（Codex / Qoder / Antigravity，并在上游 PR #34649 中如实披露）。对所有 AI 产出的验证方式包括：（1）本地 MSVC Release 静态编译并实跑原生 C++ 测试 `test-batch-alloc.exe`（63/456/0 PASS），逐一复核全仓 4 处 `llama_ubatch` 构造点；（2）运行 `python run.py test` 单命令通过 236 个 Python 单元测试与路径泄露守卫；（3）保留全部原始 CSV/JSON 与负向结果，运行 `verify_report_data.py`（25/25 PASS）交叉核对正文数值并人工修正了早期 AI 绘图行覆盖与双轨工件标注缺陷；（4）人工复核全部 Git diff、24 项数据来源许可及最终 PDF 版面。
