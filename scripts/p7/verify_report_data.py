#!/usr/bin/env python3
"""Verify that numbers and structure in report/report.md match P1-P6 data.

This is an audit aid, not a generator: it only reads existing report and
experiment files. Results are written to
report/meta/report_data_verification.csv and a non-zero exit code means at
least one check failed.
"""

from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / "report" / "report.md"
BIB = ROOT / "report" / "references.bib"
MAPPING = ROOT / "report" / "meta" / "report_figure_mapping.csv"
OUT = ROOT / "report" / "meta" / "report_data_verification.csv"

CHECKS: list[tuple[str, bool, str, str]] = []


def check(name: str, ok: bool, detail: str, source: str) -> None:
    CHECKS.append((name, "PASS" if ok else "FAIL", detail, source))


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def has(text: str, *needles: str) -> bool:
    return all(n in text for n in needles)


def md_table_separator_ok(text: str) -> tuple[bool, str]:
    bad = []
    for idx, line in enumerate(text.splitlines(), 1):
        if not line.strip().startswith("|"):
            continue
        if not re.fullmatch(r"\|[\s:\-|]+\|", line.strip()):
            continue
        header = ""
        for back in range(idx - 2, -1, -1):
            prev = text.splitlines()[back].strip()
            if prev.startswith("|"):
                header = prev
                break
            if prev:
                break
        if header and header.count("|") != line.count("|"):
            bad.append(f"line {idx}: header {header.count('|')} pipes, separator {line.count('|')}")
    return (not bad, "; ".join(bad) if bad else "all Markdown table separators match headers")


