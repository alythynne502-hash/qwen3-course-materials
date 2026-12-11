# P6 测试断言与执行记录复核

核查日期：2026-12-11 17:20 +0800

核查对象：`8f85082d29315553268693c570473cdf52484570`（`fix/multi-sequence-decode-threadpool`）

## 1. 结论

- 基线：`62 tests / 412 assertions / 0 failures`。
- 指定 Commit：`63 tests / 456 assertions / 0 failures / 0 exceptions / 0 skipped`。
- 新增用例：`batch_threads_predicate`，执行期 `42 assertion(s)`，全部通过。
- 差额：新增 1 个 test、44 条运行时断言。其中新用例 42 条，既有 `ubatch_reserve` 用例新增 2 条。
- 未把既有测试计入新增：基线 `split` 组为 82 条断言，补丁后为 126 条，差额 44 条，正好由上述 42 + 2 构成。

## 2. 证据来源与版本一致性

| 证据 | 结果 |
|---|---|
| `results/p6/upstream_patch/test-batch-alloc-p6.log` | 第 84-85 行：`batch_threads_predicate (42 assertion(s)) [PASS]`；末尾 `63 / 456 / 0` |
| 基线日志 `results/p6/reproduction/build/test-batch-alloc-base.log` | 末尾 `62 / 412 / 0`；`ubatch_reserve (9 assertion(s))` |
| 提交前差异 `pre-commit-working-tree.diff` | 与 `git diff 51b2562 8f85082d2 -- src tests` 逐字节相同，均为 10,645 字节，`diff` 返回 0 |
| 测试日志时间 | 2026-12-11 14:39:06 +0800；Commit 时间 14:40:31 +0800。日志来自提交前的同一工作树内容 |
| 本次只读复跑 | 同一工作区二进制输出 `63 / 456 / 0`，`batch_threads_predicate (42 assertion(s))`；未写入或覆盖任何 results 文件 |

测试源码本身位于：

- `tests/test-batch-alloc.cpp:710`：既有 `ubatch_reserve` 用例，新增 2 条断言。
- `tests/test-batch-alloc.cpp:727`：新增 `batch_threads_predicate` 用例。

## 3. 新用例输入与期望结果

| # | 输入布局 | 切分调用 | `n_tokens` | `n_seqs_unq` | `n_seq_tokens_total` | `needs_batch_threads()` 期望 | 执行结果 |
|---|---|---|---:|---:|---:|---|---|
| 1 | seq 0 单 token | `split_simple(1)` | 1 | 1 | 1 | false | PASS |
| 2 | seq 0 连续 3 token | `split_simple(3)` | 3 | 1 | 3 | true | PASS |
| 3 | seq 0、seq 1 各 1 token | `split_simple(2)` | 2 | 2 | 2 | false | PASS |
| 4 | seq 0、1、2、3 各 1 token | `split_simple(4)` | 4 | 4 | 4 | false | PASS |
| 5 | seq 0、seq 1 各 2 token | `split_equal(4)` | 4 | 2 | 4 | true | PASS |
| 6a | seq 0 共 3 token，seq 1 共 1 token；第一块 | `split_equal(4)` | 2 | 2 | 2 | false | PASS |
| 6b | 同一输入；剩余部分 | `split_equal(4)` | 2 | 1 | 2 | true | PASS |
| 7 | 两行均共享 `{0,1}` | `split_simple(2)` | 2 | 2 | 4 | true | PASS |
| 8 | 第一行 `{0,1}`，第二行 `{0}` | `split_simple(2)` | 2 | 2 | 3 | true | PASS |

这些用例直接调用生产切分器 `split_simple` / `split_equal`，再读取生产 ubatch 的字段和 helper，没有重写布尔表达式，也没有构造伪 ubatch。

## 4. “42 条断言”的准确含义

`batch_threads_predicate` 在源码中有 **37 个静态 `t.assert_*` 调用点**，但执行期断言数为 **42**：

- `split_simple` 匿名 helper 内含 1 条断言，被调用 6 次；
- `split_equal` 匿名 helper 内含 1 条断言，被调用 1 次；
- 静态计数已包含两个 helper 各一次，因此执行期增加 `(6-1) + (1-1) = 5` 条；
- `37 + 5 = 42`。

这与测试日志中的 `batch_threads_predicate (42 assertion(s))` 完全一致。报告中的“42 条断言”指该新用例的执行期数量，不是整个测试文件新增的断言总数。

另外，既有 `ubatch_reserve` 用例从 9 条增加到 11 条，新增：

```cpp
t.assert_equal(6u, ub.n_seq_tokens_total);
t.assert_true(ub.needs_batch_threads());
```

因此整个文件从 412 条增至 456 条，净增 44 条；新用例 42 条，加上既有用例扩展 2 条。基线 62 个 test 未计入新增。

## 5. 未计入断言的场景

`t == tb`（单线程池挂接时两个线程池为同一对象）没有单元测试断言，报告也未把它计为断言。它由代码路径分析和 P6-D 的等线程烟测覆盖；本次核查不把该场景算入 42 条。

## 6. 判定

- 新测试名称、输入布局、期望值与提交源码一致。
- 42 条执行期断言真实存在，并由提交前日志和本次只读复跑双重确认。
- 456 条总数、63 个 test、0 失败与报告一致。
- 没有把基线已有的 62 个 test 或既有断言算作新增。
