#!/usr/bin/env python3
"""Lightweight submission/repository sanity check.

Usage:
    python scripts/p7/verify_submission.py [--root PATH]

Designed to work both in the materials repository and in the packaged
submission directory. It checks presence, CSV shape, key statistics,
patch contents, figure mappings, and absence of absolute Windows paths
in the reader-facing docs. No network, no model, no GPU.
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

RESULTS: list[tuple[bool, str, str]] = []


def check(ok: bool, name: str, detail: str = "") -> None:
    RESULTS.append((bool(ok), name, detail))


def first(root: Path, candidates: list[str]) -> Path | None:
    for rel in candidates:
        p = root / rel
        if p.exists():
            return p
    return None


def detect_root(start: Path) -> Path:
    for p in [start, *start.parents]:
        if (p / "README.md").exists() and (
            (p / "report").is_dir() or (p / "01_Report").is_dir()
        ):
            return p
    return start


def read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        rows = list(reader)
        return list(reader.fieldnames or []), rows


def check_doc(root: Path, names: list[str], label: str) -> None:
    p = first(root, names)
    check(p is not None, f"{label} 存在", str(p.relative_to(root)) if p else "缺失")


def check_csv_shape(root: Path, names: list[str], label: str,
                     rows_expected: int, cols_expected: int | None = None,
                     required: list[str] | None = None) -> None:
    p = first(root, names)
    if not p:
        check(False, f"{label} 存在", "缺失")
        return
    try:
        fields, rows = read_csv(p)
    except Exception as exc:  # boundary: user-supplied package files
        check(False, f"{label} 可解析", str(exc))
        return
    check(len(rows) == rows_expected, f"{label} 行数",
          f"{len(rows)} (期望 {rows_expected})")
    if cols_expected is not None:
        check(len(fields) == cols_expected, f"{label} 字段数",
              f"{len(fields)} (期望 {cols_expected})")
    if required:
        missing = [c for c in required if c not in fields]
        check(not missing, f"{label} 必要字段", f"缺失 {missing}" if missing else "完整")


def check_stats(root: Path) -> None:
    p5 = first(root, [
        "results/p5/analysis/main_summary.csv",
        "04_Experiment_Data/statistics/main_summary.csv",
        "04_Experiment_Data/processed/main_summary.csv",
    ])
    if not p5:
        check(False, "P5 主统计存在", "缺失")
    else:
        _, rows = read_csv(p5)
        row = next((r for r in rows if r.get("scenario_id") == "cpu_l512_np4"), None)
        if not row:
            check(False, "P5 cpu_l512_np4 行", "缺失")
        else:
            ratio = float(row["ratio_median"])
            low = float(row["ci95_low"])
            high = float(row["ci95_high"])
            n = int(row["n_pairs"])
            pos = int(row["pairs_positive"])
            check(abs(ratio - 1.0417467875535897) < 1e-9, "P5 比值", f"{ratio:.7f}")
            check(abs(low - 1.0118483341997577) < 1e-9
                  and abs(high - 1.0741285435227033) < 1e-9,
                  "P5 95% CI", f"[{low:.7f}, {high:.7f}]")
            check(n == 10 and pos == 10, "P5 配对数/方向", f"{n} 对，{pos} 正")

    p6 = first(root, [
        "results/p6/reproduction/derived/p6_performance_summary.csv",
        "04_Experiment_Data/statistics/p6_performance_summary.csv",
    ])
    if not p6:
        check(False, "P6 PM1 统计存在", "缺失")
    else:
        _, rows = read_csv(p6)
        row = next((r for r in rows if str(r.get("scenario_id", "")).startswith("PM1")), None)
        if not row:
            check(False, "P6 PM1 行", "缺失")
        else:
            ratio = float(row["ratio_median"])
            n = int(row["n_pairs"])
            check(abs(ratio - 1.0119661787831913) < 1e-9, "P6 PM1 比值", f"{ratio:.7f}")
            check(n == 3, "P6 PM1 样本数", str(n))


def check_patch(root: Path) -> None:
    p = first(root, [
        "source/patches/P6_final.patch",
        "03_Source_Code/patches/P6_final.patch",
    ])
    if not p:
        check(False, "P6 补丁存在", "缺失")
        return
    text = p.read_text(encoding="utf-8", errors="replace")
    diffs = text.count("diff --git ")
    check(diffs == 5, "P6 补丁文件数", f"{diffs} (期望 5)")
    check("n_seq_tokens_total" in text, "P6 补丁含 n_seq_tokens_total")
    check("n_tokens > 1" in text, "P6 补丁含原始谓词上下文")


def check_mappings(root: Path) -> None:
    report_map = first(root, [
        "report/meta/report_figure_mapping.csv",
        "05_Figures/indexes/report_figure_mapping.csv",
    ])
    if not report_map:
        check(False, "报告图表映射存在", "缺失")
    else:
        fields, rows = read_csv(report_map)
        check(len(rows) == 27, "报告图表映射行数", f"{len(rows)} (期望 27)")
        missing = []
        for r in rows:
            rel = r.get("figure_file") or r.get("source_path") or r.get("file")
            if not rel:
                continue
            candidates = [
                root / rel,
                root / "05_Figures" / Path(rel).name,
                root / "01_Report" / "figures" / Path(rel).name,
                root / "report" / "figures" / Path(rel).name,
            ]
            if not any(c.exists() for c in candidates):
                missing.append(rel)
        check(not missing, "报告图表文件存在", f"缺失 {missing[:3]}" if missing else "27/27")

    defense_map = first(root, [
        "slides/defense_figure_mapping.csv",
        "05_Figures/indexes/defense_figure_mapping.csv",
        "02_Defense/figures/defense_figure_mapping.csv",
    ])
    if not defense_map:
        check(False, "答辩图表映射存在", "缺失")
    else:
        _, rows = read_csv(defense_map)
        check(len(rows) == 18, "答辩图表映射行数", f"{len(rows)} (期望 18)")
        missing = []
        for r in rows:
            rel = (r.get("source_path") or "").strip()
            if not rel:
                continue
            candidates = [
                root / rel,
                root / "05_Figures" / Path(rel).name,
                root / "02_Defense" / "figures" / Path(rel).name,
                root / "slides" / "figures" / Path(rel).name,
            ]
            if not any(c.exists() for c in candidates):
                missing.append(rel)
        check(not missing, "答辩图表文件存在", f"缺失 {missing[:3]}" if missing else "18/18")


def check_relative_paths(root: Path) -> None:
    docs = [
        first(root, ["README.md"]),
        first(root, ["QUICK_START.md"]),
        first(root, ["REPRODUCIBILITY.md"]),
        first(root, ["THIRD_PARTY_NOTICES.md"]),
    ]
    bad = []
    for p in docs:
        if not p:
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        if "D:\\" in text or "D:/" in text:
            bad.append(p.name)
    check(not bad, "面向教师文档无 D: 绝对路径", f"发现 {bad}" if bad else "0")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", type=Path, default=None)
    args = ap.parse_args()
    root = (args.root or detect_root(Path(__file__).resolve().parent)).resolve()
    print(f"root: {root}")

    for name in ["README.md", "QUICK_START.md", "REPRODUCIBILITY.md",
                 "THIRD_PARTY_NOTICES.md"]:
        check_doc(root, [name], name)

    report = first(root, ["report/report.pdf", "01_Report/report.pdf"])
    check(report is not None, "正式报告 PDF 存在",
          str(report.relative_to(root)) if report else "缺失")
    if report:
        data = report.read_bytes()[:5]
        check(data.startswith(b"%PDF"), "正式报告 PDF 头", data.decode("latin1", "replace"))
        check(report.stat().st_size > 1_000_000, "正式报告大小",
              f"{report.stat().st_size} B")

    pptx = first(root, ["slides/P7_defense.pptx", "02_Defense/P7_defense.pptx"])
    check(pptx is not None, "答辩 PPTX 存在",
          str(pptx.relative_to(root)) if pptx else "缺失")
    if pptx:
        check(pptx.stat().st_size > 1_000_000, "答辩 PPTX 大小",
              f"{pptx.stat().st_size} B")

    check_csv_shape(root, [
        "report/meta/final_experiment_summary.csv",
        "04_Experiment_Data/processed/final_experiment_summary.csv",
    ], "402 行统一摘要", 402, 25)
    check_csv_shape(root, [
        "report/meta/paper_claims_evidence.csv",
        "04_Experiment_Data/processed/paper_claims_evidence.csv",
    ], "15 条主张证据", 15, 11)
    check_csv_shape(root, [
        "report/meta/report_data_verification.csv",
        "06_Validation/audits/report_data_verification.csv",
    ], "报告数据核对", 25, None, ["check", "result"])

    verify = first(root, [
        "report/meta/report_data_verification.csv",
        "06_Validation/audits/report_data_verification.csv",
    ])
    if verify:
        _, rows = read_csv(verify)
        fails = [r for r in rows if str(r.get("result", "")).upper() != "PASS"]
        check(not fails, "报告数据核对全部 PASS", f"{len(fails)} 失败" if fails else "25/25")

    check_stats(root)
    check_patch(root)
    check_mappings(root)
    check_relative_paths(root)

    failed = [r for r in RESULTS if not r[0]]
    for ok, name, detail in RESULTS:
        print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f": {detail}" if detail else ""))
    if failed:
        print(f"VERIFY_FAILED: {len(failed)}/{len(RESULTS)}")
        return 1
    print(f"VERIFY_OK: {len(RESULTS)}/{len(RESULTS)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
