@echo off
call "D:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars64.bat" >nul
set "PATH=D:\tool\NVDIA GPU ComputingToolkit\CUDA\v13.2\bin;%PATH%"
nvcc -O2 -std=c++17 -arch=sm_89 "D:\Qwen3-course-project\qwen3-course-materials\tools\p2\cuda_memory_bandwidth.cu" -o "D:\Qwen3-course-project\qwen3-course-materials\results\p2\microbench\build\cuda_memory_bandwidth.exe"
