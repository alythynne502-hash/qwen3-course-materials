# P5-0 准备与基线固结报告

生成时间：2026-12-10
任务书：《P5 正式对比实验、消融实验与优化有效性验证开发任务书》

## 1. 目标与范围

P5-0 的目标是在进入正式实验前，完成以下准备：

1. 对 P4 源码修改和 P4 资料进行 Git 本地提交，确保所有后续实验都基于可追溯的 commit；
2. 固化实验环境快照（硬件、系统、工具链、模型清单）；
3. 验证 ORIG 与 OPT 两套构建除源码补丁外不存在性能相关配置差异；
4. 保留 P4-0 审计文件与 P4 v1（错误谓词）记录，不覆盖、不删除；
5. 建立 P5 的目录与脚本约定。

本阶段只做本地 commit，不 push、不建 PR。

## 2. 版本基线

| 仓库 | 分支 | HEAD | 说明 |
|---|---|---|---|
| `llama.cpp` | `course/qwen3-inference-optimization` | `8326f614d1b0c48e64872dface44e1c115128d3a` | P4 源码补丁提交 |
| `qwen3-course-materials` | `main` | `71ac7f433dd326f853ac3253e88656ef029ba566` | P4 完整交付（配置/报告/结果/脚本/测试） |

上游基线固定在 b12855，提交 `9a278b02b83d476d7c9758c8c91e32392f896e66`，本阶段未升级、未变基。

P4 补丁内容（`src/llama-context.cpp`，2 行新增 / 1 行删除）：

```cpp
// prompt-processing ubatches contain at least one sequence with multiple tokens
// (split_simple reports n_seq_tokens == 1); pure decode ubatches have exactly
// one token per sequence
const auto status = graph_compute(res->get_gf(), ubatch.n_tokens > ubatch.n_seqs_unq);
```

原谓词为 `ubatch.n_tokens > 1`。两套构建 `llama-cli --version` 均报告
`build 12855, commit 9a278b02b`，MSVC 19.51.36246.0；OPT 构建由补丁后的工作树生成，
诊断工作树 `llama-p5-diag` 同样基于 `8326f614d`（仅额外加一条受环境变量控制的日志）。

## 3. 环境快照

快照文件：

- `results/p5/environment/environment_snapshot.json`
- `results/p5/environment/build_comparison.json`
- `results/p5/environment/git_status.txt`

| 项 | 值 |
|---|---|
| CPU | 13th Gen Intel(R) Core(TM) i7-13620H，10 物理核 / 16 逻辑核 |
| 内存 | 16 GB（快照时可用约 3.2 GB） |
| GPU | NVIDIA GeForce RTX 4060 Laptop GPU，8188 MiB，驱动 610.91 |
| 系统 | Windows 10.0.26300（Windows 11 内核），x64 |
| CMake | 4.3.3 |
| CUDA | 13.2，V13.2.78 |
| Python | 3.11.7 |
| 编译器 | MSVC 19.51.36246.0 |

模型清单（`models/` 下 13 个 GGUF，P3/P4 已生成，本阶段未改动权重）：

| 模型 | 大小 |
|---|---|
| Qwen3-0.6B-F16 | 1.406 GiB |
| Qwen3-0.6B-Q3_K_M | 0.386 GiB |
| Qwen3-0.6B-Q4_K_M | 0.451 GiB |
| Qwen3-0.6B-Q8_0 | 0.749 GiB |
| Qwen3-1.7B-F16 | 3.790 GiB |
| Qwen3-1.7B-Q2_K | 0.819 GiB |
| Qwen3-1.7B-Q3_K_M | 1.000 GiB |
| Qwen3-1.7B-Q4_K_M | 1.194 GiB |
| Qwen3-1.7B-Q5_K_M | 1.371 GiB |
| Qwen3-1.7B-Q6_K | 1.558 GiB |
| Qwen3-1.7B-Q8_0 | 2.016 GiB |

## 4. 构建一致性核对

`build_comparison.json` 对每组 ORIG/OPT 构建解析 CMakeCache，并区分：

- **性能相关键**：生成器、平台、构建类型、C/C++/CUDA 编译选项、CUDA 架构、
  `GGML_NATIVE/OPENMP/CUDA`、`GGML_CUDA_FORCE_MMQ/FA/FA_ALL_QUANTS`、
  `BUILD_SHARED_LIBS`、`GGML_BACKEND_DL`、`GGML_CPU_ALL_VARIANTS`、服务端/测试开关；
