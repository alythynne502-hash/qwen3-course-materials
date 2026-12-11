# P6 补丁源码版本一致性核查

核查日期：2026-12-11 17:20 +0800

核查对象：`8f85082d29315553268693c570473cdf52484570`

工作树：`D:\Qwen3-course-project\llama-p6-pr`，分支 `fix/multi-sequence-decode-threadpool`

## 0. 最终判定

**分类 A（高置信）：独立审查所依据的五文件源码版本错误；实际 Commit 正确。**

- 指定 Commit 包含报告所述的全部五处修改。
- 审查观察到的五个“缺失”特征与父提交 `51b2562cd0db941d14dd58b39ccdd84c3ecd1086`（`llama-p6-base`）完全一致。
- 审查观察到的 `ubatch.n_tokens > 1` 也出现在上游原始版本 `b12855`；但两者都不是指定 Commit。
- 由于送审文件包不在当前工作区，无法给出送审文件本身的 SHA-256；分类依据是内容签名，而不是上传包哈希。
- 在取得实际 Git 对象后，**源码审计在指定 Commit 上通过**。此前基于旧文件的失败结论不适用于该 Commit。

## 1. P6-V1：Git 对象与工作区

| 检查项 | 实际结果 |
|---|---|
| 工作树 | `llama-p6-pr` |
| 分支 | `fix/multi-sequence-decode-threadpool` |
| HEAD | `8f85082d29315553268693c570473cdf52484570` |
| Commit 类型 | `commit` |
| 父提交 | `51b2562cd0db941d14dd58b39ccdd84c3ecd1086` |
| 作者/日期 | `alythynne502-hash <alythynne502@gmail.com>`，2026-12-11 14:40:31 +0800 |
| Subject | `fix: select the decode threadpool for multi-sequence decode` |
| 工作区状态 | `git status --short` 为空 |
| 五文件是否在 Commit 树中 | 是，`git ls-tree` 全部命中 |
| Commit 差异范围 | 5 文件，+136/−6 |
| Commit 与工作区差异 | `git diff --quiet 8f85082d... -- <五文件>` 返回 0 |
| 提交前差异与 Commit 差异 | `pre-commit-working-tree.diff` 与 `git diff 51b2562 8f85082d2 -- src tests` 逐字节相同，均为 10,645 字节，`diff` 返回 0 |

## 2. P6-V2：五文件逐项复核

完整代码、逐文件 diff 和当前工作区一致性见 `p6_source_diff_review.md`；指纹见 `p6_commit_file_inventory.csv`。

| 文件 | Commit 实际内容 | 当前工作区 | 与 `P6_FINAL_REPORT.md` 一致 |
|---|---|---|---|
| `src/llama-batch.h` | 新增 `n_seq_tokens_total`（line 50）和 `needs_batch_threads()`（line 38） | 与 Commit 字节一致 | 是 |
| `src/llama-batch.cpp` | debug 初始化（line 390-403）、`ubatch_reserve`（line 629）、`ubatch_add` 累加并写入（line 1028、1062、1103） | 与 Commit 字节一致 | 是 |
| `src/llama-context.cpp` | line 1878 改为 `ubatch.needs_batch_threads()` | 与 Commit 字节一致 | 是 |
| `src/llama-kv-cache-dsv4.cpp` | line 159 写入 `n_tokens` | 与 Commit 字节一致 | 是 |
| `tests/test-batch-alloc.cpp` | 既有 `ubatch_reserve` 增加 2 条断言；新增 `batch_threads_predicate`，执行期 42 条断言 | 与 Commit 字节一致 | 是 |

文件 SHA-256（Commit 工作区）：

- `src/llama-batch.h`：`f9a3b00455b971e16478bfa1478a6e937cd2ffa389c36f17605355ca0b9bf04b`
- `src/llama-batch.cpp`：`9b46540eafe9ea23e13eae06438032317decb00402af07e1bbe201c27481fde7`
- `src/llama-context.cpp`：`5bbf43bfef18f863dcf2668047b35e42f75f6d8d1a6682119641a344dd5c1581`
- `src/llama-kv-cache-dsv4.cpp`：`c4ea5b7f29bfa965759edc911018fabd4996614835af6ecdcdbb85b78f098aca`
- `tests/test-batch-alloc.cpp`：`0af56aed240b3a75bc07e6dfbe8e136d7050ec8d2580240bb7aee8cd8198d64d`

## 3. 审查五条观察与三个版本的对照

