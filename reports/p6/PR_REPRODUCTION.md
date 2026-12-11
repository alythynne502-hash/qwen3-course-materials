# Reproduction guide

This guide reproduces the native regression test and the server-level
multi-sequence decode workload. Model weights and build products are not
included in the repository or the source archive.

## 1. Code under test

```text
Upstream base:       51b2562cd0db941d14dd58b39ccdd84c3ecd1086
Contribution commit: 8f85082d29315553268693c570473cdf52484570
Branch:              fix/multi-sequence-decode-threadpool
Patch scope:         5 files, +136/-6
```

The contribution commit is based on `51b2562cd`. Before an upstream
submission it must be rebased onto the current `master`; rebasing changes the
commit SHA. The commands below use the local contribution commit.

## 2. Build and run the native test

The test is registered in `test-batch-alloc`; on Windows, use a static build
because the shared build does not register that test target.

```sh
cmake -S . -B build-pr \
  -G "Visual Studio 18 2026" -A x64 \
  -DBUILD_SHARED_LIBS=OFF -DGGML_CUDA=OFF \
  -DLLAMA_BUILD_TESTS=ON \
  -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_SERVER=OFF
cmake --build build-pr --config Release --target test-batch-alloc
./build-pr/bin/Release/test-batch-alloc.exe
```

Expected result:

```text
tests      : 63
assertions : 456
failures   : 0
exceptions : 0
skipped    : 0
```

The new case is `batch_threads_predicate`. It uses `split_simple` and
`split_equal` to construct real ubatches and calls
`llama_ubatch::needs_batch_threads()`. It does not duplicate the predicate in
the test file.

The unmodified base reports 62 tests / 412 assertions / 0 failures. The new
test contributes 42 runtime assertions.

## 3. Server-level workload

Use a local Qwen3-1.7B Q4_K_M GGUF. Do not upload model weights to GitHub or
to the course repository. The measured configuration was:

```text
context:        16384 for server, 512 for performance windows
batch/ubatch:   -b 2048 -ub 512
parallel:       -np 4
threads:        -t 8 -tb 16
flash attention: -fa on
prompt:         512 tokens per request
generation:     128 tokens per request
sampling:       temperature=0, top_k=1, ignore_eos=true,
                cache_prompt=false
```

Start one server per measurement window:

```sh
./build-pr/bin/Release/llama-server.exe \
  -m /path/to/Qwen3-1.7B-Q4_K_M.gguf \
  -c 16384 -b 2048 -ub 512 -np 4 \
  -t 8 -tb 16 -fa on \
  --host 127.0.0.1 --port 8080
```

Send four concurrent requests with distinct prompts. A minimal Python client
using only the standard library is sufficient; compute aggregate throughput
as total generated tokens divided by the wall-clock window. Do not sum token
counts across windows.

To make the routing observable, add a temporary `LLAMA_LOG_INFO` at the
`process_ubatch` call site and print `n_tokens`, `n_seqs_unq`,
`n_seq_tokens_total`, and the helper result. This instrumentation is for
diagnosis only and must not be included in the submitted patch. A debugger
breakpoint at the same call site is an alternative.

Expected routing for the pure four-sequence decode used by the workload:

```text
n_tokens = 4
n_seqs_unq = 4
n_seq_tokens_total = 4
needs_batch_threads() = false  -> decode pool
```

For prompt processing, or for a shared-row layout where some sequence owns
more than one token, the helper returns true and the batch pool is selected.

## 4. CUDA functional smoke

A CUDA build of `llama-batched-bench` completed a four-sequence decode with
`-ngl 99` and `-ngl 0`. This verifies compilation and completion only; it is
not a performance claim.

```sh
cmake -S . -B build-pr-cuda \
  -G "Visual Studio 18 2026" -A x64 \
  -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=89 \
  -DBUILD_SHARED_LIBS=ON \
  -DLLAMA_BUILD_TESTS=OFF \
  -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_SERVER=OFF
cmake --build build-pr-cuda --config Release --target llama-batched-bench
```

Run with the same model and `-npl 4 -npp 32 -ntg 8 -t 8 -tb 16`, once with
`-ngl 99` and once with `-ngl 0`.

## 5. Interpreting the result

- The native test is the deterministic regression check.
- The server workload is the performance context; a single pair is not
  enough for a performance claim.
- On a CPU build with `-t == -tb`, both branches use the same thread count and
  the same attached pool; the change has no observable effect in that
  configuration.
- On CUDA, no statistically clear benefit was observed in the project data.
- Negative quantization results and the unresolved H2 ablation are documented
  in `PR_PERFORMANCE_SUMMARY.md`; they are not omitted.
