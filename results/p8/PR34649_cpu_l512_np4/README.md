# PR #34649 同源 GGUF 复测

2026-12-25 在课程原 Windows 笔记本上测量 `237d04487 → 8c11ad2b9`。基线通过父提交的 `git archive` 提取，补丁版取固定的 PR 工作树。两侧使用 Visual Studio 18 2026 x64 生成器和 MSVC 19.51，编译 Release 静态 CPU `llama-server`。

## 设置及证据

- [实测前计划](plan.json)记录了两侧提交、二进制和模型文件的 SHA-256。模型使用 P5 路径下自量化的 Qwen3-1.7B Q4_K_M。
- [窗口记录](window_metrics.csv)与[请求记录](request_metrics.csv)包含 20 个窗口、每侧 40 个有效请求。零失败，所有有效请求均为 512 输入、128 输出 token。原始文件和服务日志保存在 `raw/`、`logs/`，历史路径字段保留，日志可按文件名查找。
- [汇总](paired_summary.json)给出配对比值中位数 1.0456、95% CI [0.9998, 1.0560]、精确双侧 Wilcoxon p=0.083984。7 对为正，3 对为负，区间跨 1。TTFT、TPOT、E2E 对内变化的中位数为 +1.30%、−8.39%、−4.36%。窗口起始背景 CPU 中位数为 67.5%、49.3%，可能影响差异估计。

## 在其他机器重复运行

按照 [模型准备说明](../../../REPRODUCIBILITY.md#4-模型工件双轨与数据溯源) 生成同源 Q4_K_M，核对计划中的模型哈希。先在基线、补丁两个独立源码目录用同一组 CMake flags 构建。

```powershell
cmake -S <SOURCE> -B <BUILD_DIR> -G 'Visual Studio 18 2026' -A x64 -DBUILD_SHARED_LIBS=OFF -DGGML_CUDA=OFF -DLLAMA_BUILD_SERVER=ON -DLLAMA_BUILD_UI=OFF -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF
cmake --build <BUILD_DIR> --config Release --target llama-server --parallel 3
```

将两侧构建目录填入 [固定实验配置](../../../configs/p6/pr34649_cpu_same_gguf.json) 的副本。然后从资料仓库运行以下命令。缺省会创建新的运行目录。

```powershell
python run.py reproduce --stage performance --config configs/p6/pr34649_cpu_same_gguf.json
```

窗口聚合输出吞吐为每窗生成 token 总数除以整窗墙钟时间。窗口对按 `原版→补丁`、`补丁→原版` 交替，先逐对求比值，区间用标准中位数的 10,000 次重采样估计。候选版与当前 PR 分别使用对应的源码基线。
