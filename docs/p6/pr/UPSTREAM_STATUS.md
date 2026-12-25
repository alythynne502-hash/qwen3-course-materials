# Initial PR submission record

This page records the first PR snapshot on 2026-12-14. See the [current status and commit history](../../UPSTREAM_CONTRIBUTION_STATUS.md) for the submission version.

```text
Upstream repository: ggml-org/llama.cpp (https://github.com/ggml-org/llama.cpp)
Target branch:       master
Upstream revision:   historical base 51b2562cd0db941d14dd58b39ccdd84c3ecd1086
                     rebased base    0f8f3d7b93ffb4db5b0ab5b159fe94b13d6593c9 (2026-12-14)
Contribution branch: fix/multi-sequence-decode-threadpool-upstream (pushed to origin)
Archived branch:     fix/multi-sequence-decode-threadpool (8f85082d2, preserved without force-push)
Upstream PR commit:  aaa19def6 (5 files changed, +136/-6; test-batch-alloc 63/456/0 PASS)
Fork URL:            https://github.com/alythynne502-hash/llama.cpp (Public)
Issue URL:           https://github.com/ggml-org/llama.cpp/issues/34648 (#34648, open)
PR URL:              https://github.com/ggml-org/llama.cpp/pull/34649 (#34649, open)
PR state:            open (awaiting maintainer CI approval and review)
Review state:        pending (2 maintainer approvals required)
Merge state:         not merged (no +10% bonus claimed)
```

## Notes

- Reproducible bug issue `#34648` and linked pull request `#34649` (`Fixes #34648`)
  were submitted to `ggml-org/llama.cpp` on 2026-12-14 against `master` (`0f8f3d7b9`).
- The PR branch `fix/multi-sequence-decode-threadpool-upstream` (`aaa19def6`) was
  verified locally with a static Windows MSVC Release build (`test-batch-alloc`:
  63 tests, 456 assertions, 0 failures; including 42 new assertions in
  `batch_threads_predicate`).
- A related but distinct open PR exists:
  [#34084](https://github.com/ggml-org/llama.cpp/pull/34084), which modifies
  `common_threadpools::init` rather than the `process_ubatch` predicate.
- Status date: 2026-12-14. The PR is currently open and unmerged; no `+10%`
  upstream merge bonus is claimed unless/until merged by maintainers.
