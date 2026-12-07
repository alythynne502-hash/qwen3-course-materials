# CUDA Toolkit: decision history and actual state (updated 2026-12-07)

## Actual installed state (P1-E verified)

| Item | Observed value |
|---|---|
| CUDA Toolkit | 13.2 (`Cuda compilation tools, release 13.2, V13.2.78`) |
| Toolkit root | `D:\tool\NVDIA GPU ComputingToolkit\CUDA\v13.2` |
| nvcc | `D:\tool\NVDIA GPU ComputingToolkit\CUDA\v13.2\bin\nvcc.exe` |
| NVIDIA driver | 610.91 (`nvidia-smi`) |
| GPU | NVIDIA GeForce RTX 4060 Laptop GPU, 8,188 MiB total, compute capability 8.9 |
| Build target arch | `CMAKE_CUDA_ARCHITECTURES=89` |

Verified with a pre-existing minimal CUDA program (`tmp/p1b/cuda_smoke.exe`, re-run without rebuilding): it initializes the device, reports compute capability 8.9, and produces correct arithmetic output.

Evidence: `results/p1/environment/cuda_environment.txt` (captured by `scripts/p1/build_cuda.ps1`) and the CUDA build logs in `results/p1/build/`.

## Decision history (P1-A, superseded by the actual install)

At P1-A time no Toolkit was installed and the recommended target was CUDA 13.4.3 after a driver update. The operator instead installed CUDA 13.2 with driver 610.91. This is a real, working configuration: configure and compilation succeeded with MSVC 19.51 / Visual Studio 18, and the CUDA build's device recognition is recorded in the P1-E report. The earlier recommendation is retained only as planning history.

## Acceptance evidence (all captured)

```powershell
nvcc --version          # 13.2, V13.2.78
nvidia-smi              # driver 610.91, RTX 4060 Laptop, 8188 MiB
cmake -S llama.cpp -B llama.cpp\build-cuda -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=89 -DLLAMA_BUILD_TOOLS=ON
cmake --build llama.cpp\build-cuda --config Release --parallel 1 --target llama-cli llama-bench
llama-cli.exe --list-devices   # must list the RTX 4060 Laptop GPU
```

## Sources

- NVIDIA CUDA Windows installation guide: https://docs.nvidia.com/cuda/cuda-installation-guide-microsoft-windows/
- NVIDIA CUDA Toolkit Archive: https://developer.nvidia.com/cuda-toolkit-archive/
- NVIDIA GPU compute capability table: https://developer.nvidia.com/cuda/gpus?lng=en-US
