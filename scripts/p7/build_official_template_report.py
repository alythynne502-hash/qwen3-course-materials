#!/usr/bin/env python3
"""Build the official 6-section course project report DOCX (and Chaoxing submission Markdown)
directly from the course's official Word template (report/templates/项目报告模板.docx).

Outputs:
    report/course_project_report.docx
    report/chaoxing_submission.md
(Export to report/course_project_report.pdf is performed via Word COM on Windows.)
"""
from __future__ import annotations

import argparse
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

from submission_paired_evidence import P5, PM1, P8, SCENARIO, build_interval_figure, paired_summary

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = ROOT / "report" / "templates" / "项目报告模板.docx"
FIGURES = ROOT / "report" / "figures"
OUT_DOCX = ROOT / "report" / "course_project_report.docx"
OUT_PDF = OUT_DOCX.with_suffix(".pdf")
OUT_CHAOXING = ROOT / "report" / "chaoxing_submission.md"

TOPIC_ID = "#04"
TOPIC_NAME = "Qwen / Gemma（基于 CPU-GPU 异构架构的 Qwen3 推理性能分析与优化）"

LEADER_NAME = "安玲玉"
LEADER_ID = "2024141530124"
MEMBER1_NAME = "熊可昕"
MEMBER1_ID = "2024141530097"

UPSTREAM_URL = "https://github.com/ggml-org/llama.cpp"
CORE_URL = "https://github.com/alythynne502-hash/llama.cpp"
COURSE_BRANCH_URL = CORE_URL + "/tree/course/qwen3-inference-optimization"
MATERIALS_URL = "https://github.com/alythynne502-hash/qwen3-course-materials"
PR_URL = "https://github.com/ggml-org/llama.cpp/pull/34649"
ISSUE_URL = "https://github.com/ggml-org/llama.cpp/issues/34648"
EVIDENCE_URL = MATERIALS_URL + "/tree/main"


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
    p = _insert_p_before(
        anchor_p, title, bold=True, size_pt=12.5, font_name="黑体",
        space_before=8.0, space_after=4.0, color=(0x00, 0x00, 0x00),
    )
    p.paragraph_format.keep_with_next = True
    return p


def _add_link(paragraph, label: str, url: str, size_pt: float = 9.5) -> None:
    link = OxmlElement("w:hyperlink")
    link.set(qn("r:id"), paragraph.part.relate_to(url, RT.HYPERLINK, is_external=True))
    run = paragraph.add_run(label)
    _set_run_font(run, size_pt=size_pt, color=(0x12, 0x35, 0x5B))
    run.underline = True
    link.append(run._r)
    paragraph._p.append(link)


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
    caption_p = _insert_p_before(
        anchor_p, caption, bold=True, size_pt=10.0, font_name="黑体",
        space_before=6.0, space_after=3.0, align=WD_ALIGN_PARAGRAPH.CENTER,
    )
    caption_p.paragraph_format.keep_with_next = True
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


def pr_performance_sentence(pr_run: dict) -> str:
    lo, hi = pr_run["ci"]
    change = (pr_run["ratio"] - 1) * 100
    inference = "区间跨 1，当前样本未确认收益。" if lo <= 1 <= hi else ""
    original_load, patched_load = pr_run["background_cpu_pct"]
    return (
        f"同源 GGUF 的当前 PR 复测为 {pr_run['n']} 对，窗口聚合吞吐配对比值 {pr_run['ratio']:.4f}"
        f"（{change:+.2f}%，CI [{lo:.4f}, {hi:.4f}]，p={pr_run['p']:.6f}）。"
        f"{pr_run['positive']} 对为正、{pr_run['negative']} 对为负。{inference}"
        f"原版与补丁版窗口起始背景 CPU 中位数为 {original_load:.1f}%、{patched_load:.1f}%。"
    )


