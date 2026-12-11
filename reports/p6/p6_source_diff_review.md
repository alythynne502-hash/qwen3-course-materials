# P6 Commit 五文件源码差异复核

核查日期：2026-12-11 17:20 +0800

核查对象：`8f85082d29315553268693c570473cdf52484570`（`fix/multi-sequence-decode-threadpool`，父提交 `51b2562cd0db941d14dd58b39ccdd84c3ecd1086`）

## 1. 版本与字节一致性

| 文件 | Commit blob SHA-1 | 工作区 `git hash-object` | Commit 与工作区一致 |
|---|---|---|---|
| `src/llama-batch.h` | `6fc4694cba96d866a0721ab0ed3c2196379cc2f5` | `6fc4694cba96d866a0721ab0ed3c2196379cc2f5` | 是 |
| `src/llama-batch.cpp` | `dc5d9b4470121402519ad98e494e97756190f62f` | `dc5d9b4470121402519ad98e494e97756190f62f` | 是 |
| `src/llama-context.cpp` | `4a13b08587a08be294d55edf7f1840e69cb5b6fb` | `4a13b08587a08be294d55edf7f1840e69cb5b6fb` | 是 |
| `src/llama-kv-cache-dsv4.cpp` | `dd247a78dd0dfc05e7da55c6d66381785a09639a` | `dd247a78dd0dfc05e7da55c6d66381785a09639a` | 是 |
| `tests/test-batch-alloc.cpp` | `056943e4b46187757ba0ac2890ef186a91adebfb` | `056943e4b46187757ba0ac2890ef186a91adebfb` | 是 |

`git diff --quiet 8f85082d... -- <五文件>` 返回 0；工作区没有这五个文件的修改。

## 2. `src/llama-batch.h`

报告声明：新增 `n_seq_tokens_total` 和 `needs_batch_threads()`。

提交中的实际代码（工作区与提交相同）：

```cpp
// true when at least one sequence has more than one token
bool needs_batch_threads() const {
    return n_seq_tokens_total > n_seqs_unq;
}

uint32_t n_seq_tokens_total;    // sequence-token pairs (sum of n_seq_id); can exceed n_tokens for shared tokens
```

Git diff：

```diff
@@ -34,15 +34,21 @@ struct llama_ubatch {
         return type != nullptr;
     }

+    // true when at least one sequence has more than one token
+    bool needs_batch_threads() const {
+        return n_seq_tokens_total > n_seqs_unq;
+    }
+
     uint32_t b_equal_seqs; // note: this is a boolean, but we use an int32_t for alignment
                            //       otherwise address sanitizer complains
     // TODO: whole_seqs for embeddings?

-    uint32_t n_tokens;     // total tokens (n_seq_tokens * n_seqs)
-    uint32_t n_seq_tokens; // tokens per sequence set
-    uint32_t n_seqs;       // sequence sets in the ubatch
-    uint32_t n_seqs_unq;   // unique sequence ids in the ubatch
-    uint32_t n_pos;        // number of position inputs for each token/embedding
+    uint32_t n_tokens;              // total tokens (n_seq_tokens * n_seqs)
+    uint32_t n_seq_tokens;          // tokens per sequence set
+    uint32_t n_seqs;                // sequence sets in the ubatch
+    uint32_t n_seqs_unq;            // unique sequence ids in the ubatch
+    uint32_t n_seq_tokens_total;    // sequence-token pairs (sum of n_seq_id); can exceed n_tokens for shared tokens
+    uint32_t n_pos;                 // number of position inputs for each token/embedding
```

结论：与报告一致；不含仅注释/格式之外的额外改动。

## 3. `src/llama-batch.cpp`

报告声明：debug 初始化、`ubatch_reserve`、`ubatch_add` 补齐/累计字段；生产 split 路径在既有 `n_seq_id` 循环内累加。

提交中的实际代码（工作区与提交相同）：

```cpp
// debug init
uint32_t n_seq_tokens_total = 0;
for (int32_t i = 0; i < batch.n_tokens; ++i) {
    n_seq_tokens_total += batch.n_seq_id[i];
}
/*.n_seq_tokens_total =*/ n_seq_tokens_total,

// ubatch_reserve
/*.n_seq_tokens_total =*/ n_tokens,

// ubatch_add
uint32_t n_seq_tokens_total = 0;
...
n_seq_tokens_total += udata->n_seq_id[i];
...
/*.n_seq_tokens_total =*/ n_seq_tokens_total,
```

