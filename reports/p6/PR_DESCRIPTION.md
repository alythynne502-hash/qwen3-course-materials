# fix: select the decode threadpool for multi-sequence decode

## Summary

This change fixes the threadpool selection in `llama_context::process_ubatch`
for ubatches that contain more than one sequence but only one token per
sequence. Such a ubatch is a pure multi-sequence decode, not prompt
processing, and should use the decode threadpool.

The current predicate uses `ubatch.n_tokens > 1`. `n_tokens` is the number of
rows in the ubatch, so two or more sequences decoding in parallel make the
condition true even when no sequence owns more than one token. The patch adds
a derived sequence-token association count and tests whether some sequence
actually owns more than one token.

## Problem

The current call site is:

```cpp
const auto status = graph_compute(res->get_gf(), ubatch.n_tokens > 1);
```

Two failure modes follow from using a row count:

1. **Pure multi-sequence decode is sent to the batch pool.** Two sequences
   with one decode token each produce two rows. `n_tokens > 1` is true, so the
   batch threadpool is selected even though every sequence contributes exactly
   one token. On a CPU build with different `-t` and `-tb` values, this
   bypasses the thread configuration intended for generation.
2. **Shared sequence ids make the opposite case ambiguous.** A row can be
   associated with more than one sequence (`n_seq_id[i] > 1`). For rows
   `{0,1}` followed by `{0}`, `n_tokens == n_seqs_unq == 2`, but sequence 0
   owns two tokens and the batch pool is appropriate. A predicate based only
   on row counts cannot express "some sequence owns more than one token".

The earlier course candidate `n_tokens > n_seqs_unq` fixes the first case but
has a false negative for the second: it returns false for the shared-row
example above. The patch addresses both cases without changing how ubatches
are split.

Both layouts are reachable through the public `llama_batch` API. The
shared-row layout was also observed in a diagnostic build on revision
`51b2562cd` (CPU, `n_threads=8`, `n_threads_batch=16`, `kv_unified=true`):

```text
LLAMA_POOL_DIAG n_tokens=2 n_seqs_unq=2 n_seq_tokens=1 n_seqs=2 orig_batched=1 opt_batched=0
```

The diagnostic is routing evidence only; it is not part of the submitted
patch.

## Implementation

Add one derived field and one helper to `llama_ubatch`:

```cpp
uint32_t n_seq_tokens_total; // sum of n_seq_id over rows

bool needs_batch_threads() const {
    return n_seq_tokens_total > n_seqs_unq;
}
```

Use the helper at the existing call site:

```cpp
const auto status = graph_compute(res->get_gf(), ubatch.needs_batch_threads());
```

Let `m_s` be the number of rows that contain sequence `s`. Then:

```text
n_seq_tokens_total = sum_s m_s
n_seqs_unq         = |{s : m_s >= 1}|
```

The inequality `n_seq_tokens_total > n_seqs_unq` holds exactly when some
`m_s > 1`, i.e. when at least one sequence owns more than one token in this
ubatch. That is the condition the batch threadpool is for.

The patch touches five files:

- `src/llama-batch.h`: field and helper.
- `src/llama-batch.cpp`: accumulate the sum in `ubatch_add` inside the
  existing row loop; fill the field in the debug ubatch, `ubatch_reserve`,
  and the production split path.
- `src/llama-context.cpp`: call the helper.
- `src/llama-kv-cache-dsv4.cpp`: fill the field for the synthetic raw-write
  ubatch. Each synthetic row has one sequence id, so the total equals
  `n_tokens`.
- `tests/test-batch-alloc.cpp`: add `batch_threads_predicate`.

No public API is added. The helper is in the internal `llama_ubatch` struct.
No model math, tokenization, sampling, KV layout, or quantization code is
changed. The new field is derived metadata only.

## Testing

The new native test uses the production splitters (`split_simple`,
`split_equal`) and calls the production helper rather than duplicating the
boolean expression. It covers:

| Case | Expected pool |
|---|---|
| Single sequence, single token | decode |
| Single sequence, three tokens | batch |
| Two sequences, one token each | decode |
| Four sequences, one token each | decode |
| Multiple sequences, multiple tokens each | batch |
| Mixed prompt/decode split by `split_equal` | one-token remainder: decode; multi-token block: batch |
| Rows shared by `{0,1}` | batch |
| Shared row `{0,1}` plus `{0}` | batch |
| `ubatch_reserve` | total equals `n_tokens` when each row has one sequence id |

