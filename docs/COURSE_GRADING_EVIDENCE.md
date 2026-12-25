# 课程评分证据索引

课程要求依据《计算机组成与体系结构》第 8 讲第 68–70 页及最终提交说明。答题框文本与附件见 [提交说明](../SUBMISSION_README.md)。

| 评分项 | 主要证据 | 结果与适用范围 |
| --- | --- | --- |
| 优化效果 35% | [架构测量](../results/p2/)、[量化结果](../results/p3/)、[候选配对窗口](../results/p5/main/window_metrics.csv)、[历史最终补丁复现](../results/p6/reproduction/performance/) | 候选版 CPU l512 np4 窗口聚合输出吞吐配对比值 1.0417，10/10 同向，校正后 CI [1.0118, 1.0660]。历史最终版 PM1 为 3 对，CI 跨 1 |
| 代码质量与可复现 30% | [三级复现指南](../QUICK_START.md)、[统一入口](../run.py)、[当前原生测试](../report/meta/pr34649_native_tests.json) | 资料库单独运行 227 通过、9 跳过，配套模型与核心源码在位为 236 通过。当前 PR 原生测试 64 用例、486 断言、0 失败 |
| 项目报告 25% | [正式模板 PDF](../report/course_project_report.pdf)、[扩展技术报告](../report/report.pdf) | 正式模板六节，扩展报告给出方法、完整实验与参考文献。正式报告和答题框可直接校验 |
| 提交规范 10% | [核心课程分支](https://github.com/alythynne502-hash/llama.cpp/tree/course/qwen3-inference-optimization)、[资料库历史](https://github.com/alythynne502-hash/qwen3-course-materials/commits/main/)、[数据台账](data_sources.csv)、[第三方声明](../THIRD_PARTY_NOTICES.md)、[讨论记录](DISCUSSIONS.md) | 上游、核心 Fork 与资料库公开。数据记录包含版本、采集与处理口径 |
| 上游 PR 合并 +10% | [Issue #34648](https://github.com/ggml-org/llama.cpp/issues/34648)、[PR #34649](https://github.com/ggml-org/llama.cpp/pull/34649)、[上游版本沿革](UPSTREAM_CONTRIBUTION_STATUS.md) | PR 开放，合并加分为 0 |

组员身份以正式模板报告封面为准。贡献评阅使用上表链接中的真实提交、PR、实验记录和报告章节，份额由课程评阅核定。
