# 基于 CPU-GPU 异构架构的 Qwen3 大语言模型推理性能分析与优化

本仓库是课程项目资料仓库，保存配置、脚本、测试、原始实验记录、派生分析、图表与报告。模型权重、llama.cpp 构建产物、虚拟环境与凭据不在仓库内。

核心源码位于同级目录 `llama.cpp`；P6 的上游贡献准备使用独立的 `llama-p6-base` 与 `llama-p6-pr` 工作树。推荐布局：

```text
qwen3-course-project/
├── llama.cpp/                 课程实验核心仓库
├── llama-p6-base/             最新上游基线工作树（P6）
├── llama-p6-pr/               最新上游补丁工作树（P6）
├── models/                    模型权重，不提交
└── qwen3-course-materials/    本资料仓库
```

## 研究背景

大语言模型推理同时受计算与访存约束。CPU 路径受内存带宽、线程调度与 P/E 核差异影响；GPU 路径受显存带宽、KV Cache 容量与 offload 划分影响。量化降低权重与 KV 存储，但不保证所有条件的吞吐都提升。项目围绕这些问题做可重复的测量、源码审计与最小优化，而不是只报告最好样本。

## 项目主要工作

上游已有功能的实验研究：

- Windows 原生 CPU/CUDA 构建与 Qwen3-0.6B/1.7B 部署。
- CPU 线程扩展、P/E 核与 offload 扫描、上下文与 KV 容量分析。
- llama.cpp 已有量化算法的权重量化、KV Cache 量化、PPL 与联合量化实验。
- 原生 `-t/-tb` 分阶段线程、batch/ubatch 与并发请求测量。

本项目自主源码优化：

- 发现 `llama_context::process_ubatch` 用 `ubatch.n_tokens > 1` 选择线程池，会把“每序列一个 token”的纯多序列 Decode 误送入 batch 线程池。
- P5 首版修正为 `n_tokens > n_seqs_unq`，但共享 token 场景仍会误判。
- P6 改为统计序列-token 关联总数：`n_seq_tokens_total > n_seqs_unq`，并补充原生回归测试。
- 量化算法、Qwen3 模型与 llama.cpp 已有功能均来自上游，未在本项目中重新实现。

## 实验环境

| 项 | 实测值 |
|---|---|
| 操作系统 | Windows `10.0.26300` x64 |
| CPU | Intel Core i7-13620H，6 P-core + 4 E-core，16 逻辑处理器 |
| RAM | 15.65 GiB（实验时可用内存常低于 2 GiB） |
| GPU | NVIDIA GeForce RTX 4060 Laptop GPU，8,188 MiB，计算能力 8.9 |
| NVIDIA 驱动 | 610.91 |
| CUDA Toolkit | 13.2（V13.2.78） |
| MSVC | Visual Studio 18 Community，MSVC 19.51，工具集 14.51 |
| CMake | 4.3.3，生成器 `Visual Studio 18 2026` |
| Python | 3.11.7 |

环境原始记录见 `docs/environment/`，其中数值是采集时点快照，不是性能基线。

## 版本说明

| 角色 | 版本 |
|---|---|
| 课程实验上游 | `9a278b02b83d476d7c9758c8c91e32392f896e66`（llama.cpp b12855） |
| P4/P5 课程优化 | `8326f614d1b0c48e64872dface44e1c115128d3a` |
| P6 上游贡献基线 | `51b2562cd0db941d14dd58b39ccdd84c3ecd1086` |
| P6 贡献分支 | `fix/multi-sequence-decode-threadpool`，本地 Commit `8f85082d29315553268693c570473cdf52484570` |
| 资料仓库 | 本 README 所在提交，可用 `git log -1 --oneline` 查看 |

P6 记录的最新上游 master 为 `d3178706c44cca43ac5f4c37b60715f9aa254938`（网页观察，未本地 fetch）；该版本仍保留旧谓词，正式提交前需要 rebase。