Observed result on the patched static CPU build:

```text
tests      : 63
assertions : 456
failures   : 0
exceptions : 0
skipped    : 0
```

The unmodified base reports 62 tests / 412 assertions / 0 failures. The new
`batch_threads_predicate` case contributes 42 runtime assertions. A CUDA
build of `llama-batched-bench` also completed a four-sequence decode with
`-ngl 99` and with `-ngl 0`; this is a functional smoke test, not a
performance result.

When `n_threads == n_threads_batch` and only one threadpool is attached, both
`graph_compute` branches use the same thread count and the same pool object.
That configuration is covered by code-path analysis and equal-thread
functional smoke runs, not by a model-free unit assertion.

## Performance

All numbers below are from the project's recorded measurements. They are not
a claim of universal improvement.

### Course experiment on a fixed revision

One-line predicate variant, CPU, four concurrent sequences, 512 prompt tokens,
128 generated tokens, 10 paired windows:

| Metric | Ratio (patched/original) | 95% CI | Direction |
|---|---:|---|---|
| Throughput | **1.042** | [1.012, 1.074] | 10/10 positive |
| TPOT | **0.928** | — | 10/10 lower |
| End-to-end | **0.960** | — | 10/10 lower |

This is the P5 course result. It is tied to that revision, workload, CPU, and
thread configuration. It is **not** a claim about the latest upstream.

### Independent P6 reproduction on the newer base

Separate worktrees and builds on `51b2562cd`, CPU, `-t 8 -tb 16`, prompt 512,
generated 128, three paired windows:

- Throughput ratio: **1.0120**, 95% CI **[0.9763, 1.0435]**;
- 2 positive pairs, 1 negative pair.

This is neutral. It does not reproduce the +4.2% result; the confidence
interval crosses 1.

### Single request and CUDA

- CPU single request: ratios 0.992/0.993; confidence intervals cross 1. No
  single-request improvement is claimed.
- CUDA: all 12 condition confidence intervals crossed 1 (point estimates
  0.999–1.062). No CUDA improvement is claimed; only no clear regression was
  observed.
- H2 (t16/tb8) is unresolved; the ablation was inconclusive.

## Limitations

- Benefit depends on the workload and on `-t` and `-tb` being different. With
  equal thread counts the two pools are equivalent.
- Low-bit weight quantization produced negative results in the course
  experiments (Q5_K_M −4.7%, Q3_K_M −7.4% in the CPU np4 condition). The
  change is not a universal speedup.
- No clear CUDA benefit was established.
- The measured machine is a single shared Windows laptop; background load and
  GPU clock ramp limit precision.
- Shared-sequence handling is verified at the predicate/unit-test level and
  with API routing evidence, not with an end-to-end model benchmark.
- H2 remains undecided and is not presented as a confirmed mechanism.

## Reproduction

Build and run the native test:

```sh
cmake -S . -B build-pr -G "Visual Studio 18 2026" -A x64 \
  -DBUILD_SHARED_LIBS=OFF -DGGML_CUDA=OFF -DLLAMA_BUILD_TESTS=ON \
  -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_SERVER=OFF
cmake --build build-pr --config Release --target test-batch-alloc
./build-pr/bin/Release/test-batch-alloc.exe
```

Expected summary:

```text
tests      : 63
assertions : 456
failures   : 0
exceptions : 0
skipped    : 0
```

A server-level reproduction used Qwen3-1.7B Q4_K_M, context 512 for
performance windows (16384 for the server), `-b 2048 -ub 512`, `-np 4`,
`-t 8 -tb 16`, 512 prompt tokens and 128 generated tokens per request. Model
weights are not included in this PR or in the course repository. Exact
commands and limitations are in `PR_REPRODUCTION.md` and
`PR_PERFORMANCE_SUMMARY.md`.

## Related work

At the time of preparation (2026-12-11), a search of the upstream tracker did
not find an issue or PR that fixes this exact predicate. A real but different
open PR exists:

- [#34084](https://github.com/ggml-org/llama.cpp/pull/34084) — `common: share
  thread pool when decode and batch differ only in size`. That PR changes
  `common_threadpools::init`; it does not change the `process_ubatch`
  predicate.

No issue is linked here. No upstream issue, review, approval, or merge is
claimed. If upstream requires a reproducible issue for a bug-fix PR, it must
be created and linked before submission, with the user's authorization.
