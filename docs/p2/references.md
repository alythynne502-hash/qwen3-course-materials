# P2 参考资料与来源核验记录

本文件记录 P2 阶段引用的外部资料、其在本项目中的用途，以及可核验程度。
凡"已验证"表示本项目在这一轮工作中实际读取/调用过对应资料或数据；
凡"仅背景"表示仅用于概念说明，未据此引入任何实验数值。

访问日期均为 2026-12-07。

## 1. 模型与模型参数

| 来源 | 位置 | 用途 | 核验状态 |
| --- | --- | --- | --- |
| Qwen3-1.7B 模型卡 | https://huggingface.co/Qwen/Qwen3-1.7B | 模型规格、许可证、原始权重格式 | 已验证（P1 下载记录） |
| Qwen3-0.6B 模型卡 | https://huggingface.co/Qwen/Qwen3-0.6B | 模型规格、许可证 | 已验证（P1 下载记录） |
| Qwen3 Technical Report（arXiv:2505.09388） | https://arxiv.org/abs/2505.09388 | 架构背景（GQA、层数、hidden 维度） | 仅背景 |
| 本地 GGUF 文件头 | `models/Qwen3-1.7B/*.gguf`、`models/Qwen3-0.6B/*.gguf` | 全部结构参数（层数、头数、KV 头数、维度、词表、张量清单） | 已验证（`inspect_model.py` 直读 GGUF 元数据） |

说明：P2 使用的模型结构参数一律以本地 GGUF 元数据为准（见
`results/p2/model/*_metadata.json`），不采用任何网络二手规格数字。

## 2. 推理引擎与源码依据

| 来源 | 位置 | 用途 | 核验状态 |
| --- | --- | --- | --- |
| llama.cpp 仓库 | https://github.com/ggml-org/llama.cpp | 推理引擎源码 | 已验证（本地克隆 `D:\Qwen3-course-project\llama.cpp`，b12855，commit 9a278b02） |
| `tools/llama-bench/llama-bench.cpp` | 本地仓库 | PP/TG/depth 测法、JSON 字段定义 | 已验证（逐行阅读相关函数） |
| `src/llama-model.cpp` | 本地仓库 | `-ngl` 层分配规则（输出层 + 重复层） | 已验证（约 1923–1948 行） |
| `gguf-py` | 本地仓库 `gguf-py/` | GGUF 解析 | 已验证（`inspect_model.py` 调用） |
| ggml 仓库说明 | https://github.com/ggml-org/ggml | 量化类型与后端概念 | 仅背景 |

## 3. 硬件规格

| 来源 | 位置 | 用途 | 核验状态 |
| --- | --- | --- | --- |
| Intel Core i7-13620H 官方规格 | https://www.intel.com/content/www/us/en/products/sku/232130/intel-core-i713620h-processor-24m-cache-up-to-4-90-ghz/specifications.html | 核心数/线程数/缓存 | 已验证（P1 记录） |
| 本机 `nvidia-smi` | 本机命令输出 | GPU 名称、显存容量、驱动/CUDA 版本 | 已验证（运行时采样） |
| 本机 WMI / psutil | 本机命令输出 | 内存容量、CPU 拓扑与效率类别 | 已验证（`cpu_topology.json`、D3 掩码采样） |
| NVIDIA 笔记本 GPU 对比页 | https://www.nvidia.com/en-us/geforce/laptops/compare/ | RTX 4060 Laptop 带宽/显存类型背景 | 仅背景 |
| CUDA Runtime API 文档 | https://docs.nvidia.com/cuda/cuda-runtime-api/ | 内存拷贝、事件计时接口语义 | 已验证（微基准实现依据） |

说明：GPU 理论显存带宽 256.032 GB/s 为按规格推算值（128 bit × 16 Gbps），
CPU 理论带宽 51.2 GB/s 为 DDR4-3200 双通道推算值（2 × 3200 MT/s × 8 B），二者均为**推算**，
在 `hardware_model.json` 中与**实测**微基准带宽分开标注，不混用。

## 4. 性能模型与方法论

| 来源 | 位置 | 用途 | 核验状态 |
| --- | --- | --- | --- |
| Roofline 模型原始论文（Williams, Waterman, Patterson, CACM 52(4), 2009, DOI 10.1145/1498765.1498785） | https://dl.acm.org/doi/10.1145/1498765.1498785 | roofline 分析框架 | 仅背景（本机缺少可信算力峰值，只画带宽上界线） |
| STREAM 基准 | https://www.cs.virginia.edu/stream/ | 内存带宽测量方法学（Copy/Scale/Add/Triad） | 仅背景（自实现同构微基准，未链接 STREAM 代码） |
| llama.cpp `tools/llama-bench` 文档 | 本地仓库 README | 参数与输出字段语义 | 已验证 |

## 5. 数据与结果来源

P2 全部实验数据来自本机真实运行，原始输出保存在：

- `results/p2/reference/raw/`：llama-bench 原始 JSON 与 stderr
- `results/p2/cpu/raw/`、`results/p2/offload/raw/`、`results/p2/context/raw/`：各阶段原始输出
- `results/p2/microbench/raw/`：微基准原始 CSV 与元数据
- `results/p2/resource/`：资源采样 CSV

任何图中数值都可由上述原始文件重新计算得到。理论/推算值与实测值在
同一表格中分列，并在列名或说明中明确标注来源类型。
