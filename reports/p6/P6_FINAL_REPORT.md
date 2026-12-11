# P6 最终报告：工程复现、上游贡献准备与最终审查

- 日期：2026-12-11
- 阶段：P6-0 至 P6-H
- 状态：`P6_LOCAL_COMPLETE_READY_FOR_PUBLICATION`
- 边界：未 push、未创建 fork/PR/issue、未发布 release、未改变仓库可见性、
  未上传模型或数据；未进入 P6-I 或 P7。

## 1. P6 研究与工程目标

P6 的目标不是继续扩大性能收益，而是把 P1–P5 的工程结果变成可独立
复现、可审查、可供上游评估的交付：

1. 复核 P5 的计数、统计与主张，保留负结果和未定论项。
2. 审计 `llama_ubatch` 语义，验证 P5 判据的正确性与残余边界。
3. 调查上游当前实现、相关 issue/PR 与贡献规范。
4. 在独立 worktree 中生成最小补丁并补充原生回归测试。
5. 独立构建、真实推理、统计复算，记录最新上游的实际方向。
6. 整理资料仓库、数据来源、许可证、课程文档与论文资产。
7. 准备英文 PR 材料，但不擅自发布。
8. 做发布前审查，生成远程发布计划和最终报告。

## 2. 课程提交要求

任务书评分项：

| 评分项 | 占比 | 本阶段对应 |
|---|---:|---|
| 优化效果 | 35% | P2–P5 原始与正式配对结果，保留负结果 |
| 代码质量与可复现 | 30% | 构建/运行脚本、测试、README、复现指南 |
| 项目报告 | 25% | 阶段 Markdown 报告；最终 PDF/PPT 属 P7 |
| 提交规范 | 10% | Git、数据来源、许可证记录；PR/顶层许可待定 |
| PR 被上游合并 | +10% | 无 PR/Review/Merge，不声称加分 |

本报告不填写预计得分，不把 P7 尚未生成的文件标为完成。

## 3. P5 遗留问题审查

P6-0 从未修改的原始 CSV 复算：

- 65 个配对单元、130 个单侧正式测量窗口、320 条请求；
- 唯一 window_id 130、唯一 request_id 320，失败窗口/请求 0；
- “130 个配对窗口”是层级混用，应写“65 对、130 个窗口、320 请求”。
- P5 共记录 260 个正式窗口：主实验 130、最终消融 80、稳定性 50；
  泛化 128 行与质量材料是辅助证据，不是独立 server 窗口。

H2（t16/tb8）是独立批次、不同样本子集，不是主实验数据的另一种统计。
H2 np4 的 5 对 CI 0.791–1.132 很宽，单窗后台抢占是主因；结论保持
“未定论”，不合并、不否证主实验。

统计实现记录：bootstrap 对偶数样本取上中位数，点估计用线性插值；两种
常见定义导致极小的口径差异，当前 CI 仍排除 1，P6 不因看到结果而更换
口径，只记录。若未来重写分析器，应统一两者。

P5 最终报告做了 3 处措辞修正（“无回退”等改为“未检测到明确…”），
原始数据和结论未变。`P5_B_MAIN_EXPERIMENT.md` 第 179、195 行仍有
“无回归”历史措辞，因不在 P6-0 允许修改清单内而保留，并在
`results/p6/p5_audit/claims_review.csv` 标记。

## 4. 核心源码语义分析

P6-A 审计了 `llama_ubatch` 字段与切分路径：

- 两个恒等式：
  `n_tokens == n_seq_tokens * n_seqs`；
  `n_seqs_unq <= n_seqs`。
- `split_simple`、`split_equal`、`split_seq` 的构造方式不同；
  `split_simple` 在单流路径下不会把“序列关联数”暴露为单序列 token 数。
- 上游 `n_tokens > 1` 只判断行数，无法区分“多序列各一 token”的 decode。
- P5 `n_tokens > n_seqs_unq` 修复纯多序列 decode，但对共享 token 仍会
  假阴性：共享行 `{0,1}` 加 `{0}` 时 `n_tokens = n_seqs_unq = 2`，而
  序列 0 有两个 token。
