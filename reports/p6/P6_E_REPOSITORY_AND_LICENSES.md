# P6-E 仓库文档、可复现性与许可证登记

- 状态：**P6_E_COMPLETE**
- 日期：2026-12-11
- 范围：P6-E（仓库文档与结构）与 P6-E2（数据、模型、许可证登记）
- 约束：未推送、未建 fork/PR、未创建 issue、未上传模型或数据、未修改远程设置。

## 1. 交付物

| 文件 | 作用 | 状态 |
|---|---|---|
| `README.md` | 项目定位、上游与自有工作区分、环境、版本、快速开始、P1–P6 入口、关键结果、限制、上游状态、报告索引 | 已重写 |
| `docs/REPRODUCIBILITY.md` | 从零复现：检出、补丁、依赖、模型获取、构建、P1–P5/P6 命令、分析、FAQ | 新建 |
| `docs/DATA_SOURCES.md` | 源码/模型/数据集/提示词/实验数据/依赖的来源与获取方式 | 新建 |
| `docs/LICENSES.md` | 已确认许可证、未确认项、文件级映射、发布前检查 | 新建 |
| `docs/data_sources.csv` | 24 条资产登记，13 个固定字段 | 新建并校验 |
| `requirements.txt` | Python 依赖及版本下限 | 新建 |
| `.gitignore` | 保留 P6 构建证据、隐藏临时缓存 | 修改 |
| `scripts/p1/build_cpu.ps1`、`build_cuda.ps1` | 去掉硬编码绝对路径，按脚本位置推导仓库根目录 | 修改 |

## 2. README

覆盖内容：

- 课题名称与一句话结论：CPU 多序列解码路径的 ubatch 判定修复；P5 主条件有统计显著收益，P6 最新上游复现为中性。
- 明确“上游工作 / 本人工作”：llama.cpp 源码、模型与 WikiText 为第三方；补丁、实验设计、测量引擎、统计与文档为本人完成。
- 精确环境：CPU、GPU、驱动、CUDA、MSVC、CMake、Python、依赖版本。
- 版本表：课程基线 `9a278b02…`、P4/P5 修复 `8326f614…`、P6 基线 `51b2562c…`、P6 补丁 `8f85082d…`、网页观察的最新 master `d3178706…`（未 fetch）。
- 快速开始：CPU/CUDA 构建、单请求、`reproduce.py --stage smoke --only R`、`--stage performance --only PM3`、测试。
- P1–P6 章节入口与报告链接。
- 关键结果表：P4 探索、P5 正式验证、P6 最新上游中性结果并列，不混用。
- 限制：单机单卡、Python 客户端开销、CUDA 最新构建无 `llama-server`、H2 未决、P6 未产生新的显著收益。
- 上游状态：未 push/fork/PR/review/merge；不对未验证的 fork 作声明。

## 3. 可复现指南

`docs/REPRODUCIBILITY.md` 的结构：

1. 公共前置条件与磁盘/时间估算。
2. 目录布局：`qwen3-course-project/llama.cpp` 与 `qwen3-course-materials` 并列。
3. 三个固定检出与补丁：`9a278b02`、`51b2562c`、`8f85082d`，以及 P4/P5 的 `8326f614`。
4. 依赖安装；说明 `gguf` 来自 `llama.cpp/gguf-py` 而非 PyPI。
5. 模型获取：ModelScope revision、转换、一步量化；权重不入库。
6. 构建：CPU 静态基线/补丁、CUDA 共享补丁、课程 CUDA `build-cuda`；说明诊断构建不得用于性能结论。
7. 快速路径：最小单请求、最小 smoke、最小性能窗口、测试。
8. 完整路径：P1–P5 各阶段的配置、命令、输出与资源估算；P6 `reproduce.py` 的 smoke/performance/analysis。
9. 分析与图：P5 汇总、P6 derived 重算、图清单。
10. FAQ：P4 模块遮蔽、CUDA server 缺失、路径含空格、端口占用、模型缺失。

所有命令均来自本仓库实际脚本；未写入未执行的命令。

## 4. 数据与许可证登记（P6-E2）

`docs/data_sources.csv` 使用固定字段：

`asset_id, asset_name, asset_type, upstream_url, version_or_revision, original_filename, local_artifact, license, license_evidence_url, acquisition_method, transformation, redistribution_status, notes`

统计：

| 维度 | 结果 |
|---|---|
| 行数 | 24 |
| 资产类型 | source_code、model_weights、dataset、experiment_input、experiment_data、third_party_dependency |
| 许可证字段 | MIT 5；Apache-2.0 及派生说明 8；CC BY-SA 3.0 2；BSD-3-Clause 3；Matplotlib 1；项目待定 5 |
| 空字段 | 无证据的字段留空或写 `UNKNOWN`/待确认，不猜测 |

