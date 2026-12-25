"""Build the defense PPTX (12 main + 8 backup slides) with speaker notes."""

from __future__ import annotations

from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Inches, Pt

from submission_config import (COMPLETION_DATE, COURSE_NAME, STUDENT_ID,
                               STUDENT_NAME)

ROOT = Path(__file__).resolve().parents[2]
FIG = ROOT / "slides" / "figures"
REPORT_FIG = ROOT / "report" / "figures"
OUT = ROOT / "slides" / "defense_slides.pptx"
OUT_PDF = ROOT / "slides" / "defense_slides.pdf"
PREVIEW = ROOT / "slides" / "preview"

NAVY = RGBColor(0x12, 0x35, 0x5B)
CYAN = RGBColor(0x0E, 0x7C, 0x86)
ORANGE = RGBColor(0xC0, 0x56, 0x21)
GRAY = RGBColor(0x5B, 0x67, 0x70)
DARK = RGBColor(0x1F, 0x29, 0x33)
LIGHT = RGBColor(0xEE, 0xF3, 0xF7)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
RED = RGBColor(0xA6, 0x1B, 0x1B)
FONT = "Microsoft YaHei"
MONO = "Consolas"


def set_run(run, size=18, bold=False, color=DARK, font=FONT):
    run.font.name = font
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color


def add_text(slide, x, y, w, h, text, size=18, bold=False, color=DARK,
             align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, font=FONT, spacing=1.0):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = Inches(0.02)
    tf.margin_top = tf.margin_bottom = Inches(0.01)
    for i, line in enumerate(text.split("\n")):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = spacing
        r = p.add_run()
        r.text = line
        set_run(r, size, bold, color, font)
    return box


def add_bullets(slide, x, y, w, h, items, size=17, color=DARK, space=6):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(0.02)
    for i, item in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(space)
        r = p.add_run()
        r.text = "• " + item
        set_run(r, size, False, color)
    return box


def add_title(slide, title, kicker=None):
    if kicker:
        add_text(slide, 0.55, 0.22, 12.2, 0.32, kicker, 13, True, CYAN)
    add_text(slide, 0.55, 0.50, 12.2, 0.72, title, 28, True, NAVY)
    line = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.55), Inches(1.22),
                                  Inches(12.25), Inches(0.035))
    line.fill.solid()
    line.fill.fore_color.rgb = NAVY
    line.line.fill.background()


def add_footer(slide, num, backup=False):
    add_text(slide, 0.55, 7.12, 8.5, 0.25,
             "Qwen3 推理性能分析与优化  |  课程设计答辩" + ("  |  备用页" if backup else ""),
             10, False, GRAY)
    add_text(slide, 12.2, 7.12, 0.6, 0.25, str(num), 10, False, GRAY, PP_ALIGN.RIGHT)


def add_rect(slide, x, y, w, h, fill=LIGHT, line=None, radius=True, line_w=0.75):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE
    shp = slide.shapes.add_shape(shape_type, Inches(x), Inches(y), Inches(w), Inches(h))
    shp.fill.solid()
    shp.fill.fore_color.rgb = fill
    if line is None:
        shp.line.fill.background()
    else:
        shp.line.color.rgb = line
        shp.line.width = Pt(line_w)
    shp.shadow.inherit = False
    if radius:
        shp.adjustments[0] = 0.08
    return shp


def add_picture_fit(slide, path, x, y, w, h):
    with Image.open(path) as im:
        iw, ih = im.size
    aspect = iw / ih
    if w / h > aspect:
        nh = h
        nw = h * aspect
    else:
        nw = w
        nh = w / aspect
    nx = x + (w - nw) / 2
    ny = y + (h - nh) / 2
    return slide.shapes.add_picture(str(path), Inches(nx), Inches(ny),
                                    Inches(nw), Inches(nh))


def add_table(slide, x, y, w, h, rows, col_widths=None, header=True,
              font_size=12, header_size=12, first_col_bold=False):
    table_shape = slide.shapes.add_table(len(rows), len(rows[0]), Inches(x), Inches(y),
                                         Inches(w), Inches(h))
    table = table_shape.table
    if col_widths:
        for i, cw in enumerate(col_widths):
            table.columns[i].width = Inches(cw)
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            cell = table.cell(r, c)
            cell.margin_left = cell.margin_right = Inches(0.05)
            cell.margin_top = cell.margin_bottom = Inches(0.02)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf = cell.text_frame
            tf.word_wrap = True
            p = tf.paragraphs[0]
            p.alignment = PP_ALIGN.CENTER if c > 0 else PP_ALIGN.LEFT
            r_obj = p.add_run()
            r_obj.text = str(value)
            is_head = header and r == 0
            set_run(r_obj, header_size if is_head else font_size,
                    is_head or (first_col_bold and c == 0),
                    WHITE if is_head else DARK)
            cell.fill.solid()
            if is_head:
                cell.fill.fore_color.rgb = NAVY
            else:
                cell.fill.fore_color.rgb = WHITE if r % 2 else LIGHT
    return table_shape


def add_code(slide, x, y, w, h, code, size=14):
    box = add_rect(slide, x, y, w, h, RGBColor(0xF4, 0xF6, 0xF8), GRAY, radius=False)
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = Inches(0.12)
    tf.margin_top = Inches(0.04)
    tf.margin_bottom = Inches(0.04)
    for i, line in enumerate(code.split("\n")):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = PP_ALIGN.LEFT
        r = p.add_run()
        r.text = line
        set_run(r, size, False, NAVY, MONO)
    return box


def add_notes(slide, text):
    slide.notes_slide.notes_text_frame.text = text