def build_docx(pr_run: dict | None = None) -> None:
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
    for row, links in enumerate([
        [("ggml-org/llama.cpp", UPSTREAM_URL)],
        [("llama.cpp Fork", CORE_URL), ("课程实验分支 8326f614d", COURSE_BRANCH_URL)],
        [("qwen3-course-materials", MATERIALS_URL)],
        [("PR #34649", PR_URL), ("Issue #34648", ISSUE_URL)],
    ], 1):
        cell = t_repo.rows[row].cells[1]
        _style_cell(cell, "", size_pt=9.5)
        paragraph = cell.paragraphs[0]
        for index, (label, url) in enumerate(links):
            if index:
                paragraph.add_run("   ")
            _add_link(paragraph, label, url)

    # 4. Fill Table 2 (Overview results table inside Section 4)
    t_res = doc.tables[2]
    overview_rows = [
        ["基线（CPU 1.7B F16 / Q4_K_M 单请求）", "F16 Dec 8.13 t/s；Q4 PP 134.2 / Dec 18.3 t/s", "1.0×", "非配对基线 n=5"],
        ["优化 1（GPU 全量 Offload，ngl=99）", "1.7B Q4 PP 8058.4 / Dec 150.9 t/s", "PP 60.0× / Dec 8.3×", "RTX 4060 8 GiB，不同算子路径"],
        ["优化 2（权重量化 F16 → Q4_K_M）", "体积 3881→1223 MiB；CPU Dec 8.13→21.60 t/s", "CPU Dec 2.66×", "体积 −68.5%，PPL +11.35%"],
        ["优化 3（KV Cache Q8/Q4，c4096）", "GPU KV 缓冲区 448→182 MiB\nCPU Dec 8.58→10.20 t/s", "CPU Dec 1.19×", "KV 缓冲区 −59.4%，PPL 15.2961→15.2678"],
        ["优化 4（候选版 8326f614d）", "CPU l512 np4 窗口聚合输出吞吐 23.09→23.93 t/s", "1.042×（+4.17%）", "10/10 正，CI [1.012, 1.066]，p=0.002"],
        ["历史最终补丁 8f85082d2", "PM1 CPU np4，预构建 GGUF", "1.012×（n=3）", "CI [0.976, 1.043] 跨 1"],
    ]
    # Resize template Table 2 to fit all 6 summary rows cleanly
    while len(t_res.rows) < 1 + len(overview_rows):
        t_res.add_row()
    t_res.rows[0]._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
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
    p_res_cap.paragraph_format.keep_with_next = True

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
        "实际场景是单机运行本地助手，同时处理多个请求。实验用固定长度的合成提示控制工作量，主要比较同一引擎的 CPU/CUDA 后端。",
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
        "进阶版范围（源码修复、配对验证和上游 PR）：",
        "针对多并发解码（llama-server -np 4）深入审计 llama.cpp 源码，定位并修复 llama_context::process_ubatch 线程池选择谓词缺陷；"
        "补充原生测试覆盖共享 Token 边界，通过窗口配对、消融和泛化试验比较运行表现。"
        "向上游提交了可复现 Issue #34648 与 PR #34649，并对当前 PR 固定版本补测。",
    )

    # =========================================================================
    # SECTION 2: 二、方法与系统结构 (insert before h3)
    # =========================================================================
    _insert_subhead_before(h3, "2.1 基线系统、运行方式与总体架构")
    _insert_p_before(
        h3,
        "实验基线采用 llama.cpp Release 原生构建，分别通过 llama-bench 采集固定提示/生成长度的微基准吞吐（PP/TG），"
        "通过 llama-perplexity 在固定 WikiText-2 语料上计算困惑度（PPL），通过自研流式 HTTP 压测引擎（scripts/p5/server_runner.py）"
        "驱动 llama-server，在客户端记录 TTFT、TPOT、E2E 和窗口吞吐。仓库的 python run.py 提供分级复现入口，"
        "离线核对可直接使用已有数据，新测量需要对应版本的二进制与模型。",
        first_line_indent=0.30,
    )
    _insert_figure_before(
        h3,
        "Mech01_cpu_gpu_architecture.png",
        "图 1 单机 CPU-GPU 异构推理系统结构与三个实验干预点（后端卸载、权重/KV 量化、线程池选择）",
        width_in=5.6,
    )

    _insert_subhead_before(h3, "2.2 后端配置、量化与线程池修复")
    _insert_bullet_before(
        h3,
        "层次一：异构并行与 GPU Offload 调优（配置层）：",
        "基于 Roofline 带宽与核心异构特征，分析 CPU 线程数（1–16）、P/E 核亲和性与 GPU 卸载层数（-ngl 0 至全量 99）对 Prefill/Decode 的非线性影响。",
    )
    _insert_bullet_before(
        h3,
        "层次二：权重量化与 KV Cache 量化（复用上游 GGML 算法）：",
        "使用同一官方 F16 权重和 llama-quantize，比较 F16 参考与六种权重量化档位，再独立比较四种 KV 精度组合"
        "（F16/F16、Q8/Q8、Q8/Q4、Q4/Q4）的容量、吞吐和 PPL。",
    )
    _insert_bullet_before(
        h3,
        "层次三：自主源码级优化——多序列并发 Decode 线程池选择谓词修复：",
        "在 llama.cpp 中，graph_compute(gf, batched) 依据布尔参数 batched 决定选用 batch 线程池（-tb，大线程数，适配计算密集 Prefill）"
        "还是 decode 线程池（-t，适中线程数，减少带宽受限 Decode 的同步开销）。原上游代码（src/llama-context.cpp）写作 ubatch.n_tokens > 1，"
        "导致 4 路并发各解码 1 个 Token（n_tokens=4）时被误判为 batch 而错送入 -tb 池。本项目经三阶段迭代完成修复："
        "（1）候选版（commit 8326f614d）改为 ubatch.n_tokens > ubatch.n_seqs_unq，在普通多序列 Decode 上验证了收益；"
        "（2）源码深度审计构造出共享 Token 行反例（行 A 属序列 {0,1}、行 B 属序列 {0}：n_tokens=2, n_seqs_unq=2，但序列 0 实际持有 2 个 Token，候选判据产生假阴性）；"
        "（3）最终补丁（历史版本 8f85082d2，当前 PR 版本 8c11ad2b9）在 llama_ubatch 新增衍生字段 "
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
        "图 3 最终判据在 llama.cpp 中的调用路径（历史补丁示意）",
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
            ["源码版本链", "llama.cpp 多基线受控对照", "架构及候选 9a278b02b→8326f614d\n历史最终补丁 51b2562cd→8f85082d2\n当前上游 PR 237d04487→8c11ad2b9"],
        ],
        font_size=8.8,
    )

    _insert_subhead_before(h4, "3.2 输入、数据来源、版本与许可")
    _insert_table_before(
        doc, h4, "表 2 实验用模型、数据集与代码的版本和许可",
        ["资产名称", "出处与版本（Revision / Commit）", "许可证", "用途与分发边界"],
        [
            ["llama.cpp 推理引擎", "github.com/ggml-org/llama.cpp（见表 1 各 Commit）", "MIT", "Fork 开发与上游 PR，保留原版权"],
            ["Qwen3-1.7B / 0.6B 官方权重", "ModelScope（1.7B: 980712f… / 0.6B: d033240…）", "Apache-2.0", "用于同源 F16 转换、7 档量化与正式配对验证；权重不入库"],
            ["预构建 Q4_K_M GGUF", "lmstudio-community（1.7B: 6dbdb2e3… / 0.6B: c9563381…）", "基础模型 Apache-2.0", "用于架构基线与最终补丁独立复现；与自量化链分开统计"],
            ["WikiText-2 raw test", "Salesforce/wikitext，经 ModelScope 获取（rev 49eb824fa…）", "CC BY-SA 3.0", "原始 parquet 转为保留标题、移除空行的文本，保留第三方署名"],
            ["本资料仓库代码与文档", "alythynne502-hash/qwen3-course-materials", "MIT", "覆盖原创脚本、配置、测试与文档（根目录 LICENSE）"],
        ],
        font_size=8.8,
    )
    sources = _insert_p_before(h4, "数据与许可记录  ", size_pt=9.5)
    _add_link(sources, "数据来源表", EVIDENCE_URL + "/docs/data_sources.csv")
    sources.add_run("   ")
    _add_link(sources, "第三方许可", EVIDENCE_URL + "/THIRD_PARTY_NOTICES.md")

    _insert_subhead_before(h4, "3.3 测量口径与统计协议")
    _insert_p_before(
        h4,
        "架构与量化微基准分别测 pp512 与 tg128，采用 3–5 轮中位数。PPL 取 WikiText-2 raw test 固定的前 32 个分块，"
        "在 CUDA 上测量，权重量化用 c512，表 6 的 KV 量化用 c4096。"
        "候选版服务实验以 temperature=0、seed=42 贪心解码，关闭 prompt 缓存并忽略 EOS。每个窗口使用新服务进程，"
        "以不同提示预热 32 个输出 token，再按每请求 512 输入、128 输出 token 测主条件。窗口内 4 个并发请求，每侧 40 个有效请求，两侧合计 80 个。"
        "CPU、CUDA 各 6 个主条件，先各做 5 对，之后对 CPU l512 np4 追加 5 对。以窗口为单位交替原版和候选版，"
        "聚合输出吞吐为窗口生成 token 总数除以整窗墙钟时间，包含 Prefill 和服务开销。TTFT 计至首个流式片段，TPOT 由首片后的平均间隔估算，E2E 计至请求结束。"
        "先求每对窗口的 OPT/ORIG 比值，再取比值的中位数，使用 10,000 次 Bootstrap 构造 95% 区间，并给出精确双侧 Wilcoxon p 值。"
        "提交版复核修正了旧脚本在偶数样本中误取上中位数的问题，候选版区间上界由 1.0741 改为 1.0660。",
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
            ["CPU / CUDA", "CPU ngl=0 与 CUDA ngl=99", "PP: 134.2→8058.4 t/s（60.0×）\nTG: 18.3→150.9 t/s（8.3×）", "估计算术强度 PP512 1270 FLOP/B，TG1@C512 3.07 FLOP/B"],
            ["CPU 线程扩展（1.7B Decode）", "1 / 4 / 6 / 8 / 10 / 16 线程", "8 线程峰值 19.60 t/s\n16 线程回落至 15.02 t/s", "线程扩展到 16 后，吞吐较 8 线程低 23.4%"],
            ["带宽微基准", "OpenMP 与 CUDA triad、CUDA PCIe 拷贝", "CPU 4 线程 triad 20.089 GB/s\nGPU triad 93.19 GB/s\nPCIe pinned 约 12 GB/s", "有效带宽参照，取决于测试负载的访存模式"],
        ],
        font_size=8.8,
    )
    _insert_figure_before(h5, "Fig01_cpu_cuda_prefill_decode.png", "图 4 CPU 与不同 GPU 卸载层数的 Prefill、Decode 吞吐", width_in=5.5)
    _insert_figure_before(h5, "Fig02_cpu_thread_scaling.png", "图 5 CPU 线程扩展曲线（1.7B Decode 在 8 线程见顶，16 线程显著回落）", width_in=5.5)
    _insert_figure_before(h5, "Fig06_memory_pcie_bandwidth.png", "图 6 自研微基准实测的 CPU 内存、GPU 显存和 PCIe 有效带宽", width_in=5.5)
    _insert_p_before(
        h5,
        "按 Roofline 模型 P = min(P_peak, B × AI)，批处理提示词提高了权重复用率，Decode 单步估计的算术强度低得多。"
        "若粗略假设每个输出 token 读取 1.116 GB 模型权重，实测 GPU Decode 150.9 t/s 对应约 168 GB/s，"
        "超过 GPU triad 的 93.19 GB/s。访问模式、缓存与权重流量估计都可能造成偏离，故这里只比较量级。"
        "8→16 线程时 CPU Decode 回落。带宽争用、E 核拖尾和同步等待可以解释这类趋势，仍需性能计数器验证各自贡献。",
        first_line_indent=0.30,
    )
    roofline = _insert_p_before(h5, "模型与估算  ", size_pt=9.5)
    _add_link(roofline, "Roofline 原论文", "https://doi.org/10.1145/1498765.1498785")
    roofline.add_run("   ")
    _add_link(roofline, "本机算术强度与带宽表", EVIDENCE_URL + "/results/p2/theory/roofline_estimates.csv")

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
        ["KV 精度组合", "GPU KV 缓冲区（MiB）", "容量变化", "CUDA PPL（c4096）", "ΔPPL", "CPU Dec（t/s, n=3）"],
        [
            ["F16 / F16", "448", "—", "15.2961", "—", "8.58"],
            ["Q8_0 / Q8_0", "238", "−46.9%", "15.3004", "+0.03%", "10.01"],
            ["Q8_0 / Q4_0", "182", "−59.4%", "15.2678", "−0.19%", "10.20（+18.9%）"],
            ["Q4_0 / Q4_0", "126", "−71.9%", "20.0289", "+30.94%", "9.29"],
        ],
        font_size=8.6,
    )
    _insert_figure_before(h5, "Fig12_quantization_tradeoff.png", "图 7 权重量化在存储体积、Decode 吞吐与 PPL 质量之间的综合权衡", width_in=5.5)
    _insert_figure_before(h5, "Fig10_kv_capacity.png", "图 8 不同上下文深度和精度组合的 KV 缓冲区容量", width_in=5.5)
    _insert_p_before(
        h5,
        "Q4_K_M 把权重文件缩小 68.5%，CPU 与 CUDA Decode 分别达到 F16 的 2.66 和 2.44 倍，代价是 PPL 增加 11.35%。"
        "Q5_K_M 的 PPL 只增加 0.73%，适用于设定 1% PPL 预算的比较。更低比特的 Q3_K_M 在 CUDA 上吞吐反而回落，"
        "Q2_K 的实测 PPL 为 122.23。Q8/Q4 将 GPU KV 缓冲区从 448 降到 182 MiB（−59.4%），"
        "同一容量测量记录中 GPU 峰值显存为 4814→4552 MiB（约 −5.4%）。CUDA PPL 15.2961→15.2678，CPU Decode 提升 18.9%。"
        "Q4/Q4 的 CUDA PPL 上升 30.9%，该变化不能用缓冲区容量单独反映。",
        first_line_indent=0.30,
    )

    _insert_subhead_before(h5, "4.3 自主源码优化：配对统计验证、负向边界与最终补丁复现")
    _insert_table_before(
        doc, h5, "表 7 线程池谓词源码优化的配对实验、泛化负向边界与最终补丁独立复现汇总",
        ["实验分组", "条件（模型 / 后端 / 并发 / 样本）", "配对吞吐比值", "95% Bootstrap CI", "方向与检验 / 归属"],
        [
            ["主条件（候选版 8326f614d）", "1.7B Q4 / CPU / l512 / np4 / n=10", "1.0417（+4.17%）", "[1.0118, 1.0660]", "10/10 正，p=0.001953；TPOT −7.2%，E2E −4.0%"],
            ["次并发（候选版）", "1.7B Q4 / CPU / l512 / np2 / n=5", "1.0571（+5.71%）", "[1.0040, 1.0982]", "5/5 正，p=0.0625（方向正、未达 0.05 显著）"],
            ["单请求与 CUDA 对照（候选版）", "CPU l512 np1；CUDA 共 6 个主条件", "CPU np1: 0.992\nCUDA: 0.999–1.062", "所列 CI 均跨 1", "当前样本未检出明确差异"],
            ["泛化点估计为负（候选版）", "CPU np4：Q5_K_M / Q3_K_M / KV Q8/Q4", "0.953 / 0.926 / 0.981", "见图 10 各自区间", "同一修改在不同量化配置下结果有差异"],
            ["最终补丁复现（8f85082d2）", "PM1 CPU l512 np4 / 预构建 GGUF / n=3", "1.0120", "[0.9763, 1.0435]", "2 正 1 负，CI 跨 1；与候选版工件不同，不合并"],
            ["当前上游 PR 原生测试（8c11ad2b9）", "基于 237d04487，Windows Release 静态构建", "64 用例 / 486 断言", "0 失败 / 0 跳过", "指向当前 PR #34649 的测试工件"],
        ] + ([
            ["当前 PR 同源复测（8c11ad2b9）", f"CPU l512 np4 / 自量化 GGUF / n={pr_run['n']}",
             f"{pr_run['ratio']:.4f}", f"[{pr_run['ci'][0]:.4f}, {pr_run['ci'][1]:.4f}]",
             f"{pr_run['positive']} 正 {pr_run['negative']} 负，p={pr_run['p']:.6f}"],
        ] if pr_run else []),
        font_size=8.5,
    )
    _insert_figure_before(h5, "Fig14_p5_cpu_throughput.png", "图 9 候选版 CPU 在 512、4096 输入及 1、2、4 并发下的窗口聚合输出吞吐（l512 np4 为 10 对，其余各 5 对）", width_in=5.4)
    _insert_figure_before(h5, "Fig18_p5_generalization_negative.png", "图 10 跨模型、跨量化档位与 KV 组合的泛化及负向/中性结果", width_in=5.5)
    comparisons = [("Candidate 8326f614d (n=10)", paired_summary(P5, SCENARIO)),
                   ("Historical PM1 8f85082d (n=3)", paired_summary(PM1, PM1.parent.name))]
    if pr_run:
        comparisons.append((f"Current PR 8c11ad2b9 (n={pr_run['n']})", pr_run))
    figure_path = FIGURES / "submission_paired_intervals.png"
    build_interval_figure(figure_path, comparisons)
    _insert_figure_before(h5, figure_path.name, "图 11 各版本配对比值与 95% 区间，分别使用其对应基线", width_in=5.65)
    _insert_p_before(
        h5,
        "在 CPU l512 np4（-t 8 -tb 16）下，候选版让每序列一行的解码批次使用 8 线程池。10 对窗口的配对吞吐比值中位数为 1.0417，"
        "TTFT、TPOT、E2E 的对内变化中位数分别为 +0.6%、−7.2%、−4.0%。原版和候选版窗口起始背景 CPU 使用率中位数为 64.0% 和 52.3%，"
        "可能影响估计。近似同配置独立消融 H2 得到 0.972 [0.791, 1.132]（5 对）。加测主条件与小样本均影响推断，"
        "现有结果支持该配置的候选版收益，尚无法量化 E 核或同步的贡献。CUDA 的六个主条件均未检出明确差异。"
        "PM1 属于历史最终补丁和另一项模型工件，三对的区间跨 1。"
        + (pr_performance_sentence(pr_run) if pr_run else ""),
        first_line_indent=0.30,
    )
    evidence = _insert_p_before(h5, "实验记录  ", size_pt=9.5)
    evidence_links = [
        ("候选版窗口", "results/p5/main/window_metrics.csv"),
        ("主条件与消融汇总", "results/p5/analysis"),
        ("历史 PM1", "results/p6/reproduction/performance/PM1_cpu_1.7b_l512_np4"),
    ]
    if pr_run:
        evidence_links.append(("当前 PR 复测", P8.parent.relative_to(ROOT).as_posix()))
    for index, (label, path) in enumerate(evidence_links):
        if index:
            evidence.add_run("   ")
        _add_link(evidence, label, EVIDENCE_URL + "/" + path)

    # =========================================================================
    # SECTION 5: 五、结论 (insert before h6)
    # =========================================================================
    _insert_subhead_before(h6, "5.1 主要结论与进阶版完成情况")
    _insert_p_before(
        h6,
        "单机实验量化了设备卸载、权重精度和 KV 容量对两阶段推理的影响。进阶版修复了多序列解码的线程池选择，覆盖共享行反例。"
        "候选版的性能证据来自 8326f614d，PM1 来自历史最终补丁 8f85082d2，当前 PR 版本为 8c11ad2b9（5 文件 +135/−6）。"
        "三种版本的测试和性能记录分别归档。",
        first_line_indent=0.30,
    )
    _insert_subhead_before(h6, "5.2 不足、未达成目标的原因与下一步计划")
    _insert_bullet_before(
        h6,
        "上游审阅。",
        "截至 2026-12-25，PR #34649 仍开放，已请求代码所有者审阅。合并加分当前为 0。",
    )
    _insert_bullet_before(
        h6,
        "最终补丁的性能证据。",
        "PM1 采用预构建 GGUF，样本仅三对，估计尚不稳定。与候选结果比较时需保留构建基线和模型工件的区别。"
        + ("当前 PR 的复测与候选版使用相同自量化工件，仍有新旧基线与共享机负载差异。" if pr_run else ""),
    )
    _insert_bullet_before(
        h6,
        "归因与适用范围。",
        "实验覆盖 Windows 单机与 llama.cpp 的 CPU/CUDA 后端。长测中的 RSS 增长和调度开销仍需计数器或分配器跟踪，Transformers 对照和多机扩展尚未完成。",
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
        "研发记录列出的 AI 助手包括 Codex、Qoder 和 Antigravity，用于源码梳理、脚本和测试辅助、Windows 构建排查及文档整理。"
        "上游 PR 单独披露了测试起草与文字编辑中的 AI 辅助。提交前的实验口径复核、构建入口修订与报告校对也使用了 Codex。",
        first_line_indent=0.30,
    )
    _add_end_p("6.1 AI 辅助环节与用途", bold=True, size_pt=12.5, font_name="黑体",
               space_before=8.0, space_after=4.0, color=(0x00, 0x00, 0x00))
    _add_end_bullet("资料调研与源码梳理：", "辅助查阅 llama.cpp 调用链与 GGML 量化存储细节，提升定位问题的效率。")
    _add_end_bullet("测试与图表脚本辅助：", "辅助编写部分实验调度、可视化绘图及单元测试模板脚本，辅助排查 Windows 构建与环境配置报错。")
    _add_end_bullet("文档与文案润色：", "辅助整理英文上游 Issue/PR 表述，并按课程官方 Word 模板完成排版整理。")

    _add_end_p("6.2 对 AI 产出的独立验证方式", bold=True, size_pt=12.5, font_name="黑体",
               space_before=8.0, space_after=4.0, color=(0x00, 0x00, 0x00))
    _add_end_bullet("用失败反例检查代码。", "早期 n_seq_tokens 判据把单序列 Prefill 误送入 decode 池。候选版纠正这一点后，共享行 {0,1} + {0} 又暴露了行数判据漏判。最终原生测试把这个反例纳入覆盖。")
    _add_end_bullet("从原始窗口和请求复核结果。", "用 CSV 的生成 token 数与窗口时长复算候选版的对内比值，并核对实际请求数和后端数。原生测试结果按提交版本记录，附录中的失败与负向实验保留。")
    _add_end_bullet("检查模板附件。", "核对 PDF、Word 和学习通摘要中的请求数、后端数、KV 缓冲区与当前 PR，复核图 9 图注和跨页表头。")

    OUT_DOCX.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(OUT_DOCX))
    print(f"Saved official template DOCX: {OUT_DOCX}")


