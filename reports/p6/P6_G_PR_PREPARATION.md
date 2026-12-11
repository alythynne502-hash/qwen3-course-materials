# P6-G 上游 PR 材料准备报告

- 阶段：P6-G
- 日期：2026-12-11
- 范围：英文上游 PR 材料、复现、性能、评审问答与状态记录
- 状态：`P6_G_COMPLETE`（材料完成；未 push、未创建 issue/PR）

## 1. 交付物

| 文件 | 内容 |
|---|---|
| `docs/p6/pr/PR_TITLE.txt` | `Fix threadpool selection for multi-sequence decode ubatches` |
| `docs/p6/pr/PR_BODY.md` | Problem / Current behavior / Proposed change / Correctness / Reproduction / Performance / Limitations / Tests / Related issues |
| `docs/p6/pr/MINIMAL_REPRODUCTION.md` | 构建、模型获取、server 启动、`-t/-tb`、四并发请求、观察路由、验证修复；不依赖课程仓库绝对路径 |
| `docs/p6/pr/PERFORMANCE_RESULTS.md` | 环境、编译、Commit、模型、负载、配对统计、全部 12 条件、最新上游 3 条件、负结果、资源波动 |
| `docs/p6/pr/REVIEW_GUIDE.md` | 11 个问题的技术回答，基于源码与实测 |
| `docs/p6/pr/UPSTREAM_STATUS.md` | 上游/分支/Commit/Fork/PR/Review/Merge 的实际状态 |
| `docs/p6/pr/patch_summary.md` | 英文补丁摘要、语义证明、5 文件修改、构造点审计 |
| `docs/p6/pr/test_evidence.md` | 英文测试证据、覆盖表、`t==tb` 说明、修复前诊断、CUDA 烟测 |
| `docs/p6/pr/reproduction.md` | P6-C 既有中文复现记录（保留） |

## 2. 标题选择

采用任务书首选：

```text
Fix threadpool selection for multi-sequence decode ubatches
```

理由：上游代码注释与批量切分语义都把“同一序列多个 token”作为 batch
线程池条件，当前 `n_tokens > 1` 对纯多序列 decode 产生错误路由，属于
行为缺陷；P6-B 未发现该行为是有意设计。材料中仍避免把“bug”说得
比证据更强，正文以条件、反例和测试说明。

## 3. 内容核验

- 问题描述：`n_tokens` 是行数，不是单序列 token 数；两/四序列各一
  token 时原判据为真，选择 batch 池。
- 共享 token：新增判据 `n_seq_tokens_total > n_seqs_unq`，并用
  `sum_s m_s` 与 `|{s : m_s >= 1}|` 证明等价于“存在某序列多 token”。
- 修改范围：5 文件、+136/−6；不新增公共 API，不改模型数学、分词、
  采样、KV 布局或量化代码。
- 正确性：单序列 decode、单序列 prefill、2/4 序列 decode、多序列
  prefill、混合 prefill/decode、共享 token 两种边界、`ubatch_reserve`
  均由原生测试覆盖；`t==tb` 以代码路径与等线程烟测覆盖，不虚构断言。
- 性能：PR 正文引用固定版本的 +4.2%（CPU l512 np4，CI [1.012, 1.074]，
  10/10）、TPOT −7.2%、E2E −4.0%；同时明确最新上游 PM1 1.0120
  [0.9763, 1.0435] 为中性，不能声称复现 +4.2%。
- 限制：工作负载/线程配置依赖、低比特负结果、CUDA 无明确收益、
  单机共享环境、H2 消融未定论、共享 token 未做端到端模型基准。
- 相关 issue：未验证到同一 issue/PR，材料明确写 none，不伪造链接。
- 未使用 P4 的 +27.9% 作为唯一或主要证据；仅在性能文档中标注为
  探索性、不用于主张。

## 4. 复现材料核验

- 构建：给出基线/补丁两个 worktree 与静态测试、server 构建命令。
- 模型：Qwen3-1.7B Q4_K_M（ModelScope repo/revision/file），并给出
  0.6B 小模型选项；不提交权重。
- server：`-c 16384 -np 4 -t 8 -tb 16 -b 2048 -ub 512`，两端口。
- 并发：提供仅用 Python 标准库的四请求脚本，聚合吞吐计算明确。
- 观察：给出临时 `LLAMA_LOG_INFO` 插桩与调试器断点两种方式；明确
  插桩不属于 PR，避免把调试代码带入上游。
- 验证：原生测试为确定性检查；性能为辅助证据；明确单配对不足。
- 路径：全部为占位符或相对路径，不含本机绝对路径。

## 5. 语言与规范

- 六个 PR 主文件及 `patch_summary.md`、`test_evidence.md` 均为英文。
- 未出现课程、评分、加分作为贡献理由；`UPSTREAM_STATUS.md` 只记录
  实际状态，不再提课程加分。
- 未写 Signed-off-by、未冒充维护者或用户身份。
- 未添加未经确认的 issue/PR/Review 链接。

## 6. 与实际状态的边界

- 上游仓库：`ggml-org/llama.cpp`；目标分支 `master`。
- 基线 `51b2562cd`；本地补丁提交 `8f85082d2`。
- 观察到的 master `d3178706c` 仍是原判据，但仅网页查看，未 fetch。
- Fork URL 仅是本地配置的 SSH remote，未验证、未 push。
- PR/Review/Merge 均不存在；不得在课程评分中计 +10%。
- 正式提交前必须 rebase 到最新 master 并重跑构建/测试。

## 7. 验证命令

```text
grep -Rni "course|grade|评分" docs/p6/pr/*.md   # 上游材料无结果
grep -Rni "D:\\|C:\\|Users\\HP" docs/p6/pr/*.md  # 无绝对路径
```

实际检查：英文 PR 材料无课程/评分措辞，无本机绝对路径；文件链接均
指向同目录文档。

## 8. 状态

`P6_G_COMPLETE`。下一步 P6-H 做发布前最终审查与本地提交；不进入
P6-I/P7，不 push，不创建 PR。
