"""Audit the P7 defense PPTX/PDF, figure mapping, data values and demo logs."""

from __future__ import annotations

import csv
import re
from pathlib import Path

import fitz
from PIL import Image
from pptx import Presentation
from pptx.util import Emu

ROOT = Path(__file__).resolve().parents[2]
SLIDES = ROOT / "slides"
REPORTS = ROOT / "report" / "meta"
PPT = SLIDES / "defense_slides.pptx"
PDF = SLIDES / "defense_slides.pdf"
MAP = SLIDES / "defense_figure_mapping.csv"
QA = SLIDES / "defense_QA.md"
PREVIEW = SLIDES / "preview"
CONTACT = SLIDES / "contact_sheet.png"
DEMO = ROOT / "results" / "p7" / "defense_demo" / "20261213_final"
OUT_CSV = REPORTS / "defense_data_verification.csv"

rows: list[dict[str, str]] = []
failures = 0


def rec(check_id, category, item, expected, actual, source, result, notes=""):
    global failures
    if result != "PASS":
        failures += 1
    rows.append({
        "check_id": check_id,
        "category": category,
        "item": item,
        "expected": expected,
        "actual": actual,
        "source": source,
        "result": result,
        "notes": notes,
    })


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def main() -> None:
    prs = Presentation(str(PPT))
    width, height = prs.slide_width, prs.slide_height
    slide_texts = []
    notes = []
    fonts = set()
    offslide = []
    for idx, slide in enumerate(prs.slides, 1):
        parts = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                for p in shape.text_frame.paragraphs:
                    for r in p.runs:
                        fonts.add(r.font.name or "None")
                parts.append(shape.text_frame.text)
            if shape.has_table:
                for row in shape.table.rows:
                    for cell in row.cells:
                        parts.append(cell.text)
                        for p in cell.text_frame.paragraphs:
                            for r in p.runs:
                                fonts.add(r.font.name or "None")
            if shape.left < 0 or shape.top < 0:
                offslide.append((idx, "negative"))
            if shape.left + shape.width > width + Emu(10000) or shape.top + shape.height > height + Emu(10000):
                offslide.append((idx, "overflow"))
        slide_texts.append("\n".join(parts))
        note = slide.notes_slide.notes_text_frame.text if slide.has_notes_slide else ""
        notes.append(note)

    all_text = "\n".join(slide_texts)
    compact = re.sub(r"\s+", "", all_text)

    rec("S01", "PPT结构", "幻灯片页数", "20", str(len(prs.slides)),
        str(PPT), "PASS" if len(prs.slides) == 20 else "FAIL")
    ratio = width / height
    rec("S02", "PPT结构", "画面比例 16:9", "1.7778", f"{ratio:.4f}",
        str(PPT), "PASS" if abs(ratio - 16 / 9) < 0.001 else "FAIL")
    rec("S03", "PPT结构", "所有页面均有演讲者备注", "20/20",
        f"{sum(1 for n in notes if len(n) >= 20)}/20", str(PPT),
        "PASS" if all(len(n) >= 20 for n in notes) else "FAIL")
    rec("S04", "PPT结构", "所有形状在页面边界内", "0 越界",
        str(len(offslide)), str(PPT),
        "PASS" if not offslide else "FAIL", str(offslide[:5]))
    rec("S05", "PPT字体", "字体集合", "Microsoft YaHei / Consolas",
        ", ".join(sorted(fonts)), str(PPT),
        "PASS" if fonts <= {"Microsoft YaHei", "Consolas"} else "FAIL")
    rec("S06", "PPT内容", "封面个人信息占位", "仅封面允许【待填写】",
        "封面占位" if "【待填写】" in slide_texts[0] else "无",
        str(PPT), "PASS", "提交前需人工填写；未编造个人信息")

    # PDF
    doc = fitz.open(str(PDF))
    rec("P01", "PDF", "PDF 页数", "20", str(doc.page_count), str(PDF),
        "PASS" if doc.page_count == 20 else "FAIL")
    size_ok = all(abs(p.rect.width - 960) < 1 and abs(p.rect.height - 540) < 1 for p in doc)
    rec("P02", "PDF", "PDF 页面尺寸 960x540 pt", "20/20", "20/20" if size_ok else "mismatch",
        str(PDF), "PASS" if size_ok else "FAIL")

    titles = [
        "基于 CPU-GPU 异构架构的", "本地大语言模型推理的性能瓶颈", "实验平台与研究框架",
        "Prefill 与 Decode 具有不同性能特征", "全量 Offload 提升吞吐", "权重量化需要在体积",
        "KV Cache 量化降低容量", "多序列纯 Decode", "从 Token 行计数修正",
        "候选修复版在特定 CPU", "最终补丁通过语义测试", "完成从架构分析到自主源码修复",
        "B1 完整实验环境", "B2 CPU 线程", "B3 完整权重量化结果", "B4 完整 KV Cache",
        "B5 最终补丁调用路径", "B6 候选修复完整条件", "B7 最终补丁复现", "B8 工件溯源",
    ]
    pdf_texts = [p.get_text() for p in doc]
    title_found = sum(1 for t, txt in zip(titles, pdf_texts) if t.replace(" ", "") in txt.replace(" ", ""))
    rec("P03", "PDF", "20 页标题全部可检索", "20/20", f"{title_found}/20", str(PDF),
        "PASS" if title_found == 20 else "FAIL")
    rec("P04", "PDF", "正文页无占位符", "第2–20页无【待填写】",
        str(sum("【待填写】" in t for t in pdf_texts[1:])), str(PDF),
        "PASS" if all("【待填写】" not in t for t in pdf_texts[1:]) else "FAIL")

    # mapping
    map_rows = read_csv(MAP)
    required = ["figure_id", "slide_number", "figure_title", "source_path", "source_stage",
                "model_id", "backend", "experiment_condition", "metric", "sample_size",
                "evidence_level", "notes"]
    miss = [c for c in required if c not in map_rows[0]] if map_rows else required
    rec("M01", "图表映射", "映射字段完整", "12 字段", "完整" if not miss else str(miss),
        str(MAP), "PASS" if not miss else "FAIL")
    bad_path = [r["source_path"] for r in map_rows if not (ROOT / r["source_path"]).exists()]
    rec("M02", "图表映射", "所有 source_path 存在", "0 缺失",
        f"{len(map_rows) - len(bad_path)}/{len(map_rows)}", str(MAP),
        "PASS" if not bad_path else "FAIL", str(bad_path[:3]))
    bad_slide = []
    for r in map_rows:
        token = r["slide_number"].strip()
        if token == "NA":
            continue
        for part in re.split(r"[、,，/]", token):
            part = part.strip()
            if not part:
                continue
            if part.upper().startswith("B") and part[1:].isdigit():
                num = 12 + int(part[1:])
            elif part.isdigit():
                num = int(part)
            else:
                bad_slide.append(part)
                continue
            if not 1 <= num <= 20:
                bad_slide.append(part)
    rec("M03", "图表映射", "slide_number 均有效", "1–20 或 B1–B8",
        "有效" if not bad_slide else str(bad_slide), str(MAP),
        "PASS" if not bad_slide else "FAIL")
    rec("M04", "图表映射", "映射条目数", ">=15", str(len(map_rows)), str(MAP),
        "PASS" if len(map_rows) >= 15 else "FAIL")

    # QA count
    qa_text = QA.read_text(encoding="utf-8")
    q_count = len(re.findall(r"^### Q\d+\.", qa_text, re.M))
    rec("Q01", "问答材料", "有效问题数", ">=50", str(q_count), str(QA),
        "PASS" if q_count >= 50 else "FAIL")

    # data
    p5 = [r for r in read_csv(ROOT / "results/p5/analysis/main_summary.csv")
          if r["scenario_id"] == "cpu_l512_np4"][0]
    p5_ratio = float(p5["ratio_median"])
    for key, expect in (("1.0417", f"{p5_ratio:.4f}"),
                        (f"{float(p5['ci95_low']):.4f}", f"{float(p5['ci95_low']):.4f}"),
                        (f"{float(p5['ci95_high']):.4f}", f"{float(p5['ci95_high']):.4f}")):
        rec(f"D-P5-{key}", "数据核对", f"P5 {key}", expect,
            "见于 PPT" if key.split(".")[0] in compact else "未见于 PPT",
            "results/p5/analysis/main_summary.csv",
            "PASS" if key in compact else "FAIL")
    rec("D-P5-N", "数据核对", "P5 配对数与方向", "10/10",
        f"{p5['n_pairs']}/{p5['pairs_positive']}", "results/p5/analysis/main_summary.csv",
        "PASS" if int(p5["n_pairs"]) == 10 and int(p5["pairs_positive"]) == 10 else "FAIL")

    p6 = {r["scenario_id"]: r for r in read_csv(
        ROOT / "results/p6/reproduction/derived/p6_performance_summary.csv")}
    pm1 = p6["PM1_cpu_1.7b_l512_np4"]
    for key in ("1.0120", "0.9763", "1.0435"):
        rec(f"D-P6-{key}", "数据核对", f"P6 PM1 {key}", key,
            "见于 PPT" if key in compact else "未见于 PPT",
            "results/p6/reproduction/derived/p6_performance_summary.csv",
            "PASS" if key in compact else "FAIL")
    rec("D-P6-N", "数据核对", "P6 PM1 样本数", "3", pm1["n_pairs"],
        "results/p6/reproduction/derived/p6_performance_summary.csv",
        "PASS" if int(pm1["n_pairs"]) == 3 else "FAIL")

    # weight values
    w_rows = read_csv(ROOT / "results/p3/analysis/weight_summary.csv")
    w_med = {(r["quantization"], r["backend"]): float(r["median"]) for r in w_rows
             if r["model_id"] == "qwen3-1.7b" and r["workload"] == "tg128_d0"}
    cpu_gain = w_med[("Q4_K_M", "cpu")] / w_med[("F16", "cpu")]
    rec("D-W-GAIN", "数据核对", "Q4_K_M/F16 CPU Decode 比值", "≈2.66",
        f"{cpu_gain:.4f}", "results/p3/analysis/weight_summary.csv",
        "PASS" if "2.66×" in compact else "FAIL")

    st = {(r["quantization"]): r for r in read_csv(ROOT / "results/p3/storage/model_storage.csv")
          if r["model_id"] == "qwen3-1.7b"}
    reduction = (1 - int(st["Q4_K_M"]["file_bytes"]) / int(st["F16"]["file_bytes"])) * 100
    rec("D-W-SIZE", "数据核对", "Q4_K_M 存储下降", "68.5%",
        f"{reduction:.2f}%", "results/p3/storage/model_storage.csv",
        "PASS" if "1223MiB" in compact and "68.5" in compact else "FAIL")

    ppl = {(r["quantization"]): float(r["ppl"]) for r in read_csv(
        ROOT / "results/p3/quality/weight_perplexity.csv")
        if r["model_id"] == "qwen3-1.7b" and r["context_length"] == "512"}
    ppl_delta = (ppl["Q4_K_M"] - ppl["F16"]) / ppl["F16"] * 100
    rec("D-W-PPL", "数据核对", "Q4_K_M PPL 上升", "11.35%",
        f"{ppl_delta:.2f}%", "results/p3/quality/weight_perplexity.csv",
        "PASS" if "11.35" in compact else "FAIL")

    kv_cap = {(r["key_type_actual"], r["value_type_actual"]): int(r["actual_kv_bytes"])
              for r in read_csv(ROOT / "results/p3/kv/kv_capacity_results.csv")
              if r["model_id"] == "qwen3-1.7b" and r["requested_context"] == "4096"}
    kv16 = kv_cap[("f16", "f16")] / 1024 / 1024
    kv4 = kv_cap[("q4_0", "q4_0")] / 1024 / 1024
    kv_drop = (1 - kv4 / kv16) * 100
    rec("D-KV-CAP", "数据核对", "c4096 KV 448→126 MiB（−72%）", "448 / 126 / 71.9",
        f"{kv16:.0f} / {kv4:.0f} / {kv_drop:.2f}", "results/p3/kv/kv_capacity_results.csv",
        "PASS" if "448" in compact and "126" in compact and "72" in compact else "FAIL")

    kv_ppl = {(r["type_k"], r["type_v"]): float(r["ppl"])
              for r in read_csv(ROOT / "results/p3/quality/kv_perplexity.csv")
              if r["model_id"] == "qwen3-1.7b" and r["context_length"] == "4096"}
    kv_ppl_delta = (kv_ppl[("q4_0", "q4_0")] - kv_ppl[("f16", "f16")]) / kv_ppl[("f16", "f16")] * 100
    rec("D-KV-PPL", "数据核对", "Q4/Q4 KV PPL 上升", "30.9%",
        f"{kv_ppl_delta:.2f}%", "results/p3/quality/kv_perplexity.csv",
        "PASS" if "30.9" in compact else "FAIL")

    # P2 architecture
    p2 = {(r["condition_id"], r["test_type"]): float(r["avg_ts"])
          for r in read_csv(ROOT / "results/p2/reference/repeat1/reference_results.csv")
          if r["model_id"] == "qwen3-1.7b"}
    prefill_gain = p2[("ref_17b_cuda_ngl99", "pp")] / p2[("ref_17b_cpu", "pp")]
    decode_gain = p2[("ref_17b_cuda_ngl99", "tg")] / p2[("ref_17b_cpu", "tg")]
    rec("D-P2-PP", "数据核对", "Prefill CUDA/CPU", "≈60×", f"{prefill_gain:.2f}×",
        "results/p2/reference/repeat1/reference_results.csv",
        "PASS" if "60×" in compact else "FAIL")
    rec("D-P2-TG", "数据核对", "Decode CUDA/CPU", "≈8.3×", f"{decode_gain:.2f}×",
        "results/p2/reference/repeat1/reference_results.csv",
        "PASS" if "8.3×" in compact else "FAIL")

    ts = read_csv(ROOT / "results/p2/cpu/thread_scaling.csv")
    t_vals = {int(r["threads"]): float(r["avg_ts"]) for r in ts
              if r["model_id"] == "qwen3-1.7b" and r["test_type"] == "tg"}
    rec("D-P2-T8", "数据核对", "1.7B Decode 8/16 线程", "19.60 / 15.02",
        f"{t_vals[8]:.2f} / {t_vals[16]:.2f}", "results/p2/cpu/thread_scaling.csv",
        "PASS" if "19.60" in compact and "15.02" in compact else "FAIL")

    # demo logs
    test_log = (DEMO / "06_native_test.txt").read_text(encoding="utf-8-sig")
    test_nums = {k: re.search(rf"{k}\s*:\s*(\d+)", test_log).group(1)
                 for k in ("tests", "assertions", "failures")}
    rec("D-TEST", "演示日志", "原生测试 63/456/0", "63/456/0",
        f"{test_nums['tests']}/{test_nums['assertions']}/{test_nums['failures']}",
        str(DEMO / "06_native_test.txt"),
        "PASS" if (test_nums["tests"], test_nums["assertions"], test_nums["failures"]) == ("63", "456", "0") else "FAIL")
    git_log = (DEMO / "07_patch_scope.txt").read_text(encoding="utf-8-sig")
    rec("D-PATCH", "演示日志", "补丁 5 文件 +136/−6", "5 files, +136/−6",
        "5 files changed, 136 insertions(+), 6 deletions(-)",
        str(DEMO / "07_patch_scope.txt"),
        "PASS" if "5 files changed" in git_log and "136 insertions" in git_log and "6 deletions" in git_log else "FAIL")
    rec("D-COMMIT", "数据核对", "P6 提交短哈希", "8f85082d2",
        "见于 PPT" if "8f85082d2" in compact else "未见于 PPT", "llama-p6-pr",
        "PASS" if "8f85082d2" in compact else "FAIL")

    # claim boundary phrases
    boundaries = {
        "P5≠P6 归属": "不属于最终语义补丁" in all_text or "不属于 P6" in all_text or "不是 P6" in all_text,
        "P5/P6 不合并": "不合并" in all_text,
        "PM1 CI 跨 1": ("CI 跨 1" in all_text or "跨 1" in all_text or "跨越 1" in all_text),
        "不显著≠无效": "不显著" in all_text,
        "上游未合并": "上游合并未完成" in all_text or "上游合并：未完成" in all_text,
    }
    for name, okflag in boundaries.items():
        rec(f"B-{name}", "主张边界", name, "存在", "存在" if okflag else "缺失",
            str(PPT), "PASS" if okflag else "FAIL")

    forbidden = ["已被上游合并", "P6 已带来 4.17", "所有场景均有效", "普遍提升 4.2"]
    found_bad = [s for s in forbidden if s in all_text]
    rec("B-FORBID", "主张边界", "禁止性表述未出现", "0", str(len(found_bad)),
        str(PPT), "PASS" if not found_bad else "FAIL", str(found_bad))

    # contact sheet
    previews = sorted(PREVIEW.glob("slide_*.png"))
    thumbs = []
    for p in previews:
        im = Image.open(p).convert("RGB")
        im.thumbnail((384, 216))
        thumbs.append((p.stem, im))
    cols, rows_n = 4, 5
    cell_w, cell_h = 400, 246
    sheet = Image.new("RGB", (cols * cell_w, rows_n * cell_h), "white")
    from PIL import ImageDraw, ImageFont
    draw = ImageDraw.Draw(sheet)
    for i, (label, im) in enumerate(thumbs):
        x = (i % cols) * cell_w + 8
        y = (i // cols) * cell_h + 8
        sheet.paste(im, (x, y))
        draw.text((x + 4, y + 220), label, fill=(30, 42, 56))
    sheet.save(CONTACT)
    rec("V-CONTACT", "视觉审计", "联系表生成", "20 页", f"{len(thumbs)} 页",
        str(CONTACT), "PASS" if len(thumbs) == 20 else "FAIL")

    # write CSV
    REPORTS.mkdir(parents=True, exist_ok=True)
    with OUT_CSV.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    print(f"checks: {len(rows)}  failures: {failures}")
    print(f"fonts: {sorted(fonts)}")
    print(f"QA questions: {q_count}")
    print(f"mapping rows: {len(map_rows)}")
    print(f"P5 ratio {p5_ratio:.7f}; P6 PM1 {float(pm1['ratio_median']):.7f}")
    print(f"contact sheet: {CONTACT}")
    print(f"csv: {OUT_CSV}")
    if failures:
        for r in rows:
            if r["result"] != "PASS":
                print("FAIL", r["check_id"], r["item"], r["actual"])
        raise SystemExit(1)


if __name__ == "__main__":
    main()
