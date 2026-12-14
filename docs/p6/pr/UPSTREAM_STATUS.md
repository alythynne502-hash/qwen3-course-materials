# Upstream status

```text
Upstream repository: ggml-org/llama.cpp (https://github.com/ggml-org/llama.cpp)
Target branch:       master
Upstream revision:   base 51b2562cd0db941d14dd58b39ccdd84c3ecd1086
                     latest observed d3178706c44cca43ac5f4c37b60715f9aa254938
Contribution branch: fix/multi-sequence-decode-threadpool (pushed to personal fork)
Planned rebase head: fix/multi-sequence-decode-threadpool-upstream (via scripts/p6/prepare_upstream_pr.ps1)
Local/Fork commit:   8f85082d29315553268693c570473cdf52484570
Fork URL:            https://github.com/alythynne502-hash/llama.cpp (Public)
Issue URL:           pending manual creation after authenticated rebase push
PR URL:              pending manual creation after authenticated rebase push
PR state:            not opened
Review state:        none
Merge state:         none
```

## Notes

- Both `course/qwen3-inference-optimization` (`8326f614d`) and
  `fix/multi-sequence-decode-threadpool` (`8f85082d2`) have been pushed to the
  personal fork `alythynne502-hash/llama.cpp`.
- Before opening the upstream PR against `ggml-org/llama.cpp:master`, run
  `scripts/p6/prepare_upstream_pr.ps1 -Push` from a terminal with valid GitHub
  SSH credentials. It creates a new branch
  `fix/multi-sequence-decode-threadpool-upstream` on top of the latest
  `upstream/master` (without force-pushing the archived branch), verifies all
  `llama_ubatch` aggregate initializers, rebuilds and runs `test-batch-alloc`,
  and pushes the new branch.
- Per `llama.cpp` contribution guidelines, open a reproducible Issue first
  (drafted in `docs/p6/pr/PR_BODY.md`), then open the PR referencing
  `Fixes #<ISSUE_NUM>`.
- A related but distinct open PR exists:
  [#34084](https://github.com/ggml-org/llama.cpp/pull/34084), which modifies
  `common_threadpools::init` rather than the `process_ubatch` predicate.
- No upstream PR merge exists yet; no `+10%` merge bonus is claimed.
- Status date: 2026-12-14.
