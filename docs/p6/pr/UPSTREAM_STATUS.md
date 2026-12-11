# Upstream status

```text
Upstream repository: ggml-org/llama.cpp (https://github.com/ggml-org/llama.cpp)
Target branch:       master
Upstream revision:   base 51b2562cd0db941d14dd58b39ccdd84c3ecd1086
                     latest observed d3178706c44cca43ac5f4c37b60715f9aa254938
                     (web observation only, not fetched)
Contribution branch: fix/multi-sequence-decode-threadpool
Local commit:        8f85082d29315553268693c570473cdf52484570
Fork URL:            ssh://git@ssh.github.com:443/alythynne502-hash/llama.cpp.git
                     (configured remote only; not verified, not pushed)
PR URL:              none
PR state:            not opened
Review state:        none
Merge state:         none
```

## Notes

- The local contribution branch is based on `51b2562cd`, not on the latest
  observed master. Before any submission it must be rebased onto the current
  upstream master and retested. The observed latest master still contains
  `ubatch.n_tokens > 1` and no `n_seq_tokens_total` field, but this was a web
  inspection, not a local build.
- No remote fork was created or verified. The URL above is only the
  configured SSH remote in the local clone; it must not be treated as a
  published fork.
- No upstream issue was created. Upstream rules require a reproducible issue
  for bug-fix PRs; the project was not authorized to create one.
- A related but different open PR exists:
  [#34084](https://github.com/ggml-org/llama.cpp/pull/34084). It changes
  `common_threadpools::init` when decode and batch differ only in thread
  count; it does not change the `process_ubatch` predicate.
- No PR, review, approval, or merge exists. No bonus item is claimed.
- Local commit `8f85082d2` contains 5 files, +136/−6; it has not been pushed
  to any remote.
- Status date: 2026-12-11.
