# P6-I2 Fork 与远程仓库核实

- 阶段：P6-I2
- 日期：2026-12-11
- 状态：`P6_I2_COMPLETE`（远程访问未完成验证，已如实记录）
- 约束：只读查询；未创建 Fork、未 push、未修改任何远程仓库。

## 1. 本地远程配置

```text
origin   ssh://git@ssh.github.com:443/alythynne502-hash/llama.cpp.git (fetch)
origin   ssh://git@ssh.github.com:443/alythynne502-hash/llama.cpp.git (push)
upstream ssh://git@ssh.github.com:443/ggml-org/llama.cpp.git (fetch)
upstream ssh://git@ssh.github.com:443/ggml-org/llama.cpp.git (push)
```

上游目标仓库为 `ggml-org/llama.cpp`，目标分支为 `master`。`origin` 只是本地配置的
拟用 Fork 地址，不能据此认定远程 Fork 已存在。

## 2. 实际远程查询结果

### 2.1 SSH

```text
git ls-remote upstream   -> git@ssh.github.com: Permission denied (publickey).
git ls-remote origin     -> git@ssh.github.com: Permission denied (publickey).
```

退出码均为 128。当前环境没有可用的 GitHub SSH 私钥，无法通过 SSH 读取上游或 Fork
引用。

### 2.2 HTTPS

```text
git ls-remote https://github.com/ggml-org/llama.cpp.git refs/heads/master
  -> timeout after 25 s (no output)

git ls-remote https://github.com/alythynne502-hash/llama.cpp.git \
  refs/heads/fix/multi-sequence-decode-threadpool
  -> Failed to connect to github.com:443 after 21125 ms
```

这不能证明 Fork 不存在，只能证明本机当前无法通过该通道完成验证。

### 2.3 可用的只读内容通道

`raw.githubusercontent.com` 可访问。审计时取回的 `master` 源码中：

```text
src/llama-context.cpp:1898:
const auto status = graph_compute(res->get_gf(), ubatch.n_tokens > 1);
```

`src/llama-batch.h` 未出现 `n_seq_tokens_total` 或 `needs_batch_threads`。这说明审计
时上游 `master` 的文本仍保留旧谓词，补丁仍有意义；但 raw 端点不提供 Commit SHA，
因此不能把该文本等同于一个已确认的最新提交号。

## 3. Fork 与贡献分支

| 项 | 当前状态 |
|---|---|
| 上游仓库 | 配置为 `ggml-org/llama.cpp`，未成功 `ls-remote` |
| Fork 仓库 | 配置为 `alythynne502-hash/llama.cpp`，未验证存在/可访问 |
| 贡献分支 | 本地 `fix/multi-sequence-decode-threadpool`，HEAD `8f85082d2` |
| 远程贡献分支 | 未确认存在；没有 push 记录 |
| 远程 Commit 位置 | 未知；本地分支相对 `upstream/master` 为 ahead 1 |
| 远程默认分支 | 未验证 |
| GitHub 访问凭据 | SSH 无可用私钥；HTTPS 连接超时 |

## 4. 当前本地位置

```text
fix/multi-sequence-decode-threadpool  8f85082d2 [upstream/master: ahead 1]
upstream/master                       51b2562cd
origin/master                         7d58ebd90
```

本地补丁的父提交是 `51b2562cd`。仓库中记录的最近一次网页观察上游 master 为
`d3178706c`（不是本地 fetch 的引用）。由于无法读取实时远程引用，不能确认当前上游
是否已经前进，也不能确认 Fork 分支是否已存在。

## 5. 结论与下一步

1. 不伪造 Fork、不把本地 remote 当成已发布副本、不创建远程仓库。
2. Fork 是否存在、是否有写权限，需要用户在有 GitHub 凭据的环境中核实。
3. 用户确认后，建议的只读检查：

   ```sh
   git ls-remote upstream refs/heads/master
   git ls-remote origin refs/heads/fix/multi-sequence-decode-threadpool
   git fetch upstream master
   ```

4. 在完成上述检查前，不执行 `git push`，不创建 PR，不修改远程默认分支或可见性。
5. 若 Fork 不存在，应由用户决定是否创建；本阶段只保留操作说明，不擅自创建。

远程可访问性、Fork 存在性与“已发布”是三个不同概念。本阶段没有确认 Fork，也没有
发布任何内容。

**P6_I2_COMPLETE（远程验证待用户凭据）**