| 审查观察 | 指定 Commit `8f85082d2` | 父提交 `51b2562cd`（`llama-p6-base`） | 判断 |
|---|---|---|---|
| `llama-batch.h` 没有 `n_seq_tokens_total` | 有，line 50 | 无 | 审查看到的是父提交/更早版本 |
| `llama-batch.h` 没有 `needs_batch_threads()` | 有，line 38 | 无 | 同上 |
| `llama-batch.cpp` 没有对应记账 | 有 debug/reserve/add 三处 | 无 | 同上 |
| `llama-context.cpp` 仍为 `ubatch.n_tokens > 1` | line 1878 为 `ubatch.needs_batch_threads()` | line 1878 为 `ubatch.n_tokens > 1` | 审查内容与父提交精确吻合 |
| `llama-kv-cache-dsv4.cpp` 没有新字段初始化 | line 159 有 | 无 | 同上 |
| `test-batch-alloc.cpp` 没有报告的新测试 | 有 `batch_threads_predicate`（line 727 起） | 无 | 同上 |

补充三角验证：

- 课程优化工作树 `llama.cpp`（`8326f614d1b0c48e64872dface44e1c115128d3a`）的同一位置是 P5 谓词：
  `ubatch.n_tokens > ubatch.n_seqs_unq`（line 1884），不是 `> 1`。
  因此审查看到的 `> 1` 不可能来自课程优化工作树，也不来自指定 Commit。
- 上游原始版本 `b12855` 在 `src/llama-context.cpp:1883` 也是 `ubatch.n_tokens > 1`，并且同样缺少本补丁字段。因此“错误版本”至少可以确定是父提交或更早的原始版本；两者都与指定 Commit 不同。
- 由于没有取得送审文件本身，不能仅凭 `> 1` 区分 `51b2562` 与 `b12855` 的精确来源；这不影响“送审版本不是指定 Commit”的结论。

## 4. P6-V3：ubatch 构造路径复核

完整逐点表见 `p6_ubatch_path_reconciliation.csv`。

### 4.1 生产字段维护

- `ubatch_add`（`src/llama-batch.cpp:1097`）是生产 compute path 的唯一构造器：
  - 在既有循环中读取 `udata->n_seq_id[i]`；
  - 同一循环累加 `n_seq_tokens_total += udata->n_seq_id[i]`；
  - 聚合初始化时只写入一次。
- `split_simple`、`split_equal`、`split_seq` 全部返回 `ubatch_add` 的结果，没有第二条写入路径。
- `split_*` 的 `used[]` 标记保证同一 batch idx 不会被同一轮重复取用；没有重复计数。
- 所有实际 `split_*` 调用点（`llama-context.cpp`、`llama-kv-cache-*.cpp`、`llama-memory-*.cpp`）都汇入上述 `ubatch_add`；审计表以 `ubatch_add` 一行覆盖这些调用点，未逐行枚举调用者，但语义覆盖完整。

### 4.2 特殊构造点

| 构造点 | 字段值 | 是否进入 compute | 判定 |
|---|---|---|---|
| `llama_batch_allocr::init` debug ubatch（line 395） | `sum(batch.n_seq_id[i])` | 否，仅 debug 日志 | 精确 |
| `ubatch_reserve`（line 623） | `n_tokens` | 否，仅 graph/KV/recurrent cell reservation | 合成保留布局，不参与 compute；`n_tokens` 是保留布局的精确总数 |
| `ubatch_add`（line 1097） | `sum(udata->n_seq_id[i])` | 是，生产 path | 精确 |
| DSV4 raw ubatch（line 153） | `n_tokens` | 否，raw write prepare 专用 | 每个合成行 `n_seq_id == 1`，精确 |
| 默认构造后赋值（DSV4/hybrid/recurrent 等） | 来自 splitter 的 copy assignment | 是（memory context 使用时） | 默认 copy assignment 复制字段 |
| `llm_graph_params` 成员（`llama-graph.h:882`） | 从调用者 ubatch copy | 条件性；graph build input | 复制字段 |
| 测试 fixture `llama_ubatch ubatch = {}` | 0 | 否 | 值初始化 |

### 4.3 helper 的合法使用范围

`needs_batch_threads()` 在生产源码中的唯一调用点是：

```cpp
// src/llama-context.cpp:1878
const auto status = graph_compute(res->get_gf(), ubatch.needs_batch_threads());
```

`process_ubatch` 的 ubatch 来自：

- decoder 路径：`mctx->get_ubatch()`，由真实 split 产生；
- encoder 路径：`balloc->split_simple(n_tokens)`（line 1928），同样经 `ubatch_add`。

`ubatch_reserve` 的合成 ubatch 不会进入 `process_ubatch`；它只用于 graph/KV/recurrent 预留。因此 helper 不会读取保留布局的未初始化 `n_seq_id` 数据。

