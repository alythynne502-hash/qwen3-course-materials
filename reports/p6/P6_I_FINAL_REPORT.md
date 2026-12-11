# P6-I 最终交付审计报告

- 阶段：P6-I
- 日期：2026-12-11
- 状态：`P6_I_COMPLETE_READY_FOR_USER_PUBLICATION_APPROVAL`
- 边界：本阶段只做本地发布准备；未 push、未创建 Fork/Issue/PR、未发布 Release、
  未修改远程仓库或可见性。

## 1. P6-I 总体状态

P6-I 的八项工作已执行：

| 子阶段 | 状态 | 交付物 |
|---|---|---|
| P6-I0 仓库与材料核实 | COMPLETE | `P6_I0_REPOSITORY_AUDIT.md` |
| P6-I1 许可证审查 | COMPLETE | `P6_I1_LICENSE_REVIEW.md` |
| P6-I2 Fork/远程核实 | COMPLETE（远程凭据受限，已如实记录） | `P6_I2_REMOTE_REPOSITORY_REVIEW.md` |
| P6-I3 Issue 关联 | COMPLETE | `P6_I3_ISSUE_LINKAGE.md` |
| P6-I4 分支/作者核实 | COMPLETE | `P6_I4_GIT_CONTRIBUTION_REVIEW.md` |
| P6-I5 英文 PR 材料 | COMPLETE | `PR_DESCRIPTION.md`、`PR_REVIEW_QA.md`、`PR_REPRODUCTION.md`、`PR_PERFORMANCE_SUMMARY.md` |
| P6-I6 源码/课程归档 | COMPLETE | `releases/p6/p6-source-8f85082.zip`、`P6_DELIVERY_INDEX.md` |
| P6-I7 最终审计 | COMPLETE | 本文件 |

没有为了满足流程新增 hash 框架、冻结 contract、baseline、gate、状态机或独立版本体系。
本阶段使用的是 Git Commit、现有测试、现有报告和文件级检查。

## 2. P6-V1～V4 审查结果

保留既有独立审查结论：

```text
A（高置信）：送审源码版本错误，实际 Commit 正确。
```

核查结果：

- 指定 Commit `8f85082d29315553268693c570473cdf52484570` 存在。
- 父提交 `51b2562cd0db941d14dd58b39ccdd84c3ecd1086`。
- 五个文件均属于指定 Commit。
- 工作区与指定 Commit 一致。
- 修改范围 5 文件，+136/−6。
- ubatch 生产路径由 `ubatch_add` 统一维护；debug、reserve、DSV4 合成路径已处理；
  未发现重复累计。
- 新增 `batch_threads_predicate` 的 42 条执行期断言；总测试 63/456/0。
- 没有发现需要修改生产源码的新缺陷。

本阶段没有重新打开或改写 P6-V 的五个审查文件。

## 3. 许可证核查结果

- 上游根目录 `LICENSE` 为 MIT，`Copyright (c) 2023-2026 The ggml authors`。
- 五个修改文件没有独立版权/许可证头，受顶层 MIT 覆盖。
- 补丁未复制第三方代码，未新增第三方依赖。
- 课程资料仓库已有 `docs/LICENSES.md` 与 `docs/DATA_SOURCES.md`，正确登记 llama.cpp
  的 MIT 来源与模型/数据边界。
- 课程资料仓库自身没有顶层 `LICENSE`；这是发布前必须由用户决定的事项。
- 未修改 `llama-p6-pr/LICENSE`，未把上游 MIT 文本套用到资料仓库自有内容。

## 4. Fork 与 remote 状态

本地配置：

```text
origin   ssh://git@ssh.github.com:443/alythynne502-hash/llama.cpp.git
upstream ssh://git@ssh.github.com:443/ggml-org/llama.cpp.git
```

实际查询：

- `git ls-remote upstream` / `origin`：`Permission denied (publickey)`。
- HTTPS `ls-remote`：连接超时。
- raw `master` 可读取；审计时仍为 `ubatch.n_tokens > 1`，无新字段。
- Fork 是否存在、是否有写权限、远程贡献分支是否存在：**未验证**。

因此不能把 Fork 或贡献分支描述为已发布。下一步需要用户在有 GitHub 凭据的环境
完成只读检查和授权。

## 5. Issue 关联情况

