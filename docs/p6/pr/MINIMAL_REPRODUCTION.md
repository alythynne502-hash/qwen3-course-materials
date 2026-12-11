# Minimal reproduction

This document is self-contained for a llama.cpp maintainer. It does not
require the companion materials repository, any absolute path, or the
project server harness. Replace `<work>` and `<model>` with your own directories.

Revision used for the patch: `51b2562cd0db941d14dd58b39ccdd84c3ecd1086`.
The patch is in the companion materials as
`results/p6/upstream_patch/0001-fix-select-the-decode-threadpool-for-multi-sequence-decode.patch`;
the same change can be reviewed in `patch_summary.md`.

## 1. Build

Two worktrees are useful: one unmodified baseline and one patched tree.

```sh
cd <work>
git clone https://github.com/ggml-org/llama.cpp llama-base
cd llama-base
git checkout 51b2562cd0db941d14dd58b39ccdd84c3ecd1086
cd ..
git -C llama-base worktree add ../llama-fix -b fix/multi-sequence-decode-threadpool
git -C llama-fix apply <materials>/results/p6/upstream_patch/0001-fix-select-the-decode-threadpool-for-multi-sequence-decode.patch
```

Build the static native test in the patched tree (Windows example; use the
equivalent generator on other platforms):

```sh
cmake -S llama-fix -B build-fix-test -G "Visual Studio 18 2026" -A x64 \
  -DBUILD_SHARED_LIBS=OFF -DGGML_CUDA=OFF -DLLAMA_BUILD_TESTS=ON \
  -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_SERVER=OFF
cmake --build build-fix-test --config Release --target test-batch-alloc
./build-fix-test/bin/Release/test-batch-alloc.exe
```

Expected:

```text
tests      : 63
assertions : 456
failures   : 0
exceptions : 0
skipped    : 0
```

The baseline test target reports 62 tests / 412 assertions / 0 failures.

Build a server in both trees:

```sh
cmake -S llama-base -B build-base -G "Visual Studio 18 2026" -A x64 \
  -DBUILD_SHARED_LIBS=OFF -DGGML_CUDA=OFF -DLLAMA_BUILD_SERVER=ON \
  -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF
cmake --build build-base --config Release --target llama-server

cmake -S llama-fix -B build-fix -G "Visual Studio 18 2026" -A x64 \
  -DBUILD_SHARED_LIBS=OFF -DGGML_CUDA=OFF -DLLAMA_BUILD_SERVER=ON \
  -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF
cmake --build build-fix --config Release --target llama-server
```

## 2. Model

Any small GGUF model with at least four sequences works. The measurements
used Qwen3-1.7B Q4_K_M (about 1.28 GB) from ModelScope:

- repo: `lmstudio-community/Qwen3-1.7B-GGUF`
- revision: `6dbdb2e3a34cb53d8da7f5b238643e24b2bb26d4`
- file: `Qwen3-1.7B-Q4_K_M.gguf`

A smaller option is Qwen3-0.6B Q4_K_M (about 484 MB) from
`lmstudio-community/Qwen3-0.6B-GGUF`, revision
`c9563381d1f8c417cbed52088e96fe687e75f20f`. The model is Apache-2.0; the
GGUF conversion repository's own metadata should be checked before
redistribution. Do not commit weights.

Download with the ModelScope CLI (syntax varies by version; run
`modelscope download --help` if needed):

```sh
python -m pip install modelscope
modelscope download --model lmstudio-community/Qwen3-1.7B-GGUF \
  Qwen3-1.7B-Q4_K_M.gguf \
  --revision 6dbdb2e3a34cb53d8da7f5b238643e24b2bb26d4
```

Alternatively download the same file from the ModelScope web page. Place it
at `<model>/Qwen3-1.7B-Q4_K_M.gguf`.

## 3. Start a server

Use different ports for baseline and patched trees, and use distinct
`-t` and `-tb` so the two thread pools differ:

```sh
./build-base/bin/Release/llama-server.exe \
  -m <model>/Qwen3-1.7B-Q4_K_M.gguf \
  -c 16384 -np 4 -t 8 -tb 16 -b 2048 -ub 512 \
  --flash-attn on --host 127.0.0.1 --port 8080

./build-fix/bin/Release/llama-server.exe \
  -m <model>/Qwen3-1.7B-Q4_K_M.gguf \
  -c 16384 -np 4 -t 8 -tb 16 -b 2048 -ub 512 \
  --flash-attn on --host 127.0.0.1 --port 8081
```

