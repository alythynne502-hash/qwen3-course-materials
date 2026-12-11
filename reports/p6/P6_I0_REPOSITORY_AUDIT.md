# P6-I0 仓库与现有交付材料核实

- 阶段：P6-I0
- 日期：2026-12-11
- 状态：`P6_I0_COMPLETE`
- 约束：只读核实；未修改生产源码；未 push、未创建 Fork/Issue/PR。

## 1. 两个仓库

| 角色 | 路径 | 当前分支 | HEAD | 工作区 |
|---|---|---|---|---|
| 核心工作仓库 | `D:\Qwen3-course-project\llama-p6-pr` | `fix/multi-sequence-decode-threadpool` | `8f85082d29315553268693c570473cdf52484570` | 干净 |
| 课程资料仓库 | `D:\Qwen3-course-project\qwen3-course-materials` | `main` | `b9efa26da0943e68626ff769899d674f34515891` | P6-I0 核实时有 5 个未提交的 P6-V 审查文件 |

核心仓库是 `llama.cpp` 的独立 worktree，不是课程优化分支的工作树。课程资料仓库当前
`main` 比 `origin/main` 领先 13 个本地提交；这只是本地状态，不代表已推送。

## 2. 核心仓库核实

```text
branch: fix/multi-sequence-decode-threadpool
HEAD:   8f85082d29315553268693c570473cdf52484570
parent: 51b2562cd0db941d14dd58b39ccdd84c3ecd1086
status: (empty)
upstream/master: 51b2562cd0db941d14dd58b39ccdd84c3ecd1086
origin/master:   7d58ebd90 vulkan: update topk_moe to handle bias rather than clamp (#32957)
```

提交统计：

```text
 src/llama-batch.cpp         |  11 +++++
 src/llama-batch.h           |  16 +++++--
 src/llama-context.cpp       |   2 +-
 src/llama-kv-cache-dsv4.cpp |   1 +
 tests/test-batch-alloc.cpp  | 112 ++++++++++++++++++++++++++++++++++++++++++++
 5 files changed, 136 insertions(+), 6 deletions(-)
```

五个文件均存在于指定 Commit：

- `src/llama-batch.h`
- `src/llama-batch.cpp`
- `src/llama-context.cpp`
- `src/llama-kv-cache-dsv4.cpp`
- `tests/test-batch-alloc.cpp`

提交作者与提交者均为：

```text
alythynne502-hash <alythynne502@gmail.com>
2026-12-11T14:40:31+08:00
```

该身份是否正确需要用户确认；本阶段未修改作者信息，也未改写历史。

## 3. 核心仓库远程配置

```text
origin   ssh://git@ssh.github.com:443/alythynne502-hash/llama.cpp.git (fetch/push)
upstream ssh://git@ssh.github.com:443/ggml-org/llama.cpp.git (fetch/push)
```

远程可访问性、Fork 是否存在与分支是否已推送，见
`P6_I2_REMOTE_REPOSITORY_REVIEW.md`。本文件不把本地 remote 配置当作已发布状态。

## 4. 课程资料仓库状态

`git status --short`：

```text
?? reports/p6/P6_VERSION_RECONCILIATION.md
?? reports/p6/p6_commit_file_inventory.csv
?? reports/p6/p6_source_diff_review.md
?? reports/p6/p6_test_reconciliation.md
?? reports/p6/p6_ubatch_path_reconciliation.csv
```

这些是 P6-V 审查已生成的交付物，保留原样。P6-I 新增文件不会覆盖或删除它们。
上述 `git status` 是 P6-I0 核实时的快照；随后 P6-I 主提交会把这些 P6-V 交付物与
P6-I 材料一并纳入本地提交，届时工作区状态以最终报告为准。

资料仓库远程：

```text
origin ssh://git@ssh.github.com:443/alythynne502-hash/qwen3-course-materials.git (fetch/push)
```

没有配置 `upstream`；当前也没有可验证的远程资料仓库副本。

## 5. 已有交付材料

已在仓库中存在、内容可复用：

