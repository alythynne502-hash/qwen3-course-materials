# 工程架构与详细开发规格说明（Engineering Specification）

> **项目名称**：基于 CPU-GPU 异构架构的 Qwen3 大语言模型推理性能分析与优化  
> **维护仓库**：`qwen3-course-materials`（MIT License） & `llama.cpp` Fork（MIT License）  
> **适用读者**：项目成员、外部复现者与课程评审教师

---

## 1. 系统总体架构与双仓库边界

本项目采用**核心推理引擎 Fork 与课程实验工程解耦**的双仓库布局，确保向上游提交的 C++ 补丁保持最小、纯净，同时所有实验脚本、统计引擎、原始数据与报告资产均可独立审计与复现。

```mermaid
flowchart TB
    subgraph PublicEntry["统一对外入口（零本机路径、通用术语）"]
        CLI["run.py<br/>check-env | build | reproduce | demo | test | build-docs | audit"]
        DOC["README.md / QUICK_START.md / REPRODUCIBILITY.md / LICENSE"]
        DELIV["report/report.pdf + report/meta/*.csv<br/>slides/defense_slides.pptx & .pdf"]
    end

    subgraph EnvLayer["跨机器环境适配层"]
        EP["scripts/common/env_paths.py<br/>环境变量 > 自动探测(nvcc / vswhere) > 相对路径"]
    end

    subgraph Engine["实验与验证模块"]
        TOOLS["tools/p2/ (OpenMP CPU & CUDA 带宽微基准)"]
        SCR["scripts/ (构建 / 压测 / 量化 / 统计 / 绘图 / 出版)"]
        TST["tests/ + pytest.ini (236 单测, 含路径便携性守卫)"]
        RES["results/ (不可变原始 CSV/JSON 记录)"]
    end

    subgraph Core["核心源码 Fork (alythynne502-hash/llama.cpp)"]
        B1["course/qwen3-inference-optimization (8326f614d, 候选修复)"]
        B2["fix/multi-sequence-decode-threadpool (8f85082d2, 5 文件最终补丁)"]
        B3["fix/multi-sequence-decode-threadpool-upstream (由 prepare_upstream_pr.ps1 生成)"]
    end

    CLI --> EP --> SCR
    SCR --> TOOLS
    SCR --> RES
    SCR --> DELIV
    CLI --> TST
    B3 -- "Issue + PR" --> UP["ggml-org/llama.cpp"]
```

---

## 2. 跨机器路径与工具链接口契约（`scripts/common/env_paths.py`）

为保证在任意目录与 Windows 开发环境克隆即可运行，所有脚本严禁硬编码个人盘符路径（如 `D:\...`、`C:\Users\...`），统一调用 `scripts/common/env_paths.py`：

| 函数 | 环境变量覆盖 | 默认回退与自动探测规则 |
|---|---|---|
| `get_repo_root()` | — | `Path(__file__).resolve().parents[2]` |
| `get_workspace_root()` | `QWEN3_WORKSPACE` | `get_repo_root().parent` |
| `get_llama_dir()` | `LLAMA_CPP_DIR` | `<WORKSPACE>/llama.cpp` |
| `get_upstream_pr_dir()` | `LLAMA_PR_DIR` | 优先 `<WORKSPACE>/llama-p8-pr`，其次 `<WORKSPACE>/llama-p6-pr` |
| `get_models_dir()` | `QWEN3_MODELS_DIR` | `<WORKSPACE>/models` |
| `find_cuda_home()` | `CUDA_PATH` / `CUDA_HOME` | `shutil.which("nvcc")` 上溯两级目录 |
| `find_vcvars64()` | `VCVARS64` / `VSINSTALLDIR` | `vswhere.exe -latest -prerelease -products * -property installationPath` 拼接 `VC/Auxiliary/Build/vcvars64.bat` |

自动化守卫：`tests/p6/test_portability.py` 在每次 `python run.py test` 与 `python run.py audit` 中扫描全仓脚本、配置、入口文档、报告与幻灯片，若出现任何个人盘符路径泄露立即失败。

---

## 3. 统一 CLI 门面规格（`run.py`）

| 命令 | 底层调用目标 | 预期结果 |
|---|---|---|
| `python run.py check-env` | `scripts/common/env_paths.py` | 输出 OS、Python、CMake、MSVC、CUDA 与各工作区目录探测状态 |
| `python run.py test` | `python -m pytest -q`（遵循 `pytest.ini`） | 单命令执行全仓 236 个单元测试，0 failed |
| `python run.py demo` | `demo_ubatch_predicate.py` + `demo_experiment_evidence.py` | 校验 5 类 `ubatch` 谓词边界并输出核心实验指标 |
| `python run.py build --backend cpu\|cuda\|all` | `scripts/p1/build_{cpu,cuda}.ps1` | 在独立构建目录编译 `llama.cpp` Release 二进制 |
| `python run.py reproduce --stage ...` | `scripts/p6/reproduce.py` | 执行功能冒烟、性能配对或离线统计复现 |
| `python run.py build-docs` | `build_report.py` + `build_defense_ppt.py` | 自动重建 `report/report.pdf` 与 `slides/defense_slides.pptx/.pdf` |
| `python run.py audit` | 报告数据 / PDF 版面 / 答辩材料 / 数据来源 / 路径守卫 | 全部校验项 PASS，审计 CSV 写入 `report/meta/` |