def build():
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    # ---------------- Slide 1: cover ----------------
    s = prs.slides.add_slide(blank)
    add_rect(s, 0, 0, 0.28, 7.5, NAVY, radius=False)
    add_text(s, 0.95, 1.15, 11.6, 0.4, "课程设计答辩", 18, True, CYAN)
    add_text(s, 0.95, 1.75, 11.8, 1.9,
             "基于 CPU-GPU 异构架构的\nQwen3 大语言模型推理性能分析与优化",
             36, True, NAVY, spacing=1.12)
    add_text(s, 0.95, 3.55, 11.6, 0.75,
             "Performance Analysis and Optimization of Qwen3 Large Language Model\n"
             "Inference on Heterogeneous CPU-GPU Architectures",
             17, False, GRAY, spacing=1.1)
    info = [
        ("课程名称", COURSE_NAME), ("学生姓名", STUDENT_NAME),
        ("学号", STUDENT_ID), ("完成日期", COMPLETION_DATE),
    ]
    for i, (k, v) in enumerate(info):
        col, row = i % 2, i // 2
        x = 0.95 + col * 5.9
        y = 4.75 + row * 0.55
        add_text(s, x, y, 1.4, 0.35, k, 14, True, GRAY)
        add_text(s, x + 1.45, y, 3.9, 0.35, v, 14, False, DARK)
    add_footer(s, 1)
    add_notes(s, "各位老师好。我的课程项目题目是《基于CPU-GPU异构架构的Qwen3大语言模型推理性能分析与优化》。"
                 "本次汇报围绕四个研究问题，依次说明架构测量、量化权衡、源码修复和验证边界。")

    # ---------------- Slide 2: background ----------------
    s = prs.slides.add_slide(blank)
    add_title(s, "本地大语言模型推理的性能瓶颈", "研究背景与目标")
    cards = [
        ("CPU 异构核心", "6 个 P 核 + 4 个 E 核，16 逻辑线程；线程数不等于有效算力。"),
        ("GPU 显存与带宽", "RTX 4060 Laptop 约 8 GiB；层数、KV Cache 与上下文共同占用。"),
        ("CPU–GPU 数据传输", "PCIe 搬运 KV/激活；部分 offload 可能被传输与同步抵消。"),
        ("运行时调度", "批处理、ubatch 与线程池选择决定实际执行路径。"),
    ]
    for i, (head, body) in enumerate(cards):
        col, row = i % 2, i // 2
        x = 0.55 + col * 6.25
        y = 1.45 + row * 1.55
        add_rect(s, x, y, 5.95, 1.35, LIGHT, RGBColor(0xC9, 0xD6, 0xE3))
        add_text(s, x + 0.18, y + 0.12, 5.6, 0.35, head, 19, True, NAVY)
        add_text(s, x + 0.18, y + 0.52, 5.6, 0.72, body, 14, False, DARK)
    add_text(s, 0.55, 4.72, 6.0, 0.35, "三层研究框架", 15, True, CYAN)
    layers = [("架构性能分析", "RQ1", CYAN), ("配置层优化", "RQ2", NAVY), ("源码级优化", "RQ3–RQ4", ORANGE)]
    for i, (name, rq, color) in enumerate(layers):
        x = 0.55 + i * 4.18
        add_rect(s, x, 5.15, 3.3, 1.25, WHITE, color, line_w=1.6)
        add_text(s, x, 5.30, 3.3, 0.45, name, 19, True, color, PP_ALIGN.CENTER)
        add_text(s, x, 5.80, 3.3, 0.35, rq, 13, False, GRAY, PP_ALIGN.CENTER)
        if i < 2:
            add_text(s, x + 3.33, 5.55, 0.8, 0.5, "→", 24, True, GRAY, PP_ALIGN.CENTER)
    add_notes(s, "本地推理的瓶颈不是单一的CPU或GPU速度，而是四类约束叠加。"
                 "本文把工作分为架构测量、配置评估和源码修复三层，后两层分别回答不同的研究问题。")

    # ---------------- Slide 3: platform ----------------
    s = prs.slides.add_slide(blank)
    add_title(s, "实验平台与研究框架", "实验平台")
    rows = [
        ["组件", "配置"],
        ["CPU", "Intel i7-13620H，6P+4E / 16 线程；15.65 GiB"],
        ["GPU", "RTX 4060 Laptop，8188 MiB，CC 8.9"],
        ["系统", "Windows 11 10.0.26300；驱动 610.91"],
        ["软件", "CUDA 13.2；MSVC 19.51；CMake 4.3.3"],
        ["架构基线源码", "9a278b02b（b12855）"],
        ["候选修复源码", "8326f614d（候选判据）"],
        ["最终补丁源码", "51b2562cd（基线）→ 8f85082d2（最终）"],
        ["模型", "Qwen3-0.6B / 1.7B，GGUF Q4_K_M"],
    ]
    add_table(s, 0.55, 1.42, 5.55, 4.05, rows, [1.15, 4.4], font_size=10.2, header_size=11,
              first_col_bold=True)
    add_picture_fit(s, FIG / "DFig01_cpu_gpu_architecture.png", 6.25, 1.35, 6.55, 4.05)
    add_rect(s, 0.55, 5.62, 12.25, 1.18, LIGHT)
    add_text(s, 0.75, 5.70, 11.9, 0.3, "请求路径与三个实验干预点", 14, True, CYAN)
    add_text(s, 0.75, 6.02, 11.9, 0.7,
             "用户请求 → llama-server → Tokenizer / Batch / ubatch → 计算图与线程池 → CPU / CUDA → KV Cache / Sampling → 结果\n"
             "干预点：① 后端与 offload   ② 权重与 KV 量化   ③ ubatch 线程池选择",
             11.5, False, DARK, spacing=1.08)
    add_notes(s, "实验在单台笔记本上完成，CPU 6P+4E、GPU 8 GiB。"
                 "源码版本按研究模块区分：早期架构基线使用 9a278b02b（b12855），候选修复实验使用课程分支 8326f614d，"
                 "最终补丁以 51b2562cd 为基线并应用 8f85082d2；不同实验模块并非全部使用同一 Commit。"
                 "请求路径上有三个可干预点：后端与 offload、两类量化、以及本次重点研究的线程池选择。")

    # ---------------- Slide 4: prefill decode ----------------
    s = prs.slides.add_slide(blank)
    add_title(s, "Prefill 与 Decode 具有不同性能特征", "性能模型")
    rows = [
        ["Prefill", "Decode"],
        ["多输入 Token 并行处理", "自回归逐 Token 生成"],
        ["权重复用率高", "每步读取大量权重与 KV"],
        ["算术强度较高", "算术强度较低"],
        ["更容易发挥 GPU 并行能力", "常受有效带宽与运行时开销约束"],
    ]
    add_table(s, 0.55, 1.45, 5.85, 2.85, rows, [2.92, 2.93], font_size=14, header_size=15)
    add_text(s, 0.55, 4.45, 5.9, 0.35, "Roofline 基本关系", 16, True, CYAN)
    add_rect(s, 0.55, 4.85, 5.9, 0.78, WHITE, NAVY, line_w=1.2)
    add_text(s, 0.55, 4.97, 5.9, 0.5,
             "可达性能 = min(峰值算力, 带宽 × 算术强度)", 17, True, NAVY, PP_ALIGN.CENTER)
    add_bullets(s, 0.55, 5.80, 5.9, 1.0,
                ["两个阶段不能共用同一性能解释。", "微基准用于解释数量级与趋势，不是严格因果证明。"],
                size=14, color=GRAY, space=2)
    add_picture_fit(s, FIG / "DFig02_prefill_decode.png", 6.65, 1.40, 6.15, 5.35)
    add_notes(s, "Prefill一次处理整个输入，算术强度高，GPU更容易饱和；Decode每步只生成一个Token，却要读取全部权重和KV。"
                 "所以后面的分析始终把Prefill和Decode分开报告，带宽微基准只用于解释趋势，不声称完成硬件计数器级归因。")

    # ---------------- Slide 5: architecture results ----------------
    s = prs.slides.add_slide(blank)
    add_title(s, "全量 Offload 提升吞吐，CPU 线程存在上限", "RQ1 架构性能")
    kpis = [("Prefill ≈ 60×", "1.7B：134.2 → 8058.4 t/s", CYAN),
            ("Decode ≈ 8.3×", "1.7B：18.3 → 150.9 t/s", NAVY),
            ("峰值线程 8", "Decode 19.60 t/s，16 线程回落 15.02", ORANGE)]
    for i, (big, small, color) in enumerate(kpis):
        x = 0.55 + i * 4.12
        add_rect(s, x, 1.42, 3.85, 0.95, LIGHT)
        add_text(s, x + 0.12, 1.48, 3.7, 0.4, big, 19, True, color)
        add_text(s, x + 0.12, 1.90, 3.7, 0.35, small, 11, False, GRAY)
    add_picture_fit(s, FIG / "DFig03_cpu_cuda_throughput.png", 0.45, 2.55, 6.35, 4.25)
    add_picture_fit(s, FIG / "DFig04_cpu_thread_scaling.png", 6.85, 2.55, 6.0, 4.25)
    add_text(s, 0.55, 6.85, 12.2, 0.25,
             "注：架构基线非配对测量，n=5；1.7B Q4_K_M，pp512 / tg128；不同后端不是同一算子路径。",
             10, False, GRAY)
    add_notes(s, "全量offload时，1.7B的Prefill约为CPU的60倍，Decode约8.3倍。但CPU线程扩展存在峰值，Decode在8线程后回落。"
                 "这些是架构基线的非配对测量，只用于说明趋势，不作为显著性结论。")

    # ---------------- Slide 6: weight quantization ----------------
    s = prs.slides.add_slide(blank)
    add_title(s, "权重量化需要在体积、吞吐与质量之间权衡", "RQ2 配置优化")
    add_picture_fit(s, FIG / "DFig06_weight_quantization.png", 0.40, 1.40, 8.25, 4.95)
    add_rect(s, 8.85, 1.45, 4.0, 4.85, LIGHT)
    add_text(s, 9.02, 1.58, 3.7, 0.35, "关键数字", 16, True, ORANGE)
    items = [
        "Q4_K_M 文件 1223 MiB，较 F16 −68.5%",
        "CPU Decode 8.13 → 21.60 t/s（2.66×）",
        "CUDA Decode 49.45 → 120.65 t/s",
        "PPL 14.81 → 16.49（+11.35%）",
        "Q3_K_M +30.6%；Q2_K +725%",
        "泛化比值：Q5_K_M 0.953 / Q3_K_M 0.926（<1）",
    ]
    add_bullets(s, 9.02, 1.98, 3.65, 3.0, items, size=11.8, space=7)
    add_text(s, 9.02, 5.10, 3.65, 0.55,
             "泛化比值 = 候选优化版/基线吞吐；1.7B CPU np4，n=5。不是相对 F16 的量化性能。",
             10.5, False, RED, spacing=1.05)
    add_text(s, 9.02, 5.70, 3.65, 0.55,
             "Q4_K_M 是本文条件下的折中，不是所有任务的最优解。",
             11.5, True, RED)
    add_text(s, 0.55, 6.55, 12.2, 0.4,
             "结论：更低比特通常减小体积，但吞吐非单调；质量代价必须与体积、吞吐一起报告。",
             13, True, NAVY)
    add_notes(s, "七档量化中，Q4_K_M把文件从3881 MiB降到1223 MiB，CPU Decode约2.66倍，但PPL上升11.35%。"
                 "Q3和Q2的质量代价明显。最后一条 0.953/0.926 不是量化相对 F16 的性能，而是泛化配对实验中的优化版/基线吞吐比值："
                 "Qwen3-1.7B、CPU np4、n=5，低于 1 表示候选补丁在该量化档位下反而更慢。量化使用的是llama.cpp现有格式，属于配置评估，不是自主算法创新。")

    # ---------------- Slide 7: KV cache ----------------
    s = prs.slides.add_slide(blank)
    add_title(s, "KV Cache 量化降低容量，但不保证吞吐提升", "RQ2 配置优化")
    add_picture_fit(s, FIG / "DFig08_kv_capacity_quality.png", 0.40, 1.40, 8.25, 4.95)
    rows = [
        ["KV 组合", "容量", "PPL", "CPU Dec"],
        ["F16/F16", "448 MiB", "15.30", "8.58"],
        ["Q8/Q8", "238 MiB", "15.30", "10.01"],
        ["Q8/Q4", "182 MiB", "15.27", "10.20"],
        ["Q4/Q4", "126 MiB", "20.03", "9.29"],
    ]
    add_table(s, 8.90, 1.48, 3.95, 2.15, rows, [0.85, 1.0, 0.95, 1.15],
              font_size=9.5, header_size=9.5)
    add_bullets(s, 8.90, 3.80, 3.95, 2.45,
                ["CPU Decode，c4096，1.7B Q4_K_M，n=3。",
                 "Q8/Q4 较 F16 约 +18.9%；CUDA 方差大，未作对比。",
                 "Q8/Q8 质量基本中性。",
                 "Q4/Q4 PPL +30.9%，不能声称无损。",
                 "容量下降不等于吞吐同比提升。"],
                size=10.8, space=5)
    add_text(s, 0.55, 6.55, 12.2, 0.4,
             "结论：KV 量化首先是容量工具；吞吐与质量需按后端、上下文和任务逐项验证。",
             13, True, NAVY)
    add_notes(s, "KV量化的主要收益是容量。Q8/Q4在c4096下降约59%，Q4/Q4下降约72%，但Q4/Q4的PPL上升30.9%。"
                 "这里补一组真实 CPU Decode 吞吐：1.7B Q4_K_M，c4096，n=3，F16 8.58、Q8/Q8 10.01、Q8/Q4 10.20、Q4/Q4 9.29 t/s；"
                 "Q8/Q4 较 F16 约 +18.9%。CUDA 在同组条件下 CV 较高（约 0.29–0.59），不作为吞吐结论。容量下降不能直接推出吞吐同比提升。")

    # ---------------- Slide 8: source problem ----------------
    s = prs.slides.add_slide(blank)
    add_title(s, "多序列纯 Decode 可能被错误分配到 Batch 线程池", "RQ3 源码问题")
    add_text(s, 0.55, 1.42, 5.9, 0.3, "原始判据（llama-context.cpp）", 14, True, CYAN)
    add_code(s, 0.55, 1.75, 5.85, 0.85, "graph_compute(..., ubatch.n_tokens > 1);", 15)
    add_rect(s, 0.55, 2.80, 5.85, 2.55, LIGHT, ORANGE, line_w=1.2)
    add_text(s, 0.72, 2.92, 5.5, 2.3,
             "4 个序列，各 1 个 Token\n\n"
             "Sequence 0 → Token A\nSequence 1 → Token B\n"
             "Sequence 2 → Token C\nSequence 3 → Token D\n\n"
             "n_tokens = 4，n_seqs_unq = 4\n原始判据 4 > 1 → Batch 池",
             14, False, DARK, spacing=1.08)
    add_picture_fit(s, FIG / "DFig09_threadpool_problem.png", 6.65, 1.38, 6.15, 4.45)
    add_text(s, 0.55, 5.48, 12.2, 1.05,
             "问题：Token 行数大于 1 并不表示某个序列正在处理多个 Token。\n"
             "影响：当 Decode 与 Batch 线程池配置存在差异时，错误的线程池选择可能产生更明显的性能影响；"
             "是否转化为可测差异还取决于并发、负载与后端。",
             13.5, False, DARK, spacing=1.12)
    add_text(s, 0.55, 6.66, 12.2, 0.35,
             "语义缺陷、线程池配置差异、实测性能影响与硬件级机制是四个层次；硬件级机制尚未由计数器证明。",
             11.2, False, RED)
    add_notes(s, "原始代码用ubatch的Token数量是否大于1来选择线程池。四个序列各生成一个Token时，n_tokens等于4，于是被判为Batch。"
                 "但语义上每个序列只有一个Token，应该走Decode池。这个误判不一定导致错误输出；当Decode与Batch线程池配置存在差异时，"
                 "错误的线程池选择可能产生更明显的性能影响，但实际幅度取决于并发、负载和后端。语义问题、配置差异、实测性能与硬件机制不能混为一谈。")

    # ---------------- Slide 9: source fix ----------------
    s = prs.slides.add_slide(blank)
    add_title(s, "从 Token 行计数修正为 Token–Sequence 关联计数", "RQ3 自主源码修复")
    add_text(s, 0.55, 1.36, 7.3, 0.3, "三个版本（按时间顺序）", 14, True, CYAN)
    add_code(s, 0.55, 1.72, 7.30, 0.72, "// 原始上游\nn_tokens > 1", 15)
    add_code(s, 0.55, 2.54, 7.30, 0.72, "// 候选修复\nn_tokens > n_seqs_unq", 15)
    add_code(s, 0.55, 3.36, 7.30, 0.72, "// 最终语义补丁\nn_seq_tokens_total > n_seqs_unq", 15)
    add_text(s, 0.55, 4.18, 7.3, 0.3,
             "关键：n_seq_tokens_total = Σ n_seq_id[i]", 14, True, NAVY)
    add_rect(s, 0.55, 4.58, 7.30, 1.55, RGBColor(0xFD, 0xF3, 0xEC), ORANGE, line_w=1.1)
    add_text(s, 0.72, 4.68, 7.0, 0.3, "共享 Token 反例", 14, True, ORANGE)
    add_text(s, 0.72, 5.00, 6.95, 1.05,
             "row A → 序列 {0,1}；row B → 序列 {0}\n"
             "n_tokens = 2    n_seqs_unq = 2    n_seq_tokens_total = 3\n"
             "原始 2>1 → Batch；候选 2>2 → Decode（假阴性）；最终 3>2 → Batch",
             13, False, DARK, spacing=1.12)
    add_text(s, 0.55, 6.35, 7.3, 0.62,
             "候选修复在普通多序列 Decode 上有效，但共享行仍会漏判；最终补丁用关联总数覆盖该边界。",
             12.5, False, DARK, spacing=1.08)
    add_text(s, 0.55, 6.98, 7.3, 0.25,
             "修正只改变线程池选择，不主动修改算子数学定义。", 11.5, True, NAVY)

    add_rect(s, 8.20, 1.42, 4.55, 1.62, LIGHT, CYAN, line_w=1.1)
    add_text(s, 8.36, 1.54, 4.2, 0.3, "补丁规模", 14, True, CYAN)
    add_text(s, 8.36, 1.86, 4.2, 1.05,
             "8f85082d2（父 51b2562cd）\n5 files changed\n+136 / −6",
             12.5, False, DARK, spacing=1.12)
    add_rect(s, 8.20, 3.22, 4.55, 2.15, WHITE, ORANGE, line_w=1.1)
    add_text(s, 8.36, 3.34, 4.2, 0.3, "为什么候选修复不够", 14, True, ORANGE)
    add_text(s, 8.36, 3.66, 4.2, 1.6,
             "候选版只比较 Token 行数与唯一序列数；\n共享行使两者相等，仍会漏判。\n\n"
             "最终版统计 Token–Sequence\n关联总数，覆盖共享行边界。",
             12, False, DARK, spacing=1.12)
    add_text(s, 8.36, 5.55, 4.2, 0.75,
             "原生测试覆盖单序列多 Token、多序列单 Token、共享行与 Prefill/Decode 余量。",
             11, False, GRAY, spacing=1.08)
    add_notes(s, "候选修复把判据改成Token行数大于唯一序列数，解决了普通多序列Decode。但进一步检查源码发现，多个序列可以共享同一Token行。"
                 "共享行{0,1}加{0}时，n_tokens和n_seqs_unq都等于2，候选修复仍会漏判；最终补丁改为统计Token-Sequence关联总数，3大于2，正确选择Batch池。"
                 "最终补丁修改5个文件，新增136行、删除6行。完整调用路径在备用页B5。")

    # ---------------- Slide 10: Paired experiment ----------------
    s = prs.slides.add_slide(blank)
    add_title(s, "候选修复版在特定 CPU 多并发场景取得可测收益", "RQ4 正式性能实验")
    add_picture_fit(s, FIG / "DFig11_p5_paired_experiment.png", 0.40, 1.40, 8.45, 5.10)
    rows = [
        ["指标", "结果"],
        ["基线 / 候选中位数", "23.09 / 23.93 t/s"],
        ["配对吞吐比值", "1.0417"],
        ["95% CI", "[1.0118, 1.0741]"],
        ["正向配对", "10 / 10"],
        ["Wilcoxon p", "0.001953"],
        ["TPOT / E2E", "−7.2% / −4.0%"],
    ]
    add_table(s, 9.05, 1.48, 3.80, 2.75, rows, [1.55, 2.25],
              font_size=10.5, header_size=11)
    add_text(s, 9.05, 4.45, 3.80, 1.9,
             "收益是配对比值中位数相对 1 的变化，\n不是两个独立中位数直接相除。\n\n"
             "结果属于候选修复版本（8326f614d），\n不属于最终语义补丁（8f85082d2）。",
             11.5, False, RED, spacing=1.08)
    add_text(s, 0.55, 6.60, 12.2, 0.38,
             "条件：Qwen3-1.7B Q4_K_M，CPU，l512，np4，-t 8 -tb 16，F16 KV；n=10。",
             11.5, False, GRAY)
    add_notes(s, "候选修复版本在CPU、512输入、4并发的主条件下，10对配对的中位比值是1.0417，95%置信区间[1.0118, 1.0741]，10对全部为正，Wilcoxon p约0.002。"
                 "TPOT下降7.2%，E2E下降4.0%。必须强调，这是候选修复版的收益，不是最终语义补丁的收益。")

    # ---------------- Slide 11: Final patch verification ----------------
    s = prs.slides.add_slide(blank)
    add_title(s, "最终补丁通过语义测试，但性能收益仍需进一步验证", "RQ4 正确性与复现")
    add_picture_fit(s, FIG / "DFig12_p5_p6_ci_comparison.png", 0.40, 1.45, 7.75, 4.95)
    add_rect(s, 8.35, 1.45, 4.45, 2.15, LIGHT, CYAN, line_w=1.2)
    add_text(s, 8.52, 1.56, 4.1, 0.3, "正确性证据", 14, True, CYAN)
    add_text(s, 8.52, 1.88, 4.1, 1.55,
             "原生单元测试：63 用例 / 456 断言 / 0 失败\n"
             "其中谓词相关新增断言 42 条\n"
             "补丁不主动修改算子数学定义\n"
             "已测条件下数值一致性检查通过",
             11.5, False, DARK, spacing=1.15)
    add_rect(s, 8.35, 3.78, 4.45, 2.65, RGBColor(0xFD, 0xF3, 0xEC), ORANGE, line_w=1.2)
    add_text(s, 8.52, 3.90, 4.1, 0.3, "性能边界", 14, True, ORANGE)
    add_text(s, 8.52, 4.22, 4.1, 2.05,
             "PM1 比值 1.0120，95% CI [0.9763, 1.0435]，n=3\n"
             "CI 跨 1，未确认候选修复同量级收益\n"
             "PM2/PM3 为单配对，无 CI\n"
             "候选修复与最终补丁基线/工件不同，不合并统计\n"
             "CUDA 结果中性",
             11.5, False, DARK, spacing=1.1)
    add_text(s, 0.55, 6.62, 12.2, 0.38,
             "源码语义正确性 ≠ 最终补丁性能收益；“不显著”也不等于“已证明没有效果”。",
             12.5, True, NAVY)
    add_notes(s, "最终补丁通过了63个原生测试、456个断言、0失败，说明语义修复正确。补丁不主动修改算子数学定义或量化算法，"
                 "在已测提示、采样参数和后端下数值一致性检查通过；这不等于所有输入逐位相同。"
                 "在独立复现中，PM1只有3对，比值1.012，置信区间[0.976,1.043]跨越1，没有确认候选版的4.2%收益。"
                 "两次实验的基线和GGUF工件都不同，不能合并统计。所以这里明确区分语义正确性和性能收益。")

    # ---------------- Slide 12: summary ----------------
    s = prs.slides.add_slide(blank)
    add_title(s, "完成从架构分析到自主源码修复的研究闭环", "总结与展望")
    contrib = [
        ("01 架构分析", "建立 Qwen3 在单机 CPU-GPU 平台上的 Prefill/Decode、线程、offload 与上下文性能画像。", CYAN),
        ("02 配置评估", "系统评估七档权重量化与四组 KV Cache 在体积、吞吐和质量之间的权衡。", NAVY),
        ("03 源码修复", "发现并修复 ubatch 线程池选择的多序列与共享 Token 语义问题，完成补丁、测试与独立复现。", ORANGE),
    ]
    for i, (head, body, color) in enumerate(contrib):
        x = 0.55 + i * 4.12
        add_rect(s, x, 1.42, 3.85, 2.15, WHITE, color, line_w=1.4)
        add_text(s, x + 0.15, 1.54, 3.55, 0.35, head, 17, True, color)
        add_text(s, x + 0.15, 1.98, 3.55, 1.45, body, 12, False, DARK)
    add_rect(s, 0.55, 3.85, 5.95, 2.65, RGBColor(0xFD, 0xF3, 0xEC), ORANGE, line_w=1.0)
    add_text(s, 0.72, 3.96, 5.6, 0.3, "局限", 15, True, ORANGE)
    add_bullets(s, 0.72, 4.28, 5.6, 2.1,
                ["单台笔记本、单一 CPU/GPU 平台。",
                 "最终补丁可统计复现仅 3 对（PM1），且 GGUF 工件不同。",
                 "上游合并未完成；线程调度机制仍缺硬件计数器证据。",
                 "RSS 每轮约 +280 MB 的增长未定位。"],
                size=11.5, space=5)
    add_rect(s, 6.75, 3.85, 6.05, 2.65, LIGHT, CYAN, line_w=1.0)
    add_text(s, 6.92, 3.96, 5.7, 0.3, "未来工作", 15, True, CYAN)
    add_bullets(s, 6.92, 4.28, 5.7, 2.1,
                ["扩展 CPU/GPU 平台、模型规模与配对样本。",
                 "在相同 GGUF 工件上复现最终补丁。",
                 "深入分析线程调度与内存行为。",
                 "完成上游 Rebase 与 Issue/PR 评审推进。"],
                size=11.5, space=5)
    add_text(s, 0.55, 6.48, 12.2, 0.55,
             "结论：候选修复版在特定 CPU 多并发条件下取得可测吞吐收益；最终语义补丁完善了线程池选择语义并通过测试，"
             "但其性能收益及具体调度机制仍需进一步验证。",
             11.5, True, NAVY, spacing=1.05)
    add_footer(s, 12)
    add_notes(s, "最后总结三点贡献：架构分析、配置评估和源码修复。结论要收窄：候选修复版在特定 CPU 多并发条件下取得可测吞吐收益；"
                 "最终语义补丁完善了线程池选择语义并通过测试，但其性能收益及具体调度机制仍需进一步验证。"
                 "局限也要讲清楚：单平台、最终补丁复现样本少且工件不同、上游未合并、RSS增长未定位。本文支持的是一条带条件的工程结论，而不是普遍加速。谢谢各位老师。")

    # ---------------- Backup B1 ----------------
    s = prs.slides.add_slide(blank)
    add_title(s, "B1 完整实验环境与软件版本", "备用页")
    rows = [
        ["项目", "配置"],
        ["CPU", "Intel i7-13620H，10 核（6P+4E），16 线程，24 MB，4.90 GHz"],
        ["内存 / 磁盘", "15.65 GiB 可见；本地 NVMe SSD"],
        ["GPU", "NVIDIA RTX 4060 Laptop，8188 MiB，CC 8.9，3072 CUDA 核心"],
        ["系统 / 驱动", "Windows 11 10.0.26300；NVIDIA 610.91；CUDA 13.2"],
        ["编译", "MSVC 19.51，CMake 4.3.3，Release"],
        ["模型", "Qwen3-0.6B / 1.7B，Q4_K_M；预构建与自量化两条工件链"],
        ["Python", "3.11.7；markdown、Playwright、PyMuPDF、python-pptx"],
        ["架构基线源码", "llama.cpp 9a278b02b（b12855）"],
        ["候选修复源码", "llama.cpp 8326f614d（候选判据）"],
        ["最终补丁源码", "51b2562cd（基线）→ 8f85082d2（最终补丁）"],
    ]
    add_table(s, 0.65, 1.42, 12.0, 4.95, rows, [1.8, 10.2], font_size=10.5, header_size=12,
              first_col_bold=True)
    add_text(s, 0.65, 6.50, 12.0, 0.4,
             "不同实验模块使用对应源码 Commit；同一对比实验内基线与优化版保持相同编译选项、模型文件与请求脚本。",
             10.5, False, GRAY)
    add_footer(s, "B1", backup=True)
    add_notes(s, "备用页：完整实验环境与软件版本。注意各实验模块对应不同源码 Commit：早期架构基线为 9a278b02b，候选修复为 8326f614d，"
                 "最终补丁以 51b2562cd 为基线并应用 8f85082d2。若追问构建选项、驱动版本或模型来源，可按此页逐项回答。")

    # ---------------- Backup B2 ----------------
    s = prs.slides.add_slide(blank)
    add_title(s, "B2 CPU 线程、P/E 核与带宽", "备用页")
    add_picture_fit(s, FIG / "DFig04_cpu_thread_scaling.png", 0.30, 1.35, 5.2, 3.70)
    add_picture_fit(s, REPORT_FIG / "Fig03_core_type_comparison.png", 5.55, 1.35, 3.65, 3.70)
    add_picture_fit(s, REPORT_FIG / "Fig06_memory_pcie_bandwidth.png", 9.25, 1.35, 3.85, 3.70)
    add_bullets(s, 0.60, 5.15, 12.1, 1.65,
                ["1.7B Decode 在 8 线程达到 19.60 t/s，16 线程降至 15.02；Prefill 的峰值位置不同。",
                 "P 核与 E 核微架构不同；“16 逻辑线程”不等于 16 个等效计算核心。",
                 "内存与 PCIe 微基准只用于解释数量级，不能替代硬件性能计数器。"],
                size=13.5, space=6)
    add_footer(s, "B2", backup=True)
    add_notes(s, "备用页：CPU 线程扩展、P/E 核差异与内存带宽。若追问线程峰值或带宽数字，先说明这是非配对微基准。")

    # ---------------- Backup B3 ----------------
    s = prs.slides.add_slide(blank)
    add_title(s, "B3 完整权重量化结果", "备用页")
    add_picture_fit(s, FIG / "DFig06_weight_quantization.png", 0.30, 1.35, 6.55, 4.0)
    add_picture_fit(s, FIG / "DFig07_weight_quality_tradeoff.png", 6.95, 1.35, 6.1, 4.0)
    rows = [
        ["档位", "体积 MiB", "CPU Dec", "CUDA Dec", "PPL", "ΔPPL"],
        ["F16", "3881", "8.13", "49.45", "14.81", "—"],
        ["Q8_0", "2065", "16.70", "92.90", "14.80", "−0.05%"],
        ["Q6_K", "1596", "18.68", "108.64", "14.79", "−0.11%"],
        ["Q5_K_M", "1404", "20.13", "110.38", "14.92", "+0.73%"],
        ["Q4_K_M", "1223", "21.60", "120.65", "16.49", "+11.35%"],
        ["Q3_K_M", "1024", "27.86", "107.92", "19.34", "+30.60%"],
        ["Q2_K", "839", "33.15", "126.72", "122.23", "+725.49%"],
    ]
    add_table(s, 0.55, 5.50, 12.2, 1.55, rows,
              [1.1, 1.5, 1.6, 1.7, 1.5, 1.6], font_size=8.5, header_size=8.5)
    add_footer(s, "B3", backup=True)
    add_notes(s, "备用页：完整七档权重量化数据。Q4_K_M 是折中，Q2_K 质量严重退化；表中数值与原始量化汇总 CSV 一致。")

    # ---------------- Backup B4 ----------------
    s = prs.slides.add_slide(blank)
    add_title(s, "B4 完整 KV Cache 结果", "备用页")
    add_picture_fit(s, FIG / "DFig08_kv_capacity_quality.png", 0.30, 1.35, 7.7, 4.4)
    rows = [
        ["组合", "c2048", "c4096"],
        ["F16/F16", "16.0005", "15.2961"],
        ["Q8/Q8", "16.0125", "15.3004"],
        ["Q8/Q4", "15.9764", "15.2678"],
        ["Q4/Q4", "20.8381", "20.0289"],
    ]
    add_table(s, 8.30, 1.55, 4.5, 2.1, rows, [1.5, 1.5, 1.5], font_size=10.5, header_size=11)
    add_bullets(s, 8.30, 3.95, 4.5, 2.2,
                ["c4096 容量：F16 448 / Q8/Q4 182 / Q4/Q4 126 MiB",
                 "Q8 基本中性，Q4 明显退化。",
                 "PPL 为单次运行，无置信区间。"],
                size=11.5, space=6)
    add_footer(s, "B4", backup=True)
    add_notes(s, "备用页：完整 KV Cache 容量与 PPL 数据。若追问 Q8/Q4 或 Q4/Q4，强调 PPL 为单次测量、无置信区间。")

    # ---------------- Backup B5 ----------------
    s = prs.slides.add_slide(blank)
    add_title(s, "B5 最终补丁调用路径与修改范围", "备用页")
    add_picture_fit(s, REPORT_FIG / "Mech05_p6_call_path.png", 0.30, 1.35, 7.6, 4.2)
    rows = [
        ["文件", "修改"],
        ["src/llama-batch.h", "新增字段与谓词"],
        ["src/llama-batch.cpp", "三条构造路径累加"],
        ["src/llama-context.cpp", "调用点替换谓词"],
        ["src/llama-kv-cache-dsv4.cpp", "DSV4 兼容接入"],
        ["tests/test-batch-alloc.cpp", "新增谓词测试"],
    ]
    add_table(s, 8.10, 1.55, 4.7, 2.45, rows, [2.5, 2.2], font_size=11, header_size=11.5)
    add_text(s, 8.10, 4.20, 4.7, 1.9,
             "8f85082d2（父 51b2562cd）\n5 files changed, +136 / −6\n"
             "新增字段为 uint32_t，构造时线性累加，复杂度 O(n_tokens)。",
             12, False, DARK, spacing=1.15)
    add_footer(s, "B5", backup=True)
    add_notes(s, "备用页：最终补丁的真实调用路径与五文件补丁范围。若追问字段如何累加，指向 llama-batch.cpp 的 ubatch_add 路径。")

    # ---------------- Backup B6 ----------------
    s = prs.slides.add_slide(blank)
    add_title(s, "B6 候选修复完整条件、消融与负向结果", "备用页")
    add_picture_fit(s, REPORT_FIG / "Fig17_p5_ablation.png", 0.30, 1.35, 6.2, 4.0)
    add_picture_fit(s, REPORT_FIG / "Fig18_p5_generalization_negative.png", 6.65, 1.35, 6.3, 4.0)
    add_bullets(s, 0.55, 5.50, 12.2, 1.3,
                ["12 个主条件：仅 CPU l512 np4 达到统计显著；np1 中性，np2 未达显著。",
                 "消融显示 tb16 配置本身约 +4.8%；H2 在 5 对下未定论。",
                 "泛化实验（优化版/基线吞吐）：Q5_K_M 0.953、Q3_K_M 0.926、KV Q8/Q4 0.981；CUDA 中性。"],
                size=11.5, space=5)
    add_footer(s, "B6", backup=True)
    add_notes(s, "备用页：候选修复全部主条件、消融与负向结果。若追问 np1/np2 或 Q5/Q3，按图上比值与样本数回答，不合并。")

    # ---------------- Backup B7 ----------------
    s = prs.slides.add_slide(blank)
    add_title(s, "B7 最终补丁复现、测试与数值一致性", "备用页")
    add_picture_fit(s, REPORT_FIG / "Fig20_p6_reproduction.png", 0.30, 1.35, 7.3, 4.45)
    rows = [
        ["场景", "比值", "CI / 样本"],
        ["PM1 CPU np4", "1.0120", "[0.9763, 1.0435], n=3"],
        ["PM2 CPU np1", "0.9724", "单配对，无 CI"],
        ["PM3 CUDA np4", "1.0093", "单配对，无 CI"],
    ]
    add_table(s, 7.95, 1.55, 4.85, 1.75, rows, [1.7, 1.2, 1.95], font_size=10, header_size=10.5)
    add_bullets(s, 7.95, 3.55, 4.85, 2.6,
                ["原生测试 63 用例 / 456 断言 / 0 失败。",
                 "谓词相关新增断言 42 条。",
                 "补丁只改线程池选择，不主动修改算子数学定义。",
                 "已测条件下数值一致性检查通过。",
                 "PM1 的 CI 跨 1；PM2/PM3 不能构造 CI。",
                 "候选修复与最终补丁不合并统计。"],
                size=11.5, space=5)
    add_footer(s, "B7", backup=True)
    add_notes(s, "备用页：最终补丁独立复现、原生测试与数值一致性。若追问 PM2/PM3，明确各只有一对、不能构造 CI。")

    # ---------------- Backup B8 ----------------
    s = prs.slides.add_slide(blank)
    add_title(s, "B8 工件溯源、可复现性与上游状态", "备用页")
    rows = [
        ["工件链", "对应实验", "1.7B revision", "0.6B revision"],
        ["预构建 GGUF (Q4_K_M)", "基线/架构/复现", "6dbdb2e3…", "c9563381…"],
        ["官方源模型 → 自量化", "量化/配对验证", "980712f…", "d033240…"],
    ]
    add_table(s, 0.65, 1.50, 12.0, 1.35, rows, [4.0, 2.2, 2.9, 2.9],
              font_size=11.5, header_size=11.5)
    add_bullets(s, 0.65, 3.10, 5.9, 2.9,
                ["两条链属于不同仓库、不同工件族，revision 不同本身不是错误。",
                 "两次验证的模型生产者不同，不能视为同一工件的重复测量。",
                 "复现入口：python run.py check-env / test / audit / demo。"],
                size=12, space=6)
    add_rect(s, 6.85, 3.10, 5.95, 2.95, RGBColor(0xFD, 0xF3, 0xEC), ORANGE, line_w=1.0)
    add_text(s, 7.02, 3.22, 5.6, 0.3, "上游贡献状态", 14, True, ORANGE)
    add_text(s, 7.02, 3.55, 5.6, 2.35,
             "个人 Fork：已推送（8f85082d2 → Rebase aaa19def6）\n"
             "上游 Issue：ggml-org/llama.cpp#34648（open）\n"
             "上游 PR：ggml-org/llama.cpp#34649（open）\n"
             "上游合并：未完成（等待维护者审阅）\n"
             "合并加分：当前不可申报\n\n"
             "不得把 open PR 描述为已合并。",
             11.5, False, DARK, spacing=1.12)
    add_footer(s, "B8", backup=True)
    add_notes(s, "备用页：工件溯源和上游状态。已向 ggml-org/llama.cpp 提交 Issue #34648 与 PR #34649，目前处于 open 待审状态，尚未合并。")

    prs.save(OUT)
    print("saved", OUT, "slides", len(prs.slides))
    export_pdf_and_previews()