- P6 判据 `n_seq_tokens_total > n_seqs_unq`，其中
  `n_seq_tokens_total = sum_i n_seq_id[i]`。设 `m_s` 为包含序列 s 的行数，
  则左边为 `sum_s m_s`，右边为 `|{s : m_s >= 1}|`；不等式成立当且仅当
  存在 `m_s > 1`。

该边界可通过公共 `llama_batch` API 到达；HTTP server 不会自然产生共享
token 布局，因此 P5 服务器场景没有覆盖它。

## 5. 共享序列边界测试

- 源码探针：`scripts/p6/probe_shared_seq.cpp`，CPU，`n_ctx=2048`、
  `n_batch=2048`、`n_ubatch=512`、`n_seq_max=4`、`t=8`、`tb=16`、
  `kv_unified=true`。
- 两个布局：4 行均为 `{0,1}`；2 行为 `{0,1}`、`{0}`。
- 使用 P5 诊断构建（`8326f614d`，`LLAMA_POOL_DIAG=1`）观察：
  - `shared_prefix`: `n_tokens=4, n_seqs_unq=2, orig_batched=1, opt_batched=1`；
  - `shared_token_plus_one`: `n_tokens=2, n_seqs_unq=2, orig_batched=1,
    opt_batched=0`。
- `opt_batched=0` 是 P5 判据的假阴性；新判据为 `3 > 2`，选择 batch。
- 两个探针 `rc=0`，且诊断行由 `process_ubatch` 打印，证明实际到达该函数。
- P5 日志 650 条 `LLAMA_POOL_DIAG` 未出现 `n_tokens < n_seqs_unq`；
  新判据在 P5 已测纯 decode/prefill 形态上与 P5 判据取值相同，因此
  P5 性能结论不需要改写。

## 6. 上游现状调查

| 项目 | 值 |
|---|---|
| 仓库 | `ggml-org/llama.cpp`，默认 `master` |
| 网页观察最新 master | `d3178706c44cca43ac5f4c37b60715f9aa254938` |
| 最新谓词 | `graph_compute(res->get_gf(), ubatch.n_tokens > 1)` |
| 最新 `llama-batch.h` | 无 `needs_batch_threads()`，无 `n_seq_tokens_total` |
| 本次补丁基线 | `51b2562cd0db941d14dd58b39ccdd84c3ecd1086` |
| 获取方式 | GitHub 网页/raw；`git ls-remote` 失败、SSH fetch `Permission denied` |

最新 master 未修复该路由问题；本地基线落后，正式提交前必须 rebase 并
重新验证。网页观察不是本地 fetch 证据。

## 7. 相关 Issue 与 PR

词法搜索（`n_seqs_unq`、`"multi-sequence decode"`、
`process_ubatch threadpool`、`"n_threads_batch" "decode"`、
`"continuous batching" threadpool`）未发现同一修复。相关但不同：

| 编号 | 类型 | 标题 | 状态 | 关系 |
|---|---|---|---|---|
| #34084 | PR | common: share thread pool when decode and batch differ only in size | open | 共享线程池，不改选择判据 |
| #31516 | Issue | CPU decode slower on Intel hybrid CPUs with GCC >= 14 OpenMP | open | OpenMP spin 策略 |
| #34039 | Issue | multi-stream attention split truncates tail token rows | open | 同用 `n_seqs_unq`，属 attention 切分 |
| #29002 | Issue | hybrid LFM2 co-batching corrupts recurrent state | open | co-batching 状态 |
| #32258 | Issue | iSWA + KV Unified Fails to Find Memory Slots | closed | KV slot 分配 |

词法搜索不能证明不存在；提交前需在最新 master 上重新检查。未创建
issue/PR，未冒充维护者意见。

## 8. 最小贡献补丁

基线 `51b2562cd`，分支 `fix/multi-sequence-decode-threadpool`，本地提交
`8f85082d29315553268693c570473cdf52484570`，5 文件、+136/−6：

- `src/llama-batch.h`：新增 `n_seq_tokens_total` 与
  `needs_batch_threads()`。
