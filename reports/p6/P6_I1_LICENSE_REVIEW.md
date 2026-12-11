# P6-I1 顶层许可证审查

- 阶段：P6-I1
- 日期：2026-12-11
- 状态：`P6_I1_COMPLETE`
- 范围：`llama-p6-pr` 上游许可证、五个修改文件的版权状态、第三方代码引入、
  课程资料仓库的引用与待决事项。

## 1. 实际许可证文件

核心仓库根目录只有：

```text
D:\Qwen3-course-project\llama-p6-pr\LICENSE
```

没有 `COPYING`、`NOTICE` 或其他顶层许可证文件。`README.md` 顶部标注：

```text
License: MIT
```

并以链接指向 `https://opensource.org/licenses/MIT`。

## 2. 许可证类型与原文依据

`LICENSE` 的实际正文为 MIT License，开头为：

```text
MIT License

Copyright (c) 2023-2026 The ggml authors
```

正文包含 MIT 的标准授权、版权与许可声明保留要求，以及“AS IS”免责声明。因此本次
补丁所在的上游代码库是 MIT 许可；补丁本身没有改变顶层许可证文件。

## 3. 五个修改文件的版权情况

实际检查：

| 文件 | 文件内版权/许可证头 | 说明 |
|---|---|---|
| `src/llama-batch.h` | 无 | 受仓库顶层 MIT 许可覆盖 |
| `src/llama-batch.cpp` | 无 | 受仓库顶层 MIT 许可覆盖 |
| `src/llama-context.cpp` | 无 | 受仓库顶层 MIT 许可覆盖 |
| `src/llama-kv-cache-dsv4.cpp` | 无 | 受仓库顶层 MIT 许可覆盖 |
| `tests/test-batch-alloc.cpp` | 无 | 受仓库顶层 MIT 许可覆盖 |

没有发现某个文件带有额外的、与顶层 MIT 冲突的版权或许可证要求。

## 4. 第三方代码引入情况

本次 Commit 的修改范围为 5 个文件、+136/−6，内容是：

- 在 `llama_ubatch` 中增加一个派生计数字段；
- 增加一个只比较两个 `uint32_t` 字段的内部 helper；
- 在既有 `ubatch_add` 循环中累加 `n_seq_id`；
- 在 debug、reserve、DSV4 合成路径填入同一字段；
- 在 `process_ubatch` 中调用 helper；
- 在既有测试文件中新增测试用例。

没有复制第三方源码、没有新增第三方依赖、没有嵌入外部库的代码或许可证文本。
测试复用仓库已有的 `testing` 框架和 `batch_builder`，不是从外部引入的代码。

## 5. 课程资料仓库的引用

课程资料仓库已有：

- `README.md` 的版本表明确区分课程基线、P4/P5 优化、P6 基线、P6 补丁；
- `docs/LICENSES.md` 记录 llama.cpp 为 MIT，证据为上游根目录 `LICENSE`
  与 `Copyright (c) 2023-2026 The ggml authors`；
- `docs/DATA_SOURCES.md` 与 `docs/data_sources.csv` 登记源码、模型、数据与依赖来源；
- README 明确说明模型权重、构建产物、虚拟环境和凭据不在资料仓库内。

资料仓库自身当前没有顶层 `LICENSE`。`docs/LICENSES.md` 已如实写明：

> 在没有许可证声明的情况下，仓库自有代码、文档、图表与整理数据的默认版权状态是
> “保留所有权利”，不能默认视为开源或可自由再分发。

这属于资料仓库的发布前决策，不是 llama.cpp 补丁的许可证问题。

## 6. 需要补充的声明

- 核心补丁不需要额外许可证文件；保留上游 MIT 许可与版权声明即可。
- 资料仓库公开前需要用户选择顶层许可证；在决定前不应公开或宣称开源。
- 资料仓库引用 llama.cpp 时应保留 MIT 归属与来源链接；不得把 llama.cpp 的
  MIT 文本当作资料仓库自有内容的许可证。
- 不得为了资料仓库的许可证需求而修改 `llama-p6-pr/LICENSE`。

## 7. 结论

核心补丁与上游 MIT 许可证兼容，五个文件没有额外版权/许可限制，未引入第三方代码。
资料仓库的顶层许可证仍未确定，需用户在发布前决定；本阶段未添加或修改任何许可证
文件，也未作法律结论。

**P6_I1_COMPLETE**
