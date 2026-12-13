# P7-E-Final-5 远程提交准备与状态

生成日期：2026-12-13  
本阶段未执行任何 push、未创建远程仓库、未修改仓库可见性、未创建 PR。

## 1. 远程仓库清单

### 资料仓库

```text
路径：D:\Qwen3-course-project\qwen3-course-materials
分支：main
资产提交：f4d1e5b；后续文档提交见 git log --oneline f4d1e5b..HEAD；当前 HEAD 以 git rev-parse HEAD 为准
远程：origin
URL：ssh://git@ssh.github.com:443/alythynne502-hash/qwen3-course-materials.git
跟踪：origin/main；领先数以 `git rev-list --count origin/main..HEAD` 为准
```

### 核心源码仓库

```text
路径：D:\Qwen3-course-project\llama.cpp
分支：course/qwen3-inference-optimization
HEAD：8326f614d1b0c48e64872dface44e1c115128d3a
origin：ssh://git@ssh.github.com:443/alythynne502-hash/llama.cpp.git
upstream：ssh://git@ssh.github.com:443/ggml-org/llama.cpp.git
跟踪：该分支当前未设置上游跟踪
```

```text
路径：D:\Qwen3-course-project\llama-p6-pr
分支：fix/multi-sequence-decode-threadpool
HEAD：8f85082d29315553268693c570473cdf52484570
origin：ssh://git@ssh.github.com:443/alythynne502-hash/llama.cpp.git
upstream：ssh://git@ssh.github.com:443/ggml-org/llama.cpp.git
跟踪：upstream/master，ahead 1
```

注意：P6 分支当前上游跟踪指向 `upstream/master`，直接执行无参数 `git push` 可能产生非预期目标。远程操作必须显式写 `origin` 与分支名。

## 2. 远程可达性与认证

对三个远程执行只读 `git ls-remote`：

```text
资料仓库 origin：Permission denied (publickey)
核心仓库 origin：Permission denied (publickey)
核心仓库 upstream：Permission denied (publickey)
```

结论：

- 远程地址存在，但当前环境没有可用的 SSH 公钥认证；
- 未尝试修改 SSH 配置、未生成新密钥、未切换 HTTPS、未输出任何密钥内容；
- 即使获得 push 授权，也必须先由用户完成 GitHub SSH key 配置，或明确授权改用 HTTPS/凭据方式。

## 3. 授权边界

以下项目必须由用户明确确认后才能执行远程写入：

| 项目 | 当前状态 |
|---|---|
| 是否允许 push | 未授权 |
| 资料仓库远程 URL | 已知，用户未确认是否作为课程提交目标 |
| 核心仓库远程 URL | 已知用户 fork，未确认是否已创建/可写 |
| 目标分支 | 资料 `main`；核心 `course/qwen3-inference-optimization`；P6 `fix/multi-sequence-decode-threadpool`，均未确认 |
| 是否允许创建远程仓库 | 未授权 |
| 仓库可见性 | 未确认 |
| 含姓名/学号的报告是否可公开 | 未确认 |
| 教师访问/邀请方式 | 未确认 |
| 是否允许创建上游 PR | 未授权 |

## 4. 待用户授权后的命令

### 4.1 前置检查

```powershell
ssh -T -p 443 git@ssh.github.com
git -C D:\Qwen3-course-project\qwen3-course-materials remote -v
git -C D:\Qwen3-course-project\llama.cpp remote -v
```

认证应返回 GitHub 用户名或成功提示；若仍为 `Permission denied`，不得继续 push。

### 4.2 资料仓库

```powershell
git -C D:\Qwen3-course-project\qwen3-course-materials push -u origin main
```

### 4.3 核心仓库课程分支

```powershell
git -C D:\Qwen3-course-project\llama.cpp push -u origin course/qwen3-inference-optimization
```

### 4.4 P6 贡献分支

```powershell
git -C D:\Qwen3-course-project\llama-p6-pr push -u origin fix/multi-sequence-decode-threadpool
```

说明：

- 必须显式指定 `origin`，避免因 P6 分支跟踪 `upstream/master` 而误推上游。
- 本阶段不执行上述命令。
- 上游 PR 需在 push 后由用户确认是否创建；本次未创建 Issue、PR 或 Release。

## 5. 推送后验证

```powershell
git -C D:\Qwen3-course-project\qwen3-course-materials ls-remote --heads origin main
git -C D:\Qwen3-course-project\llama.cpp ls-remote --heads origin course/qwen3-inference-optimization
git -C D:\Qwen3-course-project\llama-p6-pr ls-remote --heads origin fix/multi-sequence-decode-threadpool
```

预期远程 SHA：

```text
资料仓库 main：与本地 `git rev-parse HEAD` 一致（至少包含资产提交 f4d1e5b）
核心课程分支：8326f614d1b0c48e64872dface44e1c115128d3a
P6 分支：8f85082d29315553268693c570473cdf52484570
```

## 6. 状态

```text
GIT_REMOTE_STATUS = PENDING_USER_AUTHORIZATION
REMOTE_AUTH_STATUS = SSH_PUBLICKEY_DENIED
MATERIALS_PUSH_STATUS = NOT_PUSHED
CORE_PUSH_STATUS = NOT_PUSHED
P6_PUSH_STATUS = NOT_PUSHED
UPSTREAM_PR_STATUS = NOT_CREATED
UPSTREAM_CONTRIBUTION_STATUS = LOCAL_PATCH_NOT_SUBMITTED
COURSE_SUBMISSION_STATUS = PENDING_GIT_PUSH
```