- `src/llama-batch.cpp`：debug 初始化、`ubatch_reserve`、`ubatch_add`
  补齐/累计字段；生产 split 路径在既有 `n_seq_id` 循环内累加。
- `src/llama-context.cpp`：调用点改用 helper。
- `src/llama-kv-cache-dsv4.cpp`：合成 raw ubatch 设为 `n_tokens`。
- `tests/test-batch-alloc.cpp`：新增 42 断言测试。

不新增公共 API，不改模型数学、分词、采样、KV 布局、量化数学或 CUDA
kernel。构造点审计见
`results/p6/upstream_patch/ubatch_construction_audit.csv`。

## 9. 原生回归测试

- 基线：62 tests / 412 assertions / 0 failures。
- 补丁：63 tests / 456 assertions / 0 failures / 0 exceptions / 0 skipped。
- 新用例覆盖：单序列单 token、单序列多 token、2/4 序列各一 token、
  多序列多 token、混合 prefill/decode、共享 `{0,1}`、共享 `{0,1}`+`{0}`、
  `ubatch_reserve`。
- `t == tb` 无运行期可观察差异（线程数相同、单池挂接时两池同对象），
  以代码路径和等线程烟测覆盖，不写虚假断言。
- 新测试无法在未打补丁的基线上编译；“修复前失败”由 P5 诊断构建的
  路由日志证明，不是红灯测试。

## 10. 独立构建与复现

P6-D 使用独立 worktree/构建目录：

| 角色 | Commit | 构建 |
|---|---|---|
| 最新上游原版 | `51b2562cd` | CPU 静态 |
| 最新上游补丁 | `8f85082d2` | CPU 静态、CUDA 共享（仅 batched-bench） |
| 课程原版 | `9a278b02` | 既有 CPU/CUDA |
| 课程优化 | `8326f614d` | 既有 CPU/CUDA |

功能冒烟 14 窗口全部有效：课程 5 场景 × 2 版本 + 最新上游 2 场景 ×
2 版本；所有请求 512 prompt / 64 generated，无空输出、无计数不一致。
正式性能 10 窗口全部有效：PM1 24/24、PM2 2/2、PM3 8/8。

首次 CUDA 构建调用因后台 10 分钟时限中止，增量续建成功，日志保留。
最新上游 CUDA 构建没有 `llama-server`，因此最新上游 CUDA 只有功能
证据；CUDA 性能窗口使用课程构建。分析复算 12/12 场景匹配，逐字段
最大绝对差 0.0。

## 11. 最小性能复现实验

| 场景 | 版本对 | 配对 | 原版中位 | 优化中位 | 比值 | 95% CI | 方向 |
|---|---|---:|---:|---:|---:|---|---|
| PM1 CPU 1.7B np4 | 最新上游 | 3 | 27.602 | 27.578 | 1.0120 | [0.9763, 1.0435] | 2 正 1 负 |
| PM2 CPU 1.7B np1 | 最新上游 | 1 | 16.641 | 16.181 | 0.9724 | 不适用 | 0 正 1 负 |
| PM3 CUDA 1.7B np4 | 课程 | 1 | 345.072 | 348.275 | 1.0093 | 不适用 | 1 正 0 负 |

PM1 中性，不能声称复现 P5 的 +4.2%；PM2 是同池场景的单配对噪声；
PM3 只有方向。P4 探索的 +27.9% 与 P5 正式 +4.2% 分列，不合并、不
相乘、不作为最新上游证据。

## 12. 资料仓库整理

- README 重写：研究背景、上游/自有工作区分、环境、快速开始、P1–P6
  入口、结果、限制、上游状态。
- 新增复现指南、依赖清单、数据来源、许可证、开发日志、讨论记录、
  结果导读、评分证据、提交清单。
- 路径可移植：P1/P6 构建脚本从 `$PSScriptRoot` 推导根目录。
- `.gitignore`：模型权重、构建产物、venv、缓存、tmp 忽略；P1/P6
  构建证据按例外归档。
- 论文资产：9 个 CSV（22/86/60/24/80/16/36/80 行）+ `limitations.md`
  + 47 行图索引；全部源路径存在、ID 唯一、图 SHA256 有效。