def main() -> int:
    text = REPORT.read_text(encoding="utf-8")
    chapters = re.findall(r"^# (第[1-9]章 .+)$", text, re.M)
    figures = re.findall(r"<figcaption>(图\d+|附图A-1)", text)
    tables = re.findall(r'<p class="tabcap">(表\d+)', text)
    bib = BIB.read_text(encoding="utf-8")
    bib_keys = re.findall(r"@\w+\{([^,]+),", bib)
    cited = {int(n) for n in re.findall(r"\[(\d{1,2})\]", text)}

    check("chapter_count", len(chapters) == 9,
          f"{len(chapters)} chapters: {' / '.join(chapters)}", str(REPORT))
    check("chapter_order",
          [c[:3] for c in chapters] == [f"第{i}章" for i in range(1, 10)],
          "第1章..第9章 in order", str(REPORT))

    expected_figs = [f"图{i}" for i in range(1, 27)] + ["附图A-1"]
    check("figure_count", len(figures) == 27,
          f"{len(figures)} captions", str(REPORT))
    check("figure_numbering", figures == expected_figs,
          "图1..图26 + 附图A-1 continuous" if figures == expected_figs
          else f"unexpected order: {figures}", str(REPORT))

    expected_tables = [f"表{i}" for i in range(1, 26)]
    check("table_count", len(tables) == 25,
          f"{len(tables)} captions", str(REPORT))
    check("table_numbering", tables == expected_tables,
          "表1..表25 continuous" if tables == expected_tables
          else f"unexpected order: {tables}", str(REPORT))

    ok, detail = md_table_separator_ok(text)
    check("markdown_table_separators", ok, detail, str(REPORT))

    check("references_bib_count", len(bib_keys) == 23,
          f"{len(bib_keys)} BibTeX entries", str(BIB))
    check("references_cited", set(range(1, 24)) <= cited,
          f"cited numbers 1..23 all present={set(range(1, 24)) <= cited}", str(REPORT))

    mapping = read_csv(MAPPING)
    missing_files = []
    for row in mapping:
        p = ROOT / row["file_path"]
        if not p.exists():
            missing_files.append(row["file_path"])
    check("figure_mapping_rows", len(mapping) == 27,
          f"{len(mapping)} mapping rows", str(MAPPING))
    check("figure_mapping_files", not missing_files,
          "all mapped PNG files exist" if not missing_files else f"missing: {missing_files}",
          str(MAPPING))

    img_srcs = re.findall(r'<img src="([^"]+)"', text)
    missing_imgs = [s for s in img_srcs if not (ROOT / "report" / s).exists()]
    check("report_image_sources", not missing_imgs,
          f"{len(img_srcs)} image tags, missing={missing_imgs}", str(REPORT))

    # P5 formal main condition.
    p5 = {r["scenario_id"]: r for r in read_csv(ROOT / "results/p5/analysis/main_summary.csv")}
    r = p5["cpu_l512_np4"]
    check("p5_main_cpu_np4_values",
          has(text, "1.042", "1.012", "1.074", "10/10", "0.002", "7.2", "4.0")
          and round(float(r["ratio_median"]), 3) == 1.042
          and round(float(r["ci95_low"]), 3) == 1.012
          and round(float(r["ci95_high"]), 3) == 1.074
          and int(r["n_pairs"]) == 10 and int(r["pairs_positive"]) == 10
          and float(r["wilcoxon_p"]) == 0.001953125,
          f"CSV ratio={float(r['ratio_median']):.6f} "
          f"CI=[{float(r['ci95_low']):.6f},{float(r['ci95_high']):.6f}] "
          f"n={r['n_pairs']} p={r['wilcoxon_p']}",
          "results/p5/analysis/main_summary.csv")

    r2 = p5["cpu_l512_np2"]
    check("p5_cpu_np2_direction",
          has(text, "1.057", "1.004", "1.098", "0.063")
          and round(float(r2["ratio_median"]), 3) == 1.057
          and float(r2["wilcoxon_p"]) == 0.0625,
          f"ratio={float(r2['ratio_median']):.6f} CI=[{float(r2['ci95_low']):.6f},"
          f"{float(r2['ci95_high']):.6f}] p={r2['wilcoxon_p']}",
          "results/p5/analysis/main_summary.csv")

    r3 = p5["cpu_l4096_np2"]
    check("p5_cpu_l4096_np2",
          has(text, "1.052", "0.996", "1.121")
          and round(float(r3["ratio_median"]), 3) == 1.052,
          f"ratio={float(r3['ratio_median']):.6f} CI=[{float(r3['ci95_low']):.6f},"
          f"{float(r3['ci95_high']):.6f}]", "results/p5/analysis/main_summary.csv")

    # P6 independent reproduction.
    p6 = {r["scenario_id"]: r for r in read_csv(
        ROOT / "results/p6/reproduction/derived/p6_performance_summary.csv")}
    pm1, pm2, pm3 = (p6["PM1_cpu_1.7b_l512_np4"],
                     p6["PM2_cpu_1.7b_l512_np1"],
                     p6["PM3_cuda_1.7b_l512_np4"])
    check("p6_pm1",
          has(text, "PM1", "1.012", "0.976", "1.043", "2/1")
          and round(float(pm1["ratio_median"]), 3) == 1.012
          and int(pm1["n_pairs"]) == 3
          and int(pm1["pairs_positive"]) == 2 and int(pm1["pairs_negative"]) == 1,
          f"ratio={float(pm1['ratio_median']):.6f} n={pm1['n_pairs']}",
          "results/p6/reproduction/derived/p6_performance_summary.csv")
    check("p6_pm2_pm3",
          round(float(pm2["ratio_median"]), 3) == 0.972
          and round(float(pm3["ratio_median"]), 3) == 1.009
          and has(text, "0.972", "1.009"),
          f"PM2={float(pm2['ratio_median']):.6f} PM3={float(pm3['ratio_median']):.6f}",
          "results/p6/reproduction/derived/p6_performance_summary.csv")

    # P3 weight quantization: size and perplexity.
    q = read_csv(ROOT / "results/p3/quantization/quantization_results.csv")
    sizes = {r["quantization"]: int(r["output_file_bytes"]) / (1024 ** 2)
             for r in q if r["model_id"] == "qwen3-1.7b"}
    expected_mib = {"F16": 3881, "Q8_0": 2065, "Q6_K": 1596, "Q5_K_M": 1404,
                    "Q4_K_M": 1223, "Q3_K_M": 1024, "Q2_K": 839}
    size_ok = all(round(sizes[k]) == v for k, v in expected_mib.items())
    check("p3_weight_file_sizes", size_ok and has(text, "3881", "2065", "1596", "1404", "1223", "1024", "839"),
          ", ".join(f"{k}={sizes[k]:.1f}MiB" for k in expected_mib),
          "results/p3/quantization/quantization_results.csv")

    qs = {r["quantization"]: r for r in read_csv(
        ROOT / "results/p3/analysis/quality_summary.csv")
        if r["model_id"] == "qwen3-1.7b" and r["experiment"] == "F1"}
    ppl = {k: round(float(qs[k]["ppl"]), 4) for k in
           ("F16", "Q8_0", "Q6_K", "Q5_K_M", "Q4_K_M", "Q3_K_M", "Q2_K")}
    check("p3_weight_ppl",
          ppl["F16"] == 14.8069 and ppl["Q4_K_M"] == 16.4878
          and ppl["Q3_K_M"] == 19.3372 and ppl["Q2_K"] == 122.23
          and has(text, "14.8069", "16.4878", "19.3372", "122.23", "+11.35%", "+30.60%", "+725.49%"),
          f"PPL={ppl}", "results/p3/analysis/quality_summary.csv")

    # Negative results.
    gen = {r["condition_id"]: r for r in read_csv(
        ROOT / "results/p5/analysis/generalization_summary.csv")}
    check("p5_negative_results",
          round(float(gen["d2_1.7b_q5km_cpu_np4"]["ratio_median"]), 3) == 0.953
          and round(float(gen["d2_1.7b_q3km_cpu_np4"]["ratio_median"]), 3) == 0.926
          and round(float(gen["d3_1.7b_q4_cpu_np4_kv_q8_q4"]["ratio_median"]), 3) == 0.981
          and has(text, "0.953", "0.926", "0.981", "−4.7%", "−7.4%", "−1.9%"),
          "Q5_K_M=0.953, Q3_K_M=0.926, KV Q8/Q4=0.981; report keeps negative findings",
          "results/p5/analysis/generalization_summary.csv")

    # All 15 paper claims.
    claims = read_csv(ROOT / "report/meta/paper_claims_evidence.csv")
    claim_ids = {r["claim_id"] for r in claims}
    missing_claims = [f"C{i:02d}" for i in range(1, 16) if f"C{i:02d}" not in claim_ids]
    table_claims = re.findall(r"\| (C\d{2}) \|", text)
    check("paper_claims_15",
          not missing_claims and [f"C{i:02d}" for i in range(1, 16)] == table_claims,
          "C01..C15 present in CSV and Appendix C" if not missing_claims
          else f"missing {missing_claims}", "report/meta/paper_claims_evidence.csv")

    # Honesty guards.
    forbidden = ["已合并到上游", "PR 已合并", "PR已合并", "已获得合并", "上游已接受"]
    found = [p for p in forbidden if p in text]
    check("no_false_upstream_claim", not found,
          "no claim of merged/accepted upstream PR" if not found else f"found {found}",
          str(REPORT))
    check("local_contribution_disclosed",
          has(text, "本地", "d3178706", "未合并"),
          "report states the patch is local and upstream did not merge it", str(REPORT))
    check("h2_definition",
          has(text, "H2=C4/C3", "H3=C6/C5"),
          "H2/H3 unit definitions are the corrected ones", str(REPORT))
    check("p7b_figure_defect_disclosed",
          has(text, "绘图脚本", "覆盖") and has(text, "model_id", "qwen3-1.7b"),
          "figure row-overwrite issue and explicit model filter are disclosed", str(REPORT))

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["check", "result", "detail", "source"])
        w.writerows(CHECKS)

    failed = [c for c in CHECKS if c[1] == "FAIL"]
    for name, result, detail, _ in CHECKS:
        print(f"[{result}] {name}: {detail}")
    print(f"\n{len(CHECKS) - len(failed)}/{len(CHECKS)} checks passed; report={OUT}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
