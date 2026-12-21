#!/usr/bin/env python3
"""Build the official 6-section course project report DOCX (and Chaoxing submission Markdown)
directly from the course's official Word template (report/templates/项目报告模板.docx).

Outputs:
    report/course_project_report.docx
    report/chaoxing_submission.md
(Export to report/course_project_report.pdf is performed via Word COM on Windows.)
"""
from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = ROOT / "report" / "templates" / "项目报告模板.docx"
FIGURES = ROOT / "report" / "figures"
OUT_DOCX = ROOT / "report" / "course_project_report.docx"
OUT_CHAOXING = ROOT / "report" / "chaoxing_submission.md"

TOPIC_ID = "#04"
TOPIC_NAME = "Qwen / Gemma（基于 CPU-GPU 异构架构的 Qwen3 推理性能分析与优化）"

LEADER_NAME = "安玲玉"
LEADER_ID = "2024141530124"
MEMBER1_NAME = "熊可昕"
MEMBER1_ID = "2024141530097"

UPSTREAM_URL = "https://github.com/ggml-org/llama.cpp"
CORE_URL = "https://github.com/alythynne502-hash/llama.cpp"
MATERIALS_URL = "https://github.com/alythynne502-hash/qwen3-course-materials"
PR_URL = "https://github.com/ggml-org/llama.cpp/pull/34649"
ISSUE_URL = "https://github.com/ggml-org/llama.cpp/issues/34648"


def _set_run_font(run, font_name: str = "宋体", size_pt: float = 11.0,
                  bold: bool = False, color: tuple[int, int, int] | None = None,
                  latin_font: str = "Times New Roman") -> None:
    run.font.name = latin_font
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    rfonts.set(qn("w:eastAsia"), font_name)
    rfonts.set(qn("w:ascii"), latin_font)
    rfonts.set(qn("w:hAnsi"), latin_font)
    run.font.size = Pt(size_pt)
    run.font.bold = bold
    if color is not None:
        run.font.color.rgb = RGBColor(*color)


def _insert_p_before(anchor_p, text: str = "", bold: bool = False,
                     size_pt: float = 11.0, font_name: str = "宋体",
                     space_before: float = 2.0, space_after: float = 4.0,
                     first_line_indent: float = 0.0,
                     align=WD_ALIGN_PARAGRAPH.LEFT,
                     color: tuple[int, int, int] | None = None):
    p = anchor_p.insert_paragraph_before("")
    p.alignment = align
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.25
    if first_line_indent > 0:
        p.paragraph_format.first_line_indent = Inches(first_line_indent)
    if text:
        run = p.add_run(text)
        _set_run_font(run, font_name=font_name, size_pt=size_pt, bold=bold, color=color)
    return p


def _insert_subhead_before(anchor_p, title: str):
    return _insert_p_before(
        anchor_p, title, bold=True, size_pt=12.5, font_name="黑体",
        space_before=8.0, space_after=4.0, color=(0x12, 0x35, 0x5B),
    )


def _insert_bullet_before(anchor_p, lead: str, body: str):
    p = anchor_p.insert_paragraph_before("")
    p.paragraph_format.left_indent = Inches(0.24)
    p.paragraph_format.first_line_indent = Inches(-0.14)
    p.paragraph_format.space_before = Pt(1.5)
    p.paragraph_format.space_after = Pt(3.0)
    p.paragraph_format.line_spacing = 1.22
    r1 = p.add_run("• " + lead)
    _set_run_font(r1, font_name="宋体", size_pt=10.5, bold=True)
    r2 = p.add_run(body)
    _set_run_font(r2, font_name="宋体", size_pt=10.5, bold=False)
    return p


def _style_cell(cell, text: str, bold: bool = False, size_pt: float = 9.5,
                bg_hex: str | None = None, align=WD_ALIGN_PARAGRAPH.LEFT,
                text_color: tuple[int, int, int] | None = None):
    cell.text = ""
    p = cell.paragraphs[0]
    p.alignment = align
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.line_spacing = 1.12
    run = p.add_run(text)
    _set_run_font(run, font_name="宋体", size_pt=size_pt, bold=bold, color=text_color)
    if bg_hex:
        tc_pr = cell._tc.get_or_add_tcPr()
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:color"), "auto")
        shd.set(qn("w:fill"), bg_hex)
        tc_pr.append(shd)


def _set_table_borders(table) -> None:
    tbl_pr = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "4")
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), "888888")
        borders.append(el)
    tbl_pr.append(borders)


def _insert_table_before(doc: Document, anchor_p, caption: str,
                         headers: list[str], rows: list[list[str]],
                         font_size: float = 9.0):
    _insert_p_before(
        anchor_p, caption, bold=True, size_pt=10.0, font_name="黑体",
        space_before=6.0, space_after=3.0, align=WD_ALIGN_PARAGRAPH.CENTER,
    )
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(table)

    # prevent row splits across pages
    for ri, row_data in enumerate([headers, *rows]):
        tr = table.rows[ri]
        tr_pr = tr._tr.get_or_add_trPr()
        tr_pr.append(OxmlElement("w:cantSplit"))
        if ri == 0:
            tr_pr.append(OxmlElement("w:tblHeader"))
        for ci, val in enumerate(row_data):
            is_head = (ri == 0)
            align = WD_ALIGN_PARAGRAPH.CENTER if (is_head or ci > 0) else WD_ALIGN_PARAGRAPH.LEFT
            _style_cell(
                tr.cells[ci],
                str(val),
                bold=is_head,
                size_pt=font_size,
                bg_hex="12355B" if is_head else ("F4F7FA" if ri % 2 == 0 else None),
                align=align,
                text_color=(0xFF, 0xFF, 0xFF) if is_head else (0x1F, 0x29, 0x33),
            )

    # Move table XML directly before anchor_p
    anchor_p._p.addprevious(table._tbl)
    _insert_p_before(anchor_p, "", size_pt=6.0, space_before=0, space_after=3.0)
    return table


