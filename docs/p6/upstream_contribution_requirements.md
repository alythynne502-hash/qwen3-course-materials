# 上游贡献规范核对（P6-B）

调查对象：`ggml-org/llama.cpp`，默认分支 `master`。
调查时间：2026-12-11。
本地依据：PR worktree 基线 `51b2562cd` 中的 `CONTRIBUTING.md`、
`AGENTS.md`、`.github/pull_request_template.md`、`ci/README.md`、`LICENSE`。
最新 master 页面显示 `d3178706c44cca43ac5f4c37b60715f9aa254938`。

## 1. 贡献流程要求

| 要求 | 出处 | 对本项目的影响 |
|---|---|---|
| 开始前先搜索已有 issue 和 PR | `CONTRIBUTING.md` "Before you start"；`AGENTS.md` "Duplicate-work checks" | 已完成检索，未发现同一修复；检索为词法搜索，存在漏检可能 |
| Bug-fix PR 必须包含可复现 issue，通常还要有修复前失败的回归测试 | `CONTRIBUTING.md` "Before you start" | 当前任务书禁止创建 issue，因此提交 PR 与上游规范存在冲突，需用户决定 |
| 新贡献者同时最多 1 个 open PR | `CONTRIBUTING.md`；`AGENTS.md` "Before pushing" | 本仓库账号未查询，提交前必须确认 |
| 不做低价值 PR（拼写、格式、单行改动等） | `AGENTS.md` "No low-value busywork PRs" | 本修复是行为修复并带测试，不属于此类，但必须按 bug-fix 流程走 |
| 一个 PR 只做一件逻辑变更 | `CONTRIBUTING.md`；`AGENTS.md` | 本地补丁只改线程池选择及其测试，符合要求 |
| 本地执行完整 CI | `CONTRIBUTING.md`；`ci/README.md` | 尚未执行 `ci/run.sh`，P6-D 需要补齐可行范围内的构建与测试 |
| 用 `llama-perplexity` 和 `llama-bench` 检查困惑度与性能 | `CONTRIBUTING.md` | 尚未执行；需要在 P6-D 评估是否具备条件 |
| 修改 `ggml` 时运行 `test-backend-ops` | `CONTRIBUTING.md` | 本补丁不修改 `ggml`，不适用 |
| 新模型/新特性首个 PR 只做 CPU | `CONTRIBUTING.md` | 不适用 |
| maintainer 使用 squash merge，标题格式 `<module> : <title> (#issue)` | `CONTRIBUTING.md` "Pull requests (for maintainers)" | 只影响合并后的历史，不影响本地提交 |

## 2. AI 使用与公开文本要求

| 要求 | 出处 | 当前状态 |
|---|---|---|
| AI 生成代码允许，但用户对每一行负 100% 责任 | `AGENTS.md` 开头 | 报告中已声明，提交前需用户复核 |
| `git commit`、`git push`、`gh pr create`、`gh pr comment`、`gh pr review`、`gh issue create`、`gh issue comment` 前逐一征得用户确认 | `AGENTS.md` "Rules" | 尚未 commit，未 push，未创建 issue/PR/评论 |
| commit 使用 `Assisted-by: <assistant>`，禁止 `Co-authored-by:` | `AGENTS.md` "Rules" | 本地尚未提交；将来提交时必须遵守 |
| 公开文本必须按 PR 模板书写，并以 `_Written with <agent>_` 结尾 | `AGENTS.md` "Writing PR descriptions and comments" | 未发布任何公开文本 |
| 在 PR 模板中如实填写 AI usage disclosure | `AGENTS.md`；`.github/pull_request_template.md` | 未创建 PR |
| 完全自主、无人类监督的 agent 不得向该仓库贡献 | `AGENTS.md` "Rules" | 当前工作由用户指令驱动；仍不得自行创建 PR |
| 公开文本禁止标题、粗体、emoji、长列表（PR 正文按模板分节） | `AGENTS.md` | 未发布公开文本 |

## 3. PR 模板

`.github/pull_request_template.md` 只有三个部分：

1. `## Overview`：改了什么、为什么。
2. `## Additional information`：补充信息和相关讨论链接，可删除。
3. `## Requirements`：不得删除；包含贡献规范确认和
   `AI usage disclosure: YES / NO`。

模板还提醒 AI agent：必须告知用户其对全部改动负责，并参考
`AGENTS.md` 与 `CONTRIBUTING.md`。

## 4. CI 要求

`ci/README.md` 要求发布前在本地运行完整 CI，例如：

```bash
mkdir tmp
bash ./ci/run.sh ./tmp/results ./tmp/mnt
GG_BUILD_CUDA=1 bash ./ci/run.sh ./tmp/results ./tmp/mnt
```

CI 依托自托管 runner，覆盖 GitHub 托管 runner 没有的硬件。对本补丁而言：

- 至少需要 CPU 构建和原生测试；
- CUDA 构建作为附加验证；
- 完整 `ci/run.sh` 在当前 Windows 环境是否可执行尚未验证，P6-D 必须如实记录。

## 5. 许可证

- 上游为 MIT License，`Copyright (c) 2023-2026 The ggml authors`。
- MIT 允许使用、修改、分发，但须保留版权和许可声明。
- 本项目任务书规定许可证决策需用户确认；本阶段不新增许可证，不改变上游
  `LICENSE`，也不上传模型或数据。

## 6. 提交前检查清单

| 检查项 | 状态 |
|---|---|
| 检索重复 issue/PR | 已完成（词法检索） |
| 可复现 issue | 未创建，任务书禁止 |
| 修复前失败的回归测试 | 原生测试已覆盖谓词，但未在 upstream 原始代码上单独运行失败用例 |
| 本地 commit | 未创建，需用户确认 |
| 完整 CI | 未执行 |
| perplexity / llama-bench | 未执行 |
| rebase 到最新 master | 未执行 |
| 新贡献者 open PR 数量检查 | 未执行 |
| AI disclosure 文本 | 未起草公开版本 |

结论：本地补丁和证据可以继续完善，但按上游规范和任务书，当前不具备提交
issue 或 PR 的授权。任何提交动作都必须由用户明确确认后另行执行。
