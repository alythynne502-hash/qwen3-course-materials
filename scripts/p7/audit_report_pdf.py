#!/usr/bin/env python3
"""Programmatic layout audit for report/report.pdf.

Checks page geometry, embedded fonts, body footer numbering, TOC page numbers,
figure/table captions, image placement, and leftover Markdown artifacts.
Writes report/meta/pdf_layout_checks.csv and prints a summary. A non-zero exit
code means at least one check failed. Visual inspection is still required;
this script only covers what can be measured.
"""

from __future__ import annotations

import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[2]
PDF = ROOT / "report" / "report.pdf"
META = ROOT / "report" / "meta" / "report_build_meta.json"
OUT = ROOT / "report" / "meta" / "pdf_layout_checks.csv"

CHECKS: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str) -> None:
    CHECKS.append((name, "PASS" if ok else "FAIL", detail))


def main() -> int:
    doc = pymupdf.open(PDF)
    total = doc.page_count
    body_start = 3  # cover=1, toc=2-3, body starts on PDF page 4
    body_pages = total - body_start

    meta = json.loads(META.read_text(encoding="utf-8")) if META.exists() else {}
    expected_total = int(meta.get("total_pages", total))
    expected_body = int(meta.get("body_pages", body_pages))
    expected_headings = int(meta.get("headings", 87))

    check("pdf_pages", total == expected_total and 55 <= total <= 75,
          f"{total} pages (cover 1 + TOC 2 + body {body_pages})")
    sizes = {(round(p.rect.width, 1), round(p.rect.height, 1)) for p in doc}
    a4_ok = len(sizes) == 1 and abs(next(iter(sizes))[0] - 595.28) < 2 and abs(next(iter(sizes))[1] - 841.89) < 2
    check("a4_page_size", a4_ok, f"page sizes={sorted(sizes)} (A4 tolerance 2pt)")
    check("body_page_count", body_pages == expected_body and body_pages >= 50, f"body={body_pages}")

    fonts: Counter[str] = Counter()
    images = 0
    image_outside = []
    text_outside = []
    for idx, page in enumerate(doc):
        for f in page.get_fonts(full=True):
            fonts[f[3]] += 1
        for info in page.get_images(full=True):
            images += 1
            try:
                rects = page.get_image_rects(info[0])
            except Exception:
                rects = []
            for r in rects:
                if r.x0 < -1 or r.y0 < -1 or r.x1 > page.rect.width + 1 or r.y1 > page.rect.height + 1:
                    image_outside.append((idx + 1, tuple(round(v, 1) for v in r)))
        for block in page.get_text("blocks"):
            x0, y0, x1, y1 = block[:4]
            if x0 < -1 or y0 < -1 or x1 > page.rect.width + 1 or y1 > page.rect.height + 1:
                text_outside.append((idx + 1, tuple(round(v, 1) for v in block[:4])))

    check("embedded_fonts",
          any("SimSun" in f for f in fonts) and any("SimHei" in f for f in fonts)
          and any("Times" in f for f in fonts),
          f"fonts={dict(fonts)}")
    check("embedded_images", images == 27, f"{images} embedded image objects")
    check("images_inside_page", not image_outside,
          "all image rectangles inside page" if not image_outside else f"{image_outside[:3]}")
    check("text_inside_page", not text_outside,
          "all text blocks inside page" if not text_outside else f"{text_outside[:3]}")

    # Body footer numbering: expected 1..N.
    footer_bad = []
    for idx in range(body_start, total):
        expected = idx + 1 - body_start
        page = doc[idx]
        band = pymupdf.Rect(0, page.rect.height - 60, page.rect.width, page.rect.height)
        words = [w[4] for w in page.get_text("words") if pymupdf.Rect(w[:4]).intersects(band)]
        if str(expected) not in words:
            footer_bad.append((idx + 1, expected, words[-3:]))
    check("body_footer_numbers", not footer_bad,
          f"body pages 1..{body_pages} numbered" if not footer_bad else f"bad={footer_bad[:5]}")

    # TOC entries: title line followed by page number line.
    toc_items = []
    for idx in (1, 2):
        lines = [ln.strip() for ln in doc[idx].get_text("text").splitlines() if ln.strip()]
        i = 0
        while i < len(lines) - 1:
            if re.fullmatch(r"\d+", lines[i + 1]):
                toc_items.append((lines[i], int(lines[i + 1])))
                i += 2
            else:
                i += 1
    check("toc_entry_count", len(toc_items) == expected_headings,
          f"{len(toc_items)} TOC entries ({expected_headings} headings)")

    bookmarks = {title: page for level, title, page in doc.get_toc() if page > body_start}
    toc_mismatch = []
    toc_heading_missing = []
    for title, page_no in toc_items:
        if title == "目录":
            continue
        target = bookmarks.get(title)
        if target is None:
            cand = [k for k in bookmarks if re.sub(r"\s+", "", k) == re.sub(r"\s+", "", title)]
            target = bookmarks[cand[0]] if cand else None
        if target is None:
            toc_heading_missing.append(title)
            continue
        if target != page_no + body_start:
            toc_mismatch.append((title, page_no, target - body_start))
    check("toc_targets", not toc_heading_missing,
          "all TOC titles have bookmarks" if not toc_heading_missing else f"missing={toc_heading_missing[:5]}")
    check("toc_page_numbers", not toc_mismatch,
          "TOC numbers equal bookmark body pages" if not toc_mismatch else f"mismatch={toc_mismatch[:5]}")

    body_text = "\n".join(doc[i].get_text("text") for i in range(body_start, total))
    fig_caps = re.findall(r"(图\d+|附图A-1)\s", body_text)
    tab_caps = re.findall(r"(表\d+)\s", body_text)
    figs = sorted({m for m in fig_caps if m.startswith("图")}, key=lambda s: int(s[1:]))
    tabs = sorted({m for m in tab_caps}, key=lambda s: int(s[1:]))
    check("pdf_figure_captions", len(figs) == 26 and "附图A-1" in body_text,
          f"图1..图{len(figs)} plus 附图A-1")
    check("pdf_table_captions", len(tabs) == 25, f"表1..表{len(tabs)}")

    artifacts = {
        "markdown_pipe_separator": re.findall(r"\|\s*:?-{3,}", body_text),
        "bold_markers": re.findall(r"\*\*[^*\n]{1,40}\*\*", body_text),
        "html_tags": re.findall(r"</?(?:div|span|p|br|img)\b", body_text),
        "entity_lt": re.findall(r"&lt;|&gt;|&amp;", body_text),
    }
    bad_artifacts = {k: v[:3] for k, v in artifacts.items() if v}
    check("no_markdown_artifacts", not bad_artifacts,
          "no literal pipes/bold/HTML entities in PDF text" if not bad_artifacts
          else f"{bad_artifacts}")

    blank = []
    for idx in range(body_start, total):
        txt = re.sub(r"\s+", "", doc[idx].get_text("text"))
        if len(txt) < 80:
            blank.append((idx + 1, len(txt)))
    check("no_blank_body_pages", not blank,
          "no near-empty body pages" if not blank else f"near-empty={blank}")

    check("metadata_title",
          "Qwen3" in (doc.metadata.get("title") or ""),
          f"title={doc.metadata.get('title')}")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["check", "result", "detail"])
        w.writerows(CHECKS)

    failed = [c for c in CHECKS if c[1] == "FAIL"]
    for name, result, detail in CHECKS:
        print(f"[{result}] {name}: {detail}")
    print(f"\n{len(CHECKS) - len(failed)}/{len(CHECKS)} checks passed; report={OUT}")
    doc.close()
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
