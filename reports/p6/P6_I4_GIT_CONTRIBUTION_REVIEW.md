# P6-I4 贡献分支与 Git 作者信息核实

- 阶段：P6-I4
- 日期：2026-12-11
- 状态：`P6_I4_COMPLETE`
- 约束：只读检查；未 amend、未 rebase、未 reset、未 force-push、未改写历史。

## 1. 分支状态

```text
current branch: fix/multi-sequence-decode-threadpool
HEAD:           8f85082d29315553268693c570473cdf52484570
parent:         51b2562cd0db941d14dd58b39ccdd84c3ecd1086
upstream/master: 51b2562cd
worktree:       clean
```

`git status --short` 为空。没有未提交的源码改动。

## 2. Commit 内容

```text
fix: select the decode threadpool for multi-sequence decode

A ubatch with more than one row can be a pure multi-sequence decode, so
n_tokens > 1 is not a prefill test. Count sequence-token pairs instead:
batch threads are needed only when some sequence has more than one token.

Assisted-by: Qoder
```

统计：5 个文件，+136/−6。五个文件就是 P6 补丁文件，没有无关文件、模型、日志、
构建产物或凭据。

## 3. 作者与提交者

```text
Author:     alythynne502-hash <alythynne502@gmail.com>
AuthorDate: Fri Dec 11 14:40:31 2026 +0800
Commit:     alythynne502-hash <alythynne502@gmail.com>
CommitDate: Fri Dec 11 14:40:31 2026 +0800
```

当前 worktree 没有设置本地 `user.name` / `user.email`：

```text
git config --get user.name  -> (empty)
git config --get user.email -> (empty)
```

Commit 使用作者/提交者信息写入历史，不依赖当前仓库配置。作者显示名与 GitHub 仓库
所有者名称一致；邮箱是个人 Gmail 地址。**本阶段无法验证该邮箱是否属于用户本人或
已授权身份，也无法判断用户是否愿意公开它。**

处理原则：

- 不自动 amend 已经通过 P6-V 审查的 Commit。
- 不自动 rebase、reset 或 force-push。
- 如果用户确认身份不正确，应在正式提交前决定是否重写历史；任何重写都会改变
  `8f85082d2`，需要重新审查和重新生成源码归档。
- 如果身份正确，保持现状。

## 4. Rebase 判断

### 4.1 已知事实

- 本地父提交 `51b2562cd` 是 P6 基线，不是课程优化分支 `8326f614d`。
- 仓库记录的最近一次网页观察 master 为 `d3178706c`，晚于 `51b2562cd`。
- P6-I 审计时通过 raw 端点读取的 `master/src/llama-context.cpp` 仍为
  `ubatch.n_tokens > 1`，`src/llama-batch.h` 仍无新字段；但 raw 端点不提供实时
  Commit SHA。
- `git ls-remote upstream` 因 SSH 无凭据失败；HTTPS 查询超时。因此无法确认当前
  master 的准确 SHA，也无法确认 fork 分支位置。

### 4.2 判断

从公开文本看，上游尚未包含本补丁；从父提交与最近观察值看，本地分支很可能落后于
当前 master。正式提交前应 rebase 到当时的 `upstream/master`，并在 rebase 后重新
构建、运行原生测试和功能烟测。

但“应该 rebase”不等于“现在自动执行”：

- rebase 会改变 Commit SHA `8f85082d2`；
- 已经完成的 P6-V 源码审查、源码归档和报告引用都以该 SHA 为对象；
- 当前没有远程最新引用，无法评估冲突；
- 本阶段没有用户对历史重写的明确授权。

因此本阶段**不执行 rebase**。提交前由用户确认是否允许改变 SHA、是否接受重新审查
与重新归档。

### 4.3 推荐流程

```sh
# 在有 GitHub 凭据的环境
git fetch upstream master
git log --oneline upstream/master ^HEAD
git rebase upstream/master
# 解决冲突后重新构建并运行 test-batch-alloc
```

如果 rebase 后提交内容发生变化，必须重新执行 P6-V 级别的源码与测试核对，并更新
`P6_FINAL_REPORT.md`、源码归档和 PR 材料中的 Commit 引用。若上游已用其他方式修复，
应停止提交，改为引用上游修复。

## 5. 分支是否适合提交 PR

本地内容适合作为 PR 候选：分支名清晰、父提交明确、只有五个预期文件、工作区干净、
原生测试 63/456/0。但以下条件尚未满足：

1. Fork 与远程访问未验证；
2. 作者身份与公开意愿未确认；
3. 是否创建 Issue 未确认；
4. 是否 rebase 及是否接受 SHA 变化未确认；
5. 资料仓库许可证未确定。

在这些条件满足前，不能把本地分支描述为“已发布”或“已提交 PR”。

## 6. 结论

- 分支与 Commit 内容干净，没有发现无关文件或未提交修改。
- 作者信息已记录，但真实性与公开授权待用户确认；未修改历史。
- rebase 在正式提交前很可能是必要的，但本阶段没有执行，也没有改变已审查 Commit。
- 不 force-push，不删除已审查 Commit。

**P6_I4_COMPLETE**