def build_chaoxing_md(pr_run: dict | None = None) -> None:
    pr_performance = pr_performance_sentence(pr_run) if pr_run else ""
    content = f"""# 课程项目最终提交

复制分隔线后的内容到学习通答题框，附件选用 `report/course_project_report.pdf`。

---

【一、队员信息】

题目编号与名称：{TOPIC_ID}（{TOPIC_NAME}）
组长：{LEADER_NAME}（{LEADER_ID}）
组员 1：{MEMBER1_NAME}（{MEMBER1_ID}）
组员 2：无

【二、仓库信息】

上游原始仓库（fork 来源）：{UPSTREAM_URL}
核心仓库（代码 + commit 历史）：{CORE_URL}
课程实验分支：{COURSE_BRANCH_URL}
资料仓库（文档 / 资料 / 日志）：{MATERIALS_URL}
向上游 PR：{PR_URL}。关联 Issue：{ISSUE_URL}。截至 2026-12-25，PR 开放，已请求代码所有者审阅。

【三、报告正文】

1. 背景与选题

   本项目研究单台 CPU/GPU 异构笔记本怎样运行 Qwen3 本地推理，并兼顾并发吞吐、延迟、占用和模型质量。基础版测量 llama.cpp 的 CPU/CUDA 后端、线程、卸载层数、上下文、权重量化和 KV 量化。进阶版定位多序列 Decode 的线程池选择问题，补充反例和原生测试，并提交上游 PR。

2. 方法与系统结构

   使用 `llama-bench` 测 Prefill 与 Decode，使用 `llama-perplexity` 测 WikiText-2 PPL，用流式 HTTP 窗口测 `llama-server` 并发。权重和 KV 量化复用上游 GGML。源码修改位于 `process_ubatch`：旧判据 `n_tokens > 1` 会把每序列只有一行的并发解码送入 batch 池。经共享行 `{{0,1}} + {{0}}` 反例验证后，最终判据比较序列与 token 的归属总数和唯一序列数，保留每序列多行时的 batch 行为。系统图及调用路径见附件图 1–3。

3. 实验设置

   Windows 11，Intel i7-13620H（6P+4E / 16T），15.65 GiB RAM，RTX 4060 Laptop（8,188 MiB）。使用 MSVC 19.51、CMake 4.3.3、CUDA 13.2，Release 构建。CUDA 使用 `-DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=89`，原生测试使用 `-DBUILD_SHARED_LIBS=OFF -DLLAMA_BUILD_TESTS=ON`。模型为 Qwen3-1.7B/0.6B（Apache-2.0），质量语料为经 ModelScope 获取的 WikiText-2 raw test（CC BY-SA 3.0），PPL 使用前 32 个分块。

   架构和量化微基准报告 3–5 轮中位数。候选服务实验按窗口交替，每窗用不同提示预热 32 个输出 token。候选主矩阵 CPU 与 CUDA 各 6 个条件，先各做 5 对，对 CPU l512 np4 再追加 5 对。该条件每侧 40 个有效请求，两侧合计 80 个。统计单位为窗口对。窗口聚合输出吞吐包含 Prefill 与服务时间，配对比值使用 Bootstrap 95% 区间和精确双侧 Wilcoxon 检验。

4. 结果与分析

   - 1.7B Q4_K_M 全量 GPU 卸载后，Prefill 从 134.2 到 8058.4 t/s（60.0×），Decode 从 18.3 到 150.9 t/s（8.3×）。估算的 PP512 与单步 Decode 算术强度分别为约 1270 与 3.07 FLOP/B。带宽微基准用于量级对照，报告给出有效带宽与推理估算偏离的原因。
   - 权重从 F16 改为 Q4_K_M，文件体积减少 68.5%，CPU/CUDA Decode 分别达到基线的 2.66×/2.44×，PPL 增加 11.35%。Q8/Q4 将 c4096 的 GPU KV 缓冲区从 448 降到 182 MiB（−59.4%），容量实验记录的 GPU 峰值显存从 4814 降到 4552 MiB（约 −5.4%）。CUDA PPL 为 15.2961→15.2678，CPU Decode 增加 18.9%。
   - 候选版 `8326f614d` 的 CPU l512 np4 窗口聚合输出吞吐中位数为 23.09→23.93 t/s，配对比值中位数 1.0417（+4.17%，校正后 CI [1.0118, 1.0660]，10/10 正，p=0.001953）。TPOT、E2E 的配对变化中位数为 −7.2% 和 −4.0%，TTFT 约 +0.6%。独立消融 H2 的 5 对结果区间跨 1，CUDA 共 6 个主条件也未检出明确差异。Q5_K_M 与 Q3_K_M 的负向泛化结果保留。
   - 历史最终补丁 `8f85082d2` 的预构建 GGUF PM1 为 1.0120（CI [0.9763, 1.0435]，n=3）。当前 PR `237d04487→8c11ad2b9` 的 Windows 原生测试为 64 用例、486 断言、0 失败。{pr_performance}各版本的证据见附件表 7。

5. 结论

   项目完成单机基线测量、量化权衡和并发线程池判据修复。候选版性能收益限于实测条件，历史最终补丁的小样本尚不足以确认幅度。当前 PR #34649 开放，合并加分为 0。后台负载、调度机制、跨框架及多机效度仍有验证空间。

6. AI 使用说明

   研发记录列出的工具包括 Codex、Qoder、Antigravity，用于源码与资料梳理、辅助测试和实验脚本、排查 Windows 构建问题及整理文档。提交前也使用 Codex 核对数据、修复复现入口并修订报告。验证包括早期判据的单序列 Prefill 反例和共享行反例、重跑本地 C++ 与 Python 测试、从原始窗口及请求数据复算关键结论，并核对 Word、PDF 与学习通摘要。
"""
    OUT_CHAOXING.write_text(content, encoding="utf-8")
    print(f"Saved Chaoxing submission Markdown: {OUT_CHAOXING}")


