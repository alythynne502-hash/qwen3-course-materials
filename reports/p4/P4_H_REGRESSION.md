# P4-H：回归验证

## 1. 范围

- 原生测试：llama.cpp 相关 ctest（线程安全、context、调度、量化、rope）。
- 课程测试：P1（unittest）、P2、P3、P4（pytest）。
- 功能回归：用原版/优化版二进制对 P1–P3 代表条件做逐字节输出一致性对照（CPU/CUDA、1.7B/0.6B、F16/Q8_0/Q4_K_M、默认与分离线程、`-ngl 0/99`、KV 默认）。
- 性能回归：E7 已覆盖（np1 无回退、CUDA 无显著变化），本文不重复。

## 2. 原生 ctest

命令：

```
ctest --test-dir llama.cpp/build-p4-cpu -C Release \
  -R "^(test-llama-context|test-llama-context-model|test-thread-safety|test-backend-sched|test-barrier|test-quantize-fns|test-rope)$" \
  --output-on-failure
```

| 测试 | 结果 |
|---|---|
| test-llama-context | Passed |
| test-llama-context-model | 首次 Not Run（依赖 test-download-model） |
| test-thread-safety | 首次 Not Run（同上） |
| test-backend-sched | Passed |
| test-barrier | Passed |
| test-quantize-fns | Passed |
| test-rope | Passed |
| test-download-model | **Failed**（HuggingFace 不可达，本机已知环境限制，见 P1/P3） |

因 `test-download-model` 失败（fixture 依赖，非代码失败），使用本地 `Qwen3-0.6B-Q4_K_M.gguf` 手动执行两个模型依赖测试：

| 测试 | CPU 构建 | CUDA 构建 |
|---|---|---|
| test-llama-context-model | 13 passed / 6 skipped / 0 failed | 13 passed / 6 skipped / 0 failed |
| test-thread-safety（`-ngl 99 -p ... -n 128 -c 256 -ub 32 -np 4 -t 2`） | “All threads finished without errors” | “All threads finished without errors” |

说明：`test-thread-safety` 的 `-np 4` 正好触发本次修改的并发解码路径，CPU/CUDA 均通过；`test-llama-context`（dummy 模型生成用例）与 context-model（真实模型 state 用例）通过，说明 ubatch/线程池判据未破坏上下文状态与基本语义。

## 3. 课程测试

| 套件 | 命令 | 结果 |
|---|---|---|
| P1 | `python -m unittest discover -s tests/p1` | 27 tests OK |
| P2 | `python -m pytest tests/p2 -q` | 118 passed |
| P3 | `python -m pytest tests/p3 -q` | 53 passed |
| P4 | `python -m pytest tests/p4 -q` | 19 passed |

注：`pytest tests/p2 tests/p3 tests/p4` 一次收集会因 `tests/p2/test_analysis.py` 与 `tests/p3/test_analysis.py` 同名且无 `__init__.py` 报 import file mismatch（既有结构，非本次修改引入），按套件分别执行即通过。日志：`logs/p4_pytest_p1.log`、`logs/p4_pytest_p2.log`、`logs/p4_pytest_p3.log`、`logs/p4_pytest_p4.log`。

## 4. 功能回归矩阵（原版 vs 优化版）

脚本：`scripts/p4/run_p4h_regression.py`；数据：`results/p4/p4h/regression.json`、`results/p4/p4h/stdout/`。

- 模型：1.7B Q4_K_M、1.7B Q8_0、0.6B Q4_K_M、0.6B F16。
- 后端：CPU（`-ngl 0`）、CUDA（`-ngl 99`）。
- 线程模式：`default`（不指定，t==tb）、`split`（`-t 8 -tb 16`）。
- 生成：prompt “The meaning of life is”，`-n 32`，`-c 2048`，`-s 42`，`--temp 0 --top-k 1 --no-warmup -st`，KV 默认。
- 每条件 3 次运行：orig ×2（同构建可复现性）、opt ×1；比较 stdout（剔除每次运行必然变化的 `[ Prompt: ... ]` 计时行）的 SHA1。

结果：

| 指标 | 数值 |
|---|---|
| 检查项（4 模型 × 2 后端 × 2 线程模式） | 16 |
| opt 与 orig 输出不一致 | **0** |
| orig 同构建两次运行不一致 | **0** |
| 运行失败（非零退出） | **0**（48/48） |

即：在单序列工作负载下，优化版与原版在所有覆盖的模型/量化/后端/线程模式下输出**逐字节一致**；`split` 模式用于覆盖本次修改会改变 ubatch 选池的配置（np1 下 prefill 走 `-tb`、decode 走 `-t`，行为与原版回归一致）。

## 5. 背景与环境

- 测量期间桌面 GPU 负载高（`nvidia-smi` 98–100%），CPU 后台 30–60%；功能一致性不受影响。
- 运行时长：ctest 约 52 s（另手动两测试约 20 s）；pytest 约 11 s；功能矩阵 48 次约 2 分钟。
- 未修改 P1/P2/P3 原始结果；本阶段仅新增 `results/p4/p4h/` 与日志。

## 6. 结论

- 原生相关测试全部通过；唯一失败项为网络下载 fixture（环境限制），其依赖测试已用本地模型手动通过。
- 课程 P1–P4 共 217 项测试通过（27+118+53+19）。
- 16 组 P1–P3 代表条件的原版/优化版输出逐字节一致，覆盖 CPU/CUDA、1.7B/0.6B、F16/Q8_0/Q4_K_M、默认/分离线程与 offload 两端；无功能回归。
- 性能回归见 P4-G：np1 全部 |Δ|≤1.2%，CPU np4 解码 +57%，CUDA 无显著变化。