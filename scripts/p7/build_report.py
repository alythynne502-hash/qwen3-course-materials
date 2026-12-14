#!/usr/bin/env python3
"""Build report/report.pdf from report/report.md.

Pipeline: Markdown -> HTML -> Chromium print-to-PDF -> PyMuPDF merge.
The cover, table of contents and body are rendered as three independent PDFs
so that body page numbers start at 1 and the TOC can be generated from the
already-rendered body without a second layout pass.
"""

from __future__ import annotations

import json
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

import fitz  # PyMuPDF
import markdown
from playwright.sync_api import sync_playwright

from submission_config import (COMPLETION_DATE, COURSE_NAME, STUDENT_ID,
                               STUDENT_NAME, report_value)

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / "report"
SOURCE = REPORT / "report.md"
CSS = REPORT / "report.css"
OUT_PDF = REPORT / "report.pdf"
OUT_HTML = REPORT / "report.html"
BUILD = REPORT / ".build"
META = ROOT / "report" / "meta" / "report_build_meta.json"

FOOTER = """
<div style="width:100%;font-size:9pt;color:#333;text-align:center;
font-family:'Times New Roman',serif;margin-top:4mm;">
<span class="pageNumber"></span>
</div>
"""


def render_markdown(text: str) -> str:
    return markdown.markdown(
        text,
        extensions=["tables", "fenced_code", "sane_lists", "attr_list", "md_in_html"],
        output_format="html5",
    )


def split_source(src: str) -> tuple[str, str]:
    m = re.search(r'<div class="cover">.*?</div>\s*(?=<div class="frontmatter">)',
                  src, re.S)
    if not m:
        raise SystemExit("cover block not found")
    cover = m.group(0)
    rest = src[m.end():]

    t = re.search(r'<div class="toc-page">.*?</div>', rest, re.S)
    if not t:
        raise SystemExit("toc block not found")
    rest = rest[:t.start()] + rest[t.end():]

    rest = rest.replace('<div class="frontmatter">', "")
    rest = rest.replace('<div class="body">', "")
    rest = re.sub(r'^\s*</div>\s*$', "", rest, flags=re.M)
    return cover, rest.strip()


def headings(body_md: str) -> list[tuple[int, str]]:
    out = []
    for line in body_md.splitlines():
        m = re.match(r'^(#{1,2})\s+(.+?)\s*$', line)
        if not m:
            continue
        title = m.group(2)
        title = re.sub(r'\*\*(.+?)\*\*', r'\1', title)
        title = re.sub(r'`(.+?)`', r'\1', title)
        title = re.sub(r'\[(.+?)\]\(.+?\)', r'\1', title)
        out.append((len(m.group(1)), title.strip()))
    return out


def page_of(pdf: fitz.Document, title: str) -> int | None:
    norm = re.sub(r'\s+', '', title)
    for idx in range(pdf.page_count):
        lines = [re.sub(r'\s+', '', line)
                 for line in pdf[idx].get_text("text").splitlines()]
        if norm and norm in lines:
            return idx + 1
    for idx in range(pdf.page_count):
        text = re.sub(r'\s+', '', pdf[idx].get_text("text"))
        if norm and norm in text:
            return idx + 1
    for cut in (14, 10, 7):
        key = norm[:cut]
        if len(key) < 4:
            continue
        for idx in range(pdf.page_count):
            text = re.sub(r'\s+', '', pdf[idx].get_text("text"))
            if key in text:
                return idx + 1
    return None


