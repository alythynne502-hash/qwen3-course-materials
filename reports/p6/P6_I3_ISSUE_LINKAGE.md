# P6-I3 上游 Issue 关联方案

- 阶段：P6-I3
- 日期：2026-12-11
- 状态：`P6_I3_COMPLETE`
- 约束：只读搜索；未创建、评论或修改任何 Issue/PR。

## 1. 搜索范围

使用 GitHub Issue/PR 搜索 API 与 `raw.githubusercontent.com` 的 `master` 源码，查询：

```text
repo:ggml-org/llama.cpp threadpool ubatch decode
repo:ggml-org/llama.cpp is:issue "n_tokens > 1" threadpool
repo:ggml-org/llama.cpp is:issue ubatch threadpool decode
repo:ggml-org/llama.cpp is:issue "multi-sequence" decode
repo:ggml-org/llama.cpp is:issue "decode threadpool"
repo:ggml-org/llama.cpp is:issue "batch threadpool"
repo:ggml-org/llama.cpp is:pr "n_tokens > 1" threadpool
repo:ggml-org/llama.cpp is:pr "n_seqs_unq"
repo:ggml-org/llama.cpp is:pr "decode threadpool"
```

搜索日期为 2026-12-11。GitHub API 的仓库详情端点在审计时触发限流，部分页面无法
读取正文；下列结论只使用实际返回的搜索结果与已记录的本地报告。

## 2. 找到的真实 Issue/PR

### 2.1 相关但不同的开放 PR

| 编号 | 类型 | 标题 | 状态 | 与本次问题的关系 |
|---|---|---|---|---|
| [#34084](https://github.com/ggml-org/llama.cpp/pull/34084) | PR | `common: share thread pool when decode and batch differ only in size` | open，7 条评论，2026-12-08 创建 | 相关但不同：修改 `common_threadpools::init`，让 decode/batch 只差线程数时共享线程池；**不修改** `process_ubatch` 的 `n_tokens > 1` 谓词 |

该 PR 的正文摘要说明：当 decode 和 batch 只在 `n_threads` 上不同时，原 helper 会建立
两个线程池；无 OpenMP 构建下第二个线程池会拖慢 decode。它的改动位置是 common 线程池
构造，不是 `llama_ubatch` 的字段或 `process_ubatch` 的选池条件。

### 2.2 其他相关但非同题的记录

| 编号 | 类型 | 标题 | 状态 | 与本次问题的关系 |
|---|---|---|---|---|
| [#31516](https://github.com/ggml-org/llama.cpp/issues/31516) | Issue | CPU decode slower on Intel hybrid CPUs with GCC >= 14 OpenMP builds | open | OpenMP spin 策略，不是 ubatch 选池谓词 |
| [#34039](https://github.com/ggml-org/llama.cpp/issues/34039) | Issue | `multi-stream attention split truncates tail token rows` | open | 同用 `n_seqs_unq`，但属于 attention 切分 |
| [#29002](https://github.com/ggml-org/llama.cpp/issues/29002) | Issue | hybrid LFM2 co-batching corrupts recurrent state | open | co-batching 状态问题，不是线程池选择 |
| [#32258](https://github.com/ggml-org/llama.cpp/issues/32258) | Issue | iSWA + KV Unified Fails to Find Memory Slots | closed | KV slot 分配，不是线程池选择 |

现有 `P6_FINAL_REPORT.md` 第 7 节已记录这些编号；P6-I 复核了它们的标题、状态与
URL。它们都不能作为“本次谓词缺陷已被上游修复”的证据。

## 3. 是否存在完全同题的 Issue

没有找到。搜索没有返回一个明确描述以下问题的 Issue 或 PR：

> 当多个序列各提交一个 decode token 时，`ubatch.n_tokens > 1` 为真，导致纯多序列
> decode 被送入 batch 线程池。

也没有找到对 `process_ubatch` 谓词使用 `n_seq_tokens_total` 或
`needs_batch_threads()` 的上游修复。审计时 raw `master` 仍为：

```cpp
const auto status = graph_compute(res->get_gf(), ubatch.n_tokens > 1);
```

这说明本次补丁不是对已合并上游修复的重复提交；但远程实时 SHA 和 fork 状态无法
确认，正式提交前必须重新检查。

## 4. 是否需要关联

- **不应把 #34084 说成“修复了本问题”**，因为它修的是线程池构造，不是选池谓词。
  可以在 PR 正文中作为“related but different”提及，避免与它的作者/讨论混淆。
- **不应为了满足流程而虚构 Issue 编号**。
- 上游 bug-fix PR 通常要求关联一个可复现 Issue；当前没有同题 Issue，也没有创建
  Issue 的授权。因此这是提交前的用户决策项，不是 P6-I 可以自动完成的事项。

## 5. 推荐的引用方式

如果用户决定先创建 Issue，建议的引用关系是：

```text
Issue: process_ubatch uses n_tokens > 1 for multi-sequence decode
PR:    fix: select the decode threadpool for multi-sequence decode
```

PR 正文可以写：

```text
Related but different: #34084 changes common threadpool construction when
decode and batch differ only in thread count. This change only corrects the
ubatch-to-threadpool predicate in llama_context::process_ubatch.
```

不要写 `Fixes #<不存在或不同题的编号>`。

## 6. 可选的 Issue 草稿（未发布）

以下草稿仅保存在本地，未创建到 GitHub：

```text
Title: process_ubatch routes multi-sequence decode to the batch threadpool

When N sequences each contribute one decode token, the ubatch has N rows and
N unique sequences, but no sequence has more than one token. The current
condition in llama_context::process_ubatch is:

    graph_compute(res->get_gf(), ubatch.n_tokens > 1)

For N >= 2 this is true, so a pure multi-sequence decode is sent to the batch
threadpool. On a CPU build configured with different -t and -tb values, this
bypasses the thread configuration intended for generation.

A layout with shared sequence ids also shows why a row-count predicate is
insufficient: rows {0,1} followed by {0} have n_tokens == n_seqs_unq == 2,
but sequence 0 owns two tokens. A predicate based on the number of
sequence-token associations distinguishes both cases.

Expected behavior: use the decode threadpool when every sequence in the
ubatch owns exactly one token; use the batch threadpool when at least one
sequence owns more than one token.

Environment observed: Windows x64, CPU backend, llama.cpp base
51b2562cd0db941d14dd58b39ccdd84c3ecd1086. A local patch adds a derived
n_seq_tokens_total field and tests the predicate through the production
splitters.
```

该草稿不包含模型权重、个人凭据或未授权数据。发布前需要用户确认事实、复现环境和
Issue 标题。

## 7. 结论

- 已找到一个真实的相关 PR：#34084；它相关但不同，不是本补丁的替代修复。
- 未找到完全同题的 Issue 或 PR。
- 当前不创建 Issue；是否创建、是否在 PR 中引用 #34084，由用户在正式提交前决定。
- 任何 Issue/PR 编号都必须来自真实远程对象，不能由本地材料推定。

**P6_I3_COMPLETE**
