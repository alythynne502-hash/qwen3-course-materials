# Review Q&A

Prepared answers to likely questions for the upstream review. All claims are
backed by the project's source audit, native tests, or recorded measurements.
No upstream review has taken place; this is preparation, not a record of one.

## 1. Why is `n_tokens > 1` wrong?

`n_tokens` is the number of rows in the ubatch, not the number of tokens
owned by any one sequence. Two sequences decoding in parallel contribute one
row each, so `n_tokens == 2` while neither sequence has more than one token.
The batch threadpool exists for parallel work inside a sequence's prompt
tokens; the decode pool exists for generation. A row-count test cannot
distinguish those cases.

## 2. Why not use `n_tokens > n_seqs_unq`?

That candidate fixes pure multi-sequence decode but fails when a row is
associated with multiple sequences. Rows `{0,1}` followed by `{0}` have
`n_tokens == n_seqs_unq == 2`, yet sequence 0 owns two tokens and the batch
pool is appropriate. The patch tests sequence-token associations instead of
row counts.

## 3. What exactly does `n_seq_tokens_total` count?

It is `sum_i n_seq_id[i]` over all rows, i.e. the number of sequence-token
associations in the ubatch. Let `m_s` be the number of rows containing
sequence `s`. Then:

```text
n_seq_tokens_total = sum_s m_s
n_seqs_unq         = |{s : m_s >= 1}|
```

`n_seq_tokens_total > n_seqs_unq` holds exactly when some `m_s > 1`, which
means at least one sequence owns more than one token. This includes shared
rows.

## 4. Is the field accumulated more than once?

No. The production splitters (`split_simple`, `split_equal`, `split_seq`) all
delegate to `ubatch_add`. The field is accumulated there once per row, inside
the existing loop that already visits `n_seq_id`. `ubatch_reserve`, the
debug ubatch, and the DSV4 raw-write ubatch initialize the field directly;
each of those paths has one sequence id per row, so `n_tokens` is exact.
Default-construct-then-assign sites in the memory/KV code overwrite the whole
ubatch through the splitters.

## 5. Does this change model mathematics?

No. The new field is derived metadata. The only behavioral change is the
boolean passed to `graph_compute`, which selects the thread pool used to
execute the graph. No tensor values, graph topology, positions, attention
masks, KV layout, sampling, tokenizer, or quantization code is changed.

Thread scheduling can in principle affect floating-point reduction order.
The project checked greedy outputs: single-request outputs were token-identical
in 28/28 comparisons, concurrent outputs were identical in 20/20 request
pairs, PPL matched to four decimals on CPU and CUDA, and logprob differences
were at the 1e-5–1e-3 level with occasional 0.034 maximum. No claim of
bitwise-identical logits is made.

## 6. How are mixed prompt/decode ubatches handled?

The predicate is evaluated per ubatch, so each block is routed independently.
The native test constructs a mixed case through `split_equal`: a one-token
remainder uses the decode pool, and the multi-token block uses the batch
pool. The patch does not alter how the batch is split; it only classifies the
resulting ubatches.

## 7. Why is the CUDA benefit not obvious?

With `-ngl 99`, the main matrix work runs on the GPU; the CPU threadpool
mostly prepares and schedules work. Changing which CPU pool handles a small
decode ubatch therefore has little effect. Across 12 CUDA conditions the
confidence intervals all crossed 1 (point estimates 0.999–1.062). The CUDA
smoke run only confirms that the patch compiles and completes four-sequence
decode with `-ngl 99` and `-ngl 0`.

## 8. Why do quantization formats differ?

The measured CPU np4 generalization showed Q8_0 neutral (0.980), Q5_K_M
−4.7%, and Q3_K_M −7.4%. A plausible explanation is that lower-bit weights
make decode more memory-bound, so reduced thread coordination matters less
and scheduling/contention can dominate. This is a hypothesis; no kernel-level
profiler was available. The negative results are reported rather than omitted.

## 9. Does the patch add hot-path overhead?

The helper is a single comparison of two `uint32_t` fields. The total is
accumulated in `ubatch_add` inside an existing loop over rows and sequence
ids, so the production path adds one integer addition per row.
`ubatch_reserve` and the DSV4 raw-write ubatch set the field in O(1). The
debug-only initialization adds a loop only when debug logging is enabled.
There is no allocation, no new public API, no locking, and no logging in the
production path.

## 10. Are there native regression tests?

Yes. `tests/test-batch-alloc.cpp` adds `batch_threads_predicate` with 42
runtime assertions. It uses the production splitters and calls the production
helper, not a copy of the boolean expression. Cases cover single-token
decode, single-sequence multi-token prompt, 2/4-sequence decode,
multi-sequence multi-token, mixed prompt/decode, two shared-token layouts,
and `ubatch_reserve`.

Result: 63 tests, 456 assertions, 0 failures, 0 exceptions, 0 skipped.
Baseline: 62 tests, 412 assertions, 0 failures.

`n_threads == n_threads_batch` cannot be observed in a model-free unit test
because both branches use the same thread count and, with one attached pool,
the same pool object. It is covered by code-path analysis and equal-thread
functional smoke runs, not by an assertion.

## 11. Are there performance regressions?

The formal fixed-revision course results include:

- CPU 512 np4: +4.2% throughput, TPOT −7.2%, E2E −4.0%, 10/10 pairs.
- CPU 512 np2: +5.7%, 5/5.
- CPU single request: 0.992/0.993, CI crossing 1.
- CUDA: all CIs crossing 1.
- Q5_K_M −4.7%, Q3_K_M −7.4% (0/5 each).
- 0.6B CPU np4: +12.3% point estimate, CI [0.978, 1.284], not significant.
- H2 t16/tb8 np4: 0.972 [0.791, 1.132], inconclusive.

On the newer base, CPU np4 was neutral: 1.0120 [0.9763, 1.0435], 2 positive /
1 negative. The single np1 pair (0.9724) is noise because both versions
select the same pool. Users with equal `-t`/`-tb`, GPU-only runs, or low-bit
quantization may see no benefit or a regression.

## 12. Is there a configuration-only alternative?

For users who control the command line, setting `-t` equal to `-tb` removes
the distinction between the two pools, but that also gives up separate
prompt/decode thread tuning. Setting `-tb` lower is not equivalent: the
defect is semantic, not a numeric tuning choice, and a single configuration
cannot express "use decode threads for a one-token-per-sequence ubatch but
batch threads for prompt tokens" across mixed traffic. The source predicate
is the direct fix. Library users who submit custom `llama_batch` layouts have
no command-line workaround.

## 13. Is there an upstream Issue?

No exact issue was found. A real but different open PR exists:
[#34084](https://github.com/ggml-org/llama.cpp/pull/34084), which changes
`common_threadpools::init` when decode and batch differ only in thread count.
It does not change the `process_ubatch` predicate. No issue or PR is linked
as fixing this change. If upstream requires an issue for a bug-fix PR, it
must be created and linked before submission, with the user's authorization.

## 14. What is the upstream status?

Patch prepared locally, no push, no PR, no review, no merge. The contribution
branch is based on `51b2562cd`; before submission it must be rebased onto the
current upstream master and retested, because rebasing changes the commit SHA.
The local commit is `8f85082d2`. No upstream approval is claimed.
