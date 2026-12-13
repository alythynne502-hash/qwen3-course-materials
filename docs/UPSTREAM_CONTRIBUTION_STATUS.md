# 上游贡献状态

生成日期：2026-12-13

## 状态

| 项目 | 状态 | 证据 |
|---|---|---|
| 本地补丁 | 已完成 | `8f85082d29315553268693c570473cdf52484570`，5 文件，+136/−6 |
| 原生测试 | 已完成 | 63 用例 / 456 断言 / 0 失败 |
| 补丁导出 | 已完成 | `source/patches/P6_final.patch` |
| 贡献材料 | 已准备 | `reports/p6/PR_DESCRIPTION.md`、`PR_REVIEW_QA.md`、`PR_REPRODUCTION.md`、`PR_PERFORMANCE_SUMMARY.md` |
| Fork | 未验证 | 未执行 fork 创建或远程检查 |
| 远程 push | 未执行 | — |
| Issue | 未创建 | 任务约束禁止 |
| PR | 未创建 | 任务约束禁止 |
| Review / Merge | 未发生 | — |
| 合并加分 | 当前不可申报 | 无上游合并记录 |

## 边界

- 本地 Commit 不得描述为已合并、已接受或已提交 PR。
- P6 性能收益未被确认；原生测试通过只证明语义与测试覆盖，不证明性能收益。
- 不得把 P5 候选判据的收益归给 P6 最终补丁。
- 上游若要求 bug-fix PR 关联可复现 issue，需要用户后续授权并执行远程操作。

## 后续人工步骤

1. 确认目标 fork 与远程仓库；
2. 在授权后 push `fix/multi-sequence-decode-threadpool`；
3. 按上游模板创建 Issue / PR（如允许）；
4. 回应 Review，补充基线、测试与性能边界；
5. 只有出现真实合并记录后，才能更新“已合并”状态。