---

## 4. 全仓测试隔离规格（`pytest.ini`）

- 根目录 `pytest.ini` 启用 `addopts = --import-mode=importlib`，彻底消除历史分目录同名测试文件（`tests/p2/test_analysis.py` 与 `tests/p3/test_analysis.py`）的收集冲突。
- 冲突测试文件改用 `importlib.util.spec_from_file_location` 按唯一模块名（`qwen3_p2_analyze_results`、`qwen3_p3_analyze_results`）加载对应脚本，避免单进程 `sys.modules["analyze_results"]` 污染。

---

## 5. C++ 核心补丁与上游 PR 提交流程规格

### 5.1 最小 5 文件补丁（`8f85082d2`，`+136/−6`）

- `src/llama-batch.h`：在 `llama_ubatch` 中新增 `uint32_t n_seq_tokens_total` 与 `bool needs_batch_threads() const { return n_seq_tokens_total > n_seqs_unq; }`。
- `src/llama-batch.cpp`：在 `init`（debug 路径）、`ubatch_reserve`、`ubatch_add` 三条路径累计/填充 `n_seq_tokens_total`。
- `src/llama-context.cpp`：将 `process_ubatch` 的 `graph_compute(res->get_gf(), ubatch.n_tokens > 1)` 替换为 `ubatch.needs_batch_threads()`。
- `src/llama-kv-cache-dsv4.cpp`：同步初始化合成 `llama_ubatch` 的 `n_seq_tokens_total`。
- `tests/test-batch-alloc.cpp`：新增 `batch_threads_predicate` 原生单元测试（8 场景 / 42 条断言）。

### 5.2 在已配好 GitHub 凭据的终端一键执行上游 Rebase 与 PR 提交

1. **执行 Rebase、编译、原生测试与推送新分支（不修改/不 force-push 旧分支）**：
   ```powershell
   cd <WORKSPACE_ROOT>\qwen3-course-materials
   powershell -NoProfile -ExecutionPolicy Bypass -File scripts\p6\prepare_upstream_pr.ps1 -Push
   ```
2. **按 `llama.cpp` 规范先提可复现 Issue**：
   - 打开 `https://github.com/ggml-org/llama.cpp/issues/new`，参考 `docs/p6/pr/PR_BODY.md` 的 Problem / Current behavior 段落提交可复现 Issue，记下编号 `#<ISSUE_NUM>`。
3. **提交上游 Pull Request**：
   - 从 `alythynne502-hash:fix/multi-sequence-decode-threadpool-upstream` 向 `ggml-org/llama.cpp:master` 创建 PR，标题见 `docs/p6/pr/PR_TITLE.txt`，正文使用 `docs/p6/pr/PR_BODY.md` 并加上 `Fixes #<ISSUE_NUM>` 与刚跑通的 `test-batch-alloc` 输出。
4. **回填真实链接**：将 Issue URL 与 PR URL 填入 `docs/p6/pr/UPSTREAM_STATUS.md`、`report/report.md`、`scripts/p7/build_defense_ppt.py` 后执行 `python run.py build-docs`、`python run.py audit` 并推送。

---

## 6. 团队分工与双人 Git 协同留痕指南

| 成员 | 学号 | 主要负责模块 | 贡献份额 |
|---|---|---|---|
| 安玲玉 | 2024141530124 | 环境搭建与原生构建、异构架构性能建模与微基准、`llama.cpp` 源码审计与三阶段谓词补丁、原生测试与上游 PR 准备 | 50% |
| 熊可昕 | 2024141530097 | 权重与 KV Cache 量化实验、WikiText-2 困惑度评估、并发配对统计分析、课程报告撰写与答辩 PPT 制作 | 50% |

### 第二成员（熊可昕）提交真实审阅 Commit 的 3 步操作

为满足课程按两仓库 commit 历史核定参与度的要求，建议由熊可昕在完成对最终报告与答辩讲稿的真实审阅后，使用其本人 GitHub 账号执行一次真实的校对/确认提交：

```bash
# 1. 使用本人 Git 身份克隆资料仓库（先由仓库所有者邀请为 Collaborator）
git clone https://github.com/alythynne502-hash/qwen3-course-materials.git
cd qwen3-course-materials
git config user.name "<熊可昕 GitHub 用户名>"
git config user.email "<熊可昕 GitHub 绑定邮箱>"

# 2. 真实核对 report/report.md 附录 D 分工、slides/defense_script.md 讲稿或 docs/DISCUSSIONS.md 讨论记录并补充审阅意见
# （例如在 docs/DISCUSSIONS.md 末尾记录最终答辩分工与交叉复核确认）

# 3. 提交并推送至 main
git add docs/DISCUSSIONS.md
git commit -m "docs: confirm team review and defense division"
git push origin main
```

---

## 7. 仓库可见性与隐私规范

- **三仓库一律 Public（评分结束后方可转私有）**：按课程最终提交要求，上游原始仓库（`ggml-org/llama.cpp`）、核心 Fork（`alythynne502-hash/llama.cpp`）与资料仓库（`alythynne502-hash/qwen3-course-materials`）在评分期间全部保持 **Public**，确保教师侧 AI 评阅流程可直接拉取并分析全部 commit / PR 历史。评分结束后按个人隐私需求再转为 Private。
