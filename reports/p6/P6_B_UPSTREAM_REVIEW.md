# P6-B 上游开源贡献调查与源码对比

日期：2026-12-11
状态：`P6_B_EVIDENCE_COMPLETE`（P6-B 证据完整；项目最终状态尚未判定）
范围：只做本地调查与文档，不 push、不建 fork、不建 issue、不建 PR、不改远端。

## 1. 目标

P6-B 需要回答四个问题：

1. 上游 `ggml-org/llama.cpp` 最新默认分支是否仍然使用原始线程池谓词？
2. 是否已经有人提交或正在提交同一修复？
3. 上游当前对贡献、AI 使用、PR 模板、CI 和许可证有什么要求？
4. 本地补丁与最新上游源码的关系，以及提交前还缺什么？

## 2. 方法与限制

- 读取本地 PR worktree 的 `CONTRIBUTING.md`、`AGENTS.md`、
  `.github/pull_request_template.md`、`ci/README.md`、`LICENSE`。
- 通过 GitHub 网页和 raw 文件确认最新 master 的 SHA 与源码。
- 用 GitHub issue/PR 搜索做重复性检查，关键词包括 `n_seqs_unq`、
  `"multi-sequence decode"`、`process_ubatch threadpool`、
  `"n_threads_batch" "decode"`、`"continuous batching" threadpool`。
- 网络限制：`git ls-remote` 失败（`fatal: expected flush after ref listing`，
  exit code 124），SSH fetch 失败（`Permission denied (publickey)`）。
  因此最新 master 的 SHA 和源码来自 GitHub 网页/raw 文件，没有本地 fetch
  验证。没有修改任何 remote 配置。
- 搜索是 GitHub 词法搜索，不是穷举；不同措辞的 issue 可能漏检。没有在
  任何 issue/PR 下留言或提问。

## 3. 上游状态

| 项目 | 值 |
|---|---|
| 仓库 | `ggml-org/llama.cpp` |
| 默认分支 | `master` |
| 网页报告的最新 master | `d3178706c44cca43ac5f4c37b60715f9aa254938` |
| 最新 `src/llama-context.cpp` 谓词 | `graph_compute(res->get_gf(), ubatch.n_tokens > 1)`，raw 第 1898 行 |
| 最新 `src/llama-batch.h` | 无 `needs_batch_threads()`，无 `n_seq_tokens_total`；基础字段仍在 |
| 本地 PR 分支 | `fix/multi-sequence-decode-threadpool`，HEAD `51b2562cd` |
| 本地 PR 分支基线 | `51b2562cd0db941d14dd58b39ccdd84c3ecd1086`（等于 worktree 的 `upstream/master`） |
| 本地改动 | 5 个文件，+136 / -6，尚未 commit |
| 远端 origin | `ssh://git@ssh.github.com:443/alythynne502-hash/llama.cpp.git` |
| 远端 upstream | `ssh://git@ssh.github.com:443/ggml-org/llama.cpp.git` |

结论：最新 master 仍是原始谓词，P6-A 发现的多序列 decode 过度路由和
共享 token 欠路由在上游都未被修复；本地补丁仍有意义，但基线 `51b2562cd`
落后于 `d3178706`，提交前必须 rebase。

## 4. 源码对比

四个版本的谓词：

| 版本 | 谓词 | 多序列 decode | 共享 token |
|---|---|---|---|
| 上游基线 `9a278b02` | `n_tokens > 1` | 误判为 batch | 判为 batch |
| P5 修复 `8326f614` | `n_tokens > n_seqs_unq` | 正确判为 decode | `n_tokens <= n_seqs_unq` 时误判为 decode |
| 最新 master `d3178706` | `n_tokens > 1` | 误判为 batch | 判为 batch |
| 本地 P6 补丁 | `n_seq_tokens_total > n_seqs_unq` | 正确判为 decode | 只要某序列有多个 token 就判为 batch |

本地改动位置：

- `src/llama-batch.h:38-40`：`needs_batch_threads()` 返回
  `n_seq_tokens_total > n_seqs_unq`。
- `src/llama-batch.h:50`：新增 `uint32_t n_seq_tokens_total;`。
- `src/llama-batch.cpp:1028`、`:1062`：`ubatch_add` 累加 `n_seq_id[i]`。
- `src/llama-batch.cpp:1103`：`llama_ubatch` 初始化器写入该字段。
- `src/llama-batch.cpp:390-401`：调试初始化器逐行求和。
- `src/llama-batch.cpp:629`：`ubatch_reserve` 置为 `n_tokens`。
- `src/llama-kv-cache-dsv4.cpp:159`：DSV4 路径置为 `n_tokens`。
- `src/llama-context.cpp:1878`：调用 `ubatch.needs_batch_threads()`。
- `tests/test-batch-alloc.cpp`：新增 `batch_threads_predicate`
  （42 个断言）并扩展 `ubatch_reserve`，直接调用生产代码的谓词。

保留风险：`ubatch_reserve` 和 DSV4 路径把该字段置为 `n_tokens`，只在
“每行恰好属于一个序列”时精确。若未来共享 token 进入这些路径而字段未同步，
仍可能欠路由。这一点应在 review 中说明，不影响 P6-A 已验证的公共
`llama_batch` / `llama_decode` 路径。

## 5. 重复性调查

| 查询 | 结果数 | 结论 |
|---|---:|---|
| `issues?q=n_seqs_unq` | 11 | 没有同一线程池谓词修复 |
| `pulls?q=n_seqs_unq` | 7（0 open） | 全部 merged/closed，无同一修复 |
| `issues?q="multi-sequence decode"` | 7 | 无同一修复 |
| `issues?q=process_ubatch+threadpool` | 32 | 首页结果无匹配 |
| `issues?q="n_threads_batch"+"decode"` | 434 | 最相关为 PR #34084，但不同 |
| `issues?q="continuous batching"+threadpool` | 4 | 无同一修复 |