def export_pdf_and_previews():
    """Export defense_slides.pdf via PowerPoint COM (Windows) and render slide previews."""
    import os
    import subprocess
    from tempfile import TemporaryDirectory

    import pymupdf

    ps = """
$ErrorActionPreference = 'Stop'
$ppt = New-Object -ComObject PowerPoint.Application
try {
    $pres = $ppt.Presentations.Open($env:QWEN3_PPTX, $true, $false, $false)
    try {
        $pres.SaveAs($env:QWEN3_SLIDE_PDF, 32)
    } finally {
        $pres.Close()
    }
} finally {
    $ppt.Quit()
}
"""
    with TemporaryDirectory(dir=OUT_PDF.parent) as directory:
        staged = Path(directory) / OUT_PDF.name
        env = dict(os.environ, QWEN3_PPTX=str(OUT), QWEN3_SLIDE_PDF=str(staged))
        subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                       env=env, check=True, timeout=90)
        with pymupdf.open(staged) as doc:
            if not doc.page_count:
                raise RuntimeError("PowerPoint exported an empty PDF")
            PREVIEW.mkdir(parents=True, exist_ok=True)
            for i, page in enumerate(doc, 1):
                page.get_pixmap(dpi=150).save(PREVIEW / f"slide_{i:02d}.png")
            print("rendered previews", doc.page_count)
        staged.replace(OUT_PDF)
    print("exported", OUT_PDF)


if __name__ == "__main__":
    build()
