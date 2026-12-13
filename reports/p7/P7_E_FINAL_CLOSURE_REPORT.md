# P7-E-Final 最终交付与项目收尾报告

生成日期：2026-12-13  
项目：基于 CPU-GPU 异构架构的 Qwen3 大语言模型推理性能分析与优化  
本文件为最终收尾报告；历史 `reports/p7/P7_E_FINAL_REPORT.md` 未被覆盖或改写。

## 1. 本次执行范围

本次仅执行 P7-E-Final 最终提交收尾：

- 未启动 P8 或其他新研究开发阶段；
- 未修改 P6 最终补丁算法逻辑；
- 未修改 P1–P6 原始实验数据；
- 未重跑 P5/P6 大规模性能实验；
- 未重新开展完整 CUDA 后端构建；
- 未删除失败日志或负向结果；
- 未合并 P5 与 P6 统计，未把 P5 收益归给 P6；
- 未修改历史 Commit，未执行 rebase、reset --hard 或 force push；
- 未修改全局 Git 用户名/邮箱；
- 未创建上游 PR/Issue/Release，未自动提交课程平台。

完成的工作：

1. 个人信息同步与残留占位符清理；
2. 正式报告、PPTX 与 PDF 重建；
3. 最终归档 ZIP 重建与独立解包验收；
4. 两个课程仓库核查与资料仓库本地提交；
5. 远程提交状态核查与操作指南；
6. 最终交付索引、评分证据与收尾报告更新。

## 2. 个人信息处理

`scripts/p7/submission_config.py` 已包含真实字段：

- 课程名称：计算机组成和体系结构；
- 学生姓名：安玲玉 熊可昕；
- 学号：已填写（本报告不展开完整号码）；
- 完成日期：2026年12月；
- 班级：用户明确删除，不显示；
- 指导教师：用户明确删除，不显示。

处理结果：

- `build_report.py` 与 `build_defense_ppt.py` 已移除对已删除字段的导入和封面行，避免 `ImportError`；
- 报告 PDF、报告 HTML、PPTX 与答辩 PDF 全文检查：`待填写` = 0、`52班` = 0、`指导教师` = 0；
- 历史审计报告中的旧占位符记录保留，属于真实历史，不回写。

```text
PERSONAL_INFO_STATUS = COMPLETE
CLASS_FIELD = INTENTIONALLY_OMITTED
ADVISOR_FIELD = INTENTIONALLY_OMITTED
```

课程 PDF 第 68–70 页未规定班级或指导教师为必填字段，因此删除不构成课程要求缺失。

## 3. 正式报告与答辩材料

### 3.1 报告

| 项目 | 结果 |
|---|---|
| 页面 | 64 页（封面 1 + 目录 2 + 正文 61） |
| 中文正文 | 22,121 字 |
| 图 | 27 |
| 表 | 25 |
| 参考文献 | 23 |
| 标题/书签 | 86 |
| PDF 大小 | 7,547,074 B |
| 数据核对 | 25/25 PASS |
| 版面审计 | 16/16 PASS |

封面已实检：真实课程名称、姓名、学号、日期；无班级/指导教师；无大面积空白。

### 3.2 答辩

| 项目 | 结果 |
|---|---|
| PPTX 页数 | 20（12 主讲 + 8 备用） |
| 演讲者备注 | 20/20 |
| PDF 页数 | 20 |
| PPTX 大小 | 3,379,582 B |
| PDF 大小 | 1,838,335 B |
| 答辩审计 | 41 checks / 0 failures |
| Q&A | 70 问 |
| 图件映射 | 18 行 |

PDF 由本机 PowerPoint COM 从重建后的 PPTX 实际导出，不是旧文件改名。

## 4. 最终归档包

| 项目 | 结果 |
|---|---|
| 文件 | `Qwen3_Course_Project_Final_Archive.zip` |
| 绝对路径 | `D:\Qwen3-course-project\submission\Qwen3_Course_Project_Final_Archive.zip` |
| 压缩前 staging | 5,939 文件 / 202,400,570 B |
| ZIP 大小 | 96,889,602 B（92.40 MiB） |
| ZIP 条目 | 5,939 |
| 清单行 | 5,938 |
| CRC | `None`，无损坏 |
| 路径安全 | 不安全路径 0；反斜杠路径 0 |
| 重复条目 | 0 |
| 清单一致性 | 缺失 0；未列 0；大小不一致 0 |
| 编译产物/缓存 | 0 / 0 |
| 模型权重 | 0 |
| 敏感模式 | 0 命中 |
| 独立解包 | `D:\Qwen3-course-project\submission_verify_final\`，5,939 文件 |
| 独立副本哈希 | 报告、PPTX、答辩 PDF 均与包内对应文件一致 |

独立解包回归：

```text
verify_submission.py       29/29 PASS
pytest tests/p6            12 passed
verify_report_data.py      25/25 PASS
audit_report_pdf.py        16/16 PASS
audit_defense_materials    41/41 PASS
recompute_p5_ablation      80 rows / 16 cells / 20 tests / 0 mismatches
build_experiment_summary   402 rows / 25 fields
demo_ubatch_predicate      5 cases / 0 failures
```

关键输入文件 `experiments/p1/prompts.json` 与 `experiments/p3/quality_prompts.json` 均已包含。

旧候选包 `Qwen3_Course_Project_Submission_Candidate.zip`（96,892,146 B）保留为历史备份，不再标记为最新。

ZIP 仅用于本地归档、备份与独立复现，不替代课程 Git 提交。

## 5. 两个课程 Git 仓库

### 5.1 资料仓库

| 项目 | 值 |
|---|---|
| 路径 | `D:\Qwen3-course-project\qwen3-course-materials` |
| 分支 | `main` |
| 资产提交 | `f4d1e5b4d97586a83bc3205f2ddaa14825e170a0` |
| 后续文档提交 | 见 `git log --oneline f4d1e5b..HEAD` |
| Message | `docs: finalize Qwen3 course project report and submission materials` |
| 变更 | 267 文件；+69,616/−228 |
| 工作区 | clean |
| 远程 | `ssh://git@ssh.github.com:443/alythynne502-hash/qwen3-course-materials.git` |
| 相对远程 | 未 push；领先数与最终 HEAD 分别以 `git rev-list --count origin/main..HEAD`、`git rev-parse HEAD` 为准 |