## 快速开始

以下命令在项目根目录执行，PowerShell 与 Python 3.11 均可。资料仓库目录名可按实际克隆名调整。

```powershell
git clone https://github.com/ggml-org/llama.cpp
cd llama.cpp
git checkout 9a278b02b83d476d7c9758c8c91e32392f896e66
cd ..
python -m pip install -r qwen3-course-materials\requirements.txt
```

下载固定 revision 的 Q4_K_M 模型（写入 `models/`）：

```powershell
python qwen3-course-materials\scripts\p1\download_models.py
```

构建 CPU 与 CUDA（内存紧张时保持 `-Parallel 1`）：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File qwen3-course-materials\scripts\p1\build_cpu.ps1 -Parallel 1
powershell -NoProfile -ExecutionPolicy Bypass -File qwen3-course-materials\scripts\p1\build_cuda.ps1 -Parallel 1
```

产物在 `llama.cpp\build-cpu\bin\Release` 与 `llama.cpp\build-cuda\bin\Release`。

启动单请求 server：

```powershell
llama.cpp\build-cpu\bin\Release\llama-server.exe `
  -m models\Qwen3-1.7B\Qwen3-1.7B-Q4_K_M.gguf `
  -c 4096 -t 8 -tb 16 -ngl 0 --host 127.0.0.1 --port 8080
```

另开终端发送请求：

```powershell
Invoke-RestMethod -Uri http://127.0.0.1:8080/completion -Method Post `
  -ContentType application/json `
  -Body '{"prompt":"用两句话解释 KV Cache。","n_predict":64,"temperature":0}'
```

并发与最小性能对比使用 P6 统一入口（复用 P1 模型与课程构建）：

```powershell
# 课程对 R1-R5 功能冒烟，10 个窗口；最新上游块此时无匹配场景
python qwen3-course-materials\scripts\p6\reproduce.py --stage smoke --only R

# 课程 CUDA np4 单配对，2 个正式窗口
python qwen3-course-materials\scripts\p6\reproduce.py --stage performance --only PM3
```

输出分别写入 `results/p6/reproduction/smoke/` 与 `results/p6/reproduction/performance/`。

## 完整复现

P1-P5 与 P6 两条路径、每阶段输入/配置/命令/输出/预计耗时见 `docs/REPRODUCIBILITY.md`。各阶段入口：

| 阶段 | 入口 | 主要输出 |
|---|---|---|
| P1 | `scripts/p1/` 构建、下载、推理、基准 | `results/p1/` |
| P2 | `scripts/p2/run_p2.py --stage all --resume` | `results/p2/` |
| P3 | `scripts/p3/run_p3.py` | `results/p3/` |
| P4 | `scripts/p4/run_e2.py`、`run_e5.py`、`run_e7.py` 与 `run_c1_ab.py` | `results/p4/` |
| P5 | `scripts/p5/run_p5.py` 或分阶段 `run_main_experiment.py` 等 | `results/p5/` |
| P6 | `scripts/p6/reproduce.py --stage smoke,performance,analysis` | `results/p6/reproduction/` |

P1-P5 原始数据、失败日志与负结果均保留；P6 不覆盖这些文件。

## 测试

```powershell
python -m unittest discover -s tests\p1 -v
python -m pytest tests\p2 tests\p3 tests\p4 tests\p5 -q
```

实测结果：P1 27 项、P2 118 项、P3 53 项、P4/P5 25 项通过。P6 贡献补丁的原生测试：

```powershell
cmake --build ..\llama-p6-pr\build-pr-cpu-static --config Release --target test-batch-alloc
..\llama-p6-pr\build-pr-cpu-static\bin\Release\test-batch-alloc.exe
```

补丁版 63 项测试、456 条断言、0 失败；基线版 62 项、412 条断言、0 失败。

## 实验结果

以下指标均来自仓库内可追溯的原始或派生文件，不把不同批次的条件合并。

