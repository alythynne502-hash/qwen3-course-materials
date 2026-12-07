@echo off
call "D:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars64.bat" >nul
cl /nologo /O2 /openmp /EHsc /std:c++17 "D:\Qwen3-course-project\qwen3-course-materials\tools\p2\cpu_memory_bandwidth.cpp" /Fe:"D:\Qwen3-course-project\qwen3-course-materials\results\p2\microbench\build\cpu_memory_bandwidth.exe" /Fo:"D:\Qwen3-course-project\qwen3-course-materials\results\p2\microbench\build\cpu_memory_bandwidth.obj"
