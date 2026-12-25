# 上游贡献状态

截至 2026-12-25，Issue #34648 和 PR #34649 均处于开放状态。PR 已向代码所有者请求审阅，合并加分为 0。检查页可见 Labeler 通过，完整 CI 结果需以当前 GitHub 检查页为准。[Issue](https://github.com/ggml-org/llama.cpp/issues/34648) · [PR](https://github.com/ggml-org/llama.cpp/pull/34649) · [Checks](https://github.com/ggml-org/llama.cpp/pull/34649/checks)

| 版本 | 提交范围 | 已有证据 |
| --- | --- | --- |
| 课程候选 | `9a278b02b → 8326f614d` | P5 使用同源自量化模型，CPU l512 np4 配对聚合吞吐 +4.17% |
| 历史最终补丁 | `51b2562cd → 8f85082d2` | 5 文件 `+136/−6`，63 用例、456 断言、0 失败。预构建 GGUF 的 PM1 为 3 对，CI 跨 1 |
| 初次上游 PR，2026-12-14 | `0f8f3d7b9 → aaa19def6` | 首次提交 Issue 与 PR，历史原生测试为 63/456/0 |
| 当前上游 PR，2026-12-25 | `237d04487 → 8c11ad2b9` | 5 文件 `+135/−6`，本地 MSVC Release 静态测试 64 用例、486 断言、0 失败。同源 GGUF CPU 10 对复测比值 1.0456，区间跨 1 |

当前 PR 提交的实际父版本为 `237d04487`。公开 PR 时间线保存了从 `aaa19def6` 更新到 `8c11ad2b9` 的记录，历史补丁仍有独立归档分支。各实验数据和原生测试均按对应版本报告。[历史补丁](../source/patches/P6_final.patch) · [当前源码差异](https://github.com/ggml-org/llama.cpp/pull/34649/files) · [当前原生测试记录](../report/meta/pr34649_native_tests.json)

当前 PR 同源复测为 7 正 3 负，95% CI [0.9998, 1.0560]，`p=0.083984`。原版与补丁版的窗口起始背景 CPU 中位数为 67.5% 和 49.3%，保留为归因的限制。[实验记录](../results/p8/PR34649_cpu_l512_np4/)
