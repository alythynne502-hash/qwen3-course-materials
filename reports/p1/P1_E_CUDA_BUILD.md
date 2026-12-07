# P1-E CUDA 版本源码编译报告

## 1. 目标

使用本机 CUDA 13.2 + MSVC 19.51 编译 llama.cpp 的 CUDA 后端版本，产物与 CPU 构建完全隔离（`llama.cpp/build-cuda`），确保 `--list-devices` 能识别 RTX 4060 Laptop GPU，且不修改任何上游跟踪文件。

## 2. 工具链与源码基线

| 项目 | 实际值 |
| --- | --- |
| 源码提交 | `9a278b02b83d476d7c9758c8c91e32392f896e66`（tag b12855，跟踪文件无改动） |
| CUDA Toolkit | 13.2，V13.2.78，`D:\tool\NVDIA GPU ComputingToolkit\CUDA\v13.2` |
| NVIDIA 驱动 | 610.91 |
| CMake / 生成器 | 4.3.3 / Visual Studio 18 2026，x64 |
| MSVC | 19.51.36246.0（工具集 14.51.36231） |
| GPU | RTX 4060 Laptop GPU，计算能力 8.9，构建时 7,106 MiB 空闲显存 |

## 3. 实际执行命令

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File qwen3-course-materials\scripts\p1\build_cuda.ps1 -Parallel 1
```

configure：

```text
cmake -S llama.cpp -B llama.cpp\build-cuda -G "Visual Studio 18 2026" -A x64 \
  -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=89 -DLLAMA_BUILD_TOOLS=ON \
  -DLLAMA_USE_PREBUILT_UI=OFF
```

构建：

```text
cmake --build llama.cpp\build-cuda --config Release --parallel 1 --target llama-cli llama-bench
```

本次为增量重建：configure 1.9 s，构建 208.0 s，退出码 0。前置的完整首次编译耗时 4,698.3 s（见第 5 节失败记录）。

## 4. 构建结果与产物

| 文件 | 大小（字节） | 时间 |
| --- | ---: | --- |
| `llama-cli.exe` | 10,752 | 12:25:46 |
| `llama-bench.exe` | 10,752 | 12:25:55 |
| `ggml-cuda.dll` | 67,622,400 | 12:22 |
| `ggml.dll` / `ggml-base.dll` / `ggml-cpu.dll` | — | — |
| `llama.dll` / `llama-server-impl.dll` / `llama-cli-impl.dll` | — | — |

`llama-bench.exe` 实际大小以 `ls` 输出为准（10,752 字节）。CPU 构建产物时间戳保持 10:57/10:58，未被覆盖。

## 5. 真实失败记录与根因

首次 CUDA 构建（与早先后台任务重叠）在 `ui/apps/chat` 的自定义规则处失败：

```text
-- UI: downloading from b12855: https://huggingface.co/buckets/ggml-org/llama-ui/resolve/b12855/dist.tar.gz
-- UI: download dist.tar.gz.sha256 from b12855 failed: "Timeout was reached"
-- UI: HF download failed
CMake Error at scripts/ui-assets.cmake:295 (configure_file): No such file or directory
...MSB8066: llama-ui-assets.rule 自定义生成已退出，代码 1
```

事实链：

1. 该版本 llama-cli 依赖 `llama-server-impl`，从而依赖 `llama-ui` 静态库，其 `llama-ui-assets` 目标默认尝试从 HuggingFace 下载预构建前端包；本机 HuggingFace 不可达（P1-F 已记录的原因），下载超时。
2. 上游脚本在无资源时会降级为“嵌入 0 个资源”；CPU 构建同一代码路径真实输出了 `UI: embedded 0 assets` 并成功。
3. 本次失败的直接触发因素是**两个构建进程同时写同一 `build-cuda` 目录**（先前会话遗留的后台任务与本次任务重叠），`ui-assets.cmake` 的删除/生成过程互相竞态，`configure_file` 读取到被另一端删除的中间文件。
4. 处理：确认无编译器进程后，单实例重新运行；并按上游提供的缓存开关 `-DLLAMA_USE_PREBUILT_UI=OFF` 显式关闭 HF 预构建下载，避免无网络环境中的超时。未修改任何上游源码或跟踪文件。

结论：不是上游代码与 CUDA 13.2/MSVC 19.51 的兼容性缺陷；不需要 `-allow-unsupported-compiler`。

## 6. 运行期验证

```text
> llama-cli.exe --version
version: 1.1.0-dev (build 12855, commit 9a278b02b)
built with MSVC 19.51.36246.0 for x64

> llama-cli.exe --list-devices
Available devices:
  CUDA0: NVIDIA GeForce RTX 4060 Laptop GPU (8187 MiB, 7106 MiB free)
```

`--help` 与 `llama-bench --help` 正常输出；`-st`、`-rea`、`--temp`、`-ngl` 等后续脚本所需参数均存在。结果文件：

- `results/p1/build/cuda_configure.log`
- `results/p1/build/cuda_build.log`
- `results/p1/build/cuda_cmake_options.txt`
- `results/p1/build/cuda_console.log`
- `results/p1/build/cuda_cli_version.txt`
- `results/p1/build/cuda_cli_help.txt`
- `results/p1/build/cuda_list_devices.txt`
- `results/p1/build/cuda_bench_help.txt`

## 7. 编译告警

- CUDA 头文件 `cuda_runtime_api.h`、`cuda.h`、`ggml-impl.h` 大量 `C4819`（源文件字符集非 Unicode 页面）告警：属编码告警，不阻断编译。
- `vendor/hash` 出现 `D9025`（`/W1` 重写 `/w`）告警：来自上游构建配置。
- UI 资源降级警告：`UI: no assets available - building without an embedded UI`，仅影响 server 内嵌前端，不影响 CLI/bench。

## 8. 验收对照

| 验收项 | 状态 | 证据 |
| --- | --- | --- |
| CUDA 工具链可用 | 通过 | nvcc 13.2 被 CMake 采用，CUDA 编译链接成功 |
| 未使用 `-allow-unsupported-compiler` | 通过 | 编译命令与日志中不存在该参数 |
| 独立构建目录 | 通过 | `build-cuda`，CPU 产物未变 |
| llama-cli / llama-bench 生成 | 通过 | 两个 exe 与 `ggml-cuda.dll` 存在 |
| 识别 RTX 4060 Laptop | 通过 | `--list-devices` 列出 CUDA0 |
| 上游跟踪文件未修改 | 通过 | `git status --porcelain --untracked-files=no` 为空 |
| 失败与修复如实记录 | 通过 | 第 5 节及原始日志 |

## 9. 遗留问题

- `--list-devices` 显示的可用显存随桌面应用占用波动，P1-G/H 中每次运行前单独采样。
- 本机不能访问 HuggingFace，构建脚本已固化 `LLAMA_USE_PREBUILT_UI=OFF`；如需内嵌 Web UI，需要在有网络的环境获取官方 release 资源，P1 不要求该功能。