def _insert_figure_before(anchor_p, img_name: str, caption: str, width_in: float = 5.7):
    img_path = FIGURES / img_name
    if not img_path.exists():
        raise FileNotFoundError(f"Missing figure: {img_path}")
    p_img = anchor_p.insert_paragraph_before("")
    p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_img.paragraph_format.space_before = Pt(5)
    p_img.paragraph_format.space_after = Pt(2)
    p_img.paragraph_format.keep_with_next = True
    run = p_img.add_run()
    run.add_picture(str(img_path), width=Inches(width_in))
    _insert_p_before(
        anchor_p, caption, bold=False, size_pt=9.5, font_name="黑体",
        space_before=1.0, space_after=6.0, align=WD_ALIGN_PARAGRAPH.CENTER,
        color=(0x33, 0x33, 0x33),
    )


def _remove_paragraph(p) -> None:
    el = p._element
    el.getparent().remove(el)


def _find_paragraph(doc: Document, prefix: str):
    for p in doc.paragraphs:
        if p.text.strip().startswith(prefix):
            return p
    raise RuntimeError(f"Template paragraph not found: {prefix!r}")


def build_docx() -> None:
    doc = Document(str(TEMPLATE))

    # 1. Fill topic line
    p_topic = _find_paragraph(doc, "题目编号与名称")
    p_topic.text = ""
    r_topic = p_topic.add_run(f"题目编号与名称：{TOPIC_ID}（{TOPIC_NAME}）")
    _set_run_font(r_topic, font_name="宋体", size_pt=13.5, bold=False)

    # 2. Fill Table 0 (Team info)
    t_team = doc.tables[0]
    _style_cell(t_team.rows[1].cells[1], LEADER_NAME, size_pt=10.5, align=WD_ALIGN_PARAGRAPH.CENTER)
    _style_cell(t_team.rows[1].cells[2], LEADER_ID, size_pt=10.5, align=WD_ALIGN_PARAGRAPH.CENTER)
    _style_cell(t_team.rows[2].cells[1], MEMBER1_NAME, size_pt=10.5, align=WD_ALIGN_PARAGRAPH.CENTER)
    _style_cell(t_team.rows[2].cells[2], MEMBER1_ID, size_pt=10.5, align=WD_ALIGN_PARAGRAPH.CENTER)
    _style_cell(t_team.rows[3].cells[1], "无", size_pt=10.5, align=WD_ALIGN_PARAGRAPH.CENTER)
    _style_cell(t_team.rows[3].cells[2], "—", size_pt=10.5, align=WD_ALIGN_PARAGRAPH.CENTER)

    # 3. Fill Table 1 (Repo info)
    t_repo = doc.tables[1]
    _style_cell(t_repo.rows[1].cells[1], UPSTREAM_URL, size_pt=9.5)
    _style_cell(t_repo.rows[2].cells[1], CORE_URL, size_pt=9.5)
    _style_cell(t_repo.rows[3].cells[1], MATERIALS_URL, size_pt=9.5)
    _style_cell(t_repo.rows[4].cells[1], f"{PR_URL}（关联 Issue：{ISSUE_URL}）", size_pt=9.5)

    # 4. Fill Table 2 (Overview results table inside Section 4)
    t_res = doc.tables[2]
    overview_rows = [
        ["基线（CPU 1.7B F16 / Q4_K_M 单请求）", "F16 Dec 8.13 t/s；Q4 PP 134.2 / Dec 18.3 t/s", "1.0×", "非配对基线 n=5"],
        ["优化 1（GPU 全量 Offload，ngl=99）", "1.7B Q4 PP 8058.4 / Dec 150.9 t/s", "PP 60.0× / Dec 8.3×", "RTX 4060 8 GiB，不同算子路径"],
        ["优化 2（权重量化 F16 → Q4_K_M）", "体积 3881→1223 MiB；CPU Dec 8.13→21.60 t/s", "CPU Dec 2.66×", "体积 −68.5%，PPL +11.35%"],
        ["优化 3（KV Cache Q8/Q4，c4096）", "容量 448→182 MiB；CPU Dec 8.58→10.20 t/s", "CPU Dec 1.19×", "容量 −59.4%，PPL 中性（Q4/Q4 +30.9%）"],
        ["优化 4（自主源码修复，候选版 8326f614d）", "CPU l512 np4：23.09→23.93 t/s；TPOT −7.2%", "1.042×（+4.17%）", "10/10 正，CI [1.012,1.074]，p=0.002"],
        ["优化 5（最终语义补丁 8f85082d2 / aaa19def6）", "PM1 CPU np4 比值 1.0120；原生测试 63/456/0", "1.012×（n=3）", "CI [0.976,1.043] 跨 1；已提上游 PR #34649"],
    ]
    # Resize template Table 2 to fit all 6 summary rows cleanly
    while len(t_res.rows) < 1 + len(overview_rows):
        t_res.add_row()
    for ci, htext in enumerate(["配置与优化层次", "实测吞吐 / 延迟 / 容量", "相对基线加速比", "统计口径与边界备注"]):
        _style_cell(t_res.rows[0].cells[ci], htext, bold=True, size_pt=9.0,
                    bg_hex="12355B", align=WD_ALIGN_PARAGRAPH.CENTER, text_color=(0xFF, 0xFF, 0xFF))
    for ri, rdata in enumerate(overview_rows, 1):
        tr_pr = t_res.rows[ri]._tr.get_or_add_trPr()
        tr_pr.append(OxmlElement("w:cantSplit"))
        for ci, val in enumerate(rdata):
            _style_cell(
                t_res.rows[ri].cells[ci], val, size_pt=8.8,
                bg_hex="F4F7FA" if ri % 2 == 0 else None,
                align=WD_ALIGN_PARAGRAPH.CENTER if ci == 2 else WD_ALIGN_PARAGRAPH.LEFT,
            )

    # Locate section anchor paragraphs
    h2 = _find_paragraph(doc, "二、方法与系统结构")
    h3 = _find_paragraph(doc, "三、实验设置")
    h4 = _find_paragraph(doc, "四、结果与分析")
    p_res_cap = _find_paragraph(doc, "结果数据表")
    h5 = _find_paragraph(doc, "五、结论")
    h6 = _find_paragraph(doc, "六、AI 使用说明")

    # Remove all grey hint paragraphs from template
    hints = [p for p in doc.paragraphs if p.text.strip().startswith("提示：")]
    for hp in hints:
        _remove_paragraph(hp)

    # Update Table 2 caption
    p_res_cap.text = ""
    r_cap = p_res_cap.add_run("表 3 多层次优化核心结果总览（按严格统计口径分开报告，不合并不同工件）")
    _set_run_font(r_cap, font_name="黑体", size_pt=10.0, bold=True)
    p_res_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER

    # =========================================================================
    # SECTION 1: 一、背景与选题 (insert before h2)
    # =========================================================================
    _insert_p_before(
        h2,
        "随着大语言模型（LLM）逐步从云端下沉至个人计算机与端侧工作站，单机异构平台上的本地推理面临四类典型体系结构约束："
        "（1）现代消费级 CPU 的大小核异构调度（P-core 与 E-core 微架构及频率不同，逻辑线程数不等价于线性算力）；"
        "（2）独立 GPU 显存容量有限（如 8 GiB 显存需同时承载模型权重、激活张量与随上下文线性增长的 KV Cache）；"
        "（3）CPU–GPU 间 PCIe 总线的数据搬运与同步开销；（4）推理运行时在多用户并发请求下的批处理（ubatch）与线程池调度开销。"
        "同时，LLM 推理的 Prefill（提示词并行处理，计算密集）与 Decode（自回归逐词生成，内存/显存带宽密集）具有截然不同的性能特征，"
        "单一吞吐数字不足以指导系统优化。",
        first_line_indent=0.30,
    )
    _insert_p_before(
        h2,
        "本项目选择课程题目 #04（Qwen / Gemma），以阿里开源的 Qwen3-1.7B（主模型）与 Qwen3-0.6B（泛化对照）为负载对象，"
        "选取广泛部署且支持 CPU/CUDA 多后端与 GGUF 量化的开源 C/C++ 推理引擎 llama.cpp 作为研究平台。"
        "该组合既适合单机复现，又便于深入计算图构建与线程调度源码，把“硬件瓶颈建模—配置层权衡—自主源码优化”贯穿为完整闭环。",
        first_line_indent=0.30,
    )
    _insert_subhead_before(h2, "1.1 基础版与进阶版范围界定")
    _insert_bullet_before(
        h2,
        "基础版范围（单机异构基线、建模与配置优化）：",
        "在单台 Windows 异构笔记本上完成 llama.cpp 原生 CPU/CUDA 构建与 Qwen3-0.6B/1.7B 部署；"
        "测量 CPU 线程扩展、P/E 核亲和性、GPU offload 层数与上下文深度；自研 C++/CUDA 内存、显存与 PCIe 带宽微基准，"
        "结合 Roofline 与 KV 容量模型解释瓶颈；系统评估 7 档权重量化（F16 至 Q2_K）与 4 组 KV Cache 精度在体积、吞吐与 WikiText-2 困惑度（PPL）上的权衡。",
    )
    _insert_bullet_before(
        h2,
        "进阶版范围（源码级缺陷修复、严格配对验证与上游 PR 贡献）：",
        "针对多并发解码（llama-server -np 4）深入审计 llama.cpp 源码，定位并修复 llama_context::process_ubatch 线程池选择谓词缺陷；"
        "补充 42 条原生 C++ 单元测试断言覆盖共享 Token 边界；构建交替配对窗口统计引擎（10,000 次 Bootstrap 95% CI 与精确 Wilcoxon 检验）"
        "完成主实验、消融、泛化与稳定性验证；在最新上游 master 上 Rebase 重测并正式提交可复现 Issue #34648 与 Pull Request #34649。",
    )

    # =========================================================================
    # SECTION 2: 二、方法与系统结构 (insert before h3)
    # =========================================================================
    _insert_subhead_before(h3, "2.1 基线系统、运行方式与总体架构")
    _insert_p_before(
        h3,
        "实验基线采用 llama.cpp Release 原生构建，分别通过 llama-bench 采集固定提示/生成长度的微基准吞吐（PP/TG），"
        "通过 llama-perplexity 在固定 WikiText-2 语料上计算困惑度（PPL），通过自研流式 HTTP 压测引擎（scripts/p5/server_runner.py）"
        "驱动 llama-server 在客户端精确采集 TTFT、TPOT、E2E 与并发吞吐。同时仓库提供零硬编码路径适配层（scripts/common/env_paths.py）"
        "和统一 CLI 门面（python run.py check-env / test / demo / build-docs / audit），支持跨机器一键复现。",
        first_line_indent=0.30,
    )
    _insert_figure_before(
        h3,
        "Mech01_cpu_gpu_architecture.png",
        "图 1 单机 CPU-GPU 异构推理系统结构与三个实验干预点（后端卸载、权重/KV 量化、线程池选择）",
        width_in=5.6,
    )

    _insert_subhead_before(h3, "2.2 三层次优化思路（严格区分上游功能与自主源码贡献）")
    _insert_bullet_before(
        h3,
        "层次一：异构并行与 GPU Offload 调优（配置层）：",
        "基于 Roofline 带宽与核心异构特征，分析 CPU 线程数（1–16）、P/E 核亲和性与 GPU 卸载层数（-ngl 0 至全量 99）对 Prefill/Decode 的非线性影响。",
    )
    _insert_bullet_before(
        h3,
        "层次二：权重量化与 KV Cache 量化（复用上游 GGML 算法）：",
        "使用 llama-quantize 从同一官方 F16 权重转换 7 档量化模型，结合 GGML 块存储布局（如 Q8_0 每 32 元素 34 B、Q4_0 18 B）"
        "与 4 组 KV 精度组合（F16/F16、Q8/Q8、Q8/Q4、Q4/Q4），建立体积—带宽—PPL 帕累托权衡。本项目不将上游量化算法冒充为原创。",
    )
    _insert_bullet_before(
        h3,
        "层次三：自主源码级优化——多序列并发 Decode 线程池选择谓词修复：",
        "在 llama.cpp 中，graph_compute(gf, batched) 依据布尔参数 batched 决定选用 batch 线程池（-tb，大线程数，适配计算密集 Prefill）"
        "还是 decode 线程池（-t，适中线程数，减少带宽受限 Decode 的同步开销）。原上游代码（src/llama-context.cpp）写作 ubatch.n_tokens > 1，"
        "导致 4 路并发各解码 1 个 Token（n_tokens=4）时被误判为 batch 而错送入 -tb 池。本项目经三阶段迭代完成修复："
        "（1）候选版（commit 8326f614d）改为 ubatch.n_tokens > ubatch.n_seqs_unq，在普通多序列 Decode 上验证了收益；"
        "（2）源码深度审计构造出共享 Token 行反例（行 A 属序列 {0,1}、行 B 属序列 {0}：n_tokens=2, n_seqs_unq=2，但序列 0 实际持有 2 个 Token，候选判据产生假阴性）；"
        "（3）最终补丁（commit 8f85082d2 / Rebase 至最新 master aaa19def6，5 文件 +136/−6）在 llama_ubatch 新增衍生字段 "
        "n_seq_tokens_total = Σ n_seq_id[i] 及辅助函数 needs_batch_threads() { return n_seq_tokens_total > n_seqs_unq; }，"
        "由抽屉原理保证当且仅当至少一条序列拥有多于 1 个 Token 时才启用 batch 线程池，并在 tests/test-batch-alloc.cpp 补充 42 条原生单元测试断言。",
    )
    _insert_figure_before(
        h3,
        "Mech04_p6_predicate.png",
        "图 2 ubatch 线程池选择三阶段谓词演进与共享 Token 边界反例",
        width_in=5.5,
    )
    _insert_figure_before(
        h3,
        "Mech05_p6_call_path.png",
        "图 3 最终 5 文件语义补丁在 llama.cpp 中的完整源码调用链路",
        width_in=5.6,
    )

    # =========================================================================
    # SECTION 3: 三、实验设置 (insert before h4)
    # =========================================================================
    _insert_subhead_before(h4, "3.1 软硬件环境与编译配置")
    _insert_table_before(
        doc, h4, "表 1 软硬件实验环境与编译构建配置",
        ["类别", "规格 / 版本", "说明与编译 Flags"],
        [
            ["CPU", "Intel Core i7-13620H（6P+4E / 16 线程）", "基础/睿频最高 4.90 GHz，24 MB L3"],
            ["系统内存", "15.65 GiB DDR（Windows 可见）", "本地 NVMe SSD"],
            ["GPU 加速卡", "NVIDIA GeForce RTX 4060 Laptop（8,188 MiB）", "Ada Lovelace，CC 8.9，3072 CUDA Core"],
            ["OS 与驱动", "Windows 11 x64（10.0.26300）", "NVIDIA Driver 610.91，CUDA Toolkit 13.2"],
            ["编译器与构建", "MSVC 19.51（VS 18 2026），CMake 4.3.3", "Release，CPU：-DGGML_CUDA=OFF（/arch:AVX2）；CUDA：-DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=89；测试：-DBUILD_SHARED_LIBS=OFF -DLLAMA_BUILD_TESTS=ON"],
            ["源码版本链", "llama.cpp 多基线受控对照", "架构基线 9a278b02b（b12855）；候选修复 8326f614d；最终补丁 51b2562cd→8f85082d2；上游 PR 基线 0f8f3d7b9→aaa19def6"],
        ],
        font_size=8.8,
    )

    _insert_subhead_before(h4, "3.2 输入、数据来源、版本与许可")
    _insert_table_before(
        doc, h4, "表 2 模型、数据集与代码来源、版本及许可证清单（详见仓库 docs/data_sources.csv，24 项 0 错）",
        ["资产名称", "出处与版本（Revision / Commit）", "许可证", "用途与分发边界"],
        [
            ["llama.cpp 推理引擎", "github.com/ggml-org/llama.cpp（见表 1 各 Commit）", "MIT", "Fork 开发与上游 PR，保留原版权"],
            ["Qwen3-1.7B / 0.6B 官方权重", "ModelScope（1.7B: 980712f… / 0.6B: d033240…）", "Apache-2.0", "用于同源 F16 转换、7 档量化与正式配对验证；权重不入库"],
            ["预构建 Q4_K_M GGUF", "lmstudio-community（1.7B: 6dbdb2e3… / 0.6B: c9563381…）", "基础模型 Apache-2.0", "用于架构基线与最终补丁独立复现；与自量化链分开统计"],
            ["WikiText-2 raw test", "Hugging Face（rev 49eb824fa…）", "CC BY-SA 3.0", "固定困惑度（PPL）质量评估语料，保留署名与来源说明"],
            ["本资料仓库代码与文档", "alythynne502-hash/qwen3-course-materials", "MIT", "覆盖原创脚本、配置、测试与文档（根目录 LICENSE）"],
        ],
        font_size=8.8,
    )

    _insert_subhead_before(h4, "3.3 测量口径与统计协议")
    _insert_p_before(
        h4,
        "所有生成实验均固定贪心解码（temperature=0）、随机种子 seed=42，确保基线与优化版工作量一致。"
        "关键指标定义为：Prefill 吞吐 = 输入 Token / Prefill 秒；Decode 吞吐 = 生成 Token / Decode 秒；"
        "TTFT 为请求发出至首个流式 Token 到达时间；TPOT 为除去首 Token 后的平均逐词生成间隔；E2E 为单请求总耗时。"
        "架构与量化微基准采用预热后 3–5 轮重复测量并报告中位数；源码优化的正式验证采用交替配对窗口协议"
        "（每对窗口内先预热 32 Token，再交替运行原版与优化版，主条件 10 对共 80 有效请求/侧），先在配对内部计算吞吐比值，"
        "再以 10,000 次 Bootstrap 重采样构造 95% 置信区间，辅以精确双侧 Wilcoxon 符号秩检验。所有负向与中性结果均原样保留。",
        first_line_indent=0.30,
    )

    # =========================================================================
    # SECTION 4: 四、结果与分析
    #   Note: p_res_cap and Table 2 are ALREADY right after h4!
    #   We insert detailed sub-tables, figures, and analysis BEFORE h5!
    # =========================================================================
    _insert_subhead_before(h5, "4.1 异构架构性能画像与 Roofline 带宽模型对照")
    _insert_table_before(
        doc, h5, "表 4 Qwen3-1.7B（Q4_K_M）CPU/CUDA 与线程扩展及本机带宽微基准实测",
        ["实验维度", "关键配置", "实测指标", "与 Roofline / 硬件特征对照"],
        [
            ["CPU vs CUDA（pp512 / tg128）", "CPU ngl=0 vs CUDA ngl=99", "PP: 134.2→8058.4 t/s（60.0×）\nTG: 18.3→150.9 t/s（8.3×）", "Prefill 算术强度高受算力支配；Decode 受权重搬运带宽支配"],
            ["CPU 线程扩展（1.7B Decode）", "1 / 4 / 6 / 8 / 10 / 16 线程", "8 线程峰值 19.60 t/s\n16 线程回落至 15.02 t/s", "6P+4E 异构核：超物理大核后内存带宽饱和且跨核同步开销上升"],
            ["带宽微基准（自研 C++/CUDA）", "OpenMP STREAM 风格 + CUDA 拷贝", "实测主存/显存/PCIe 有效带宽", "Decode 实测带宽利用率逼近主存/显存上限，验证访存受限假设"],
        ],
        font_size=8.8,
    )
    _insert_figure_before(h5, "Fig01_cpu_cuda_prefill_decode.png", "图 4 CPU 与 CUDA 后端在 Prefill 与 Decode 阶段的吞吐对比", width_in=5.5)
    _insert_figure_before(h5, "Fig02_cpu_thread_scaling.png", "图 5 CPU 线程扩展曲线（1.7B Decode 在 8 线程见顶，16 线程显著回落）", width_in=5.5)
    _insert_figure_before(h5, "Fig06_memory_pcie_bandwidth.png", "图 6 自研微基准实测的 CPU 内存、GPU 显存与 PCIe 带宽上界", width_in=5.5)
    _insert_p_before(
        h5,
        "原因分析：根据 Roofline 模型 P = min(P_peak, B × AI)，Prefill 阶段一次性处理 512 个输入 Token，矩阵-矩阵乘（GEMM）"
        "权重复用度高、算术强度大，因此 GPU 相对 CPU 获得约 60 倍加速；Decode 阶段每步仅生成 1 个 Token，退化为矩阵-向量乘（GEMV），"
        "每次前向需读取全量权重与 KV Cache，算术强度低而受限于有效带宽，故 GPU 加速比收窄至 8.3 倍。"
        "在 Intel i7-13620H（6P+4E）上，CPU Decode 于 8 线程达到带宽与并行的最佳平衡（19.60 t/s），继续拉高至 16 线程反而因 E 核拖尾、"
        "带宽争用与线程同步开销跌至 15.02 t/s——这直接解释了为何多并发 Decode 必须避开 -tb 16 大线程池。",
        first_line_indent=0.30,
    )

    _insert_subhead_before(h5, "4.2 权重与 KV Cache 量化权衡分析")
    _insert_table_before(
        doc, h5, "表 5 Qwen3-1.7B 七档权重量化体积、Decode 吞吐（tg128, n=3）与 WikiText-2 PPL（c512）",
        ["量化档位", "文件体积（MiB）", "较 F16 缩减", "CPU Dec（t/s）", "CUDA Dec（t/s）", "PPL", "ΔPPL"],
        [
            ["F16", "3881.1", "—", "8.13", "49.45", "14.8069", "—"],
            ["Q8_0", "2064.7", "−46.8%", "16.70", "92.90", "14.7999", "−0.05%"],
            ["Q6_K", "1595.5", "−58.9%", "18.68", "108.64", "14.7906", "−0.11%"],
            ["Q5_K_M", "1403.6", "−63.8%", "20.13", "110.38", "14.9155", "+0.73%"],
            ["Q4_K_M", "1223.0", "−68.5%", "21.60", "120.65", "16.4878", "+11.35%"],
            ["Q3_K_M", "1023.5", "−73.6%", "27.86", "107.92", "19.3372", "+30.60%"],
            ["Q2_K", "839.1", "−78.4%", "33.15", "126.72", "122.2300", "+725.49%"],
        ],
        font_size=8.6,
    )
    _insert_table_before(
        doc, h5, "表 6 Qwen3-1.7B（Q4_K_M，c4096）四组 KV Cache 量化容量、质量与 CPU Decode 吞吐",
        ["KV 精度组合", "实测 KV 容量（MiB）", "容量变化", "WikiText-2 PPL（c4096）", "ΔPPL", "CPU Dec（t/s, n=3）"],
        [
            ["F16 / F16", "448", "—", "15.2961", "—", "8.58"],
            ["Q8_0 / Q8_0", "238", "−46.9%", "15.3004", "+0.03%", "10.01"],
            ["Q8_0 / Q4_0", "182", "−59.4%", "15.2678", "−0.19%", "10.20（+18.9%）"],
            ["Q4_0 / Q4_0", "126", "−71.9%", "20.0289", "+30.94%", "9.29"],
        ],
        font_size=8.6,
    )
    _insert_figure_before(h5, "Fig12_quantization_tradeoff.png", "图 7 权重量化在存储体积、Decode 吞吐与 PPL 质量之间的综合权衡", width_in=5.5)
    _insert_figure_before(h5, "Fig10_kv_capacity.png", "图 8 不同上下文深度与精度组合下的 KV Cache 显存占用对比", width_in=5.5)
    _insert_p_before(
        h5,
        "原因分析：权重量化通过减少 Decode 阶段每步从主存/显存搬运的字节数直接缓解带宽瓶颈。Q4_K_M 将体积压缩 68.5%，"
        "使 CPU Decode 提升 2.66×、CUDA Decode 提升 2.44×，PPL 上升 11.35%，是单机 8 GiB 显存下的最佳性价比折中；"
        "但更低比特并非单调更优（Q3_K_M 在 CUDA 上反量化开销上升导致吞吐回落，Q2_K 困惑度飙升 725% 已失去可用性）。"
        "KV Cache 量化首要价值在于扩展长上下文显存容量（Q8/Q4 省 59.4% 且质量中性，CPU Decode 提升 18.9%），而 Q4/Q4 会引发 +30.9% 质量退化，"
        "且在 CPU Prefill 阶段因反量化开销反而变慢，说明 KV 量化必须按场景审慎选用。",
        first_line_indent=0.30,
    )

    _insert_subhead_before(h5, "4.3 自主源码优化：配对统计验证、负向边界与最终补丁复现")
    _insert_table_before(
        doc, h5, "表 7 线程池谓词源码优化的配对实验、泛化负向边界与最终补丁独立复现汇总",
        ["实验分组", "条件（模型 / 后端 / 并发 / 样本）", "配对吞吐比值", "95% Bootstrap CI", "方向与检验 / 归属"],
        [
            ["主条件（候选版 8326f614d）", "1.7B Q4 / CPU / l512 / np4 / n=10", "1.0417（+4.17%）", "[1.0118, 1.0741]", "10/10 正，p=0.001953；TPOT −7.2%，E2E −4.0%"],
            ["次并发（候选版）", "1.7B Q4 / CPU / l512 / np2 / n=5", "1.0571（+5.71%）", "[1.0040, 1.0982]", "5/5 正，p=0.0625（方向正、未达 0.05 显著）"],
            ["单请求与 CUDA 回归（候选版）", "CPU np1；CUDA 全 12 条件", "CPU np1: 0.992\nCUDA: 0.999–1.062", "全部 CI 跨 1", "符合预期：修复针对 CPU 多序列线程池，无回归"],
            ["泛化负向结果（候选版）", "CPU np4：Q5_K_M / Q3_K_M / KV Q8/Q4", "0.953 / 0.926 / 0.981", "均 < 1（保留负结果）", "收益依赖具体量化核计算/访存比，并非普遍加速"],
            ["最终补丁复现（8f85082d2）", "PM1 CPU l512 np4 / 预构建 GGUF / n=3", "1.0120", "[0.9763, 1.0435]", "2 正 1 负，CI 跨 1；与候选版工件不同，不合并"],
            ["上游 Rebase 语义测试（aaa19def6）", "test-batch-alloc（最新 master 0f8f3d7b9）", "63 用例 / 456 断言", "0 失败 / 0 跳过", "新增 42 条谓词断言全通过；已提上游 PR #34649"],
        ],
        font_size=8.5,
    )
    _insert_figure_before(h5, "Fig14_p5_cpu_throughput.png", "图 9 候选修复版在 CPU 4 并发（l512, n=10）下的配对吞吐提升", width_in=5.4)
    _insert_figure_before(h5, "Fig18_p5_generalization_negative.png", "图 10 跨模型、跨量化档位与 KV 组合的泛化及负向/中性结果", width_in=5.5)
    _insert_figure_before(h5, "Fig21_p5_p6_evidence_comparison.png", "图 11 候选修复版（n=10）与最终语义补丁独立复现（n=3）置信区间并列对比", width_in=5.5)
    _insert_p_before(
        h5,
        "原因分析：在 CPU l512 np4（-t 8 -tb 16）主条件下，候选修复版让 4 路纯解码回归 8 线程 decode 池，避免了 16 线程在带宽受限阶段"
        "的额外同步与 E 核拖尾，稳定实现 10/10 正向提升（中位比值 1.0417，p=0.002，TPOT −7.2%）；CUDA 全卸载时算子在 GPU 执行，"
        "不受 CPU 线程池主导，故呈中性。同时我们严格保留了 Q5_K_M（−4.7%）、Q3_K_M（−7.4%）负向泛化结果，并明确区分："
        "最终补丁（n_seq_tokens_total > n_seqs_unq）以 42 条原生测试严格证明了共享 Token 语义正确性，但 PM1 仅 3 对且更换了预构建 GGUF，"
        "置信区间跨 1，因此绝不将候选版的 +4.17% 混同归因给最终补丁。",
        first_line_indent=0.30,
    )

    # =========================================================================
    # SECTION 5: 五、结论 (insert before h6)
    # =========================================================================
    _insert_subhead_before(h6, "5.1 主要结论与进阶版完成情况")
    _insert_p_before(
        h6,
        "本项目完成了从单机异构硬件测量、Roofline 建模、权重/KV 量化权衡到 llama.cpp 运行时源码修复的完整工程闭环。"
        "基础版任务全部达标；进阶版完成了多序列并发 Decode 线程池缺陷定位、三阶段谓词修正（含共享 Token 反例）、"
        "42 条原生 C++ 单元测试（总计 63/456/0 PASS）、236 个 Python 自动化单元测试与跨机器便携性守卫（python run.py 统一入口），"
        "并已在 2026-12-14 最新上游 master（0f8f3d7b9）上静态编译验证，正式向 ggml-org/llama.cpp 提交可复现 Issue #34648 与关联 Pull Request #34649。",
        first_line_indent=0.30,
    )
    _insert_subhead_before(h6, "5.2 不足、未达成目标的原因与下一步计划")
    _insert_bullet_before(
        h6,
        "上游 PR 尚未合并（不申报 +10% 加分）：",
        "PR #34649 目前处于 open 状态（已自动分配核心维护者 ggerganov 审阅并标记 testing），因上游首次贡献者 PR 需维护者审批 CI 与 2 位核心维护者批准，"
        "截至提交前尚未完成合并。",
    )
    _insert_bullet_before(
        h6,
        "最终补丁独立复现样本有限且工件不同：",
        "最终补丁（8f85082d2）仅在预构建 GGUF 上完成 3 对复现（PM1 CI 跨 1），尚未在与候选版相同的自量化工件上补齐 10 对配对实验，"
        "受限于时间与单机共享负载波动，该项留作下一步首要工作。",
    )
    _insert_bullet_before(
        h6,
        "硬件底层归因与平台覆盖局限：",
        "受限于 Windows 笔记本缺少硬件性能计数器（perf / Nsight）权限，线程池同步开销下降与长测中每轮约 +280 MB RSS 增长尚未定位至硬件/分配器级根因；"
        "此外未扩展至多机集群或 Transformers 跨框架对比。后续将持续跟进 PR #34649 审阅反馈，并在 Linux 多核平台上补充大样本与硬件计数器剖析。",
    )

    # =========================================================================
    # SECTION 6: 六、AI 使用说明 (append at end of document)
    # =========================================================================
    def _add_end_p(text: str = "", bold: bool = False, size_pt: float = 11.0,
                   font_name: str = "宋体", first_line_indent: float = 0.0,
                   space_before: float = 2.0, space_after: float = 4.0,
                   color: tuple[int, int, int] | None = None):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(space_before)
        p.paragraph_format.space_after = Pt(space_after)
        p.paragraph_format.line_spacing = 1.25
        if first_line_indent > 0:
            p.paragraph_format.first_line_indent = Inches(first_line_indent)
        if text:
            r = p.add_run(text)
            _set_run_font(r, font_name=font_name, size_pt=size_pt, bold=bold, color=color)
        return p

    def _add_end_bullet(lead: str, body: str):
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Inches(0.24)
        p.paragraph_format.first_line_indent = Inches(-0.14)
        p.paragraph_format.space_before = Pt(1.5)
        p.paragraph_format.space_after = Pt(3.0)
        p.paragraph_format.line_spacing = 1.22
        r1 = p.add_run("• " + lead)
        _set_run_font(r1, font_name="宋体", size_pt=10.5, bold=True)
        r2 = p.add_run(body)
        _set_run_font(r2, font_name="宋体", size_pt=10.5, bold=False)
        return p

    _add_end_p(
        "本项目在研发与整理过程中合理使用了 AI 编程助手（包括 Codex、Qoder 与 Antigravity，并在上游 PR #34649 中按社区规范如实披露 AI 辅助），"
        "所有 AI 产出均经本地真实编译、实机实验与自动化审计严格验证，具体使用环节与核验机制如下：",
        first_line_indent=0.30,
    )
    _add_end_p("6.1 AI 辅助环节与用途", bold=True, size_pt=12.5, font_name="黑体",
               space_before=8.0, space_after=4.0, color=(0x12, 0x35, 0x5B))
    _add_end_bullet("资料调研与源码审计：", "辅助梳理 llama.cpp 源码调用链（llama_batch_allocr、process_ubatch、graph_compute）与 Roofline / GGML 分块存储公式。")
    _add_end_bullet("代码与实验脚本编写：", "辅助编写跨机器路径适配层（env_paths.py）、统一入口（run.py）、流式并发配对压测引擎（server_runner.py）、C++/CUDA 带宽微基准及 42 条原生 C++ 单元测试断言。")
    _add_end_bullet("调试与缺陷排查：", "辅助定位 Windows 静态测试开关（-DBUILD_SHARED_LIBS=OFF）、全仓 pytest 模块缓存污染，以及构造共享 Token 行反例推动谓词升级。")
    _add_end_bullet("文档、图表与上游 PR 整理：", "辅助生成 Matplotlib 实验图表、整理英文上游 Issue/PR 文案，并按官方 Word 模板自动化组装报告。")

    _add_end_p("6.2 对 AI 产出的独立验证方式", bold=True, size_pt=12.5, font_name="黑体",
               space_before=8.0, space_after=4.0, color=(0x12, 0x35, 0x5B))
    _add_end_bullet("原生 C++ 编译与单元测试核验：", "全部 5 文件补丁均在本地 MSVC 19.51 Release 静态编译并实跑 test-batch-alloc.exe（63 用例 / 456 断言 / 0 失败），并人工核查 src/ 下全部 4 处 llama_ubatch 构造点。")
    _add_end_bullet("全仓自动化测试与路径守卫：", "执行 python run.py test 单命令通过 236 个 Python 单元测试（含 tests/p6/test_portability.py 零个人路径硬编码守卫）。")
    _add_end_bullet("原始数据不可变与反编造核对：", "所有实验数据均来自本机实测并原样保留于 results/（含负向与中性结果）；通过 verify_report_data.py（25/25 PASS）逐项核对正文数字与原始 CSV 一致性，人工排查并修正了早期 AI 脚本中的模型行覆盖绘图缺陷与双轨工件标注错误。")
    _add_end_bullet("仓库与文档人工复核：", "人工审查全部 Git diff、上游 PR #34649 页面、数据来源许可（24 项 0 错）与最终导出的 PDF 版面，确保结论边界诚实严谨。")

    OUT_DOCX.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(OUT_DOCX))
    print(f"Saved official template DOCX: {OUT_DOCX}")