Git diff：

```diff
@@ -387,12 +387,18 @@ bool llama_batch_allocr::init(
     if (debug > 0) {
         LLAMA_LOG_DEBUG("%s: input batch info:\n", __func__);

+        uint32_t n_seq_tokens_total = 0;
+        for (int32_t i = 0; i < batch.n_tokens; ++i) {
+            n_seq_tokens_total += batch.n_seq_id[i];
+        }
+
         llama_ubatch ubatch {
             /*.b_equal_seqs =*/ false,
             /*.n_tokens     =*/ (uint32_t) batch.n_tokens,
             /*.n_seq_tokens =*/ (uint32_t) 1,
             /*.n_seqs       =*/ (uint32_t) batch.n_tokens,
             /*.n_seqs_unq   =*/ (uint32_t) this->seq_id_unq.size(),
+            /*.n_seq_tokens_total =*/ n_seq_tokens_total,
             /*.n_pos        =*/ n_pos_per_embd,
             /*.token        =*/ batch.token,
             /*.embd         =*/ batch.embd,
@@ -620,6 +626,7 @@ llama_ubatch llama_batch_allocr::ubatch_reserve(uint32_t n_seq_tokens, uint32_t
         /*.n_seq_tokens =*/ n_seq_tokens,
         /*.n_seqs       =*/ n_seqs,
         /*.n_seqs_unq   =*/ n_seqs,
+        /*.n_seq_tokens_total =*/ n_tokens,
         /*.n_pos        =*/ n_pos_per_embd,

         /*.token        =*/ udata->token.data(),
@@ -1018,6 +1025,7 @@ llama_ubatch llama_batch_allocr::ubatch_add(const std::vector<int32_t> & idxs, u
     udata->seq_id_data.reserve(n_tokens);

     seq_set_t seq_set_unq;
+    uint32_t n_seq_tokens_total = 0;

     for (size_t i = 0; i < idxs.size(); ++i) {
         if (use_token) {
@@ -1051,6 +1059,8 @@ llama_ubatch llama_batch_allocr::ubatch_add(const std::vector<int32_t> & idxs, u
         udata->n_seq_id[i] = batch.n_seq_id[idxs[i]];
         udata->output[i]   = batch.logits[idxs[i]];

+        n_seq_tokens_total += udata->n_seq_id[i];
+
         if (!span.empty()) {
             udata->span[i]      = span[idxs[i]];
             udata->span_type[i] = span_type[idxs[i]];
@@ -1090,6 +1100,7 @@ llama_ubatch llama_batch_allocr::ubatch_add(const std::vector<int32_t> & idxs, u
         /*.n_seq_tokens =*/ n_tokens/n_seqs,
         /*.n_seqs       =*/ n_seqs,
         /*.n_seqs_unq   =*/ (uint32_t) udata->seq_id_unq.size(),
+        /*.n_seq_tokens_total =*/ n_seq_tokens_total,
         /*.n_pos        =*/ n_pos_per_embd,

         /*.token        =*/ use_token ? udata->token.data() : nullptr,
```

结论：与报告一致；累加发生在既有 `udata->n_seq_id[i]` 写入之后、同一循环内，每个被选 idx 只访问一次。

## 4. `src/llama-context.cpp`

报告声明：调用点改用 helper。

提交中的实际代码（工作区与提交相同）：

```cpp
const auto status = graph_compute(res->get_gf(), ubatch.needs_batch_threads());
```

Git diff：

```diff
@@ -1875,7 +1875,7 @@ llm_graph_result * llama_context::process_ubatch(const llama_ubatch & ubatch, ll
         //LLAMA_LOG_INFO("graph set inputs time: %.3f ms\n", (ggml_time_us() - t_start_us)/1000.0);
     }

-    const auto status = graph_compute(res->get_gf(), ubatch.n_tokens > 1);
+    const auto status = graph_compute(res->get_gf(), ubatch.needs_batch_threads());
     if (status != GGML_STATUS_SUCCESS) {
         LLAMA_LOG_ERROR("%s: failed to compute graph, compute status: %d\n", __func__, status);
         ret = status;
```

