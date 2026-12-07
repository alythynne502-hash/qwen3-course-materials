# P1 最终报告：环境搭建、源码编译与 Qwen3 模型部署

报告时间：2026-12-07（Asia/Shanghai）。本报告只覆盖 P1-D ~ P1-I，未进入 P2。

## 1. 执行范围与总体结论

| 阶段 | 内容 | 结果 |
| --- | --- | --- |
| P1-D | CPU 版 llama-cli / llama-bench 编译 | 完成 |
| P1-E | CUDA 13.2 版编译与 GPU 识别 | 完成 |
| P1-F | Qwen3-1.7B / 0.6B Q4_K_M 下载与核验 | 完成 |
| P1-G | CPU/CUDA 推理矩阵（8 例，含中文） | 完成，8/8 成功 |
| P1-H | llama-bench 冒烟矩阵（6 例 × PP/TG） | 完成，12/12 记录成功 |
| P1-I | 测试、汇总、文档、Git | 测试与汇总完成；Git 提交/推送已由用户在 P2-0 前完成（见 §12 补记） |

总体结论：CPU/CUDA 双构建、双模型部署、真实推理与冒烟基准均已跑通，全部数据来自本机真实日志。未修改任何上游跟踪文件，未使用 `-allow-unsupported-compiler`，未执行 P2。

## 2. 环境基线

| 项目 | 实测值 |
| --- | --- |
| CPU | Intel Core i7-13620H，10 核 / 16 逻辑处理器 |
| 内存 | 15.65 GiB 总量；构建期可用 0.95–2.67 GiB |
| GPU | NVIDIA GeForce RTX 4060 Laptop GPU，8,188 MiB，CC 8.9 |
| 驱动 | 610.91 |
| CUDA | 13.2（V13.2.78） |
| Visual Studio | 18 Community，MSVC 19.51.36246.0 |
| CMake | 4.3.3，生成器 `Visual Studio 18 2026` |
| Python | 3.11.7 |

## 3. 源码与上游状态

- 路径：`D:\Qwen3-course-project\llama.cpp`
- 分支：`course/qwen3-inference-optimization`
- HEAD：`9a278b02b83d476d7c9758c8c91e32392f896e66`（tag b12855，version 1.1.0-dev build 12855）
- `git status --porcelain --untracked-files=no` 为空：上游跟踪文件零改动。
- 构建目录 `build-cpu`、`build-cuda` 通过 `.git/info/exclude` 排除。

## 4. CPU 构建（P1-D）

- configure 6.8 s，Release 构建 395.3 s（可用内存不足 2 GiB，自动降为 `--parallel 1`）。
- 参数：`-G "Visual Studio 18 2026" -A x64 -DGGML_CUDA=OFF -DLLAMA_BUILD_TOOLS=ON`。
- 产物：`build-cpu/bin/Release/llama-cli.exe`、`llama-bench.exe` 及运行 DLL。
- `--version`：1.1.0-dev build 12855；`--list-devices`：`(none)`（纯 CPU 预期）。
- 真实告警：MSB8027（同名源文件）、ccache 未安装提示，不阻断构建。
- 首次 configure 因生成器名被拆分的引号问题失败，修复脚本后成功，失败记录保留。

## 5. CUDA 构建（P1-E）

- 参数：`-DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=89 -DLLAMA_BUILD_TOOLS=ON -DLLAMA_USE_PREBUILT_UI=OFF`。
- 首次完整编译 4,698.3 s 后失败：`ui-assets.cmake` 的 HF 下载不可达 + 两个构建进程并发写同一目录导致中间文件竞态（`configure_file: No such file or directory`，MSBuild 报 `VCEnd`）。
- 处置：确认无残留编译器进程后单实例增量重建，显式关闭 HF 预构建 UI；configure 1.9 s，构建 208.0 s，退出码 0。
- 产物含 `ggml-cuda.dll`（67.6 MB）；`--list-devices` 输出：
  `CUDA0: NVIDIA GeForce RTX 4060 Laptop GPU (8187 MiB, 7106 MiB free)`。
- 未修改上游源码；未使用 `-allow-unsupported-compiler`。

## 6. 模型部署（P1-F）

| 模型 | 来源（ModelScope，修订固定） | 字节数 | 校验 |
| --- | --- | ---: | --- |
| Qwen3-1.7B Q4_K_M | `lmstudio-community/Qwen3-1.7B-GGUF` @ `6dbdb2e3…` | 1,282,439,328 | 大小一致 + `GGUF` 魔数 |
| Qwen3-0.6B Q4_K_M | `lmstudio-community/Qwen3-0.6B-GGUF` @ `c9563381…` | 484,219,808 | 大小一致 + `GGUF` 魔数 |

- HuggingFace 在本机 DNS/连接不可用，改用 ModelScope；远端 SHA256 仅记录，未声称本地重算。
- 许可证：0.6B 仓库标注 apache-2.0；1.7B 仓库元数据未单独标注，按基础模型 apache-2.0 记录并注明差异。
- 权重位于 `models/`，被 `.gitignore` 排除。

## 7. 推理验证（P1-G）

命令：`python scripts/p1/run_inference_smoke.py`；每例 `-n 128 -c 2048 -t 6 --seed 42 --temp 0 -rea off -st -v`。

| 用例 | 配置 | 实际 offload | 生成 t/s |
| --- | --- | ---: | ---: |
| G1 | 1.7B CPU | —（CPU 构建） | 25.88 |
| G2 | 1.7B CUDA ngl=0 | 0/29 | 27.15 |
| G3 | 1.7B CUDA ngl=8 | **8/29** | 34.61 |
| G4 | 1.7B CUDA ngl=99 | 29/29 | 58.19 |
| G5 | 0.6B CPU | — | 66.35 |
| G6 | 0.6B CUDA ngl=99 | 29/29 | 109.06 |
| G1_zh | 1.7B CPU 中文 | — | 25.36 |
| G4_zh | 1.7B CUDA 全 offload 中文 | 29/29 | 58.19 |