- 仓库统计：5,442 个受跟踪文件；P6 资料约 8.6 MB；未提交模型。

## 13. 数据与模型来源

`docs/data_sources.csv` 24 条、6 类资产，`check_sources.py` 0 错误
0 警告。主要来源：

- llama.cpp：MIT，课程基线 `9a278b02`、修复 `8326f614`、P6 基线
  `51b2562cd`、补丁 `8f85082d2`。
- Qwen3-1.7B：ModelScope `Qwen/Qwen3-1.7B`，revision
  `980712f58bdf09497308d37d0e30b535064cde04`，Apache-2.0。
- Qwen3-0.6B：ModelScope `Qwen/Qwen3-0.6B`，revision
  `d033240f3f8fbdda767f6c43ba6d856b6871eaa6`，Apache-2.0。
- P1 GGUF：`lmstudio-community/Qwen3-{1.7B,0.6B}-GGUF` 固定 revision；
  GGUF 仓库元数据许可未单独确认。
- WikiText-2 raw test：CC BY-SA 3.0，固定 revision；仓库只保存处理后
  测试文本与来源。
- Python 依赖：numpy/scipy/psutil BSD-3、matplotlib PSF、pytest MIT。
- 模型权重、构建产物、venv 不提交；未上传模型或未确认数据。

## 14. 许可证与分发限制

- llama.cpp MIT；补丁保留上游版权与许可证。
- Qwen3 Apache-2.0；GGUF 转换仓库许可需再分发时核实。
- WikiText-2 CC BY-SA 3.0；需遵守署名/相同方式共享要求。
- 本资料仓库没有顶层 `LICENSE`，默认“保留所有权利”；候选
  Apache-2.0/MIT/CC BY 4.0/不授权待用户确认，P6 未擅自添加。
- 不发布模型权重、第三方原始大数据、构建产物、凭据或个人配置。
- 顶层许可与再分发方式未定，是发布前的阻塞项。

## 15. 课程评分证据对应

`docs/COURSE_GRADING_EVIDENCE.md` 五行表：

| 项 | 状态 |
|---|---|
| 优化效果 35% | 已核实（有条件）；+4.2% 与负/中性结果并存 |
| 代码质量与可复现 30% | 已核实；脚本、测试、README、指南 |
| 项目报告 25% | 待完成（P7 PDF/PPT） |
| 提交规范 10% | 部分核实；PR 链接、顶层许可待定 |
| PR 合并 +10% | 待上游决定；无 PR/Review/Merge |

未填写预计得分，未把 P4 探索值写成正式结果。

## 16. PR 材料

英文材料：

- `PR_TITLE.txt`：fix: select the decode threadpool for multi-sequence
  decode（P6-I 已与 Commit 标题统一）。
- `PR_BODY.md`：问题、现状、修改、正确性、复现、性能、限制、测试、
  相关 issue。
- `MINIMAL_REPRODUCTION.md`：构建、模型、server、四并发、观察、验证。
- `PERFORMANCE_RESULTS.md`：环境、构建、全部 12 条件、最新上游 3 条件、
  泛化负结果、资源波动。
- `REVIEW_GUIDE.md`：11 个技术问答。
- `UPSTREAM_STATUS.md`：仓库/分支/Commit/Fork/PR/Review/Merge。
- `patch_summary.md`、`test_evidence.md`：英文技术摘要与测试证据。

材料不写课程/评分作为贡献理由，不伪造链接、Review 或 Signed-off-by。
所有性能表述以 P5 正式值和 P6 中性值为准。

## 17. 最终回归测试

实际执行：

```text
python scripts/p6/check_sources.py     -> 0 errors, 0 warnings
python -m pytest tests/p6 -q           -> 12 passed
python -m compileall -q scripts/p6 tests/p6 -> COMPILE_OK
git diff --check                       -> rc=0
```

其他检查：

- 核心补丁 `git diff --check` rc=0；5 文件、+136/−6；无无关修改。
- 基线与补丁工作树干净，分支/HEAD 正确。
- 新文本文件未检出 API key、GitHub token、SSH 私钥、密码。
- 无模型权重、exe/dll/obj、tmp、venv 被提交；P6 证据中未检出本机
  绝对路径或个人目录。
