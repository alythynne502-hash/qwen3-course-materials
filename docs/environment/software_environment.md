# Software and compiler environment

Updated at 2026-12-07 with values actually captured during P1-D/P1-E builds.

| Component | Observed value | Status |
|---|---|---|
| OS | Windows `10.0.26300`, x64 | detected |
| Git | 2.55.0.windows.2 | usable |
| Python | 3.11.7 at `D:\Program Files\Python311\python.exe` | usable; scripts invoke 3.11 explicitly because `py` also exposes 3.8.7 |
| CMake | 4.3.3 (`D:\Program Files\Cmake\bin\cmake.exe`) | usable; Visual Studio 18 2026 generator |
| Visual Studio | Visual Studio 18 Community, `D:\Program Files\Microsoft Visual Studio\18\Community` | installed |
| MSVC toolset | 14.51.36231; `cl.exe` reports 19.51.36246 x64 | installed; validated via `VsDevCmd.bat` |
| CUDA Toolkit / nvcc | 13.2, V13.2.78 at `D:\tool\NVDIA GPU ComputingToolkit\CUDA\v13.2` | installed and used for the CUDA build |
| NVIDIA driver | 610.91 | detected by `nvidia-smi` |
| Ninja | absent | not required; Visual Studio generator is used |

## Build implication

Both builds are performed with the installed MSVC toolset through `VsDevCmd.bat`, from independent directories `llama.cpp/build-cpu` and `llama.cpp/build-cuda`. The CUDA build adds `-DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=89`. No `-allow-unsupported-compiler` flag is used; the installed CUDA 13.2 + MSVC 19.51 combination compiles without needing it.

`where.exe cl` and `where.exe nvcc` do not resolve in a plain shell; both compilers exist in their installation directories and are activated by developer-shell variables.

## Actual MSVC smoke build (P0/P1-A)

After invoking `VsDevCmd.bat -arch=x64 -host_arch=x64`, the compiler located `cl.exe` and successfully compiled and ran `tools/msvc_smoke.cpp` with `/std:c++17 /EHsc`. The executable printed `P1 MSVC smoke test`; the unedited output is in `logs/msvc_smoke.log`. This validates the C++ host toolchain but is not a llama.cpp build; the llama.cpp CPU build itself is documented in `reports/p1/P1_D_CPU_BUILD.md`.