覆盖资产：

- llama.cpp 课程基线、P4/P5 修复、P6 基线、P6 补丁（MIT）。
- Qwen3-1.7B / 0.6B 官方源（Apache-2.0，含 ModelScope revision）。
- P1 参考 GGUF（基础模型 Apache-2.0；GGUF 仓库未单独声明）。
- P3 F16 与各量化 GGUF（Apache-2.0 派生；不入库）。
- WikiText-2 raw test 原始 parquet 与处理后文本（CC BY-SA 3.0，revision `49eb824…`）。
- P1/P3 提示词、P4/P5 并发输入与稳定性输入（项目自拟）。
- P1–P5 原始/派生实验数据（项目自有，待定许可证）。
- 脚本与测试（项目自有，待定许可证）。
- numpy、matplotlib、psutil、scipy、pytest、gguf-py（第三方依赖，仅版本声明）。

`docs/DATA_SOURCES.md` 补充了获取、转换、量化与再分发状态；`docs/LICENSES.md` 补充了文件级映射与发布前检查。

## 5. 路径可移植性与依赖

- `scripts/p1/build_cpu.ps1` 与 `build_cuda.ps1` 原先依赖固定绝对路径；现由 `$PSScriptRoot` 推导：
  - `$ProjectRoot`：`qwen3-course-project`；
  - `$materialsRoot`：`qwen3-course-materials`。
- 参数默认值保持原语义，显式传参仍可覆盖。
- 新增 `requirements.txt`：numpy>=1.26、matplotlib>=3.8、psutil>=5.9、scipy>=1.11、pytest>=8.0；注明 `gguf` 来自 llama.cpp。
- 未添加 `pyproject.toml` 或锁文件，避免把本机环境伪装成可移植包。

## 6. 仓库卫生

- `.gitignore` 增加 `!results/p1/build/`、`!results/p1/build/**`、`!results/p6/reproduction/build/`、`!results/p6/reproduction/build/**`，使构建日志和测试日志可作为证据提交。
- 增加 `results/p5/tmp/`、`results/p6/tmp/`，隐藏 token 缓存与临时生成器。
- 验证：`git check-ignore -v results/p6/reproduction/build/cpu-base/CMakeCache.txt` 命中否定规则，说明构建证据未被忽略；`results/p6/tmp/make_data_sources.py` 被忽略。
- 当前 `results/p6/reproduction/build/` 下保留 9 个 configure/build/test 日志，未包含二进制或 CMake 缓存。
- 仓库规模：Git 跟踪 5,442 个文件；工作树（不含 `.git`）约 133 MiB，其中 `results/` 约 123 MiB，主要是原始日志与图表。未包含模型权重、GGUF、构建产物、虚拟环境。

## 7. 已同步修正

- `reports/p5/P5_FINAL_REPORT.md` 将“无回退/无收益”等超出统计证据的措辞改为“未检测到明确回退/差异”，与 P5 CI 全部跨 1 的事实一致。原始数据、失败记录与负结果未改动。
- README 中 P3/P4 命令改为仓库实际存在的入口：P3 `run_p3.py`，P4 `run_e2.py`、`run_e5.py`、`run_e7.py`、`run_c1_ab.py`，不再引用不存在的 `run_p4.py`。

## 8. 未决事项

| 事项 | 影响 | 需要 |
|---|---|---|
| 资料仓库无顶层 LICENSE | 公开后默认保留所有权利，无法声明开源 | 用户选择许可证后添加 |
| LMStudio GGUF 仓库未单独声明许可 | 只能记录基础模型许可 | 不分发该文件即可规避 |
| WikiText 处理文本的 CC BY-SA 3.0 义务 | 需署名、变更说明、相同方式共享 | 发布说明中保留 |
| 上游 issue/PR 关联与“不创建 issue”冲突 | 影响 P6-G/P6-I 流程 | 正式发布前用户决定 |
| 最新 CUDA 构建无 `llama-server` | P6 CUDA 只能做功能/构建验证 | 已在 README 与 P6-D 披露 |

## 9. 验证记录

```text
docs/data_sources.csv: 24 rows, 13 fields, 6 asset types
git ls-files: 5442 files
working tree (without .git): 133M; results/: 123M
build evidence: 9 logs untracked and not ignored
results/p6/tmp: ignored
```

## 10. 结论

P6-E 与 P6-E2 的文档、登记与仓库卫生工作完成。仓库可以从 README 与 `docs/REPRODUCIBILITY.md` 出发复现 P1–P6；数据与许可证边界已登记，未确认项明确留给用户决定。未执行任何远程操作。

**P6_E_COMPLETE**
