# Test evidence

## 1. Native test result

```sh
cmake --build build-pr-cpu-static --config Release --target test-batch-alloc
./build-pr-cpu-static/bin/Release/test-batch-alloc.exe
```

Full log: `results/p6/upstream_patch/test-batch-alloc-p6.log`; build log:
`results/p6/upstream_patch/build-test-batch-alloc.log`.

```text
tests      : 63
assertions : 456
failures   : 0
exceptions : 0
skipped    : 0
```

`batch_threads_predicate` is new and contributes 42 assertions. All existing
tests still pass. The unmodified base reports 62 tests / 412 assertions /
0 failures.

## 2. Coverage map

| Case | Test | Key assertion | Result |
|---|---|---|---|
| Single-sequence, single token | `single-token decode uses the decode pool` | `n_seq_tokens_total = 1`, helper false | PASS |
| Single-sequence, multiple tokens | `multi-token prefill uses the batch pool` | `n_tokens = 3`, helper true | PASS |
| Two sequences, one token each | `two-sequence decode uses the decode pool` | `n_seqs_unq = 2`, helper false | PASS |
| Four sequences, one token each | `four-sequence decode uses the decode pool` | `n_seqs_unq = 4`, helper false | PASS |
| Multiple sequences, multiple tokens | `multi-sequence prefill uses the batch pool` | two rows per sequence, helper true | PASS |
| Mixed prompt/decode | `prefill/decode remainder is one token per sequence` and `prefill remainder uses the batch pool` | first block false, remainder true | PASS |
| Shared rows, both belong to `{0,1}` | `shared prefix uses the batch pool` | total 4, unique 2 -> true | PASS |
| Shared row `{0,1}` plus `{0}` | `sequence 0 has two tokens` | total 3, unique 2 -> true | PASS |
| `t == tb` | see section 3 | no observable runtime difference | analysis |

## 3. About `t == tb`

When `n_threads == n_threads_batch`:

- `llama_context::graph_compute` uses the same thread count on both branches
  (`src/llama-context.cpp`, the `n_threads` / `n_threads_batch` arguments).
- If the caller attaches one threadpool, `attach_threadpool` makes
  `threadpool_batch == threadpool`.

Therefore both return values of the predicate lead to the same execution
parameters, and a model-free test cannot observe which branch was taken.
This row is covered by code-path analysis and by functional smoke runs with
equal thread counts, not by an assertion.

## 4. Why the test is in `tests/test-batch-alloc.cpp`

- The file already includes `../src/llama-batch.h` and uses `batch_builder`
  plus the production `split_*` functions.
- `tests/test-llama-context.cpp` needs a model and state dumps; it cannot
  observe pool selection without loading a model.
- `tests/test-thread-safety.cpp` needs a model and GPU and is an end-to-end
  stress test, not a predicate regression.
- No CMake target was added; the test reuses the existing `test-batch-alloc`
  registration. Windows shared builds do not register that target, so a
  static build was used.

## 5. Observable interface and limits

Production call site:

```cpp
const auto status = graph_compute(res->get_gf(), ubatch.needs_batch_threads());
```

(`src/llama-context.cpp`)

The test calls the same `llama_ubatch::needs_batch_threads()` and constructs
ubatches with the production splitters; it does not duplicate the predicate.
No public API or production logging was added. The test verifies the
predicate's value for real ubatches; the call site itself is verified by
source review. `graph_compute` is private, so a model-free test cannot assert
the threadpool object directly.

## 6. Pre-fix evidence

From the P6-A diagnostic build (P5 worktree, commit `8326f614d`,
`LLAMA_POOL_DIAG=1`), using layouts reachable through the public
`llama_batch` API:

```text
LLAMA_POOL_DIAG n_tokens=4 n_seqs_unq=2 n_seq_tokens=1 n_seqs=4 orig_batched=1 opt_batched=1 threads=8 threads_batch=16
PROBE_CALL shared_prefix n_tokens=4 rc=0
LLAMA_POOL_DIAG n_tokens=2 n_seqs_unq=2 n_seq_tokens=1 n_seqs=2 orig_batched=1 opt_batched=0 threads=8 threads_batch=16
PROBE_CALL shared_token_plus_one n_tokens=2 rc=0
```

- `orig_batched` is the upstream predicate `n_tokens > 1`. On the second
  layout, `n_tokens = 2` makes it true (batch pool), which is correct here
  but for the wrong reason; on a pure two-sequence decode it is also true,
  which is the defect.
- `opt_batched` is the earlier candidate `n_tokens > n_seqs_unq`. It is
  false on the second layout even though sequence 0 owns two tokens, so that
  candidate has a false negative.
- The new predicate evaluates `3 > 2` as true for that layout; the native
  test asserts this.

The diagnostic build predates the patch and is only evidence about the old
predicates. The new test cannot compile on the unpatched base because the
field and helper do not exist; therefore "fails before the patch" is shown
by the independent diagnostic behavior, not by a red test run.

## 7. Construction-point completeness

Audit table: `results/p6/upstream_patch/ubatch_construction_audit.csv`.

- Production compute-path ubatches are completed by `ubatch_add`, with the
  field equal to `sum(udata->n_seq_id[i])`.
- `llama_ubatch ubatch;` declarations in
  `llama-kv-cache-dsv4.cpp`, `llama-memory-hybrid-idx.cpp`,
  `llama-memory-hybrid-iswa.cpp`, `llama-memory-hybrid.cpp`, and
  `llama-memory-recurrent.cpp` are overwritten by `ubatch = balloc.split_*()`.
- `ubatch_reserve` and the DSV4 raw ubatch use `n_tokens`; each row has one
  sequence id, so the total is exact.
- `tests/test-kv-cache.cpp` uses `{}` value initialization, which zeroes the
  new field; that fixture does not enter the compute path.

## 8. CPU and CUDA functional smoke

A separate CUDA build `build-pr-cuda` (`GGML_CUDA=ON`,
`CMAKE_CUDA_ARCHITECTURES=89`, Release) built `llama-batched-bench` with
Qwen3-1.7B Q4_K_M, `-npl 4 -npp 32 -ntg 8 -t 8 -tb 16`. Build log:
`results/p6/upstream_patch/build-cuda-batched-bench.log`.

| Backend | Command | Output | Result |
|---|---|---|---|
| CPU | `-ngl 0 -v` | `t_pp=0.569s, t_tg=0.797s, n_kv=160` | rc=0, all sequences completed |
| CUDA | `-ngl 99 -v` | `using device CUDA0 (NVIDIA GeForce RTX 4060 Laptop GPU)`, `layer 0..27 assigned to device CUDA0`, `t_pp=0.046s, t_tg=0.073s` | rc=0, all sequences completed |

Logs:

- `results/p6/upstream_patch/cuda-build-cpu-ngl0-batched-bench.log`
- `results/p6/upstream_patch/cuda-build-gpu-ngl99-batched-bench.log`

This smoke only verifies compilation and completion, not performance. The
`-ngl 0` run uses the CUDA build and may still offload some operators, so it
is not a pure CPU performance measurement. The first CUDA build invocation
was stopped by a default background time limit; the incremental continuation
completed with rc=0, and both log sections are retained.
