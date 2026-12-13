# P6 最终源码补丁说明

## 1. 提交身份

| 项目 | 值 |
|---|---|
| Commit | `8f85082d29315553268693c570473cdf52484570` |
| 短哈希 | `8f85082d2` |
| Parent | `51b2562cd0db941d14dd58b39ccdd84c3ecd1086` |
| Subject | `fix: select the decode threadpool for multi-sequence decode` |
| 分支 | `fix/multi-sequence-decode-threadpool`（本地 worktree `llama-p6-pr`） |

以上信息由 `git log -1 --format='%H%n%P%n%s'` 实际读取，未手工填写。

## 2. 修改范围

```text
5 files changed, 136 insertions(+), 6 deletions(-)
```

| 文件 | 修改 |
|---|---|
| `src/llama-batch.h` | 新增 `n_seq_tokens_total` 字段与 `needs_batch_threads()` 谓词 |
| `src/llama-batch.cpp` | 在 `init`、`ubatch_reserve`、`ubatch_add` 三条构造路径填充该字段 |
| `src/llama-context.cpp` | `graph_compute(..., ubatch.n_tokens > 1)` 替换为 `graph_compute(..., ubatch.needs_batch_threads())` |
| `src/llama-kv-cache-dsv4.cpp` | DSV4 raw write ubatch 补齐字段初始化 |
| `tests/test-batch-alloc.cpp` | 新增谓词测试，覆盖单 token 解码、单序列 Prefill、多序列解码、4 序列解码、多序列 Prefill 与共享 token |

核心语义：

```cpp
// Original
n_tokens > 1

// P5 candidate
n_tokens > n_seqs_unq

// P6 final
n_seq_tokens_total > n_seqs_unq
// n_seq_tokens_total = Σ n_seq_id[i]
```

共享 Token 反例：

```text
row A -> {0,1}
row B -> {0}
n_tokens = 2, n_seqs_unq = 2, n_seq_tokens_total = 3
Original: 2 > 1 -> Batch
P5:       2 > 2 -> Decode（假阴性）
P6:       3 > 2 -> Batch
```

## 3. 文件清单

- `P6_final.patch`：由 `git format-patch -1 8f85082d2 --stdout` 直接生成，262 行。
- `P6_changed_files.txt`：`git diff --name-status 51b2562cd..8f85082d2` 输出，5 个 `M`。
- `P6_commit_info.txt`：`git log -1` 的完整提交信息。

未根据论文描述手工重写补丁。

## 4. 适用性验证

在临时目录执行，未触碰 `llama-p6-base` 正式基线工作树：

```bash
mkdir -p tmp/p6-base-verify
git -C llama-p6-pr archive 51b2562cd0db941d14dd58b39ccdd84c3ecd1086 \
  | tar -x -C tmp/p6-base-verify
cd tmp/p6-base-verify
git apply --check /path/to/source/patches/P6_final.patch
git apply /path/to/source/patches/P6_final.patch
```

结果：

- `git apply --check` 通过。
- 应用后五个文件与 Commit `8f85082d2` 的 blob 逐行一致（比较时忽略 Windows `core.autocrlf` 产生的 CRLF 差异）。
- 临时目录随后丢弃，未改动任何工作树。

## 5. 归档一致性

`releases/p6/p6-source-8f85082.zip`：

- `unzip -t` 无错误。
- ZIP 注释为 `8f85082d29315553268693c570473cdf52484570`。
- 5,393 个条目，201,118,943 字节解压后总量。
- 五个修改文件与 Commit 内容一致（同样忽略 CRLF）。
- 包含 `LICENSE`、`CMakeLists.txt`、`cmake/`、`tests/` 等构建与测试文件。
- 不含 Qwen 实验模型权重；`models/` 下仅有上游仓库自带的 tokenizer 词表测试文件（`ggml-vocab-*.gguf`），不是 P1–P6 使用的 Qwen3 权重。

## 6. 测试与性能边界

- P6 原生测试：63 用例 / 456 断言 / 0 失败；谓词相关新增断言 42 条。
- 数值一致性：在已测条件下通过；补丁不主动修改算子数学定义或量化算法。
- P6 PM1：比值 1.011966，95% CI [0.976346, 1.043462]，n=3，CI 跨 1。
- PM2/PM3 为单配对，不能构造 CI。
- P5 与 P6 使用不同基线与工件，结果不合并统计。
- 不存在硬件计数器级的调度开销因果证明。

## 7. 复现命令

```bash
git -C llama-p6-pr log -1 --format=fuller 8f85082d2
git -C llama-p6-pr show --stat 8f85082d2
git -C llama-p6-pr diff --stat 51b2562cd 8f85082d2
git -C llama-p6-pr format-patch -1 8f85082d2 --stdout > P6_final.patch
```
