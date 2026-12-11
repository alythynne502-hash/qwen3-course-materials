# P6-I 课程材料交付索引

- 日期：2026-12-11
- 范围：P6-I 发布准备与最终交付
- 说明：所有路径均为课程资料仓库内的真实相对路径；没有为缺失文件编造链接。

## 1. 核心交付

| 类别 | 文件 | 说明 |
|---|---|---|
| 核心源码归档 | `releases/p6/p6-source-8f85082.zip` | 从 Commit `8f85082d29315553268693c570473cdf52484570` 直接生成的源码归档（`git archive`，5,393 个条目） |
| 技术报告 | `reports/p6/P6_FINAL_REPORT.md` | P6-0～P6-H 的核心技术实现、测试、性能与限制 |
| P6-I 最终报告 | `reports/p6/P6_I_FINAL_REPORT.md` | P6-I 发布准备、许可证、Fork、Issue、作者、PR、归档与审计 |
| 开发记录 | `docs/DEVELOPMENT_LOG.md` | 阶段执行记录 |
| 技术讨论 | `docs/DISCUSSIONS.md` | 技术问题讨论 |
| 结果导读 | `docs/RESULTS_GUIDE.md` | 实验结果阅读指南 |
| 版本审查 | `reports/p6/P6_VERSION_RECONCILIATION.md` | P6-V1/V2 源码版本核查 |
| 源码差异 | `reports/p6/p6_source_diff_review.md` | 五文件差异审查 |
| 提交清单 | `reports/p6/p6_commit_file_inventory.csv` | Commit 文件清单 |
| ubatch 路径 | `reports/p6/p6_ubatch_path_reconciliation.csv` | 构造路径与字段维护核查 |
| 测试审查 | `reports/p6/p6_test_reconciliation.md` | 42 条新增执行期断言与 63/456 证据 |
| PR 正文 | `reports/p6/PR_DESCRIPTION.md` | 可直接用于上游 PR 的英文正文 |
| PR 评审问答 | `reports/p6/PR_REVIEW_QA.md` | 英文技术问答 |
| PR 复现 | `reports/p6/PR_REPRODUCTION.md` | 构建、测试、server 复现步骤 |
| PR 性能摘要 | `reports/p6/PR_PERFORMANCE_SUMMARY.md` | P5/P6、CPU/CUDA、单请求/多请求与负结果 |
| 许可证审查 | `reports/p6/P6_I1_LICENSE_REVIEW.md` | 上游 MIT 与资料仓库许可证边界 |
| 远程审查 | `reports/p6/P6_I2_REMOTE_REPOSITORY_REVIEW.md` | upstream/origin/Fork 的实际可访问性 |
| Issue 关联 | `reports/p6/P6_I3_ISSUE_LINKAGE.md` | 真实相关 PR #34084 与无同题 Issue 的结论 |
| Git 贡献审查 | `reports/p6/P6_I4_GIT_CONTRIBUTION_REVIEW.md` | 分支、作者、rebase 判断 |
| 仓库审计 | `reports/p6/P6_I0_REPOSITORY_AUDIT.md` | 两个仓库的 HEAD、分支、工作区与材料清单 |

## 2. 发布准备材料（草稿/证据）

| 类别 | 文件 | 说明 |
|---|---|---|
| 远程发布计划 | `docs/p6/REMOTE_PUBLICATION_PLAN.md` | 远程操作前的用户确认项；未执行任何远程操作 |
| 上游状态 | `docs/p6/pr/UPSTREAM_STATUS.md` | 上游、分支、Commit、Fork、PR、Review、Merge 状态 |
| 英文 PR 草稿 | `docs/p6/pr/PR_BODY.md` | P6-G 草稿；P6-I 已同步标题与关联信息 |
| PR 标题 | `docs/p6/pr/PR_TITLE.txt` | 已与 Commit 标题统一 |
| 最小复现 | `docs/p6/pr/MINIMAL_REPRODUCTION.md` | P6-G 的详细复现材料 |
| 性能原始材料 | `docs/p6/pr/PERFORMANCE_RESULTS.md` | 完整 12 条件与最新上游复现 |
| 评审指南 | `docs/p6/pr/REVIEW_GUIDE.md` | P6-G 评审问答；P6-I 已同步关联信息 |
| 测试证据 | `docs/p6/pr/test_evidence.md` | 原生测试、构造点、CUDA 烟测 |
| 补丁摘要 | `docs/p6/pr/patch_summary.md` | 五文件补丁与语义证明 |

## 3. 数据与许可证

| 类别 | 文件 | 说明 |
|---|---|---|
| 许可证登记 | `docs/LICENSES.md` | llama.cpp MIT、第三方依赖、资料仓库待决许可证 |
| 数据来源 | `docs/DATA_SOURCES.md` | 源码、模型、数据、提示词与依赖来源 |
| 资产登记 | `docs/data_sources.csv` | 24 条资产、固定字段的机器可读记录 |
| 源码许可证 | `llama-p6-pr/LICENSE` | 上游 MIT；不在本资料仓库内，路径为同级工作树 |

## 4. 归档校验记录

```text
archive:        releases/p6/p6-source-8f85082.zip
source commit:  8f85082d29315553268693c570473cdf52484570
entries:        5,393
size:           about 41 MiB
five files:     src/llama-batch.h, src/llama-batch.cpp,
                src/llama-context.cpp, src/llama-kv-cache-dsv4.cpp,
                tests/test-batch-alloc.cpp
blob check:     all five archive members match the commit blobs
```

归档从 Git 对象生成，未从其他工作树手工拼接，也未混入课程优化分支。归档不包含
模型权重、构建产物、虚拟环境、凭据或临时实验文件；上游原本跟踪的小型测试词表
文件保留。

## 5. 未纳入本索引的材料

- P7 的 PDF/PPT 尚未制作；本阶段只整理 P7 所需素材。
- 模型权重、GGUF 构建产物、虚拟环境与凭据不在仓库内。
- 远程 PR/Issue/Review/Merge 链接尚不存在；不得在索引中伪造。