结论：与报告一致；这是 `needs_batch_threads()` 在生产源码中的唯一调用点。

## 5. `src/llama-kv-cache-dsv4.cpp`

报告声明：DSV4 合成 raw ubatch 设为 `n_tokens`。

提交中的实际代码（工作区与提交相同）：

```cpp
/*.n_seq_tokens_total =*/ n_tokens,
```

Git diff：

```diff
@@ -156,6 +156,7 @@ static llama_ubatch dsv4_build_raw_write_ubatch(const llama_ubatch & ubatch) {
         /*.n_seq_tokens =*/ n_seq_tokens,
         /*.n_seqs       =*/ ubatch.n_seqs_unq,
         /*.n_seqs_unq   =*/ ubatch.n_seqs_unq,
+        /*.n_seq_tokens_total =*/ n_tokens,
         /*.n_pos        =*/ ubatch.n_pos,
         /*.token        =*/ data->token.empty() ? nullptr : data->token.data(),
         /*.embd         =*/ nullptr,
```

结论：与报告一致；`dsv4_build_raw_write_ubatch` 每个合成行执行 `data->n_seq_id.push_back(1)`，因此 `n_tokens` 就是精确的 sequence-token 总数。

## 6. `tests/test-batch-alloc.cpp`

报告声明：新增 `batch_threads_predicate`，42 条执行期断言；既有 `ubatch_reserve` 增加 2 条断言。

提交中的实际代码与 Git diff：

