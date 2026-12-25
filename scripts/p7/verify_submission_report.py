"""Compare the official Word, PDF and submission text with recorded experiment data."""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

import pymupdf
from docx import Document
from submission_paired_evidence import P8, PM1, SCENARIO, paired_summary, read_csv

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / "report"
P5 = ROOT / "results/p5"


def compact(text: str) -> str:
    return re.sub(r"\s+", "", text)


def main() -> int:
    report_doc = Document(REPORT / "course_project_report.docx")
    doc_text = "\n".join(p.text for p in report_doc.paragraphs)
    doc_text += "\n".join(cell.text for table in report_doc.tables for row in table.rows for cell in row.cells)
    with pymupdf.open(REPORT / "course_project_report.pdf") as doc:
        pdf_text = "\n".join(page.get_text(sort=True) for page in doc)
        pdf_links = {link.get("uri") for page in doc for link in page.get_links()}
    chaoxing = (REPORT / "chaoxing_submission.md").read_text(encoding="utf-8")

    requests = read_csv(P5 / "main/request_metrics.csv")
    count = Counter(row["implementation"] for row in requests
                    if row["scenario_id"] == SCENARIO and row["ok"] == "True")
    candidate = paired_summary(P5 / "main/window_metrics.csv", SCENARIO)
    cuda_count = sum(row["scenario_id"].startswith("cuda_")
                     for row in read_csv(P5 / "analysis/main_summary.csv"))
    pm1 = paired_summary(PM1, PM1.parent.name)
    capacity = {row["condition_id"]: row for row in read_csv(ROOT / "results/p3/kv/kv_capacity_results.csv")}
    key = "kvcap-qwen3-1.7b-Q4_K_M-cuda_ngl99-kv_{}-c4096"
    baseline, mixed = (capacity[key.format(k)] for k in ("f16", "mixed"))
    buffers = [int(row["gpu_kv_buffer_bytes"]) // 2**20 for row in (baseline, mixed)]
    peak = [float(row["gpu_mem_peak_mib"]) for row in (baseline, mixed)]
    pr = json.loads((ROOT / "configs/p6/pr34649_cpu_same_gguf.json").read_text(encoding="utf-8"))
    tests = json.loads((REPORT / "meta/pr34649_native_tests.json").read_text(encoding="utf-8"))

    phrases = {
        "每侧请求数": f"每侧 {count['orig']} 个有效请求",
        "总请求数": f"两侧合计 {sum(count.values())} 个",
        "CUDA 主条件数": f"CUDA 共 {cuda_count} 个主条件",
        "候选窗口配对比值": f"{candidate['ratio']:.4f}",
        "候选窗口配对区间": f"[{candidate['ci'][0]:.4f}, {candidate['ci'][1]:.4f}]",
        "候选窗口配对 p 值": f"{candidate['p']:.6f}",
        "历史 PM1 配对比值": f"{pm1['ratio']:.4f}",
        "GPU KV 缓冲区降幅": f"{(1 - buffers[1] / buffers[0]) * 100:.1f}%",
        "GPU 峰值显存降幅": f"{(1 - peak[1] / peak[0]) * 100:.1f}%",
        "当前 PR 提交": pr["latest"]["opt_commit"][:9],
        "原生测试用例数": f"{tests['tests']} 用例",
        "原生测试断言数": f"{tests['assertions']} 断言",
        "AI 使用披露": "Codex",
    }
    failures = []
    if candidate["n"] != 10 or count["orig"] != count["opt"] or sum(count.values()) != candidate["n"] * 8:
        failures.append("候选实验窗口或请求数量与协议不符")
    if tests["commit"] != pr["latest"]["opt_commit"] or tests["failures"] != 0 or tests["skipped"] != 0:
        failures.append("当前 PR 与原生测试记录不一致")
    if P8.is_file():
        pr_run = paired_summary(P8, P8.parent.name)
        pr_manifest = json.loads((P8.parent / "run_manifest.json").read_text(encoding="utf-8"))
        pr_count = Counter(r["implementation"] for r in read_csv(P8.parent / "request_metrics.csv")
                           if r["ok"] == "True" and r["generated_tokens"] == "128" and r["prompt_tokens"] == "512")
        if (pr_run["n"] != 10 or pr_manifest["windows_completed"] != 20 or pr_manifest["failures"]
                or pr_count != {"orig": 40, "opt": 40} or pr_manifest["opt_commit"] != tests["commit"]):
            failures.append("当前 PR 新复测的窗口、请求或提交版本有异常")
        phrases.update({
            "当前 PR 配对比值": f"{pr_run['ratio']:.4f}",
            "当前 PR 配对区间": f"[{pr_run['ci'][0]:.4f}, {pr_run['ci'][1]:.4f}]",
            "当前 PR 配对 p 值": f"{pr_run['p']:.6f}",
        })
    for label, content in [("DOCX", doc_text), ("PDF", pdf_text), ("学习通", chaoxing)]:
        for name, phrase in phrases.items():
            if name == "CUDA 主条件数":
                number = rf"CUDA(?:共)?(?:各)?{cuda_count}个主条件"
                present = bool(re.search(number, compact(content)))
            else:
                present = compact(phrase) in compact(content)
            if not present:
                failures.append(f"{label} {name}：应包含 {phrase!r}")
        for stale in ("80有效请求/侧", "CUDA全12条件", "CUDA全部12条件", "PDF已作为附件提交"):
            if stale in compact(content):
                failures.append(f"{label} 含过期说法 {stale!r}")
    if "https://github.com/ggml-org/llama.cpp/pull/34649" not in pdf_links:
        failures.append("PDF 未保留 PR 超链接")
    for failure in failures:
        print(f"[FAIL] {failure}")
    if not failures:
        print(f"[PASS] 三份提交材料各覆盖 {len(phrases)} 项，含配对原始数据、容量和 PR 版本")
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