| 结果 | 数值 | 来源 |
|---|---|---|
| P5 CPU l512 np4 正式配对 | OPT/ORIG 中位 1.042，95% CI [1.012, 1.074]，10/10 正 | `results/p5/analysis/main_summary.csv` |
| P5 CPU l512 np2 正式配对 | 中位 1.057，5/5 正，p=0.0625 | 同上 |
| P4 CPU l512 np4 探索性 | 16.79 → 21.47 tok/s，约 +27.9% | `results/p4/e7/processed/summary.json` |
| P6 最新上游 CPU np4 | 3 配对中位 1.012，CI [0.976, 1.043]，2 正 1 负 | `results/p6/reproduction/derived/p6_performance_summary.csv` |
| P6 最新上游 CPU np1 | 单配对 0.972 | 同上 |
| P6 课程 CUDA np4 | 单配对 1.009 | 同上 |
| P3 KV q4_0 质量 | 1.7B Q4_K_M c4096 PPL 15.30 → 20.03（约 +30.9%） | `results/p3/joint/joint_quality.csv` |
| P5 质量与数值 | 已测试 greedy 输出、logits 与 PPL 条件下未发现异常 | `results/p5/analysis/quality_summary.csv` |

P5 的 +4.2% 是正式课程版结果；P6 在最新上游上只得到中性方向，不能把两者混为同一结论。

## 自主源码贡献

问题：server 并发解码时，每个序列向同一 ubatch 贡献一个 token，`n_tokens` 等于序列数且大于 1。旧代码因此调用 batch 线程池，尽管工作负载是 Decode。

修复：在 `llama_ubatch` 中维护 `n_seq_tokens_total = sum(n_seq_id[i])`，仅当该值大于唯一序列数时使用 batch 线程池。该条件与“至少一个序列拥有多于一个 token”严格等价。

测试覆盖单序列单 token、单序列多 token、两/四序列解码、多序列多 token、混合 prefill/decode 与共享序列边界。补丁只改 5 个文件（+136/-6），不含课程数据、模型、日志或构建产物。

## 数据与许可

- 来源登记：`docs/DATA_SOURCES.md` 与 `docs/data_sources.csv`。
- 许可证分析：`docs/LICENSES.md`。
- 模型权重不提交、不公开分发；WikiText 处理文本按 CC BY-SA 3.0 保留。
- 本资料仓库尚无顶层 LICENSE，许可证选择需要项目负责人确认，未在 P6 中代替用户决定。

## 局限性

- 单机、共享桌面环境，CPU/GPU 受后台进程、WDDM 与频率爬坡影响。
- P2/P5 的部分条件存在跨批次漂移；P5 H2 仍为未定论，未与主实验合并。
- CUDA 未检测到明确收益，不能表述为 CUDA 无回退。
- 部分量化条件为负收益；Q4_0 KV 的 PPL 明显上升。
- RSS 随请求增长的模式未被完全定位，不声称无泄漏。
- 最新上游 CUDA 服务器未构建，P6 CUDA 正式窗口使用课程构建。
- P6 最新上游性能只有 3/1/1 配对，统计功效有限。

## 开源贡献状态

- 本地补丁、原生测试、独立构建、补丁导出与 PR 材料已准备。
- 未执行 push、fork 创建、PR 创建、Review 或合并。
- 远端 fork 是否存在未验证；本仓库不填写虚构链接。
- 上游要求 bug-fix PR 关联可复现 issue，而任务书禁止创建 issue，因此正式提交需要用户后续决策。
- 当前状态见 `docs/p6/pr/UPSTREAM_STATUS.md` 与 `reports/p6/P6_FINAL_REPORT.md`。

## 报告索引

各阶段报告位于 `reports/p1/` 至 `reports/p6/`；结果与图表索引见 `docs/RESULTS_GUIDE.md`，提交清单见 `docs/SUBMISSION_CHECKLIST.md`。
