# 快速开始（跨机器三级复现指南）

默认从资料仓库根目录运行命令。配套源码和模型可通过 `LLAMA_CPP_DIR` 与 `QWEN3_MODELS_DIR` 指定，默认使用同级的 `llama.cpp/` 和 `models/`。

---

## Level 1：离线结果、测试与文档复核（无需 GPU 与模型权重，约 1–2 分钟）

```powershell
python -m pip install -r requirements.txt
python run.py check-env

# 资料库单独运行时预期 227 通过、9 个真实模型测试跳过
# 提供预构建 1.7B Q4_K_M GGUF 及配套 llama.cpp/gguf-py 后预期 236 通过
python run.py test

# 3. 运行离线演示（5 类 ubatch 谓词边界 + 核心实验证据摘要）
python run.py demo

# 4. 核查正式提交版、扩展报告、资料台账与答辩材料
python run.py audit
python run.py reproduce --stage analysis
```

如需单独复算消融统计与统一汇总表：

```powershell
python scripts\p7\recompute_p5_ablation.py
python scripts\p7\build_experiment_summary.py
```

输出分别写入 `results/p7/reconciliation/` 与 `report/meta/final_experiment_summary.csv`。

---

## Level 2：C++ 核心源码补丁正确性复现（需要 CMake + C++ 编译器，约 10–20 分钟）

```powershell
# 从资料仓库父目录执行，将历史补丁应用到单独检出的基线
Set-Location ..
git clone https://github.com/ggml-org/llama.cpp llama-p6-check
Set-Location llama-p6-check
git checkout 51b2562cd0db941d14dd58b39ccdd84c3ecd1086
git apply ..\qwen3-course-materials\source\patches\P6_final.patch
git diff --stat
# 期望：5 files changed, 136 insertions(+), 6 deletions(-)

# 2. 编译并运行原生单元测试
cmake -S . -B build-cpu -DBUILD_SHARED_LIBS=OFF -DGGML_CUDA=OFF -DLLAMA_BUILD_TESTS=ON -DLLAMA_BUILD_SERVER=OFF
cmake --build build-cpu --config Release --target test-batch-alloc --parallel 4
.\build-cpu\bin\Release\test-batch-alloc.exe
# 期望：63 tests, 456 assertions, 0 failures
```

验证当前 PR 时，在公开 Fork 中检出 `8c11ad2b9`，使用同样的静态构建选项，预期 64 个用例、486 条断言、0 失败。历史补丁和当前 PR 各有对应构建证据。[上游版本表](docs/UPSTREAM_CONTRIBUTION_STATUS.md)

---

## Level 3：端到端推理与性能复现（需要准备模型权重，约 20–60 分钟）

```powershell
# 下载历史复现用的预构建 GGUF 到 <WORKSPACE_ROOT>/models/
python scripts\p1\download_models.py

# 在下方版本表所列二进制就位后运行历史 PM1
python run.py reproduce --stage performance --only PM1
```

| 对照 | 基线与补丁版本 | 默认二进制目录（其下为 `bin/Release`） |
| --- | --- | --- |
| 历史 PM1、PM2 及 L1、L4 | `51b2562cd`、`8f85082d2` | `llama-p6-base/build-base-cpu-static`、`llama-p6-pr/build-pr-cpu-static` |
| 课程 R1–R5、PM3 | `9a278b02b`、`8326f614d` | `llama.cpp/build-cpu`、`llama.cpp/build-p4-cpu`，CUDA 用相应 `build-cuda`、`build-p4-cuda` |
| 当前 PR 同源 CPU | `237d04487`、`8c11ad2b9` | `tmp/pr34649-same-gguf/build-base`、`tmp/pr34649-same-gguf/build-opt` |

在对应版本的独立工作树中用 CMake 构建 `llama-server`，历史目录组合见 [配置文件](configs/p6/reproduction.json)。需要自定义位置时，可复制配置、修改 `binaries` 中的目录，然后传 `--config`。`--output-dir` 指向一个新目录，缺省自动在 `results/p6/reproduction/reruns/` 创建新运行。`analysis` 复算存档数据，无需编译或加载模型。

当前 PR 的具体构建参数、配对命令和模型哈希见 [复测记录](results/p8/PR34649_cpu_l512_np4/)。

## 重建提交材料

`python run.py build-docs --scope submission` 需要 Windows 上的 Microsoft Word，用来生成模板 DOCX、PDF 与答题框文本。`--scope archive` 通过 Edge 或 Chrome 重建扩展技术报告，`--scope slides` 通过 PowerPoint 导出可选的答辩材料。已有附件可直接打开，无需上述工具。

详细环境依赖、统计协议与已知边界见 [REPRODUCIBILITY.md](REPRODUCIBILITY.md) 与 [docs/ENGINEERING_SPEC.md](docs/ENGINEERING_SPEC.md)。