- 唯一公开的账号信息是配置中的 GitHub 用户名/邮箱，属提交元数据，
  发布前需用户确认。

## 18. Git 分支与 Commit

资料仓库 `main`：

- `636825a` `fix: clarify paired experiment accounting and ablation analysis`
- `2edff1d` `feat: prepare reproducible course project and upstream contribution`
- `8248020` `docs: add P6 final audit and publication plan`
- 记录本提交号的最终文档提交紧随其后，见 `git log`。

核心仓库：

- `llama.cpp`：分支 `course/qwen3-inference-optimization`，HEAD
  `8326f614d1b0c48e64872dface44e1c115128d3a`。
- `llama-p6-pr`：分支 `fix/multi-sequence-decode-threadpool`，HEAD
  `8f85082d29315553268693c570473cdf52484570`。
- `llama-p6-base`：detached 于 `51b2562cd0db941d14dd58b39ccdd84c3ecd1086`。

所有仓库均未 push；未 force-push、未改写既有历史。核心提交作者为
`alythynne502-hash <alythynne502@gmail.com>`，公开前需用户确认。

## 19. 远程发布计划

`docs/p6/REMOTE_PUBLICATION_PLAN.md` 列出 12 项：Fork、核心/资料目标
仓库、push 分支、PR 上游/base/head、待发布 Commit、公开文件范围、
许可证待确认、重复 PR 风险、用户需确认操作。关键边界：

- 贡献分支必须 rebase 到最新 master 并重新测试。
- 上游 bug-fix PR 通常要求关联 issue，当前任务书禁止创建 issue；
  这是提交前的阻塞项。
- 顶层许可证未定。
- 未验证 Fork 是否存在或可创建。
- 不 force-push；远程冲突停止并人工处理。
- 本次未执行任何远程操作。

## 20. 未解决问题

1. 资料仓库顶层许可证待用户选择。
2. 上游 issue/PR 关联方式待用户决定。
3. 贡献分支落后于最新 master，需 rebase 后重测。
4. 最新上游 PM1 为中性，不能声称复现 +4.2%。
5. P5 H2（t16/tb8）未定论。
6. H4 的 0.954 是配置与修复混合效应，不能完全归因补丁。
7. Q5_K_M/Q3_K_M 负结果与 CUDA 中性结果保留，机制未做 kernel 级解释。
8. P5 bootstrap 中位数定义与点估计不完全一致，当前结论不受影响，
   未来分析器应统一。
9. `P5_B_MAIN_EXPERIMENT.md` 两处“无回归”历史措辞保留，最终报告已
   修正。
10. 单机、共享环境，无跨日重复与 Nsight 级 profiler。
11. 最新上游 CUDA 未产出 server，只有功能烟测。
12. P7 的 PDF/PPT 与最终提交尚未生成。

## 21. P7 所需资产与剩余任务

- 基于 P1–P6 报告与 `results/p6/paper_assets/` 生成最终课程 PDF。
- 生成答辩 PPT，包含问题、方法、12 条件表、负结果、P6 中性复现、
  限制与贡献边界。
- 补充 `figure_index.csv` 中选定图的最终排版与图注。
- 完成顶层许可证选择与仓库可见性决定。
- 用户授权后执行 P6-I：核实 Fork、push 分支、rebase、创建 issue/PR；
  当前一律不执行。
- 保存实际 PR/Review/Merge 链接与状态，更新评分证据；未合并不得
  计 +10%。
- 如继续研究：统一 bootstrap 中位数定义、补做最新上游 CUDA server
  复现、增加跨日重复与 profiler 证据。

## 最终状态

```text
P6_LOCAL_COMPLETE_READY_FOR_PUBLICATION
```

含义：P6-0 至 P6-H 的本地研究、补丁、复现、资料、PR 材料与审查均已完成；
没有执行任何远程发布；在用户确认许可证、Fork、issue 关联和推送范围后，
才可进入 P6-I。当前不是 `P6_COMPLETE`。