On Linux/macOS omit `.exe` and use the corresponding binary path.
`-np 4` allows four concurrent sequences. `-t 8` is the decode thread count
and `-tb 16` the batch/prompt thread count. If your build does not accept
`--flash-attn on`, use the equivalent `-fa` form or omit it; it is not needed
to observe the threadpool selection.

## 4. Send concurrent requests

Save the following as `send4.py` outside both repositories. It uses only the
Python standard library and sends four independent completion requests,
with different prompts to avoid prefix-cache sharing:

```python
import concurrent.futures
import json
import time
import urllib.request

PORT = 8080  # change to 8081 for the patched server
PROMPT = ("The quick brown fox jumps over the lazy dog. " * 60)

def request(i):
    body = json.dumps({
        "prompt": f"Request {i}. " + PROMPT,
        "n_predict": 128,
        "temperature": 0,
        "cache_prompt": False,
        "ignore_eos": True,
        "stream": False,
    }).encode()
    req = urllib.request.Request(
        f"http://127.0.0.1:{PORT}/completion",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.load(r)

start = time.perf_counter()
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
    results = list(ex.map(request, range(4)))
wall = time.perf_counter() - start

generated = sum(r["timings"]["predicted_n"] for r in results)
print("generated", generated, "wall_s", round(wall, 3),
      "aggregate_tok_s", round(generated / wall, 2))
```

Run it against the baseline server, then the patched server (or alternate
the order across repeats). Repeat at least three cold-start rounds; do not
compare a single pair. The workload is four decode streams after a single
prompt per stream, which is the case affected by the predicate.

## 5. Observe the problem

The patch does not add production logging. To see the routing directly, add
temporary instrumentation to a scratch build (do not include it in the PR).
At the start of `llama_context::process_ubatch`, log the ubatch shape and
the condition:

```cpp
LLAMA_LOG_INFO("POOL n_tokens=%u n_seqs=%u n_seqs_unq=%u n_seq_tokens=%u batch=%d\n",
               ubatch.n_tokens, ubatch.n_seqs, ubatch.n_seqs_unq,
               ubatch.n_seq_tokens, (int)(ubatch.n_tokens > 1));
```

Run the server with four concurrent requests. Baseline shows
`n_tokens=4 n_seqs_unq=4` and `batch=1` for pure decode steps: four rows,
one token per sequence, yet the batch pool is selected. Patched builds
should show `batch=0` for the same steps after replacing the condition with
`ubatch.needs_batch_threads()`.

A debugger breakpoint at `llama_context::process_ubatch` is equivalent and
requires no source edit: inspect `ubatch.n_tokens`, `n_seqs_unq`, and
`n_seq_tokens` on a decode step.

For shared-token layouts, the native test is the direct check: layout
`{0,1}` followed by `{0}` has `n_seq_tokens_total = 3`, `n_seqs_unq = 2`,
so `needs_batch_threads()` is true. The baseline diagnostic probe reached
this layout through the public `llama_batch` API and returned `rc=0`.

## 6. Verify the fix without performance measurement

The deterministic check is the native test:

```sh
cmake --build build-fix-test --config Release --target test-batch-alloc
./build-fix-test/bin/Release/test-batch-alloc.exe
```

The new `batch_threads_predicate` case covers one-token decode, multi-token
prompt, 2/4-sequence decode, multi-token multi-sequence, mixed
prompt/decode, both shared-token boundaries, and `ubatch_reserve`. It calls
the production helper; it does not duplicate the boolean expression.

Performance is supporting evidence only. On the newer revision the measured
CPU np4 result was neutral (1.0120, CI [0.9763, 1.0435], 2 positive / 1
negative pair), so do not expect a fixed percentage. See
`PERFORMANCE_RESULTS.md` for the full setup and all conditions.

## 7. What not to infer

- The patch does not change model math or tokenization.
- A single throughput pair is not evidence; use paired, alternating runs.
- The earlier +27.9% exploratory result is not reproducible evidence and is
  not part of this reproduction.
- CUDA and low-bit quantization results were neutral or negative in the
  project experiments; this patch is not a universal speedup.
