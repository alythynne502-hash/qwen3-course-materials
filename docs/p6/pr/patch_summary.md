# Patch summary: threadpool selection for multi-sequence decode

## Goal

Fix the threadpool choice in `llama_context::process_ubatch` with a minimal,
reviewable patch. A ubatch containing one decode token per sequence, with
multiple sequences, must use the decode threadpool. A ubatch in which any
sequence owns more than one token must use the batch threadpool, including
shared-token layouts.

## Base and local artifacts

| Item | Value |
|---|---|
| Upstream repository | `ggml-org/llama.cpp` |
| Contribution branch | `fix/multi-sequence-decode-threadpool` |
| Base commit | `51b2562cd0db941d14dd58b39ccdd84c3ecd1086` |
| Local commit | `8f85082d29315553268693c570473cdf52484570` |
| Change size | 5 files, 136 insertions, 6 deletions |
| Remote state | No push, no fork, no PR |

The local `upstream/master` tracking ref stays at the base. The latest master
observed via the GitHub web UI was
`d3178706c44cca43ac5f4c37b60715f9aa254938`; it still contains
`ubatch.n_tokens > 1` in `src/llama-context.cpp` and has no
`n_seq_tokens_total` field. The patch semantics still apply, but a rebase and
rebuild are required before submission.

## Semantics

- `n_tokens`: number of rows in the ubatch.
- `n_seqs`: number of sequence sets.
- `n_seqs_unq`: number of distinct sequence ids.
- `n_seq_id[i]`: number of sequence ids attached to row `i` (greater than 1
  for shared tokens).

New field:

```cpp
uint32_t n_seq_tokens_total; // sum of n_seq_id over rows
```

New helper:

```cpp
bool needs_batch_threads() const {
    return n_seq_tokens_total > n_seqs_unq;
}
```

For each sequence `s`, let `m_s` be the number of rows containing `s`.
`n_seq_tokens_total = sum_s m_s` and `n_seqs_unq = |{s : m_s >= 1}|`.
The inequality holds exactly when some `m_s > 1`, i.e. at least one sequence
owns more than one token. This matches the purpose of the batch threadpool.

Comparison of the three predicates:

| Predicate | Counterexample |
|---|---|
| `n_tokens > 1` (upstream) | Two sequences, one token each: `n_tokens = 2`, misrouted to batch |
| `n_tokens > n_seqs_unq` (earlier candidate) | Shared row `{0,1}` plus row `{0}`: `n_tokens = 2`, `n_seqs_unq = 2`, but sequence 0 has two tokens; misrouted to decode |
| `n_seq_tokens_total > n_seqs_unq` (this patch) | None; exactly equivalent to "some sequence has more than one token" |

## File changes

| File | Change | Reason |
|---|---|---|
| `src/llama-batch.h` | Add `n_seq_tokens_total` and `needs_batch_threads()` | Single source of truth for production call site and test |
| `src/llama-batch.cpp` | Fill the field in the debug initialization, `ubatch_reserve`, and `ubatch_add` | `ubatch_add` computes the true sum while already iterating `n_seq_id`; other constructors need consistent values |
| `src/llama-context.cpp` | Replace `ubatch.n_tokens > 1` with `ubatch.needs_batch_threads()` | The actual selection point |
| `src/llama-kv-cache-dsv4.cpp` | Set `n_seq_tokens_total = n_tokens` for the raw-write ubatch | That ubatch has one sequence id per row and does not enter compute, but the field should be initialized |
| `tests/test-batch-alloc.cpp` | Add `batch_threads_predicate` (42 assertions) | Covers the required cases through the production splitter and helper |

The alignment of five adjacent comments in `src/llama-batch.h` changed only
because the new field name is longer; no unrelated code was reformatted.

## Construction-point audit

See `results/p6/upstream_patch/ubatch_construction_audit.csv`.

- All production compute-path ubatches are created by
  `llama_batch_allocr::ubatch_add`, which sets the field to
  `sum(udata->n_seq_id[i])`.
- `llama_ubatch ubatch;` declarations followed by
  `ubatch = balloc.split_*()` are overwritten by the returned value.
- `ubatch_reserve` and the DSV4 raw ubatch use `n_tokens`; each row has one
  sequence id, so the value is exact.
- The `{}` initialization in `tests/test-kv-cache.cpp` zero-initializes the
  new field; that fixture does not enter the compute path.

## Compatibility

- No public API is added; the helper is in the internal `llama-batch.h`.
- Existing meanings of `n_tokens`, `n_seqs`, and `n_seqs_unq` are unchanged.
- No change to splitting, positions, KV allocation, attention, sampling, or
  quantization.
- When `n_threads == n_threads_batch` and one threadpool is attached,
  `graph_compute` receives the same thread count and pool on both branches,
  so the change has no observable effect for that configuration.

## Not included

Project results, reports, model weights, logs, Windows build outputs, virtual
environments, and personal configuration are not in the contribution branch.
The patch adds no debug output to the production path.
