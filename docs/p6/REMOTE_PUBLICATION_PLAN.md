# 远程发布计划

本文件只是计划。P6 期间未执行任何远程操作：没有 push、force-push、
fork、PR、issue、release、可见性修改或数据上传。所有 URL 均需在用户
授权后重新核实。

## 1. 拟使用的 GitHub Fork

| 用途 | 账号/仓库 | 当前状态 |
|---|---|---|
| 核心仓库 Fork | `alythynne502-hash/llama.cpp` | 仅在本地配置为 `origin`，未验证远端是否存在、未 push |
| 资料仓库 Fork | `alythynne502-hash/qwen3-course-materials` | 仅在本地配置为 `origin`，未验证、未 push |

## 2. 目标核心仓库

`ggml-org/llama.cpp`，上游 `master`。本地 `upstream` 配置为
`ssh://git@ssh.github.com:443/ggml-org/llama.cpp.git`；未 fetch 最新提交。

## 3. 目标资料仓库

`alythynne502-hash/qwen3-course-materials`（拟议）。当前仓库只有本地
`main`，没有已验证的远程副本。

## 4. 拟 Push 分支

核心仓库：

- `course/qwen3-inference-optimization`，HEAD
  `8326f614d1b0c48e64872dface44e1c115128d3a`（课程实验优化分支）。
- `fix/multi-sequence-decode-threadpool`，HEAD
  `8f85082d29315553268693c570473cdf52484570`（上游贡献分支，基于
  `51b2562cd`）。

资料仓库：

- `main`，HEAD 至少包含 `2edff1d`（P6 资料与贡献准备）与 `8248020`
  （最终审查与发布计划）；记录提交号的文档提交紧随其后，见 `git log`。

## 5. 拟创建 PR 的上游仓库

`ggml-org/llama.cpp`。PR 从一个经过验证的 Fork 的
`fix/multi-sequence-decode-threadpool` 指向 `master`。

## 6. PR base 分支

`master`。提交前必须 rebase 到当时最新 master，重新构建并重跑原生
测试与功能烟测。

## 7. PR head 分支

`alythynne502-hash:fix/multi-sequence-decode-threadpool`（拟议）。
需确认 Fork 归属与分支名未被占用。

## 8. 实际待发布 Commit

| 仓库 | Commit | 内容 | 状态 |
|---|---|---|---|
| 核心 | `8326f614d` | 课程实验版 1 行判据 + 注释 | 仅本地 |
| 核心 | `8f85082d2` | 5 文件补丁 + 42 断言测试 | 仅本地 |
| 资料 | `2edff1d` + `8248020`（记录提交号的最终文档提交紧随其后） | 文档、脚本、测试、原始/派生数据、报告 | 仅本地 |

核心补丁的父提交为 `51b2562cd`，不是最新 master；发布前必须 rebase，
rebase 后 Commit 号会变化，需重新记录。

## 9. 预计公开的文件范围

核心 PR：

- `src/llama-batch.h`
- `src/llama-batch.cpp`
- `src/llama-context.cpp`
- `src/llama-kv-cache-dsv4.cpp`
- `tests/test-batch-alloc.cpp`

不含课程数据、报告、模型、日志、构建产物、个人配置。

资料仓库：

- `README.md`、`requirements.txt`
- `docs/`（数据来源、许可证、复现、开发日志、讨论、结果导读、评分证据、
  提交清单、P6 文档与 PR 材料）
- `configs/p1`–`configs/p6`
- `scripts/p1`–`scripts/p6`
- `tests/p1`–`tests/p6`
- `results/p1`–`results/p6`（原始/派生数据、图、构建与测试日志；
  `tmp/` 已忽略）
- `reports/p1`–`reports/p6`

不包含模型权重、虚拟环境、`.exe/.dll/.obj` 等构建产物、`tmp/` 缓存。

## 10. 许可证待确认事项

- 本资料仓库顶层许可证尚未确定；当前没有 `LICENSE`，默认“保留所有
  权利”。必须在公开前由用户决定（Apache-2.0 / MIT / 文档 CC BY 4.0 /
  不授权）。
- llama.cpp 为 MIT，核心补丁保留上游许可证与版权声明。
- Qwen3 模型为 Apache-2.0；GGUF 转换仓库的元数据需在再分发时核实。
- WikiText-2 raw test 为 CC BY-SA 3.0；仓库只保存处理后的测试文本与
  来源记录，需确认再分发方式。
- Python 依赖为 BSD-3/PSF/MIT 等；`requirements.txt` 只列版本，不
  vendoring 源码。
- 不发布模型权重；不发布未确认许可的第三方数据。

## 11. 是否存在重复 PR 风险

- P6-B 的词法搜索未发现同一判据修复的 issue/PR；最新观察到的 master
  仍为 `ubatch.n_tokens > 1`。
- 词法搜索不能证明绝对不存在；提交前必须在最新 master 上重新搜索
  issue/PR、检查 `git log`，并确认贡献分支已 rebase。
- 上游贡献规范要求 bug-fix PR 关联可复现 issue；当前没有创建 issue，
  这是提交前的阻塞项。
- 若上游已用其他方式修复，应停止 PR，改为引用上游修复。

## 12. 用户需要确认的操作

1. 确认 GitHub 登录身份与两个 Fork 是否存在/可创建。
2. 确认是否公开个人 Commit 作者姓名与邮箱（核心提交当前包含
   `alythynne502-hash <alythynne502@gmail.com>`）。
3. 确认资料仓库顶层许可证选择。
4. 确认是否 push 课程分支与资料仓库；是否将资料仓库设为公开。
5. 确认是否创建上游 issue（任务书当前禁止；上游 bug-fix PR 通常需要）。
6. 确认 PR 标题、正文、性能表述和“最新上游中性”结论。
7. 确认是否允许把 commit 作者信息与仓库链接写入课程材料。
8. 确认 rebase 后重新构建/测试的安排。
9. 确认发布范围不含模型、原始第三方数据或其他受限资产。
10. 明确禁止 force-push；如远程分支冲突，应停止并人工处理。
11. 确认 P7 的 PDF/PPT 尚未生成，发布资料仓库时如实标注。
12. 确认发布后是否需要保存 PR/Review 链接与状态，用于课程提交。

## 执行边界

本次只生成计划，不执行以上任何远程操作。P6-I 需用户显式授权后另行
执行；P7 不在本阶段范围。