8/8 成功，中英文输出连贯；G3 证明真实部分 offload；CPU 构建不打印 offload 行，按 `no usable GPU found` 记录为 CPU，未虚构层数。

## 8. 基准冒烟（P1-H）

命令：`python scripts/p1/run_benchmark_smoke.py`；`-p 128 -n 32 -t 6 -r 3`。

关键结果（均值 t/s，PP / TG）：

| 用例 | 配置 | PP | TG |
| --- | --- | ---: | ---: |
| H1 | 1.7B CPU | 186.40 | 27.08 |
| H2 | 1.7B CUDA ngl=0 | 415.17 | 27.95 |
| H3 | 1.7B CUDA ngl=8 | 492.29 | 36.90 |
| H4 | 1.7B CUDA ngl=99 | 2542.75 | 59.13 |
| H5 | 0.6B CPU | 505.61 | 68.90 |
| H6 | 0.6B CUDA ngl=99 | 4881.89 | 121.05 |

- 12/12 条记录成功；PP/TG 正确区分；`actual_offloaded_layers` 保持为空（llama-bench 不报告该值），未把请求 99 层当作实际层数。
- GPU 与桌面应用共享，标准差偏大，仅作冒烟，不作正式基线。

## 9. 自动化测试（P1-I）

- 命令：`python -m unittest discover -s tests/p1 -v`
- 结果：27 tests, 0 failures, 0 errors, 0 skipped
- 结果文件：`results/p1/summary/test_results.json`
- 覆盖：配置校验/路径逃逸、量化文件匹配与歧义拒绝、命令构造与中文参数、offload/计时解析、请求与实际层数分离、超时/非零退出、PP/TG 区分、速度比可比性校验。

## 10. 成果物与目录

配置：`configs/p1/models.json`、`configs/p1/smoke_benchmark.json`
脚本：`scripts/p1/{build_cpu.ps1,build_cuda.ps1,download_models.py,run_inference_smoke.py,run_benchmark_smoke.py,summarize_p1.py}`
测试：`tests/p1/{test_download_models.py,test_inference_smoke.py,test_benchmark_smoke.py}`
实验：`experiments/p1/prompts.json`
结果：`results/p1/{environment,build,inference,benchmark,summary}/`
报告：`reports/p1/{P1_D_CPU_BUILD.md,P1_E_CUDA_BUILD.md,P1_F_MODEL_DEPLOYMENT.md,P1_G_INFERENCE_VALIDATION.md,P1_H_BENCHMARK_SMOKE.md,P1_FINAL_REPORT.md}`
文档：`docs/environment/*`、`docs/models/model_sources.md`、`README.md`、`.gitignore`

汇总数据：`results/p1/summary/p1_summary.json`（CPU/CUDA 构建 exit 0、推理 8/8、基准 12/12、测试 passed）。

## 11. 问题、真实失败与处理

1. CMake 生成器名含空格被脚本拆分 → 保留内嵌引号，失败日志保留。
2. HuggingFace 不可达 → 改用 ModelScope 并固定 revision。
3. 新 CLI 默认不输出详细计时/offload → 使用 `-v` 并验证参数确实存在。
4. CPU 构建无 offload 行 → 依据真实警告判定 CPU 后端，新增测试。
5. llama-bench 字段为 `backends` 而非 `backend` → 修正解析并重跑。
6. CUDA 首次构建失败：HF UI 资源下载超时 + 两构建进程并发竞态 → 单实例重建，关闭预构建 UI 下载；未修改上游。

## 12. 未完成事项与人工操作

Git 提交与推送未完成，原因是本机未配置 `user.name`/`user.email`，资料仓库也没有 remote；直接提交会产生无身份记录，故不伪造。另对 `alythynne502-hash/qwen3-course-materials.git` 的只读探测返回 `Permission denied (publickey)`，当前 SSH 凭据不可用。待人工执行：

```powershell
cd D:\Qwen3-course-project\qwen3-course-materials
git config user.name "<你的 GitHub 用户名>"
git config user.email "<你的 GitHub 邮箱>"
git add .gitignore README.md configs docs experiments reports results scripts tests
git commit -m "P1: CPU/CUDA builds, model deployment, inference and benchmark smoke"
# 经确认远程仓库存在且授权后再执行：
git remote add origin ssh://git@ssh.github.com:443/alythynne502-hash/qwen3-course-materials.git
git push -u origin main
```

llama.cpp 仓库本身无需提交（保持在上游 b12855，零改动）。

补记（2026-12-07，P2-0 期间核实）：以上待办已由用户完成。资料仓库本地提交为 `c0c31fe feat: complete P1 Windows CPU CUDA inference deployment`，remote `origin` 已配置为 `ssh://git@ssh.github.com:443/alythynne502-hash/qwen3-course-materials.git`，工作区在 P2-0 开始时干净。保留上述历史记录不改写。

## 13. P1 状态与后续边界

**P1_STATUS: P1_PARTIAL_COMPLETE**

补记：Git 提交与推送在 P1 报告定稿后由用户补齐；本报告的"部分完成"结论指 P1 执行当时的状态，保留原文以保持记录连续性。

除 Git 提交/推送外，P1-D ~ P1-I 的技术目标全部完成并有可复现证据。Git 操作属于需要用户身份与授权的环节，未擅自处理。P1 到此停止，未进入 P2；正式性能基线、体系结构分析、量化与 KV Cache/batching 对比等留待后续阶段。
