# fix: select the decode threadpool for multi-sequence decode

## Problem

When several sequences each contribute exactly one decode token to the same
ubatch, the ubatch has more than one row but no sequence has more than one
token. The current check in `llama_context::process_ubatch` uses the number
of rows as a proxy for "this is prompt processing":

```cpp
const auto status = graph_compute(res->get_gf(), ubatch.n_tokens > 1);
```

For two or more sequences decoding in parallel, `n_tokens > 1` is true even
though every sequence contributes a single token. The ubatch is therefore
sent to the batch threadpool instead of the decode threadpool. On a CPU
backend configured with different `-t` and `-tb` values, this bypasses the
thread configuration intended for generation and adds synchronization work
that the decode path does not need.

The check also has the opposite failure mode with shared tokens: a row can
be associated with more than one sequence (`n_seq_id[i] > 1`). A ubatch such
as `{0,1}` followed by `{0}` has `n_tokens == n_seqs_unq == 2`, yet sequence
0 owns two tokens and should use the batch threadpool. A predicate based
only on row counts cannot express "some sequence has more than one token".

## Current behavior

`llama_ubatch` exposes `n_tokens`, `n_seq_tokens`, `n_seqs`, and
`n_seqs_unq`, but not the total number of sequence-token associations.
`process_ubatch` decides between the decode and batch threadpools using
`n_tokens > 1`.

For two sequences with one token each, `n_tokens = 2`, so the current
condition is true and the batch pool is selected. The same happens for four
sequences: `n_tokens = 4`. This follows directly from the condition; it was
also observed in diagnostic routing logs from the earlier experiment.

A diagnostic build on revision `51b2562cd0db941d14dd58b39ccdd84c3ecd1086`
(CPU, `n_threads=8`, `n_threads_batch=16`, `kv_unified=true`) showed the
shared-token limitation of a row-count predicate. The layout
`{0,1}` followed by `{0}` has sequence 0 in two rows:

```text
LLAMA_POOL_DIAG n_tokens=2 n_seqs_unq=2 n_seq_tokens=1 n_seqs=2 orig_batched=1 opt_batched=0
PROBE_CALL shared_token_plus_one n_tokens=2 rc=0
```

The original condition happens to select the batch pool here for the wrong
reason; the earlier candidate `n_tokens > n_seqs_unq` returns false and is a
false negative. Both layouts are reachable through the public `llama_batch`
API.

## Proposed change

Add one derived field and one helper to `llama_ubatch`:

```cpp
uint32_t n_seq_tokens_total; // sum of n_seq_id over rows

bool needs_batch_threads() const {
    return n_seq_tokens_total > n_seqs_unq;
}
```

and use it at the call site:

```cpp
const auto status = graph_compute(res->get_gf(), ubatch.needs_batch_threads());
```

`n_seq_tokens_total` is the sum of `n_seq_id[i]` over all rows. Let `m_s` be
the number of rows that contain sequence `s`. Then
`n_seq_tokens_total = sum_s m_s` and
`n_seqs_unq = |{s : m_s >= 1}|`. The inequality holds exactly when some
`m_s > 1`, i.e. when at least one sequence owns more than one token in this
ubatch. That is the condition the batch threadpool is for.

The patch touches five files:

- `src/llama-batch.h`: field and helper.
- `src/llama-batch.cpp`: compute the sum in `ubatch_add` while it already
  iterates over `n_seq_id`; fill the field in the debug initialization,
  `ubatch_reserve`, and the production split path.
- `src/llama-context.cpp`: use the helper.
- `src/llama-kv-cache-dsv4.cpp`: fill the field for the synthetic raw-write
  ubatch (one sequence id per row, so the total equals `n_tokens`).
- `tests/test-batch-alloc.cpp`: new `batch_threads_predicate` test.

No public API is added; the helper is in the internal `llama_ubatch` struct.
No model math, tokenization, sampling, KV layout, or quantization code is
changed. The new field is derived metadata only.

## Correctness

The following cases are covered by the native test, which constructs
ubatches through the production splitters (`split_simple`, `split_equal`)
and calls the production helper:

