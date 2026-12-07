# P1-G CPU/GPU 推理验证报告

## 1. 目标

用 CPU 与 CUDA 两套真实产物加载 Qwen3-1.7B/0.6B Q4_K_M 模型，验证：

- 模型可加载并生成连贯中英文回答；
- CUDA 版本能真实识别并使用 RTX 4060 Laptop GPU；
- 请求 GPU 层数与实际 offload 层数分离记录，`-ngl 8` 出现真实的部分 offload（0 < 实际 < 总层数）；
- 记录每例的提示/生成 token 数、提示处理与生成吞吐、GPU 采样。

## 2. 用例矩阵与命令

```powershell
"D:\Program Files\Python311\python.exe" qwen3-course-materials\scripts\p1\run_inference_smoke.py
```

每个用例实际执行的 llama-cli 参数（脚本生成）：

```text
-m <模型> -p <提示词> -n 128 -c 2048 -t 6 -ngl <N> --seed 42 --temp 0 -rea off -st -v
```

提示词来自 `experiments/p1/prompts.json`：英文 `p1_en_basic`（26 tokens 模板后）与中文 `p1_zh_basic`。`--temp 0` 为贪心解码，保证可比性；`-rea off` 关闭 Qwen3 思考模式；`-st` 单轮退出；`-v` 输出完整 llama.cpp 日志（含 offload 与计时）。

## 3. 实测结果（2026-12-07 第二次完整运行）

| 用例 | 模型 | 构建 | 请求 ngl | 实际/可 offload 层 | 后端 | Prompt tokens | 生成 tokens | Prompt t/s | 生成 t/s | 墙钟 s |
| --- | --- | --- | ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| G1 | 1.7B | CPU | 0 | —（CPU 构建无 GPU offload 能力） | CPU | 26 | 49 | 120.68 | 25.88 | 3.744 |
| G2 | 1.7B | CUDA | 0 | 0 / 29 | CPU | 26 | 49 | 90.82 | 27.15 | 3.446 |
| G3 | 1.7B | CUDA | 8 | **8 / 29** | GPU | 26 | 70 | 105.14 | 34.61 | 3.889 |
| G4 | 1.7B | CUDA | 99 | 29 / 29 | GPU | 26 | 63 | 502.78 | 58.19 | 2.703 |
| G5 | 0.6B | CPU | 0 | — | CPU | 26 | 40 | 409.50 | 66.35 | 1.664 |
| G6 | 0.6B | CUDA | 99 | 29 / 29 | GPU | 26 | 34 | 518.99 | 109.06 | 1.628 |
| G1_zh | 1.7B | CPU | 0 | — | CPU | 27 | 36 | 140.57 | 25.36 | 3.340 |
| G4_zh | 1.7B | CUDA | 99 | 29 / 29 | GPU | 27 | 38 | 471.45 | 58.19 | 2.274 |

8 例全部 `status=success`、`exit_code=0`，无超时。

要点：

- **实际 offload 与请求分离**：G3 请求 8 层，日志明确为 `load_tensors: offloaded 8/29 layers to GPU`，后端 GPU，属于真实部分 offload。
- **G2（CUDA 构建、ngl=0）**：日志为 `offloaded 0/29 layers to GPU`，脚本按实际层数判定后端为 CPU，而不是把“CUDA 构建”当成“已用 GPU”。
- **CPU 构建**：不打印 offload 行（`llama_supports_gpu_offload()` 为假），后端依据真实警告 `no usable GPU found` 记录为 CPU，`actual_offloaded_layers` 保持空，不做推断。
- **生成 token 数小于 128**：模型在 EOS 处提前结束；脚本记录真实生成数，不使用 `-n` 的参数值冒充。

## 4. 输出质量抽查

- G3 英文回答（节选）：CPU 负责通用串行任务，GPU 擅长并行矩阵/图形运算。
- G4_zh 中文回答：`CPU 通常用于串行处理，适合执行单线程任务，而 GPU 专为并行计算设计……`
- 中英文输出均连贯、与提示相关，未出现乱码或空输出。

完整原文位于 `results/p1/inference/G*_stdout.txt`，含每例的 `[ Prompt: … t/s | Generation: … t/s ]`。

## 5. GPU 采样

每例在运行前、运行中（1 s 间隔）、运行后采样 `nvidia-smi`。以 G4 为例：

| 时点 | 显存已用 MiB | 利用率 % | 温度 C |
| --- | ---: | ---: | ---: |
| 运行前 | 3,161 | 94 | 65 |
| 运行中 | 4,596 | 98–99 | 65–66 |

显存增量约 1.4 GiB，与 1.7B Q4_K_M 全量 offload 的权重+上下文规模相符。由于桌面聊天应用同时占用 GPU，利用率采样是设备级数值，不归属到本进程；所有采样保存在 `G*_gpu_samples.json`。

## 6. 噪声与可比性说明

- 两次完整运行的吞吐存在差异（例如 1.7B 全 GPU 中文用例生成 86.8 → 58.2 t/s），原因是 GPU 与桌面应用共享、显存/利用率波动。本阶段数据只证明功能与量级，不作正式性能基线。
- 墙钟时间包含模型加载与预热，不等同于纯生成时间。
- 0.6B 的吞吐显著高于 1.7B，符合参数量与计算量差异。

## 7. 实际遇到的问题与处理

1. 该版本 `llama-cli` 默认只打印 `[ Prompt: … | Generation: … ]`，stderr 无 offload/详细计时。通过 `-v` 获取真实日志，并复核 `--help` 确认标志存在。
2. CPU 构建不打印 `offloaded` 行。解析器据 `no usable GPU found` 记录后端为 CPU，避免虚构层数；新增对应单元测试。
3. 首次快速验证时 `-n 8` 只生成 8 tokens 用于脚本联调；正式矩阵恢复 `-n 128`。

## 8. 结果文件

- `results/p1/inference/inference_results.csv`
- `results/p1/inference/G*_result.json`（含命令、退出码、前后 GPU 快照、解析指标）
- `results/p1/inference/G*_stdout.txt` / `G*_stderr.txt`
- `results/p1/inference/G*_gpu_samples.json`
- `results/p1/inference/run_inference.log`

## 9. 验收对照

| 验收项 | 状态 | 证据 |
| --- | --- | --- |
| 8 个用例真实运行 | 通过 | 8× exit 0，日志与输出齐全 |
| 模型加载成功 | 通过 | ftype `Q4_K - Medium`，生成连贯文本 |
| CUDA 识别 GPU | 通过 | `using device CUDA0 (NVIDIA GeForce RTX 4060 Laptop GPU)` |
| 真实部分 offload | 通过 | G3 `offloaded 8/29 layers to GPU` |
| 请求/实际分离 | 通过 | G2 请求 0、实际 0；G3 请求 8、实际 8 |
| 中文提示 | 通过 | G1_zh、G4_zh 中文回答 |
| 未伪造指标 | 通过 | 全部指标来自解析真实 stderr/stdout |
| GPU 采样 | 通过 | 每例 ≥3 个采样点 |

## 10. 结论与后续

P1-G 达成功能验证目标：CPU/CUDA 双后端、部分/全量 offload、中英文输入均真实工作。正式性能结论留给 P2 及后续阶段，并需在 GPU 独占条件下重复测量。