源码中另一个直接调用 `graph_compute` 的位置是 `src/llama-kv-cache.cpp:917` 的 K-shift 图计算；该路径执行 `res->set_inputs(nullptr)`，没有 `llama_ubatch`，不属于 ubatch decode/prefill 路由，因此其固定的 `false` 参数不在本补丁的判定范围内。

### 4.4 语义证明

令 `m_s` 为包含序列 `s` 的 token 行数，则：

- `n_seqs_unq = |{s : m_s >= 1}|`
- `n_seq_tokens_total = Σ_s m_s`

所以：

`n_seq_tokens_total > n_seqs_unq` 当且仅当存在某个 `s` 满足 `m_s > 1`。

这正好等价于“至少一个序列有多个 token”，与 `needs_batch_threads()` 的注释和实现一致。共享 token 行让 `n_seq_tokens_total` 大于 `n_tokens`，例如一行 `{0,1}` 使两个序列各获得一个 token；该行本身不会错误触发 helper，只有某个序列获得第二个 token 才会触发。

## 5. P6-V4：42 条断言的执行记录

完整测试复核见 `p6_test_reconciliation.md`。

- 基线：`62 tests / 412 assertions / 0 failures`。
- 补丁：`63 tests / 456 assertions / 0 failures / 0 exceptions / 0 skipped`。
- 新用例：`batch_threads_predicate`，执行期 `42 assertion(s)`。
- 源码有 37 个静态 `t.assert_*` 调用点；`split_simple` helper 被调用 6 次、`split_equal` helper 被调用 1 次，执行期展开为 `37 + (6-1) = 42`。
- 既有 `ubatch_reserve` 增加 2 条断言：`n_seq_tokens_total == 6`、`needs_batch_threads() == true`。
- 净增：`42 + 2 = 44`；`412 + 44 = 456`。
- 基线 `split` 组 82 条断言，补丁后 126 条，差额 44 条，与上述计算一致。
- 测试日志 `test-batch-alloc-p6.log` 第 84-85 行直接记录 `batch_threads_predicate (42 assertion(s))`。
- 提交前 diff 与 Commit diff 逐字节相同；日志时间 14:39:06 早于 Commit 时间 14:40:31，且工作树内容未变。本次只读复跑仍为 63/456/0，未覆盖任何 results 文件。

## 6. 审查材料是否来自另一版本

| 材料 | 是否与指定 Commit 同版本 | 证据 |
|---|---|---|
| 五文件源码（审查对象） | 否 | 五条缺失特征与父提交 `51b2562` 一致；Commit 中全部存在 |
| 构造路径审计表 | 是 | 行号 395/623/1097/153/1533/83/76/78/486/882 与 Commit 实际行号一致；`ubatch_add` 记账行号 1028/1062/1103 也一致 |
| 测试源码/日志 | 是 | `pre-commit-working-tree.diff` 与 Commit 五文件 diff 逐字节相同；日志新用例 42 条；只读复跑 63/456 |
| 报告描述 | 是 | 5 文件、+136/−6、字段/helper、调用点、DSV4、42 条断言、63/456/0 全部与 Commit 一致 |

因此：

- **B 不成立**：Commit 没有缺少报告所述修改。
- **C 不成立**：审计表和测试材料与 Commit 同版本，没有另一版本材料混入。
- **D 不成立**：指定 Commit 在本地可读取、可校验。
- **A 成立**：审查所依据的五文件源码不是指定 Commit；内容签名指向父提交/更早原始版本。

## 7. 证据边界

当前工作区只找到以下 `llama-batch.h`：

- `llama-p5-diag/src/llama-batch.h`
- `llama-p6-base/src/llama-batch.h`
- `llama-p6-pr/src/llama-batch.h`
- `llama.cpp/src/llama-batch.h`

没有找到独立的送审源码包；`qwen3-course-materials.zip` 为 9,018,444 字节，时间 2026-12-07 17:38，早于 P6，且不包含这五个源码文件。因此：

- 本报告不能声称已对“送审文件”做过哈希级比对；
- 但可以确认：送审源码的内容特征与指定 Commit 不符，且与 `llama-p6-base`/原始版本相符；
- 源码审计的通过结论只针对指定 Commit 的实际 Git 内容，不针对错误的送审副本。

## 8. 结论

在指定 Commit `8f85082d29315553268693c570473cdf52484570` 上：

- 五文件修改完整且与 `P6_FINAL_REPORT.md` 一致；
- 所有生产 ubatch 路径维护 `n_seq_tokens_total`，无重复计数；
- helper 仅用于合法 compute ubatch；
- 42 条新用例执行期断言和 456 条总断言均有记录；
- 源码审计通过。

独立审查若继续得到“字段缺失/仍用 `> 1`/无新测试”的结果，应首先核对送审文件是否来自 `51b2562` 或更早版本，而不是该 Commit。