def build_chaoxing_md() -> None:
    content = f"""# 课程项目最终提交（学习通答题框直接复制填写版）

> 使用说明：将下方虚线内的内容直接复制到学习通「课程项目报告提交（project）」答题框，并将 `report/course_project_report.pdf` 作为必交附件上传。
> 请在提交前确认题号 `{TOPIC_ID}` 与课程选题表一致，并确认三个仓库均已设为 **Public**。

---

【一、队员信息】
题目编号与名称：{TOPIC_ID}（{TOPIC_NAME}）
组长：{LEADER_NAME}（{LEADER_ID}）
组员 1：{MEMBER1_NAME}（{MEMBER1_ID}）
组员 2：无

【二、仓库信息】（三仓库一律 public，评分结束后方可转私有）
上游原始仓库（fork 来源）：{UPSTREAM_URL}
核心仓库（代码 + commit 历史）：{CORE_URL}
资料仓库（文档 / 资料 / 日志）：{MATERIALS_URL}
向上游 PR：{PR_URL}（关联可复现 Issue：{ISSUE_URL}，当前 open，待维护者审阅）

【三、报告正文】（排版版 PDF 已作为附件提交：`course_project_report.pdf`）

1. 背景与选题
单机异构平台（CPU 大小核 + 8 GiB 消费级 GPU）上运行小参数大语言模型（Qwen3-0.6B/1.7B）同时受限于核间异构、显存容量、PCIe 带宽与运行时线程池调度，且 Prefill（计算密集）与 Decode（访存带宽密集）特征截然不同。本项目选用阿里开源 Qwen3 与多后端推理引擎 llama.cpp：
- 基础版范围：完成 Windows 原生 CPU/CUDA 构建与 Qwen3-0.6B/1.7B 部署、线程/P-E 核/offload/上下文画像、自研 C++/CUDA 带宽微基准与 Roofline/KV 建模，以及 7 档权重量化（F16→Q2_K）和 4 组 KV Cache 精度与 WikiText-2 PPL 质量权衡。
- 进阶版范围：审计 llama.cpp 并发解码源码，定位并修复 `llama_context::process_ubatch` 的线程池选择缺陷（三阶段谓词演进覆盖共享 Token 反例，5 文件 +136/−6），补充 42 条原生 C++ 测试断言，完成 10 对交替窗口配对统计验证（Bootstrap 95% CI + 精确 Wilcoxon），并在最新 `upstream/master`（`0f8f3d7b9`）重测并正式提交上游 Issue #34648 与 PR #34649。

2. 方法与系统结构
- 基线与运行方式：使用 `llama-bench`（微基准）、`llama-perplexity`（WikiText-2 质量）与自研流式 HTTP 压测引擎驱动 `llama-server` 精确采集 TTFT/TPOT/E2E；仓库提供零硬编码路径适配层 `env_paths.py` 与统一入口 `python run.py`。
- 三层优化思路：（1）异构并行与 GPU 全量/部分 offload 调优；（2）复用上游 GGML 权重量化与 KV Cache 量化缓解带宽与显存压力；（3）自主源码修复：原 `process_ubatch` 用 `ubatch.n_tokens > 1` 选池，将多序列纯 Decode（如 4 并发各 1 Token）误送入 `-tb` batch 池；候选版（`8326f614d`）改为 `n_tokens > n_seqs_unq`，进一步针对共享行 `{0,1} + {0}` 漏判反例，最终补丁（`8f85082d2` / Rebase `aaa19def6`）引入 `n_seq_tokens_total = Σ n_seq_id[i]` 及 `needs_batch_threads() = (n_seq_tokens_total > n_seqs_unq)`，由抽屉原理保证语义完备（系统结构图与调用链图详见 PDF 附件图 1–图 3）。

3. 实验设置
- 软硬件环境：Intel Core i7-13620H（6P+4E / 16T）、15.65 GiB RAM、NVIDIA RTX 4060 Laptop（8,188 MiB, CC 8.9）、Windows 11 10.0.26300、驱动 610.91、CUDA 13.2、MSVC 19.51、CMake 4.3.3，Release 构建（CPU `/arch:AVX2`，CUDA `-DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=89`，原生测试 `-DBUILD_SHARED_LIBS=OFF -DLLAMA_BUILD_TESTS=ON`）。
- 数据与版本许可：llama.cpp（MIT，架构基线 `9a278b02b` / 候选 `8326f614d` / 最终补丁 `51b2562cd→8f85082d2` / 上游 Rebase `0f8f3d7b9→aaa19def6`）；Qwen3-1.7B/0.6B（Apache-2.0，严格区分官方自量化链与预构建 GGUF 链，不合并统计）；WikiText-2 raw test（CC BY-SA 3.0）；资料仓库 MIT（根目录 `LICENSE`，24 条来源登记于 `docs/data_sources.csv`，0 错 0 警）。
- 测法口径：固定贪心解码（`temperature=0`）、`seed=42`；微基准 3–5 轮中位数；源码优化采用预热 32 Token + 交替配对窗口（主条件 10 对），对配对比值做 10,000 次 Bootstrap 95% CI 与精确双侧 Wilcoxon 检验。

4. 结果与分析（完整数据表与 11 张精选图详见 PDF 附件）
- 异构架构与 Roofline 对照：1.7B `Q4_K_M` 全量 GPU offload 相对 CPU，Prefill `134.2 → 8058.4 t/s`（60.0×，计算密集），Decode `18.3 → 150.9 t/s`（8.3×，带宽密集）；CPU Decode 在 8 线程见顶 `19.60 t/s`，16 线程回落至 `15.02 t/s`（E 核拖尾、内存带宽饱和与同步开销），与自研带宽微基准及 Roofline 模型一致。
- 量化权衡：权重 `F16 → Q4_K_M` 体积减少 68.5%（`3881 → 1223 MiB`），CPU Decode `8.13 → 21.60 t/s`（2.66×），CUDA Decode `49.45 → 120.65 t/s`（2.44×），PPL `+11.35%`（`14.81 → 16.49`）；`Q2_K` PPL `+725%` 不可用；KV `Q8/Q4` 在 `c4096` 省显存 59.4% 且质量中性（CPU Decode `+18.9%`），`Q4/Q4` 容量 −71.9% 但 PPL `+30.9%`。
- 自主源码优化与边界：候选版（`8326f614d`）在 CPU `l512 np4`（`-t 8 -tb 16`）下吞吐中位数由 `23.09` 升至 `23.93 t/s`，配对比值 `1.0417`（`+4.17%`，95% CI `[1.0118, 1.0741]`，10/10 全正，`p=0.001953`），TPOT `−7.2%`，E2E `−4.0%`；CUDA 全部 12 条件中性（符合预期）；泛化中 `Q5_K_M`（0.953）、`Q3_K_M`（0.926）负向结果原样保留。最终补丁（`8f85082d2` / `aaa19def6`）在最新 `master` 原生 `test-batch-alloc` 全通过（63 用例 / 456 断言 / 0 失败，含 42 条新增谓词断言），独立小样本复现 PM1 比值 `1.0120`（CI `[0.9763, 1.0435]`, `n=3`，跨 1，不与候选版合并）。

5. 结论
项目完成了基础版全部目标与进阶版源码修复、配对验证、自动化复现与上游 PR 提交流程。未达成与不足之处：（1）上游 PR #34649 处于 `open` 待审状态（已分配 `ggerganov` 审阅），尚未合并，不申报 +10% 加分；（2）最终语义补丁仅在预构建 GGUF 上完成 3 对小样本复现，未在同源工件上补齐 10 对实验；（3）受 Windows 笔记本缺少硬件性能计数器权限限制，调度同步机制与每轮约 +280 MB RSS 增长尚未做硬件级归因，且未做多机/跨框架扩展。下一步将跟进 PR #34649 审阅意见并在 Linux 多核平台补充硬件计数器分析。

6. AI 使用说明
本项目在资料调研与源码调用链梳理、实验调度与压测/微基准/单元测试脚本编写、构建与谓词边界调试，以及文档图表与英文 PR 文案整理环节使用了 AI 编程助手（Codex / Qoder / Antigravity，并在上游 PR #34649 中如实披露）。对所有 AI 产出的验证方式包括：（1）本地 MSVC Release 静态编译并实跑原生 C++ 测试 `test-batch-alloc.exe`（63/456/0 PASS），逐一复核全仓 4 处 `llama_ubatch` 构造点；（2）运行 `python run.py test` 单命令通过 236 个 Python 单元测试与路径泄露守卫；（3）保留全部原始 CSV/JSON 与负向结果，运行 `verify_report_data.py`（25/25 PASS）交叉核对正文数值并人工修正了早期 AI 绘图行覆盖与双轨工件标注缺陷；（4）人工复核全部 Git diff、24 项数据来源许可及最终 PDF 版面。
"""
    OUT_CHAOXING.write_text(content, encoding="utf-8")
    print(f"Saved Chaoxing submission Markdown: {OUT_CHAOXING}")


if __name__ == "__main__":
    build_docx()
    build_chaoxing_md()
