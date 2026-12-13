"""Convert defense markdown documents to DOCX with simple, readable styling."""

from __future__ import annotations

import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor, Cm

ROOT = Path(__file__).resolve().parents[2]
SLIDES = ROOT / "slides"


def set_font(run, size=10.5, bold=False, color=None, mono=False):
    run.font.name = "Consolas" if mono else "Microsoft YaHei"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    run.font.size = Pt(size)
    run.font.bold = bold
    if color:
        run.font.color.rgb = RGBColor(*color)


def add_inline(paragraph, text, size=10.5, color=None):
    parts = re.split(r"(\*\*[^*]+\*\*|`[^`]+`)", text)
    for part in parts:
        if not part:
            continue
        if part.startswith("**") and part.endswith("**"):
            r = paragraph.add_run(part[2:-2])
            set_font(r, size, True, color)
        elif part.startswith("`") and part.endswith("`"):
            r = paragraph.add_run(part[1:-1])
            set_font(r, size - 0.5, False, (0x12, 0x35, 0x5B), mono=True)
        else:
            r = paragraph.add_run(part)
            set_font(r, size, False, color)


def shading(cell, hex_color):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.makeelement(qn("w:shd"), {qn("w:val"): "clear",
                                          qn("w:color"): "auto",
                                          qn("w:fill"): hex_color})
    tc_pr.append(shd)


def add_table(doc, rows):
    cols = max(len(r) for r in rows)
    table = doc.add_table(rows=0, cols=cols)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for ri, row in enumerate(rows):
        cells = table.add_row().cells
        for ci in range(cols):
            text = row[ci] if ci < len(row) else ""
            cell = cells[ci]
            cell.text = ""
            p = cell.paragraphs[0]
            add_inline(p, text, 9)
            if ri == 0:
                for r in p.runs:
                    r.font.bold = True
                    r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
                shading(cell, "12355B")
    doc.add_paragraph()


def convert(md_path: Path, docx_path: Path, title: str):
    lines = md_path.read_text(encoding="utf-8").splitlines()
    doc = Document()
    sec = doc.sections[0]
    sec.top_margin = Cm(2.0)
    sec.bottom_margin = Cm(2.0)
    sec.left_margin = Cm(2.2)
    sec.right_margin = Cm(2.2)

    h = doc.add_heading(title, level=0)
    for r in h.runs:
        set_font(r, 18, True, (0x12, 0x35, 0x5B))
    h.alignment = WD_ALIGN_PARAGRAPH.CENTER

    table_buffer = []
    in_code = False

    def flush_table():
        nonlocal table_buffer
        if table_buffer:
            add_table(doc, table_buffer)
            table_buffer = []

    for raw in lines:
        line = raw.rstrip()
        if line.startswith("```"):
            in_code = not in_code
            if in_code:
                flush_table()
            continue
        if in_code:
            p = doc.add_paragraph()
            r = p.add_run(line)
            set_font(r, 9, False, (0x12, 0x35, 0x5B), mono=True)
            continue
        if line.strip().startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
                continue
            table_buffer.append(cells)
            continue
        flush_table()
        if not line.strip():
            continue
        if line.startswith("#"):
            level = len(line) - len(line.lstrip("#"))
            text = line[level:].strip()
            if level == 1:
                continue
            p = doc.add_heading(level=min(level, 3))
            add_inline(p, text, {2: 14, 3: 11.5}.get(level, 11))
            for r in p.runs:
                r.font.color.rgb = RGBColor(0x12, 0x35, 0x5B)
        elif line.startswith(">"):
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(0.5)
            add_inline(p, line.lstrip("> ").strip(), 10, (0x5B, 0x67, 0x70))
        elif re.match(r"^\s*[-*]\s+", line):
            p = doc.add_paragraph(style="List Bullet")
            add_inline(p, re.sub(r"^\s*[-*]\s+", "", line), 10.5)
        elif re.match(r"^\s*\d+\.\s+", line):
            p = doc.add_paragraph(style="List Number")
            add_inline(p, re.sub(r"^\s*\d+\.\s+", "", line), 10.5)
        elif line.strip() == "---":
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(2)
            p.paragraph_format.space_after = Pt(2)
        else:
            p = doc.add_paragraph()
            p.paragraph_format.space_after = Pt(3)
            p.paragraph_format.line_spacing = 1.15
            add_inline(p, line, 10.5)
    flush_table()

    # simple footer page number
    footer = sec.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = footer.add_run("P7 答辩材料  ·  ")
    set_font(r, 8, False, (0x8A, 0x94, 0x9E))
    fld = footer.add_run()
    set_font(fld, 8, False, (0x8A, 0x94, 0x9E))
    fld._r.append(fld._r.makeelement(qn("w:fldChar"), {qn("w:fldCharType"): "begin"}))
    instr = fld._r.makeelement(qn("w:instrText"), {qn("xml:space"): "preserve"})
    instr.text = " PAGE "
    fld._r.append(instr)
    fld._r.append(fld._r.makeelement(qn("w:fldChar"), {qn("w:fldCharType"): "end"}))

    doc.save(docx_path)
    print("saved", docx_path)


if __name__ == "__main__":
    convert(SLIDES / "P7_defense_script.md", SLIDES / "P7_defense_script.docx",
            "P7 答辩讲稿（10 分钟主讲版）")
    convert(SLIDES / "P7_defense_QA.md", SLIDES / "P7_defense_QA.docx",
            "P7 答辩问题与参考答案（70 问）")