def export_pdf() -> None:
    """Export the Word layout without mistaking a previous PDF for a new export."""
    with TemporaryDirectory(dir=OUT_PDF.parent) as directory:
        staged = Path(directory) / OUT_PDF.name
        env = dict(os.environ, QWEN3_REPORT_DOCX=str(OUT_DOCX), QWEN3_REPORT_PDF=str(staged))
        script = """
$ErrorActionPreference = 'Stop'
$word = New-Object -ComObject Word.Application
try {
    $word.DisplayAlerts = 0
    $document = $word.Documents.Open($env:QWEN3_REPORT_DOCX, $false, $true)
    try {
        $document.ExportAsFixedFormat($env:QWEN3_REPORT_PDF, 17)
    } finally {
        $document.Close($false)
    }
} finally {
    $word.Quit()
}
"""
        subprocess.run(["powershell", "-NoProfile", "-Command", script],
                       env=env, check=True, timeout=90)
        if not staged.is_file() or staged.stat().st_size == 0:
            raise RuntimeError("Microsoft Word did not generate the course PDF")
        staged.replace(OUT_PDF)
    print(f"Saved official template PDF: {OUT_PDF}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf", action="store_true", help="Export PDF with Microsoft Word on Windows")
    args = parser.parse_args()
    pr_run = paired_summary(P8, P8.parent.name) if P8.is_file() else None
    build_docx(pr_run)
    build_chaoxing_md(pr_run)
    if args.pdf:
        export_pdf()