def html_doc(title: str, body: str, extra_css: str = "",
             base: str | None = None) -> str:
    css = CSS.read_text(encoding="utf-8")
    if base is None:
        base = REPORT.as_uri() + "/"
    base_tag = f'<base href="{base}" />' if base else ""
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8" />
<title>{title}</title>
{base_tag}
<style>{css}{extra_css}</style></head>
<body>{body}</body></html>"""


def render_pdf(page, path: Path, *, footer: bool, margin: dict[str, str]) -> None:
    page.pdf(
        path=str(path),
        format="A4",
        print_background=True,
        margin=margin,
        display_header_footer=footer,
        header_template="<div></div>",
        footer_template=FOOTER if footer else "<div></div>",
    )


def build_toc_html(entries: list[tuple[int, str, int]]) -> str:
    lines = ['<div class="toc-page"><div class="toc-heading">目录</div>']
    for level, title, page_no in entries:
        cls = "lvl1" if level == 1 else "lvl2"
        page_txt = str(page_no) if page_no else "?"
        lines.append(
            f'<div class="toc-line {cls}"><span class="toc-text">{title}</span>'
            f'<span class="toc-dots"></span><span class="toc-page-no">{page_txt}</span></div>'
        )
    lines.append("</div>")
    return "\n".join(lines)


def apply_cover_fields(cover: str) -> str:
    fields = {
        "课程名称": COURSE_NAME,
        "学生姓名": STUDENT_NAME,
        "学　　号": STUDENT_ID,
        "完成日期": COMPLETION_DATE,
    }
    for label, value in fields.items():
        cover = re.sub(
            rf"(<tr><td>{label}</td><td>).*?(</td></tr>)",
            rf"\g<1>{report_value(value)}\g<2>",
            cover,
        )
    return cover


def main() -> None:
    if not SOURCE.exists():
        raise SystemExit("report/report.md not found")
    BUILD.mkdir(parents=True, exist_ok=True)
    src = SOURCE.read_text(encoding="utf-8")
    cover_md, body_md = split_source(src)
    cover_md = apply_cover_fields(cover_md)
    body_html = render_markdown(body_md)
    heads = headings(body_md)

    (BUILD / "body.html").write_text(
        html_doc("report-body", f'<div class="body-content">{body_html}</div>'),
        encoding="utf-8",
    )
    (BUILD / "cover.html").write_text(
        html_doc("report-cover", cover_md), encoding="utf-8"
    )

    margin = {"top": "25mm", "bottom": "22mm", "left": "22mm", "right": "22mm"}
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(
                channel="msedge", args=["--allow-file-access-from-files"]
            )
        except Exception:
            browser = p.chromium.launch(
                channel="chrome", args=["--allow-file-access-from-files"]
            )
        page = browser.new_page()

        page.goto((BUILD / "body.html").as_uri(), wait_until="load")
        page.wait_for_timeout(700)
        render_pdf(page, BUILD / "body.pdf", footer=True, margin=margin)

        body_doc = fitz.open(BUILD / "body.pdf")
        mapped = []
        missing = []
        for level, title in heads:
            no = page_of(body_doc, title)
            mapped.append((level, title, no or 0))
            if no is None:
                missing.append(title)
        body_pages = body_doc.page_count
        body_doc.close()

        toc_html = build_toc_html(mapped)
        (BUILD / "toc.html").write_text(
            html_doc("report-toc", toc_html), encoding="utf-8"
        )
        page.goto((BUILD / "toc.html").as_uri(), wait_until="load")
        page.wait_for_timeout(400)
        render_pdf(page, BUILD / "toc.pdf", footer=False, margin=margin)

        page.goto((BUILD / "cover.html").as_uri(), wait_until="load")
        page.wait_for_timeout(300)
        page.pdf(
            path=str(BUILD / "cover.pdf"),
            format="A4",
            print_background=True,
            margin={"top": "0", "bottom": "0", "left": "0", "right": "0"},
            display_header_footer=False,
        )
        browser.close()

    toc_doc = fitz.open(BUILD / "toc.pdf")
    toc_pages = toc_doc.page_count
    toc_doc.close()

    out = fitz.open()
    cover_doc = fitz.open(BUILD / "cover.pdf")
    out.insert_pdf(cover_doc)
    toc_doc = fitz.open(BUILD / "toc.pdf")
    out.insert_pdf(toc_doc)
    body_doc = fitz.open(BUILD / "body.pdf")
    out.insert_pdf(body_doc)

    bookmarks = [[1, "封面", 1], [1, "目录", 2]]
    for level, title, no in mapped:
        if not no:
            continue
        bookmarks.append([level, title, 1 + toc_pages + no])

    out.set_metadata(
        {
            "title": "基于CPU-GPU异构架构的Qwen3大语言模型推理性能分析与优化",
            "author": STUDENT_NAME if STUDENT_NAME != "【待填写】" else "________（姓名待填）",
            "subject": "Qwen3 inference performance on CPU-GPU heterogeneous architecture",
            "keywords": "Qwen3; CPU-GPU; quantization; KV cache; llama.cpp; thread pool",
            "creator": "scripts/p7/build_report.py (Markdown + Playwright + PyMuPDF)",
            "producer": "Chromium print-to-PDF; PyMuPDF merge",
        }
    )
    out.set_toc(bookmarks)
    out.save(OUT_PDF, garbage=3, deflate=True)
    total_pages = out.page_count
    out.close()
    for doc in (cover_doc, toc_doc, body_doc):
        doc.close()

    # Preview HTML (not paginated; useful for text review)
    preview = (
        cover_md
        + '<div style="page-break-after:always"></div>'
        + toc_html
        + '<div style="page-break-after:always"></div>'
        + f'<div class="body-content">{body_html}</div>'
    )
    OUT_HTML.write_text(html_doc("report-preview", preview, base=""),
                        encoding="utf-8")

    cn = len(re.findall(r"[\u4e00-\u9fff]", body_md))
    figures = len(re.findall(r"<figcaption>", body_md))
    tables = len(re.findall(r'class="tabcap"', body_md))
    meta = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "body_pages": body_pages,
        "toc_pages": toc_pages,
        "total_pages": total_pages,
        "body_chinese_chars": cn,
        "body_figure_captions": figures,
        "body_table_captions": tables,
        "headings": len(heads),
        "toc_missing_headings": missing,
        "pdf_bytes": OUT_PDF.stat().st_size,
    }
    META.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")
    shutil.rmtree(BUILD, ignore_errors=True)
    print(json.dumps(meta, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    sys.exit(main())
