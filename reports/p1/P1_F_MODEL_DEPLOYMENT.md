# P1-F Qwen3 模型部署报告

## 1. 目标

下载并核验主模型 Qwen3-1.7B 与辅助模型 Qwen3-0.6B 的 Q4_K_M GGUF 权重，记录可追溯的来源、修订号、文件大小与 GGUF 文件头校验结果；权重不进入 Git。

## 2. 来源选择与依据

| 模型 | 仓库 | 平台 | 修订（commit） | 文件 |
| --- | --- | --- | --- | --- |
| Qwen3-1.7B | `lmstudio-community/Qwen3-1.7B-GGUF` | ModelScope | `6dbdb2e3a34cb53d8da7f5b238643e24b2bb26d4` | `Qwen3-1.7B-Q4_K_M.gguf` |
| Qwen3-0.6B | `lmstudio-community/Qwen3-0.6B-GGUF` | ModelScope | `c9563381d1f8c417cbed52088e96fe687e75f20f` | `Qwen3-0.6B-Q4_K_M.gguf` |

选择说明：

- 官方 `Qwen/Qwen3-1.7B-GGUF` 仓库不提供 Q4_K_M 量化文件，因此选用第三方转换产物。
- HuggingFace 域名在本机 DNS 解析异常（解析到错误地址，请求超时），hf-mirror 同样超时，故改用 ModelScope 官方模型平台；两个仓库均为 lmstudio-community 发布，文件命名与量化规格明确，修订号可固定。
- 下载脚本直接调用 ModelScope API 拉取文件，不依赖页面跳转。

## 3. 实际下载结果

| 模型 | 本地路径 | 字节数 | API 声明字节数 | 一致 |
| --- | --- | --- | --- | --- |
| Qwen3-1.7B | `D:\Qwen3-course-project\models\Qwen3-1.7B\Qwen3-1.7B-Q4_K_M.gguf` | 1,282,439,328 | 1,282,439,328 | 是 |
| Qwen3-0.6B | `D:\Qwen3-course-project\models\Qwen3-0.6B\Qwen3-0.6B-Q4_K_M.gguf` | 484,219,808 | 484,219,808 | 是 |

平台 API 返回的远端 SHA256（仅做记录，未由本机重算）：

- Qwen3-1.7B：`e0801cbda7e2f3fd00bea4d73b53b422b14b13aa130e778f6414b6b641920b7e`
- Qwen3-0.6B：`cd47557a67d7e8f2891d98b5e1dbf2988544569fdf4f1bdb30e92b71aa61b548`

两文件均以 `.part` 临时文件下载后原子重命名，下载过程日志见 `results/p1/environment/model_download.log`，来源清单见 `results/p1/environment/model_sources.json`。

## 4. 本地核验

| 核验项 | Qwen3-1.7B | Qwen3-0.6B |
| --- | --- | --- |
| 文件存在 | 是 | 是 |
| 大小与远端一致 | 是 | 是 |
| 偏移 0 处魔数 | `GGUF` | `GGUF` |
| 下载状态 | downloaded | downloaded |

## 5. 许可证记录

| 模型 | 记录 |
| --- | --- |
| Qwen3-0.6B | GGUF 仓库标注 apache-2.0 |
| Qwen3-1.7B | 基础模型 `Qwen/Qwen3-1.7B` 为 apache-2.0；GGUF 仓库元数据未单独声明许可证，按基础模型许可证记录并在报告中注明该差异 |

该差异不构成下载阻塞，但若后续需要对外分发或公开权重衍生物，应先复核官方许可证条款。

## 6. 目录组织

```text
models/
  Qwen3-1.7B/Qwen3-1.7B-Q4_K_M.gguf
  Qwen3-0.6B/Qwen3-0.6B-Q4_K_M.gguf
```

`.gitignore` 已忽略 `*.gguf`、`*.safetensors`、`*.bin`，权重不会进入任何 Git 仓库。

## 7. 验收对照

| 验收项 | 状态 | 证据 |
| --- | --- | --- |
| 两个模型均真实下载完成 | 通过 | exit 0，进度 100%，本地文件存在 |
| 大小与远端一致 | 通过 | 与 API 返回字节数逐一比对 |
| GGUF 文件头有效 | 通过 | 偏移 0 读取到 `GGUF` |
| 来源可追溯 | 通过 | 仓库名 + commit 修订 + API URL |
| 未虚构校验值 | 通过 | 仅记录远端 Sha256，未声称本地重算 |
| 权重未纳入 Git | 通过 | `.gitignore` 规则 |

## 8. 遗留说明

- 模型尚未在本阶段做加载级推理验证（P1-G 执行），文件级校验不替代推理验证。
- 低内存与 GPU 占用条件下，1.7B 全量 CPU 推理速度预期较低，属性能分析对象而非部署故障。