- **良性差异键**：Windows 资源工具探测（`CMAKE_MT`、`CMAKE_RC_COMPILER`）、
  CUDA 包查找缓存变量、Web UI 资源来源（`LLAMA_USE_PREBUILT_UI`）。

结果：

| 对比 | 性能相关差异 | 良性差异 | 结论 |
|---|---|---|---|
| `build-cpu` vs `build-p4-cpu` | 0 | CMAKE_MT、CMAKE_RC_COMPILER | 一致 |
| `build-cuda` vs `build-p4-cuda` | 0 | 同上 + CUDA 查找缓存 + LLAMA_USE_PREBUILT_UI | 一致 |

两组构建均为 Visual Studio 18 2026 / x64 / Release（`/O2 /Ob2 /DNDEBUG`），
CPU 构建 `GGML_CUDA=OFF`，CUDA 构建 `GGML_CUDA=ON`、`CMAKE_CUDA_ARCHITECTURES=89`、
`GGML_CUDA_FA=ON`、`GGML_CUDA_FORCE_MMQ=OFF`。差异仅为补丁本身。

## 5. 安全边界与数据保留

本阶段及后续 P5 阶段遵守：

- 不修改模型权重、网络结构、计算公式、GGUF、量化数学、KV 精度语义、
  CUDA kernel、采样、分词器或输出语义；
- 不删除既有线程同步、内存安全、错误处理、资源释放与测试；
- 不覆盖 P1–P4 原始结果，不删除失败/超时/OOM/负结果；
- 不通过修改负载或 token 数制造增益，不删不利样本，不模拟数据；
- 不杀用户其他研究进程，不改 BIOS/电源计划/GPU 功耗/系统安全设置；
- 重负载串行执行，记录背景负载与温度。

P4 资料保留核对：

- `reports/p4/` 下 P4_0_CALL_GRAPH.md、P4_0_SOURCE_AUDIT.md 等 10 份报告齐全；
- `results/p4/e7/v1_nseq_tokens_{raw,processed,logs}`、`V1_PREDICATE_NOTE.json`、
  `v1_nseq_tokens_run.log` 均存在，v1 错误谓词记录未被覆盖；
- P4 原始结果目录 `results/p4/{e2,e5,e7,figures,p4h,source_audit}` 未改动。

## 6. P5 目录与执行约定

```
configs/p5/       experiment_config.json / workload_config.json / quality_config.json
scripts/p5/       server_runner.py 及各阶段 runner
results/p5/       environment/ correctness/ main/ ablation/ generalization/
                  quality/ stability/ analysis/ figures/ tmp/
reports/p5/       P5_0_PREPARATION.md 及后续阶段报告
tests/p5/         语义与输出一致性测试
```

测量约定：

1. 每个测量窗口使用全新服务进程，窗口之间完全卸载；
2. 每个条件 5 对（ORIG/OPT）窗口，顺序交替，成对统计；
3. 每个窗口先做一次不记录的热身组，再测正式组；
4. 热身 prompt 与测量 prompt 采用不同旋转种子（额外 +50000），
   保证测量 prompt 与热身缓存的最长公共前缀为 0，避免 slot 前缀缓存伪造收益；
5. 每请求校验 `prompt_n == 输入长度`，生成 token 数固定，异常样本保留并标记；
6. 流式请求由客户端记录 TTFT/TPOT/E2E，服务端 timings 同步保存；
7. 正式性能测量只用 ORIG/OPT 构建；诊断构建仅用于 P5-A 语义观测。

## 7. 上下文策略

`-c` 为服务总上下文，单槽上下文 = `-c / -np`。按“输入 + 生成长度不超单槽”原则：

| 条件 | 总上下文 |
|---|---|
| 默认（l512，np1/2/4；l4096 np1） | 16384 |
| l4096 + np4 | 18432 |
| D5：l8192 + np2 | 18432 |

## 8. 预检与下一步

已完成：源码/资料本地提交；环境快照；构建一致性核对；P4 数据保留核对；
诊断构建（独立工作树）编译完成，`llama-server --version` 报告
`build 12856, commit 8326f614d`。

下一步按任务书顺序执行：P5-A 正确性（ubatch 语义与线程池路由证据）→
P5-B 主对比 → P5-C 消融 → P5-D 泛化 → P5-E 质量 → P5-F 稳定性 →
P5-G 统计 → P5-H 图表 → P5-I 汇总与最终报告。

预检不代替真实执行；本报告中的一致性结论均来自实测文件，未使用模拟数据。