相关但不同的条目：

| 编号 | 类型 | 标题 | 状态 | 关系 |
|---|---|---|---|---|
| #34084 | PR | common: share thread pool when decode and batch differ only in size | open | 在 `common_threadpools::init` 中共享线程池，不改变 `process_ubatch` 的选择 |
| #31516 | Issue | CPU decode slower on Intel hybrid CPUs with GCC >= 14 OpenMP | open | OpenMP spin 策略，根因不同 |
| #34039 | Issue | multi-stream attention split truncates tail token rows | open | 同用 `n_seqs_unq`，但属 attention 行切分 |
| #29002 | Issue | hybrid LFM2 co-batching corrupts recurrent state | open | co-batching 状态正确性 |
| #32258 | Issue | iSWA + KV Unified Fails to Find Memory Slots | closed | KV slot 分配 |

没有发现同一修复，但词法搜索不能证明绝对没有。按上游规范，提交前还应
用 `gh` 做一次带评论的 issue/PR 检查；当前任务书不允许创建 issue/PR，
也没有执行任何 `gh` 写操作。

## 6. 贡献规范、PR 模板、CI、许可证

### 6.1 贡献流程

- 先搜索已有讨论和 PR；有 open PR 解决同一问题就不要另开。
- Bug-fix PR 必须包含可复现 issue，通常还要有修复前失败的回归测试。
- 新贡献者同时最多 1 个 open PR；不提交拼写、格式等琐碎修复。
- 一个 PR 只做一件逻辑变更；本地运行完整 CI；用 `llama-perplexity`
  和 `llama-bench` 检查困惑度与性能。
- 修改 `ggml` 时运行 `test-backend-ops`。本补丁不修改 `ggml`，不适用。

冲突点：任务书禁止创建 issue，而上游 bug-fix 流程要求 issue。因此当前
不能提交 PR；需要用户后续明确决策。

### 6.2 AI 规则

- AI 生成代码允许，但用户对每一行负 100% 责任。
- 在 `git commit`、`git push`、`gh pr create`、`gh pr comment`、
  `gh pr review`、`gh issue create`、`gh issue comment` 前逐一征得用户确认。
- commit 用 `Assisted-by:`，禁止 `Co-authored-by:`。
- 公开文本按 PR 模板书写，结尾为 `_Written with <agent>_`。
- 在 PR 模板中如实填写 AI usage disclosure。
- 完全自主的 agent 不得向该仓库贡献。
- 代码风格：ASCII-only，禁止 em dash 和 Unicode 箭头；注释简洁。

### 6.3 PR 模板

`.github/pull_request_template.md` 要求：

1. `Overview`：改了什么、为什么。
2. `Additional information`：补充信息和相关讨论链接。
3. `Requirements`：不得删除；确认已读贡献规范；填写
   `AI usage disclosure: YES / NO`。

### 6.4 CI

`ci/README.md` 要求在发布前本地运行完整 CI：

```bash
mkdir tmp
bash ./ci/run.sh ./tmp/results ./tmp/mnt
GG_BUILD_CUDA=1 bash ./ci/run.sh ./tmp/results ./tmp/mnt
```

当前 Windows 环境能否运行 `ci/run.sh` 尚未验证，P6-D 必须如实记录。

### 6.5 许可证

上游为 MIT License，`Copyright (c) 2023-2026 The ggml authors`。MIT 允许
使用、修改、分发，但须保留版权和许可声明。任务书规定许可证决策需用户
确认；本阶段不新增许可证，不修改上游 `LICENSE`，不上传模型或数据。

## 7. 风险评估

| 风险 | 等级 | 说明 |
|---|---|---|
| 最新 master 与本地基线不同步 | 中 | `51b2562cd` 落后于 `d3178706`，提交前必须 rebase 并重跑测试 |
| 上游要求 issue，任务书禁止 issue | 高 | 当前无法满足 bug-fix PR 的前置条件 |
| 搜索漏检 | 中 | 词法搜索，可能存在不同措辞的重复工作 |
| reserve/DSV4 初始化不精确 | 中 | 共享 token 进入这些路径时可能欠路由 |
| 完整 CI 未运行 | 中 | 只完成 Windows CPU 静态构建和原生测试 |
| 未做性能/困惑度验证 | 中 | 上游要求；P6-D 需评估条件 |
| 许可证 | 低 | MIT，补丁不改变许可证；分发决策仍需用户确认 |

## 8. 结论

- 上游最新 master 仍使用 `ubatch.n_tokens > 1`，没有同一修复。
- P5 谓词仍不足以处理共享 token；P6 总出现次数谓词仍适用。
- 本地补丁、原生测试和源码审计已具备，但尚未 commit、未 rebase、未跑
  完整 CI，也未完成性能/困惑度验证。
- P6-B 的证据收集完成；任何 issue/PR/push 都未执行，且按任务书不应执行。
- 最终项目状态继续保持待判定，不写成 `P6_COMPLETE`。

## 9. 交付物

| 文件 | 内容 |
|---|---|
| `results/p6/upstream/upstream_status.json` | 上游 SHA、源码检查、网络失败、重复性检索、决策 |
| `results/p6/upstream/related_issues_prs.csv` | 相关 issue/PR 清单与关系 |
| `results/p6/upstream/source_comparison.md` | 四版本源码对比、补丁面、初始化风险 |
| `docs/p6/upstream_contribution_requirements.md` | 贡献、AI、PR 模板、CI、许可证要求与检查清单 |
| `reports/p6/P6_B_UPSTREAM_REVIEW.md` | 本报告 |
