# P7-D6 现场演示方案与实际验证

生成时间：2026-12-13  
执行目录：`D:\Qwen3-course-project\qwen3-course-materials`  
最终日志目录：`results/p7/defense_demo/20261213_final/`

## 1. 结论

现场演示脚本已真实执行并通过。七个环节全部返回退出码 0：

| 环节 | 结果 | 日志 |
|---|---|---|
| 环境与版本 | 已记录 | `01_environment.txt` |
| CPU 推理冒烟 | PASS，退出码 0 | `02_cpu_inference.txt` |
| CUDA 推理冒烟 | PASS，退出码 0 | `03_cuda_inference.txt` |
| ubatch 谓词演示 | PASS，5 个构造用例 0 失败 | `04_predicate_demo.txt` |
| 实验数据溯源 | PASS，11 项检查 | `05_evidence_trace.txt` |
| P6 原生测试 | PASS，63 用例 / 456 断言 / 0 失败 | `06_native_test.txt` |
| 补丁范围 | PASS，5 文件 +136/−6 | `07_patch_scope.txt` |

汇总：`summary.txt` 中 `overall: PASS`。

## 2. 执行方式

```powershell
powershell -NoProfile -ExecutionPolicy Bypass `
  -File scripts/p7/run_defense_demo.ps1 -Tag 20261213_final
```

脚本只启动本次演示的 `llama-cli.exe`、Python 演示脚本与 `test-batch-alloc.exe`；这些进程均在命令结束后自行退出。脚本**不调用** `Stop-Process`、`taskkill`，不会终止任何已有服务。

## 3. 环境实测

来自 `01_environment.txt`：

- CPU：13th Gen Intel Core i7-13620H，10 核 / 16 逻辑线程。
- GPU：NVIDIA GeForce RTX 4060 Laptop GPU，8188 MiB，驱动 610.91，计算能力 8.9。
- 系统：Windows 11 专业版，10.0.26300。
- CPU/CUDA 构建：llama.cpp build 12855，commit 9a278b02b，MSVC 19.51。
- Python：3.11.7。
- P6 工作树：`8f85082d29315553268693c570473cdf52484570`，父提交 `51b2562cd0db941d14dd58b39ccdd84c3ecd1086`。

## 4. 推理冒烟测试

两条命令均使用 Qwen3-0.6B Q4_K_M、`-p Hello`、`-n 8`、`--temp 0 --no-warmup`：

| 后端 | 命令要点 | 本次生成速度 | 退出码 |
|---|---|---|---|
| CPU | `-t 8` | 62.9 tokens/s | 0 |
| CUDA | `-ngl 99` | 101.6 tokens/s | 0 |

**边界**：这是 8 Token 的冒烟运行，没有预热、没有重复、没有配对，**不是** P2 的 pp512/tg128 基准，不得把这两个数字写入性能结论或与历史测量比较。

## 5. 谓词演示（构造样例）

`04_predicate_demo.txt` 明确输出警告：`constructed ubatch-level examples; NOT an end-to-end server trace`。演示同时读取 P6 工作树 `src/llama-batch.h`，确认 `n_seq_tokens_total > n_seqs_unq` 存在于源码。

| 构造用例 | n_tokens | n_seqs_unq | n_seq_tokens_total | 原始 | P5 | P6 | P6 选择 |
|---|---:|---:|---:|---|---|---|---|
| 单序列多 Token | 3 | 1 | 3 | true | true | true | batch |
| 双序列各 1 Token | 2 | 2 | 2 | true | false | false | decode |
| 共享行 `{0,1}` + `{0}` | 2 | 2 | 3 | true | false | true | batch |
| 4 序列各 1 Token | 4 | 4 | 4 | true | false | false | decode |
| 单序列单 Token | 1 | 1 | 1 | false | false | false | decode |

结果：5 个用例、0 失败。共享行用例是 P5 的假阴性、P6 的正确修复点。

## 6. 数据溯源

`05_evidence_trace.txt` 从真实 CSV 读取并断言：

- P5 主条件 `cpu_l512_np4`：ORIG 23.0940、OPT 23.9326 t/s；配对比值中位数 1.0417468；95% CI [1.0118483, 1.0741285]；10 对全部为正；Wilcoxon p=0.001953125；吞吐增益 4.17%；TPOT −7.20%；E2E −4.00%。
- P6 PM1：1.0119662，n=3，CI [0.9763464, 1.0434618]，跨 1；PM2 0.9723606、PM3 1.0092811，各 1 对、无 CI。
- P3 权重量化：1.7B tg128 上 F16→Q4_K_M，CPU 8.1311→21.5954（2.6559×），CUDA 49.4484→120.6520（2.4400×）。
- 脚本显式声明 P5 与 P6 不合并统计。

共 11 项检查，全部 PASS。

## 7. 原生测试与补丁范围

`06_native_test.txt`：

```text
tests      : 63
assertions : 456
failures   : 0
exceptions : 0
skipped    : 0
```

`07_patch_scope.txt`：

```text
8f85082d2 fix: select the decode threadpool for multi-sequence decode
 src/llama-batch.cpp         |  11 +++++
 src/llama-batch.h           |  16 +++++--
 src/llama-context.cpp       |   2 +-
 src/llama-kv-cache-dsv4.cpp |   1 +
 tests/test-batch-alloc.cpp  | 112 ++++++++++++++++++++++++++++++++++++++++++++
 5 files changed, 136 insertions(+), 6 deletions(-)
```

## 8. 演示脚本与安全边界

| 文件 | 作用 |
|---|---|
| `scripts/p7/run_defense_demo.ps1` | 统一编排环境、推理、谓词、溯源、测试与补丁范围 |
| `scripts/p7/demo_ubatch_predicate.py` | 5 个构造 ubatch 用例，校验三阶段谓词 |
| `scripts/p7/demo_experiment_evidence.py` | 从 P5/P6/P3 CSV 读取并断言关键数字 |

安全边界：

1. 未修改 llama.cpp 生产源码、P5/P6 补丁、P1–P6 原始数据或历史日志。
2. 未重新开展 P5/P6 大规模正式实验。
3. 未执行 push、PR、rebase 或 merge。
4. 未终止任何已有进程或服务；演示进程均由本次命令启动并自行退出。
5. 冒烟推理的短序列速度不进入任何性能结论。

## 9. 现场演示顺序建议（3–4 分钟）

1. 打开 `01_environment.txt`，说明平台与 P6 提交。
2. 运行 `demo_ubatch_predicate.py`，重点指共享行用例：P5 false、P6 true。
3. 运行 `demo_experiment_evidence.py`，展示 P5 的 1.0417/CI 与 P6 PM1 的 CI 跨 1。
4. 运行 `test-batch-alloc.exe` 尾部三行：63 / 456 / 0。
5. 运行 `git show --stat`，展示 5 文件 +136/−6。
6. 如需展示推理，只跑 CPU/CUDA 8 Token 冒烟，并声明“这不是基准”。

## 10. 状态

**P7_D6_STATUS = COMPLETE**  
演示已真实执行，日志已保存；未发现未记录的成功声明。