- Single-sequence, single-token decode: decode pool.
- Single-sequence, multi-token prompt processing: batch pool.
- Two and four sequences, one token each: decode pool.
- Multiple sequences, multiple tokens each: batch pool.
- Mixed prompt/decode split by `split_equal`: a one-token-per-sequence
  remainder uses the decode pool; the remaining multi-token block uses the
  batch pool.
- Shared sequence layouts (`{0,1}` rows and `{0,1}` plus `{0}`): batch pool,
  because at least one sequence owns multiple tokens.
- `ubatch_reserve`: total equals `n_tokens` when each row has one sequence
  id.

Default thread configuration: when `n_threads == n_threads_batch` and only
one threadpool is attached, both `graph_compute` branches use the same
thread count and the same pool, so the change has no observable effect.
This case is covered by code-path analysis and by functional smoke runs with
equal thread counts, not by a unit assertion. No performance claim is made
for it.

Shared-sequence behavior is verified at the predicate and unit-test level,
including a baseline diagnostic build that proves the layout reaches
`process_ubatch` via the public API. It was not benchmarked end-to-end with
a model, and this PR does not claim a speedup for that layout.

## Reproduction

Build the static test target and run the native test:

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

Server-level reproduction of the multi-sequence decode workload is in
[`MINIMAL_REPRODUCTION.md`](MINIMAL_REPRODUCTION.md). The measured setup
used Qwen3-1.7B Q4_K_M, context 512 (performance windows) or 16384 (server),
`-b 2048 -ub 512`, `-np 4`, `-t 8 -tb 16`, 512 prompt tokens and 128
generated tokens per request. Exact numbers and limitations are in
[`PERFORMANCE_RESULTS.md`](PERFORMANCE_RESULTS.md).

## Performance

On a fixed revision (one-line predicate plus comment, no other
changes), CPU, 4 concurrent sequences, 512 prompt tokens, 128 generated
tokens, 10 paired windows:

- throughput ratio (patched/original): **1.042**, 95% bootstrap CI
  [1.012, 1.074], 10/10 positive pairs;
- TPOT ratio: **0.928** (about −7.2%), 10/10;
- end-to-end ratio: **0.960** (about −4.0%), 10/10.

On the newer revision this patch is based on (`51b2562cd`), a separate
3-pair CPU np4 run gave a median throughput ratio of **1.0120**, CI
[0.9763, 1.0435], with 2 positive and 1 negative pair. That is neutral, not
a reproduction of the 4.2% figure. The newer-upstream result is the relevant
one for this PR.

The +27.9% exploratory result from an earlier single-batch experiment is
**not** used as evidence here; it came from a different, less controlled
protocol.

## Limitations

- Benefit depends on the workload and on `-t`/`-tb` being different. With
  equal thread counts the pools are equivalent.
- Some quantization conditions were negative in the project experiments
  (Q5_K_M −4.7%, Q3_K_M −7.4% on CPU np4); the change is not a universal
  speedup.
- No clear CUDA improvement was established; all 12 CUDA conditions had
  confidence intervals crossing 1.
- All measurements came from one shared Windows machine; background load
  and GPU clock ramp limit precision.
- The thread-configuration ablation was inconclusive for the t16/tb8
  condition, so the effect cannot be separated from configuration in every
  case.
- Shared-sequence handling is covered by unit tests and API-level routing
  evidence, not by an end-to-end model benchmark.

## Tests

```text
cmake --build build-pr --config Release --target test-batch-alloc
./build-pr/bin/Release/test-batch-alloc.exe
```

Result: 63 tests, 456 assertions, 0 failures, 0 exceptions, 0 skipped.
The new `batch_threads_predicate` case contributes 42 assertions. Baseline
before the patch: 62 tests, 412 assertions, 0 failures.

A CUDA build of `llama-batched-bench` also completed a 4-sequence decode
with `-ngl 99` and with `-ngl 0` (functional smoke only, not performance).

## Related issues

No exact upstream issue or fix for this predicate was found. A real but
different open PR exists: [#34084](https://github.com/ggml-org/llama.cpp/pull/34084)
changes `common_threadpools::init` when decode and batch differ only in
thread count; it does not change the `process_ubatch` predicate. No issue or
PR is linked as fixing this change because none was created or confirmed.
If upstream requires a reproducible issue for a bug-fix PR, it must be
created and linked before submission, with the user's authorization.
