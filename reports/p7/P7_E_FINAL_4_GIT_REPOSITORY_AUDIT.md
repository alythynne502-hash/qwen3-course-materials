# P7-E-Final-4 Git 仓库审计

生成日期：2026-12-13  
审计对象：资料仓库 `qwen3-course-materials` 与 `llama.cpp` 四个工作树。

## 1. 资料仓库

| 项目 | 值 |
|---|---|
| 绝对路径 | `D:\Qwen3-course-project\qwen3-course-materials` |
| 分支 | `main` |
| 审计前 HEAD | `89c9c3fa64a2c4e4dc0ad2eeb76684eb57db0483` |
| 资产提交 | `f4d1e5b4d97586a83bc3205f2ddaa14825e170a0` |
| 后续文档提交 | 见 `git log --oneline f4d1e5b..HEAD` |
| 最终 HEAD | 以 `git rev-parse HEAD` 为准 |
| 远程 | `origin` = `ssh://git@ssh.github.com:443/alythynne502-hash/qwen3-course-materials.git` |
| 远程跟踪 | `origin/main` |
| 相对远程领先 | 以 `git rev-list --count origin/main..HEAD` 为准 |
| 推送状态 | 未 push |

提交前工作区：

- 已跟踪修改：`README.md`、`docs/COURSE_GRADING_EVIDENCE.md`；
- 未跟踪顶层路径：`QUICK_START.md`、`REPRODUCIBILITY.md`、`SUBMISSION_README.md`、`THIRD_PARTY_NOTICES.md`、`docs/UPSTREAM_CONTRIBUTION_STATUS.md`、`figures/`、`report/`、`reports/p7/`、`results/p7/`、`scripts/p7/`、`slides/`、`source/`；
- 未使用 `git add -A`，按上述明确路径暂存。

## 2. 忽略规则检查

`.gitignore` 已覆盖：

```text
*.gguf
*.safetensors
*.bin
build/
build-cpu/
build-cuda/
*.exe
*.dll
*.obj
*.lib
*.pdb
__pycache__/
*.py[cod]
.pytest_cache/
*.nsys-rep
*.qdrep
.env
.env.*
*.pem
*.key
*.user
```

对关键交付文件执行 `git check-ignore -v`：

| 文件 | 结果 |
|---|---|
| `report/report.pdf` | 可跟踪 |
| `report/report.html` | 可跟踪 |
| `slides/P7_defense.pptx` | 可跟踪 |
| `slides/P7_defense.pdf` | 可跟踪 |
| `results/p5/analysis/main_summary.csv` | 可跟踪 |
| `figures/p7/fig07_qwen3-1.7b_cpu_throughput.png` | 可跟踪 |
| `source/patches/P6_final.patch` | 可跟踪 |
| `experiments/p1/prompts.json` | 可跟踪 |
| `reports/p7/final_experiment_summary.csv` | 可跟踪 |

## 3. 暂存内容审计

| 项目 | 值 |
|---|---:|
| 暂存文件数 | 267 |
| 插入行 | 69,616 |
| 删除行 | 228 |
| 暂存内容大小 | 33,514,222 B（31.96 MiB） |
| 最大单文件 | `report/report.pdf`，7,547,074 B |
| 模型权重 | 0 |
| 编译产物 | 0（忽略规则拦截） |
| 缓存目录 | 0（忽略规则拦截） |
| 敏感模式 | 最终 ZIP 全文扫描 0 命中；暂存内容未新增凭据 |

关键文件已暂存：

```text
report/report.pdf
report/report.md
report/report.html
slides/P7_defense.pptx
slides/P7_defense.pdf
source/patches/P6_final.patch
source/patches/P6_patch_summary.md
scripts/p7/submission_config.py
results/p7/
reports/p7/
```

## 4. 核心源码工作树

| 工作树 | 分支/状态 | HEAD | 工作区 |
|---|---|---|---|
| `D:\Qwen3-course-project\llama.cpp` | `course/qwen3-inference-optimization` | `8326f614d1b0c48e64872dface44e1c115128d3a` | 干净 |
| `D:\Qwen3-course-project\llama-p6-pr` | `fix/multi-sequence-decode-threadpool` | `8f85082d29315553268693c570473cdf52484570` | 干净 |
| `D:\Qwen3-course-project\llama-p6-base` | detached HEAD | `51b2562cd0db941d14dd58b39ccdd84c3ecd1086` | 干净 |
| `D:\Qwen3-course-project\llama-p5-diag` | detached HEAD | `8326f614d1b0c48e64872dface44e1c115128d3a` | `src/llama-context.cpp` 预存诊断修改 +10/−1 |

说明：

- 四个工作树共享同一 Git 对象库，`git worktree list` 已核实。
- P6 未合并进 `course/qwen3-inference-optimization`；两个提交保持独立。
- `llama-p5-diag` 的修改属于既有诊断记录，未提交、未清理。
- 核心仓库已有提交满足课程“commit 提交”要求，本次无需新建源码提交：

```text
课程核心提交：8326f614d fix: select decode threadpool for multi-sequence decode ubatches
P6 贡献提交：8f85082d2 fix: select the decode threadpool for multi-sequence decode
P6 父提交：  51b2562cd
```

远程关系：

- `origin`：`ssh://git@ssh.github.com:443/alythynne502-hash/llama.cpp.git`
- `upstream`：`ssh://git@ssh.github.com:443/ggml-org/llama.cpp.git`
- 未 push、未创建远程 fork、未创建 PR。

## 5. 提交后校验

```text
HEAD = f4d1e5b4d97586a83bc3205f2ddaa14825e170a0
工作区 = clean
资产提交树文件数 = 5,891；状态文档提交后以 `git ls-tree -r --name-only HEAD | wc -l` 为准
```

从 `git ls-tree -r --name-only HEAD` 确认已包含：

```text
report/report.pdf
report/report.md
slides/P7_defense.pptx
slides/P7_defense.pdf
source/patches/P6_final.patch
scripts/p7/submission_config.py
results/p7/
reports/p7/P7_E_FINAL_*.md
```

## 5.1 已提交树独立验证

为避免只验证工作目录，使用 `git archive HEAD` 导出已提交树到 `D:\Qwen3-course-project\commit_verify_final`，再从该目录执行：

```text
导出文件数：5,895（ZIP 条目 6,122，含目录）
ZIP CRC：None
verify_submission.py：29/29 PASS
verify_report_data.py：25/25 PASS
audit_report_pdf.py：16/16 PASS
pytest tests/p6：12 passed
recompute_p5_ablation.py：80 rows / 16 cells / 20 tests / 0 mismatches
```

说明：上述导出只包含 Git 已提交内容，不依赖未跟踪文件；验证通过表明课程资料仓库提交树包含报告、PPT、数据、脚本与 P6 补丁等必要资产。

## 6. 结论

```text
MATERIALS_REPOSITORY_LOCAL_STATUS = COMMIT_CREATED
MATERIALS_HEAD = f4d1e5b4d97586a83bc3205f2ddaa14825e170a0
MATERIALS_WORKTREE = CLEAN
SOURCE_REPOSITORY_LOCAL_STATUS = EXISTING_COMMITS_READY
CORE_HEAD = 8326f614d1b0c48e64872dface44e1c115128d3a
P6_HEAD = 8f85082d29315553268693c570473cdf52484570
GIT_REMOTE_STATUS = PENDING_USER_AUTHORIZATION
```