| 文件 | 用途 | P6-I 处理 |
|---|---|---|
| `reports/p6/P6_FINAL_REPORT.md` | P6-0～P6-H 最终报告 | 复用；只在标题/关联信息确有缺陷时修正 |
| `reports/p6/P6_VERSION_RECONCILIATION.md` | P6-V1/V2 版本核查 | 复用，不重写 |
| `reports/p6/p6_commit_file_inventory.csv` | Commit 文件清单 | 复用，不重写 |
| `reports/p6/p6_source_diff_review.md` | 源码差异审查 | 复用，不重写 |
| `reports/p6/p6_ubatch_path_reconciliation.csv` | ubatch 构造路径核查 | 复用，不重写 |
| `reports/p6/p6_test_reconciliation.md` | 42 条新增断言核查 | 复用，不重写 |
| `docs/DEVELOPMENT_LOG.md` | 开发日志 | 复用 |
| `docs/DISCUSSIONS.md` | 技术讨论 | 复用 |
| `docs/RESULTS_GUIDE.md` | 结果导读 | 复用 |
| `docs/p6/REMOTE_PUBLICATION_PLAN.md` | 远程发布计划 | 复用；只补充实际核实结果 |
| `docs/p6/pr/PR_TITLE.txt` | 英文 PR 标题 | P6-I5 统一为 Commit 标题 |
| `docs/p6/pr/PR_BODY.md` | 英文 PR 正文草稿 | P6-I5 更新关联 Issue 信息并生成最终版 |
| `docs/p6/pr/PERFORMANCE_RESULTS.md` | 性能材料 | 复用 |
| `docs/p6/pr/REVIEW_GUIDE.md` | 评审问答 | 复用并修正关联 Issue 表述 |
| `docs/p6/pr/UPSTREAM_STATUS.md` | 上游状态 | 复用；保留未发布事实 |
| `results/p6/upstream_patch/` | 补丁、构建/测试日志 | 复用作为测试证据 |

## 6. 缺失材料

P6-I 需要新增：

- `P6_I1_LICENSE_REVIEW.md`
- `P6_I2_REMOTE_REPOSITORY_REVIEW.md`
- `P6_I3_ISSUE_LINKAGE.md`
- `P6_I4_GIT_CONTRIBUTION_REVIEW.md`
- `P6_I5` 最终 PR 材料（`PR_DESCRIPTION.md`、`PR_REVIEW_QA.md`、
  `PR_REPRODUCTION.md`、`PR_PERFORMANCE_SUMMARY.md`）
- `P6_DELIVERY_INDEX.md`
- `P6_I_FINAL_REPORT.md`
- `releases/p6/p6-source-8f85082.zip`

## 7. 本轮实际验证

在补丁 worktree 的已有静态构建上重新运行原生测试：

```text
tests      : 63
assertions : 456
failures   : 0
exceptions : 0
skipped    : 0
```

测试命令：

```text
./build-pr-cpu-static/bin/Release/test-batch-alloc.exe
```

这与 `p6_test_reconciliation.md` 和 `P6_FINAL_REPORT.md` 的记录一致。本轮没有修改
生产源码，因此没有重新运行 P1～P6 性能实验。

## 8. 需要用户确认的事项

1. GitHub 登录身份、SSH/HTTPS 凭据，以及
   `alythynne502-hash/llama.cpp` Fork 是否真实存在。
2. Commit 作者 `alythynne502-hash <alythynne502@gmail.com>` 是否为用户本人或已授权身份。
3. 是否允许公开该作者姓名与邮箱。
4. 课程资料仓库顶层许可证选择；当前仓库没有 `LICENSE`。
5. 是否创建上游 Issue；上游 bug-fix PR 通常要求可复现 Issue。
6. 是否授权 push、创建 PR 或发布资料仓库；本阶段一律不执行。
7. rebase 到最新 master 后，是否接受 Commit SHA 变化并重跑测试。

## 9. 结论

两个仓库的真实状态已经明确。核心 Commit、五个文件、测试记录和已有审查材料一致；
课程资料仓库只有 P6-V 的五个未提交交付物，没有发现被覆盖或丢失的 P6 材料。远程
发布事项仍待用户授权与凭据。

**P6_I0_COMPLETE**