- 找到真实相关但不同的开放 PR：
  [#34084](https://github.com/ggml-org/llama.cpp/pull/34084)，修改
  `common_threadpools::init`，不修改 `process_ubatch` 谓词。
- 未找到完全同题的 Issue/PR。
- 没有创建 Issue，也没有伪造编号。
- 上游 bug-fix PR 通常要求可复现 Issue；这是正式提交前的用户决策项。
- `P6_I3_ISSUE_LINKAGE.md` 保存了搜索范围、真实链接与未发布 Issue 草稿。

## 6. Git 作者身份

```text
Author:     alythynne502-hash <alythynne502@gmail.com>
Committer:  alythynne502-hash <alythynne502@gmail.com>
Date:       2026-12-11T14:40:31+08:00
```

当前 worktree 没有配置 `user.name` / `user.email`；Commit 使用写入历史时的身份。
该身份是否属于用户本人、是否允许公开，尚未由用户确认。没有执行 amend、rebase、
reset 或 force-push。

## 7. Rebase 判断

本地分支父提交为 `51b2562cd`。仓库记录的最近网页观察 master 为 `d3178706c`；
审计时 raw `master` 仍保留旧谓词。由于远程 `ls-remote` 失败，无法确认实时 SHA 和
冲突情况。

结论：正式提交前应 rebase 到当时的 `upstream/master` 并重跑构建/测试；但本阶段
没有执行 rebase，因为：

- 会改变已审查 Commit `8f85082d2`；
- 没有实时远程引用，无法评估冲突；
- 需要用户明确接受历史重写和重新审查。

## 8. PR 材料完成情况

最终英文材料：

| 文件 | 内容 |
|---|---|
| `reports/p6/PR_DESCRIPTION.md` | Summary、Problem、Implementation、Testing、Performance、Limitations、Reproduction、Related work |
| `reports/p6/PR_REVIEW_QA.md` | 14 个技术问答，含关联 Issue 与上游状态 |
| `reports/p6/PR_REPRODUCTION.md` | 构建、原生测试、server 负载、CUDA 烟测、观测方法 |
| `reports/p6/PR_PERFORMANCE_SUMMARY.md` | P5 固定版本、P6 中性复现、CPU/CUDA、单/多请求、负结果、H2 |

标题已与 Commit 统一：

```text
fix: select the decode threadpool for multi-sequence decode
```

材料明确保留：

- P5 CPU l512 np4：1.042 [1.012, 1.074]，10/10，p=0.002；
- TPOT −7.2%，E2E −4.0%；
- CPU 单请求 0.992/0.993，CI 跨 1；
- CUDA 12 条件 CI 全部跨 1；
- P6 最新基线的 1.0120 [0.9763, 1.0435] 为中性；
- H2 未定论；
- 低比特量化的负结果；
- 未关联任何虚构 Issue/PR，未声称上游认可。

## 9. 源码归档位置

```text
releases/p6/p6-source-8f85082.zip
```

生成方式：

```sh
git -c core.autocrlf=false archive --format=zip \
  --output=releases/p6/p6-source-8f85082.zip \
  8f85082d29315553268693c570473cdf52484570
```

选择单次 `core.autocrlf=false` 是为了避免本机 `core.autocrlf=true` 把归档内容
从 LF 转成 CRLF；没有修改仓库配置。

归档验证：

- 5,393 个条目，约 41 MiB；
- 五个核心文件均存在；
- 用 Python `zipfile` 按二进制读取，计算 Git blob SHA，五个文件均与 Commit
  对应 blob 完全一致；
- 未包含构建产物、模型权重、虚拟环境、凭据或临时实验文件；
- 保留了上游原本跟踪的小型测试词表文件。

归档读取验证使用 `unzip -t` 与 Python `zipfile`。本机 Git Bash 的 `tar` 不能解析
ZIP 容器（报 `This does not look like a tar archive`），因此没有把 `tar -tf` 的
失败误报为归档损坏。`unzip -t` 的结果为 `No errors detected in compressed data`；
Python `zipfile` 的 `testzip()` 返回 `None`。这不改变归档内容或来源。

## 10. 课程材料完整性

已存在并保留：

- `reports/p6/P6_FINAL_REPORT.md`
- `reports/p6/P6_VERSION_RECONCILIATION.md`
- `reports/p6/p6_commit_file_inventory.csv`
- `reports/p6/p6_source_diff_review.md`
- `reports/p6/p6_ubatch_path_reconciliation.csv`
- `reports/p6/p6_test_reconciliation.md`
- `docs/DEVELOPMENT_LOG.md`
- `docs/DISCUSSIONS.md`
- `docs/RESULTS_GUIDE.md`
- `docs/LICENSES.md`
- `docs/DATA_SOURCES.md`
- `docs/data_sources.csv`
- `docs/p6/REMOTE_PUBLICATION_PLAN.md`

本阶段新增交付索引 `reports/p6/P6_DELIVERY_INDEX.md`。索引只指向真实存在的文件；
P7 的 PDF/PPT 未制作，不写入虚假链接。

## 11. 测试与验证结果

本轮实际执行：

```text
./build-pr-cpu-static/bin/Release/test-batch-alloc.exe
```

结果：

```text
tests      : 63
assertions : 456
failures   : 0
exceptions : 0
skipped    : 0
```

基线记录：62 tests / 412 assertions / 0 failures。新增
`batch_threads_predicate` 贡献 42 条执行期断言。

本轮没有修改生产源码，因此没有重新运行 P1～P6 性能实验；性能数字复用已记录的
P5/P6 原始结果，没有重新生成或覆盖原始数据。

归档验证使用 Python `zipfile` 计算五个文件的 Git blob SHA，全部 MATCH。Markdown
链接、CSV 可读性和图片引用在提交前按仓库现有文件检查；不删除任何失败日志或负结果。

## 12. Git 提交记录

资料仓库当前 HEAD（提交前）：

```text
b9efa26da0943e68626ff769899d674f34515891 docs: record P6 final commit hash
```

P6-I 主提交：

```text
0f442465af0c11c926b2f6fd68d56424cf2caf7e docs: complete P6 release preparation materials
```

该提交包含 P6-I 文档、PR 材料、源码归档、交付索引、P6-V 审查材料和必要的一致性
修正，共 22 个文件。本文件中的 SHA 是在主提交之后回填的；回填及后续校订提交可由
`git log --oneline -3` 查看。没有 push。

核心仓库：

```text
fix/multi-sequence-decode-threadpool
8f85082d29315553268693c570473cdf52484570
```

未修改、未 rebase、未 push。

## 13. 未解决事项

| 事项 | 证据 | 是否阻塞发布 | 需要用户做什么 |
|---|---|---|---|
| Fork 是否存在、是否有写权限 | SSH publickey 失败；HTTPS 超时 | 阻塞 push/PR | 在有凭据环境核实 Fork 与远程分支 |
| 贡献分支是否已远程存在 | 未验证 | 阻塞 push 前的冲突判断 | 运行 `git ls-remote origin` |
| Commit 作者真实性/公开意愿 | 作者为 `alythynne502-hash <alythynne502@gmail.com>` | 阻塞正式提交 | 确认身份与邮箱公开授权 |
| 是否创建上游 Issue | 无同题 Issue；#34084 相关但不同 | 可能阻塞 bug-fix PR | 决定是否创建并关联 |
| rebase 与 SHA 变化 | 父提交落后于最近观察 master | 阻塞正式提交 | 授权 rebase 并接受重测/重归档 |
| 资料仓库顶层许可证 | 当前无 `LICENSE` | 阻塞资料仓库公开 | 选择许可证或明确不公开 |
| 远程 push/PR/Release | 未授权 | 阻塞发布 | 审阅本报告后明确授权范围 |

## 14. 需要用户操作的事项

1. 确认 GitHub 登录身份、Fork 是否存在、是否有写权限。
2. 确认作者姓名/邮箱是否正确，以及是否允许公开。
3. 决定是否创建同题 Issue，或是否接受在无 Issue 情况下提交。
4. 确认是否允许 rebase 到最新 `upstream/master`；rebase 会改变
   `8f85082d2`，需要重新运行测试并更新材料中的 Commit 引用。
5. 决定课程资料仓库的顶层许可证与公开范围。
6. 明确是否 push 核心贡献分支、是否创建 PR、是否 push 资料仓库。
7. 如要发布，先在有凭据环境重新搜索重复 Issue/PR，并确认当前 master 仍需要该修复。
8. 不执行 force-push；如远程分支冲突，停止并人工处理。

## 15. 最终发布建议

建议按以下顺序进行：

1. 用户审阅本报告、`PR_DESCRIPTION.md` 和 `P6_I3_ISSUE_LINKAGE.md`。
2. 在具备 GitHub 凭据的环境核实 Fork 与最新 `upstream/master`。
3. 决定 Issue 关联与作者公开授权。
4. 在最新 master 上 rebase，重新构建、运行 `test-batch-alloc` 和功能烟测。
5. 如 rebase 改变 SHA，重新生成源码归档并更新 PR 材料中的 Commit 引用。
6. 用户明确授权后，再 push 分支、创建 Issue/PR。
7. 不把本报告中的准备状态当作上游已接受、已审核或已合并。

当前结论：P6-I 的本地交付已经完成，可以交给用户做最终发布审批；远程发布尚未执行。

```text
P6_I_STATUS = P6_I_COMPLETE_READY_FOR_USER_PUBLICATION_APPROVAL
```
