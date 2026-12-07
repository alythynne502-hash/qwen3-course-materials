# P1-D CPU 版本源码编译报告

## 1. 目标

在不修改 llama.cpp 上游源码的前提下，使用本地 CMake + Visual Studio 工具链编译纯 CPU 版本 `llama-cli` 与 `llama-bench`，输出到独立的 `llama.cpp/build-cpu`，并记录可复现的命令、版本信息、耗时与警告。

## 2. 源码与工具链基线

| 项目 | 实际值 |
| --- | --- |
| 源码路径 | `D:\Qwen3-course-project\llama.cpp` |
| 分支 | `course/qwen3-inference-optimization` |
| 提交 | `9a278b02b83d476d7c9758c8c91e32392f896e66`（tag b12855） |
| 上游跟踪文件状态 | 干净（`git status --porcelain --untracked-files=no` 无输出） |
| CMake | 4.3.3（`D:\Program Files\Cmake\bin\cmake.exe`） |
| 生成器 | Visual Studio 18 2026，平台 x64 |
| VS 安装 | `D:\Program Files\Microsoft Visual Studio\18\Community` |
| cl.exe | `...\VC\Tools\MSVC\14.51.36231\bin\HostX64\x64\cl.exe` |
| 构建时可用物理内存 | 1.15 GiB（自动将并行度降为 1） |

## 3. 实际执行命令

构建脚本：`scripts/p1/build_cpu.ps1`

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File qwen3-course-materials/scripts/p1/build_cpu.ps1 -Parallel 2
```

脚本内部实际执行的 configure 命令：

```text
"D:\Program Files\Cmake\bin\cmake.exe" -S D:\Qwen3-course-project\llama.cpp \
  -B D:\Qwen3-course-project\llama.cpp\build-cpu \
  -G "Visual Studio 18 2026" -A x64 \
  -DGGML_CUDA=OFF -DLLAMA_BUILD_TOOLS=ON
```

构建命令：

```text
cmake --build D:\Qwen3-course-project\llama.cpp\build-cpu --config Release --parallel 1 --target llama-cli llama-bench
```

## 4. 失败尝试记录（真实发生）

第一次 configure 时，脚本将 `-G "Visual Studio 18 2026"` 拆成多个参数传给 CMake，报错：

```text
CMake Error: Could not create named generator Visual
```

原因：`Start-Process` 的 `ArgumentList` 未保留引号，生成器名被空格拆分。修复方式：在脚本中传 `'"Visual Studio 18 2026"'`（保留内嵌引号）。修复后重新 configure 成功，两次尝试均保留在 `results/p1/build/cpu_configure.log` 中，未删除失败记录。

## 5. 结果

| 阶段 | 结果 |
| --- | --- |
| Configure | 成功，耗时 6.8 s |
| Build（Release，并行 1） | 成功，耗时 395.3 s |
| 内存受限 | 构建时可用内存 1.15 GiB，脚本自动降并行度至 1（避免触发链接期内存不足） |

### 构建告警（真实记录）

- `MSB8027`：`src\llama.cpp` 与 `src\models\llama.cpp` 同名，MSBuild 提示可能产生同位置输出。这是上游源码目录结构导致的提示，构建产物正常生成，未做任何上游修改。
- `ccache not found`：CMake 提示可安装 ccache 加速，仅提示，不影响产物。

## 6. 产物核验

输出目录：`llama.cpp/build-cpu/bin/Release/`

| 文件 | 大小（字节） | 时间 |
| --- | --- | --- |
| `llama-cli.exe` | 10,752 | 2026-12-07 10:57:55 |
| `llama-bench.exe` | 10,752 | 2026-12-07 10:58:07 |

同时生成运行所需动态库：`llama.dll`、`ggml.dll`、`ggml-base.dll`、`ggml-cpu.dll`、`llama-common.dll`、`llama-common-base.lib`、`cpp-httplib.lib`、`llama-bench-impl.dll` 等。

结果文件：

- `results/p1/build/cpu_configure.log`
- `results/p1/build/cpu_build.log`
- `results/p1/build/cpu_cmake_options.txt`
- `results/p1/build/cpu_console.log`
- `results/p1/build/cpu_cli_version.txt`
- `results/p1/build/cpu_cli_help.txt`
- `results/p1/build/cpu_list_devices.txt`
- `results/p1/build/cpu_bench_help.txt`

## 7. 运行期验证

```text
> llama-cli.exe --version
version: 1.1.0-dev (build 12855, commit 9a278b02b)
built with MSVC 19.51.36246.0 for x64

> llama-cli.exe --list-devices
Available devices:
  (none)
```

`--list-devices` 返回 `(none)` 是纯 CPU 构建的预期结果，说明本产物未链接 CUDA 后端，后续 CUDA 对比实验使用独立的 `build-cuda` 产物。

`--help` 与 `llama-bench --help` 均正常输出，已保存到结果目录，用于确认后续脚本所用参数（`-st`、`-rea off` 等）在该版本中真实存在。

## 8. 验收对照

| 验收项 | 状态 | 证据 |
| --- | --- | --- |
| 使用上游源码 | 通过 | 提交 9a278b02，跟踪文件无改动 |
| 独立构建目录 | 通过 | `llama.cpp/build-cpu` |
| CPU 版本编译成功 | 通过 | exit 0，耗时 395.3 s |
| llama-cli / llama-bench 均生成 | 通过 | 两个 exe 均存在 |
| 版本信息可查 | 通过 | 1.1.0-dev build 12855 |
| 设备枚举符合纯 CPU 预期 | 通过 | `(none)` |
| 构建命令可复现 | 通过 | 脚本 + 完整日志 |

## 9. 遗留问题

- 构建期动态库与 exe 分离输出，运行脚本已按 `bin/Release` 目录解析，不依赖 PATH。
- 低内存环境下只能并行 1，后续 CUDA 构建同样受此限制，编译时间会偏长。
