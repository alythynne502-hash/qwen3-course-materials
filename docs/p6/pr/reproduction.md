# P6-C 复现说明

## 环境

- 平台：Windows 10/11 x64
- 生成器：Visual Studio 18 2026，x64
- 基线：`ggml-org/llama.cpp` commit `51b2562cd0db941d14dd58b39ccdd84c3ecd1086`
- 补丁文件：`results/p6/upstream_patch/0001-fix-select-the-decode-threadpool-for-multi-sequence-decode.patch`

以下命令均在 llama.cpp 仓库根目录执行。使用独立 worktree 或独立构建目录，避免覆盖课程实验分支及其构建产物。

## 1. 准备代码

```powershell
git worktree add ..\llama-p6-pr -b fix/multi-sequence-decode-threadpool 51b2562cd0db941d14dd58b39ccdd84c3ecd1086
cd ..\llama-p6-pr
git apply --check <materials>\results\p6\upstream_patch\0001-fix-select-the-decode-threadpool-for-multi-sequence-decode.patch
git am <materials>\results\p6\upstream_patch\0001-fix-select-the-decode-threadpool-for-multi-sequence-decode.patch
```

`git am` 会保留提交信息与 `Assisted-by: Qoder` 尾注。若只需工作区变更，可改用 `git apply`。

## 2. 静态 CPU 构建与原生测试

Windows 共享库构建默认不注册该测试目标，因此使用静态构建：

```powershell
cmake -S . -B build-pr-cpu-static -G "Visual Studio 18 2026" -A x64 `
  -DBUILD_SHARED_LIBS=OFF -DGGML_CUDA=OFF -DLLAMA_BUILD_TESTS=ON `
  -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_SERVER=OFF
cmake --build build-pr-cpu-static --config Release --target test-batch-alloc
.\build-pr-cpu-static\bin\Release\test-batch-alloc.exe
```

期望输出结尾：

```text
tests      : 63
assertions : 456
failures   : 0
exceptions : 0
skipped    : 0
```

其中 `batch_threads_predicate` 贡献 42 条断言。

## 3. 测试内容

测试位于 `tests/test-batch-alloc.cpp`，直接调用内部头 `src/llama-batch.h`，用生产切分器构造 ubatch：

- `split_simple`：对应 `n_stream == 1`（unified KV / `-kvu`）的路径，每行一个 token。
- `split_equal`：对应多序列等分路径。

场景与断言：

| 场景 | 构造 | 期望 `needs_batch_threads()` |
|---|---|---|
| 单序列单 token | 1 行，seq 0 | false |
| 单序列多 token | 3 行，seq 0 | true |
| 两序列各一个 token | 2 行，seq 0 / 1 | false |
| 四序列各一个 token | 4 行，seq 0..3 | false |
| 多序列各多个 token | 每序列 2 行，seq 0 / 1 | true |
| 混合 prefill/decode | seq 0 三行 + seq 1 一行，按 `split_equal` 切分 | 第一块仅一行一序列 -> false；剩余块 -> true |
| 共享序列关联 | 两行都属于 seq {0,1}；以及共享行 {0,1} + 单独行 {0} | true（每个序列均多 token / seq 0 多 token） |

测试只调用生产 helper `llama_ubatch::needs_batch_threads()`，不在测试文件中重写布尔表达式。

## 4. CUDA 功能验证

```powershell
cmake -S . -B build-pr-cuda -G "Visual Studio 18 2026" -A x64 `
  -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=89 -DBUILD_SHARED_LIBS=ON `
  -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_SERVER=OFF
cmake --build build-pr-cuda --config Release --target llama-batched-bench

$env:PATH = "$PWD\build-pr-cuda\bin\Release;<CUDA>\bin;$env:PATH"
.\build-pr-cuda\bin\Release\llama-batched-bench.exe -m <model>\Qwen3-1.7B-Q4_K_M.gguf `
  -c 512 -b 128 -ub 64 -npp 32 -ntg 8 -npl 4 -t 8 -tb 16 -ngl 99 -v --output-format jsonl
```

将 `-ngl 99` 改为 `-ngl 0` 可做同二进制的 CPU 功能烟测。运行参数与输出见 `results/p6/upstream_patch/cuda-build-gpu-ngl99-batched-bench.log` 与 `cuda-build-cpu-ngl0-batched-bench.log`。该验证只确认补丁在 CUDA 构建下可编译并完成多序列 decode，不作为性能结论。

## 5. 质量检查

```powershell
git diff --check
git diff --stat
git status --short
```

本地产物：

- `pre-commit-git-diff-check.txt`：空输出，无空白错误。
- `pre-commit-git-diff-stat.txt`：5 files changed, 136 insertions(+), 6 deletions(-)。
- `pre-commit-git-status-short.txt`：仅 5 个预期文件。
- `post-commit-git-status-short.txt`：空，工作区干净。

## 6. 与最新上游的差异

本地基线为 `51b2562cd`。P6-B 通过 GitHub 网页观察到最新 master `d3178706c`，其 `src/llama-context.cpp` 仍为 `ubatch.n_tokens > 1`，`src/llama-batch.h` 不含本补丁新增字段。正式提交前应在最新 master 上 rebase 并重复第 2、4 节。网络受限，本阶段未执行 fetch。
