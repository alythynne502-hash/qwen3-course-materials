# P6-B Upstream Source Comparison

Checked 2026-12-11. Upstream: `ggml-org/llama.cpp`, default branch `master`.

Latest master SHA reported by the GitHub repository page:
`d3178706c44cca43ac5f4c37b60715f9aa254938`.

`git ls-remote` against `upstream` failed on this host
(`fatal: expected flush after ref listing`, exit code 124), and an SSH fetch
failed with `Permission denied (publickey)`. The latest-master facts below
therefore come from the GitHub web page and the raw files served for that SHA,
not from a local fetch. Remote configuration was not changed.

## 1. Four versions compared

| Version | Commit | Threadpool predicate | New field/helper |
|---|---|---|---|
| Upstream baseline used in P4/P5 | `9a278b02b83d476d7c9758c8c91e32392f896e66` | `ubatch.n_tokens > 1` | none |
| P5 local fix | `8326f614d1b0c48e64872dface44e1c115128d3a` | `ubatch.n_tokens > ubatch.n_seqs_unq` | none |
| Latest upstream master | `d3178706c44cca43ac5f4c37b60715f9aa254938` | `ubatch.n_tokens > 1` at raw line 1898 | none |
| Local P6 PR branch | `51b2562cd` + working-tree diff | `ubatch.needs_batch_threads()` at line 1878 | `n_seq_tokens_total`, `needs_batch_threads()` |

The logical range covered by the three predicates:

- `n_tokens > 1`: true for pure multi-sequence decode (`n_tokens = N`,
  `n_seqs_unq = N`), so it over-routes decode to the batch pool.
- `n_tokens > n_seqs_unq`: false for pure decode (correct), but also false for
  a shared-token ubatch with `n_tokens <= n_seqs_unq` where one sequence still
  owns more than one token (under-routes).
- `n_seq_tokens_total > n_seqs_unq`: true exactly when at least one sequence
  has more than one token, because every unique sequence contributes at least
  one token to the sum.

## 2. Latest upstream master still has the original predicate

Observed in raw `src/llama-context.cpp` at
`d3178706c44cca43ac5f4c37b60715f9aa254938`, line 1898:

```cpp
const auto status = graph_compute(res->get_gf(), ubatch.n_tokens > 1);
```

Observed in raw `src/llama-batch.h` at the same SHA:

- no `needs_batch_threads()` helper;
- no `n_seq_tokens_total` field;
- `n_tokens`, `n_seq_tokens`, `n_seqs`, `n_seqs_unq`, `n_seq_id`, `seq_id`
  still exist.

Consequence: the shared-token under-routing found in P6-A is still present in
latest master, and the proposed predicate is still applicable. The local
branch is based on `51b2562cd`, which is older than `d3178706`, so it must be
rebased before any submission.

## 3. Local patch surface

`git diff --stat` in the PR worktree (`51b2562cd` plus working-tree changes):

```text
 src/llama-batch.cpp         |  11 +++++
 src/llama-batch.h           |  16 +++++--
 src/llama-context.cpp       |   2 +-
 src/llama-kv-cache-dsv4.cpp |   1 +
 tests/test-batch-alloc.cpp  | 112 ++++++++++++++++++++++++++++++++++++++++++++
 5 files changed, 136 insertions(+), 6 deletions(-)
```

Local details:

- `src/llama-batch.h:38-40` defines the helper:
  `return n_seq_tokens_total > n_seqs_unq;`
- `src/llama-batch.h:50` declares
  `uint32_t n_seq_tokens_total;` with a one-line comment.
- `src/llama-batch.cpp:1028` and `:1062` accumulate
  `n_seq_id[i]` in `ubatch_add`; `:1103` writes the field in the
  `llama_ubatch` initializer; `:390-401` sums the field in the debug
  initializer; `:629` sets it to `n_tokens` in `ubatch_reserve`.
- `src/llama-kv-cache-dsv4.cpp:159` sets it to `n_tokens`.
- `tests/test-batch-alloc.cpp` adds `batch_threads_predicate` (42 assertions)
  and extends `ubatch_reserve`; the test calls the production
  `llama_ubatch::needs_batch_threads()` directly.

## 4. Initializer caveat

`ubatch_reserve` and the DSV4 cache path set `n_seq_tokens_total = n_tokens`.
That is exact when every row belongs to exactly one sequence, which is the
shape those paths construct. If a future call site attaches shared tokens to
those ubatches without updating the field, the predicate would under-route
again. This is a residual risk to raise during review; it does not affect the
public `llama_batch` / `llama_decode` path covered by the P6-A probe, where the
field is accumulated from `n_seq_id`.

## 5. Conclusion

- Upstream has not fixed the multi-sequence decode routing as of
  `d3178706`.
- The P5 predicate is not sufficient for shared-token ubatches.
- The total-incidence predicate is the minimal exact condition and remains
  applicable to latest master.
- Any upstream action is out of scope for P6: no issue, comment, push or PR
  was created.