### 5.2 核心源码仓库

| 项目 | 值 |
|---|---|
| 路径 | `D:\Qwen3-course-project\llama.cpp` |
| 分支 | `course/qwen3-inference-optimization` |
| HEAD | `8326f614d1b0c48e64872dface44e1c115128d3a` |
| 工作区 | clean |
| 本次新增 Commit | 无（既有提交已满足交付） |

P6 贡献分支位于同一 Git 对象库：

| 项目 | 值 |
|---|---|
| 路径 | `D:\Qwen3-course-project\llama-p6-pr` |
| 分支 | `fix/multi-sequence-decode-threadpool` |
| HEAD | `8f85082d29315553268693c570473cdf52484570` |
| 父提交 | `51b2562cd0db941d14dd58b39ccdd84c3ecd1086` |
| 工作区 | clean |

P6 未合并进旧课程分支，保留独立历史。`llama-p5-diag` 的既有诊断修改未提交。

### 5.3 远程状态

只读 `git ls-remote` 对资料仓库、核心仓库 origin 与 upstream 均返回：

```text
Permission denied (publickey)
```

因此：

```text
GIT_LOCAL_STATUS = COMPLETE
GIT_REMOTE_STATUS = PENDING_USER_AUTHORIZATION
COURSE_SUBMISSION_STATUS = PENDING_GIT_PUSH
UPSTREAM_CONTRIBUTION_STATUS = LOCAL_PATCH_NOT_SUBMITTED
```

未 push、未创建远程仓库、未修改仓库可见性、未创建 PR。

## 6. 研究结果与证据边界

最终材料保留原有研究结论：

- P5 主条件（1.7B Q4_K_M、CPU、l512、np4）：比值 `1.0417468`，95% CI `[1.0118483, 1.0741285]`，10/10 正，精确 Wilcoxon `p=0.001953125`，TPOT −7.204%，E2E −4.002%；
- 该收益属于 P5 候选判据 `8326f614d`，不得归给 P6 最终补丁；
- P6 PM1：比值 `1.0119662`，95% CI `[0.9763464, 1.0434618]`，n=3；PM2/PM3 为单配对；PM1 CI 跨 1；
- P5 与 P6 基线、构建与 GGUF 工件不同，禁止合并统计；
- Q5_K_M/Q3_K_M 等负向结果、KV Q4 质量损失与 CUDA 中性结果继续保留；
- 上游 PR 未创建、未合并，不得申报 +10% 加分。

## 7. 已知限制

- 单台笔记本、单一 CPU/GPU 平台；
- P6 可统计复现仅 3 对（PM1），PM2/PM3 无 CI；
- 线程调度机制缺少硬件性能计数器证据；
- RSS 每轮约 +280 MB 的增长未定位；
- 全仓单次 `pytest` 存在历史收集冲突，需按阶段执行；
- 模型权重不随归档包分发；
- 远程 SSH 认证当前不可用；
- 课程文档未规定平台、分支、仓库名、可见性与截止时间，需以教师通知为准。

## 8. 用户仍需完成的操作

1. 配置 GitHub SSH 公钥，验证 `ssh -T -p 443 git@ssh.github.com`。
2. 确认两个仓库地址、目标分支、仓库可见性，以及含姓名/学号的报告是否允许公开。
3. 授权后按 `submission/GIT_SUBMISSION_GUIDE.md` 执行 Push：

```powershell
git -C D:\Qwen3-course-project\qwen3-course-materials push -u origin main
git -C D:\Qwen3-course-project\llama.cpp push -u origin course/qwen3-inference-optimization
git -C D:\Qwen3-course-project\llama-p6-pr push -u origin fix/multi-sequence-decode-threadpool
```

4. 推送后核实远程 SHA 与教师访问方式。
5. 按课程要求提交仓库链接或平台材料；ZIP 不作为课程正式提交。
6. 如需上游开源加分，另行授权创建 fork/PR；当前不得申报。

## 9. 最终状态

```text
P7_E_FINAL_STATUS = COMPLETE_WITH_OPEN_ITEMS
PERSONAL_INFO_STATUS = COMPLETE
PROJECT_LOCAL_DELIVERY_STATUS = COMPLETE
GIT_LOCAL_STATUS = COMPLETE
GIT_REMOTE_STATUS = PENDING_USER_AUTHORIZATION
COURSE_SUBMISSION_STATUS = PENDING_GIT_PUSH
UPSTREAM_CONTRIBUTION_STATUS = LOCAL_PATCH_NOT_SUBMITTED
RESEARCH_DEVELOPMENT_STATUS = COMPLETE
```
