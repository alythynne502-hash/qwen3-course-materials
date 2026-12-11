@echo off
call "D:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars64.bat" >nul
if errorlevel 1 exit /b 1
pushd "D:\Qwen3-course-project\qwen3-course-materials\results\p5\correctness\probe_build"
cl /nologo /std:c++17 /EHsc /O2 /MD /DNDEBUG /I"D:\Qwen3-course-project\llama-p5-diag\include" /I"D:\Qwen3-course-project\llama-p5-diag\ggml\include" "D:\Qwen3-course-project\qwen3-course-materials\scripts\p5\probe_mixed_ubatch.cpp" /Fe:probe_mixed_ubatch.exe /Fo:probe_mixed_ubatch.obj /link /LIBPATH:"D:\Qwen3-course-project\llama-p5-diag\build-diag\src\Release" llama.lib
set RC=%ERRORLEVEL%
popd
exit /b %RC%