```diff
@@ -715,12 +715,124 @@ static void test_split(testing & t) {
         t.assert_equal(3u, ub.n_seq_tokens);
         t.assert_equal(2u, ub.n_seqs);
         t.assert_equal(2u, ub.n_seqs_unq);
+        t.assert_equal(6u, ub.n_seq_tokens_total);
+        t.assert_true(ub.needs_batch_threads());
         t.assert_true(ub.equal_seqs());
         t.assert_equal(0, ub.seq_id_unq[0]);
         t.assert_equal(1, ub.seq_id_unq[1]);
         t.assert_true(ub.token != nullptr);
         t.assert_true(ub.embd == nullptr);
     });
+
+    t.test("batch_threads_predicate", [&](testing & t) {
+        llama_vocab vocab;
+
+        auto split_simple = [&](batch_builder & bb, uint32_t n) {
+            llama_batch_allocr ba(1);
+            t.assert_true(ba.init(bb.b, vocab, false));
+            return ba.split_simple(n);
+        };
+        auto split_equal = [&](batch_builder & bb, uint32_t n) {
+            llama_batch_allocr ba(1);
+            t.assert_true(ba.init(bb.b, vocab, false));
+            return ba.split_equal(n, false, 0);
+        };
+
+        {
+            batch_builder bb;
+            bb.add(0, {0}, true);
+            const llama_ubatch ub = split_simple(bb, 1);
+            t.assert_equal(1u, ub.n_tokens);
+            t.assert_equal(1u, ub.n_seq_tokens_total);
+            t.assert_true("single-token decode uses the decode pool", !ub.needs_batch_threads());
+        }
+        {
+            batch_builder bb;
+            for (int i = 0; i < 3; ++i) {
+                bb.add(i, {0}, i == 2);
+            }
+            const llama_ubatch ub = split_simple(bb, 3);
+            t.assert_equal(3u, ub.n_tokens);
+            t.assert_equal(3u, ub.n_seq_tokens_total);
+            t.assert_true("multi-token prefill uses the batch pool", ub.needs_batch_threads());
+        }
+        {
+            batch_builder bb;
+            bb.add(0, {0}, false);
+            bb.add(0, {1}, true);
+            const llama_ubatch ub = split_simple(bb, 2);
+            t.assert_equal(2u, ub.n_tokens);
+            t.assert_equal(2u, ub.n_seqs_unq);
+            t.assert_equal(2u, ub.n_seq_tokens_total);
+            t.assert_true("two-sequence decode uses the decode pool", !ub.needs_batch_threads());
+        }
+        {
+            batch_builder bb;
+            for (llama_seq_id s = 0; s < 4; ++s) {
+                bb.add(0, {s}, s == 3);
+            }
+            const llama_ubatch ub = split_simple(bb, 4);
+            t.assert_equal(4u, ub.n_tokens);
+            t.assert_equal(4u, ub.n_seqs_unq);
+            t.assert_equal(4u, ub.n_seq_tokens_total);
+            t.assert_true("four-sequence decode uses the decode pool", !ub.needs_batch_threads());
+        }
+        {
+            batch_builder bb;
+            for (llama_seq_id s = 0; s < 2; ++s) {
+                bb.add(0, {s}, false);
+                bb.add(1, {s}, true);
+            }
+            const llama_ubatch ub = split_equal(bb, 4);
+            t.assert_equal(4u, ub.n_tokens);
+            t.assert_equal(2u, ub.n_seqs_unq);
+            t.assert_equal(4u, ub.n_seq_tokens_total);
+            t.assert_true("multi-sequence prefill uses the batch pool", ub.needs_batch_threads());
+        }
+        {
+            batch_builder bb;
+            for (int i = 0; i < 3; ++i) {
+                bb.add(i, {0}, false);
+            }
+            bb.add(0, {1}, true);
+
+            llama_batch_allocr ba(1);
+            t.assert_true(ba.init(bb.b, vocab, false));
+
+            const llama_ubatch first = ba.split_equal(4, false, 0);
+            t.assert_equal("one token per sequence", 2u, first.n_tokens);
+            t.assert_equal(2u, first.n_seqs_unq);
+            t.assert_equal(2u, first.n_seq_tokens_total);
+            t.assert_true("prefill/decode remainder is one token per sequence",
+                          !first.needs_batch_threads());
+
+            const llama_ubatch second = ba.split_equal(4, false, 0);
+            t.assert_equal("remaining prefill tokens", 2u, second.n_tokens);
+            t.assert_equal(1u, second.n_seqs_unq);
+            t.assert_equal(2u, second.n_seq_tokens_total);
+            t.assert_true("prefill remainder uses the batch pool", second.needs_batch_threads());
+        }
+        {
+            batch_builder bb;
+            bb.add(0, {0, 1}, false);
+            bb.add(1, {0, 1}, true);
+            const llama_ubatch ub = split_simple(bb, 2);
+            t.assert_equal(2u, ub.n_tokens);
+            t.assert_equal(2u, ub.n_seqs_unq);
+            t.assert_equal(4u, ub.n_seq_tokens_total);
+            t.assert_true("shared prefix uses the batch pool", ub.needs_batch_threads());
+        }
+        {
+            batch_builder bb;
+            bb.add(0, {0, 1}, false);
+            bb.add(1, {0}, true);
+            const llama_ubatch ub = split_simple(bb, 2);
+            t.assert_equal("one shared token plus one token", 2u, ub.n_tokens);
+            t.assert_equal(2u, ub.n_seqs_unq);
+            t.assert_equal(3u, ub.n_seq_tokens_total);
+            t.assert_true("sequence 0 has two tokens", ub.needs_batch_threads());
+        }
+    });
 }

 static void test_spans(testing & t) {
```

结论：与报告一致；新用例名称、输入布局、期望值和 `ubatch_reserve` 的两条新增断言都存在。

## 7. 与 `P6_FINAL_REPORT.md` 的逐项对照

| 报告声明 | Commit 实际内容 | 是否一致 |
|---|---|---|
| 5 文件、+136/−6 | `git show --stat` 为 5 文件、+136/−6 | 是 |
| `llama-batch.h` 新增字段和 helper | 字段在 line 50，helper 在 line 38 | 是 |
| `llama-batch.cpp` debug/reserve/add 补齐 | 行 390-403、629、1028/1062/1103 | 是 |
| `llama-context.cpp` 调用 helper | line 1878 | 是 |
| DSV4 raw ubatch 设为 `n_tokens` | line 159 | 是 |
| 新测试 42 条断言 | 执行期 42；源码 37 个静态调用点 + helper 展开 | 是 |
| 63/456/0 | 日志和只读复跑均为 63/456/0 | 是 |

未发现 Commit 缺少报告所述修改，也未发现 Commit 包含报告之外的五文件改动。
