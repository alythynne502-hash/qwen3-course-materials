"""P2-E: GPU offload sweep on the CUDA build, with real offload evidence.

E1 sweeps Qwen3-1.7B over -ngl 0..99, E2 sweeps Qwen3-0.6B at 0/25/50/75/max.
E3 runs a short llama-cli inference per condition to read the actual assigned
layers and buffer sizes printed by load_tensors. E4 computes speedups against
the same-build CUDA ngl=0 condition.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from benchmark_runner import (BenchmarkError, BenchmarkRunner, DEFAULT_CONFIG,
                              PROJECT_ROOT, resolve)
from performance_model import load_inputs, offload_weight_fraction

DEFAULT_OUTPUT = PROJECT_ROOT / "results/p2/offload"
FIGURES = PROJECT_ROOT / "results/p2/figures"

E1_LAYERS = [0, 4, 8, 12, 16, 20, 24, 28, 99]
E2_MODEL = "qwen3-0.6b"
E3_CONTEXT = 512
EVIDENCE_RAWS = DEFAULT_OUTPUT / "raw/evidence"

REPEATING_RE = re.compile(r"offloading (\d+) repeating layers to GPU")
OUTPUT_RE = re.compile(r"offloading output layer to GPU")
OFFLOADED_RE = re.compile(r"offloaded (\d+)/(\d+) layers to GPU")
MODEL_BUF_RE = re.compile(r"(\w+)\s+model buffer size =\s+([\d.]+) MiB")
KV_BUF_RE = re.compile(r"(\w+)\s+KV buffer size =\s+([\d.]+) MiB")


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def model_summaries() -> dict:
    path = PROJECT_ROOT / "results/p2/model/model_summary.json"
    return {m["model_id"]: m for m in json.loads(path.read_text(encoding="utf-8"))}


def get_model_offloadable_layers(summaries: dict) -> dict:
    # llama-model.cpp: n_gpu layers span [0, n_layer_all] where n_layer_all is
    # the output layer, so units = block_count + 1.
    return {model_id: meta["block_count"] + 1 for model_id, meta in summaries.items()}


def generate_offload_cases(summaries: dict) -> list[dict]:
    cases = []
    for ngl in E1_LAYERS:
        cases.append({
            "id": f"e1_17b_ngl{ngl}", "suite": "E1", "model_id": "qwen3-1.7b",
            "backend": "cuda", "n_gpu_layers": ngl,
        })
    k = summaries[E2_MODEL]["block_count"] + 1
    e2_layers = sorted({0, round(k * 0.25), round(k * 0.50), round(k * 0.75), 99})
    for ngl in e2_layers:
        cases.append({
            "id": f"e2_06b_ngl{ngl}", "suite": "E2", "model_id": E2_MODEL,
            "backend": "cuda", "n_gpu_layers": ngl,
        })
    return cases


def parse_offload_log(text: str) -> dict:
    model_buffers = {name: float(value) for name, value in MODEL_BUF_RE.findall(text)}
    kv_buffers = {name: float(value) for name, value in KV_BUF_RE.findall(text)}
    repeating = REPEATING_RE.search(text)
    offloaded = OFFLOADED_RE.search(text)
    cpu_model = sum(v for k, v in model_buffers.items() if not k.startswith("CUDA"))
    gpu_model = sum(v for k, v in model_buffers.items() if k.startswith("CUDA"))
    cpu_kv = sum(v for k, v in kv_buffers.items() if not k.startswith("CUDA"))
    gpu_kv = sum(v for k, v in kv_buffers.items() if k.startswith("CUDA"))
    fraction = gpu_model / (cpu_model + gpu_model) if cpu_model + gpu_model else None
    return {
        "actual_repeating_layers": int(repeating.group(1)) if repeating else None,
        "offload_output_layer": bool(OUTPUT_RE.search(text)),
        "actual_offloaded_units": int(offloaded.group(1)) if offloaded else None,
        "total_offloadable_layers": int(offloaded.group(2)) if offloaded else None,
        "cpu_model_buffer_mib": round(cpu_model, 2),
        "gpu_model_buffer_mib": round(gpu_model, 2),
        "cpu_kv_buffer_mib": round(cpu_kv, 2),
        "gpu_kv_buffer_mib": round(gpu_kv, 2),
        "model_buffers_by_backend": model_buffers,
        "kv_buffers_by_backend": kv_buffers,
        "actual_gpu_weight_storage_fraction": round(fraction, 6) if fraction else None,
        "parsed_ok": offloaded is not None and bool(model_buffers),
    }


def extract_actual_offload(config: dict, model_id: str, ngl: int,
                           tag: str) -> dict:
    cli = resolve(config["binaries"]["cuda_cli"])
    model_path = resolve(config["models"][model_id]["path"])
    command = [
        str(cli), "-m", str(model_path), "-ngl", str(ngl), "-t", "6",
        "-c", str(E3_CONTEXT), "-p", "Hello", "-n", "2", "-v",
    ]
    EVIDENCE_RAWS.mkdir(parents=True, exist_ok=True)
    log_path = EVIDENCE_RAWS / f"{tag}.log"
    result = subprocess.run(command, cwd=str(PROJECT_ROOT), capture_output=True,
                            text=True, encoding="utf-8", errors="replace",
                            timeout=int(config.get("timeout_seconds", 1800)))
    log_path.write_text((result.stdout or "") + "\n--- stderr ---\n" +
                        (result.stderr or ""), encoding="utf-8")
    parsed = parse_offload_log((result.stderr or "") + "\n" + (result.stdout or ""))
    parsed.update({
        "model_id": model_id, "requested_gpu_layers": ngl,
        "context_size": E3_CONTEXT, "evidence_command": command,
        "returncode": result.returncode, "log_file": str(log_path),
    })
    return parsed


def run_offload_sweep(runner: BenchmarkRunner, cases: list[dict]) -> tuple[list, list, list]:
    rows, raw, failures = [], [], []
    for case in cases:
        try:
            outcome = runner.run(case)
            records = outcome["records"]
            if len(records) != 2:
                raise BenchmarkError(f"{case['id']}: expected 2 records, got {len(records)}")
            for record in records:
                rows.append({
                    "condition_id": case["id"], "suite": case["suite"],
                    "model_id": case["model_id"],
                    "requested_gpu_layers": case["n_gpu_layers"],
                    "test_type": "pp" if record["n_prompt"] > 0 else "tg",
                    "threads": runner.config["defaults"]["threads"],
                    "n_prompt": record["n_prompt"], "n_gen": record["n_gen"],
                    "n_depth": record.get("n_depth"),
                    "avg_ts": record["avg_ts"], "stddev_ts": record["stddev_ts"],
                    "avg_ns": record["avg_ns"], "stddev_ns": record["stddev_ns"],
                    "repetitions": len(record.get("samples_ts", [])),
                    "samples_ts": ";".join(f"{v:.6f}" for v in record.get("samples_ts", [])),
                    "model_size": record.get("model_size"),
                    "build_commit": record.get("build_commit"),
                    "backends": record.get("backends"),
                    "no_op_offload": record.get("no_op_offload"),
                })
            raw.append(outcome["meta"])
            pp = next(r for r in records if r["n_prompt"] > 0)
            tg = next(r for r in records if r["n_gen"] > 0 and r["n_prompt"] == 0)
            print(f"[ok] {case['id']} pp={pp['avg_ts']:.2f} tg={tg['avg_ts']:.2f}",
                  flush=True)
        except Exception as exc:
            print(f"[fail] {case['id']}: {exc}", flush=True)
            failures.append({"condition_id": case["id"], "error": str(exc)})
    return rows, raw, failures


def calculate_offload_speedup(rows: list[dict]) -> None:
    base = {}
    for row in rows:
        if row["requested_gpu_layers"] == 0:
            base[(row["model_id"], row["test_type"])] = float(row["avg_ts"])
    for row in rows:
        reference = base.get((row["model_id"], row["test_type"]))
        row["speedup_vs_ngl0"] = round(float(row["avg_ts"]) / reference, 4) if reference else ""


def theory_fractions(summaries: dict, layers: list[int]) -> dict:
    _, inventory, _ = load_inputs(PROJECT_ROOT)
    fractions = {}
    for model_id, meta in summaries.items():
        rows = inventory[model_id]
        for ngl in layers:
            frac = offload_weight_fraction(rows, ngl, meta["block_count"])
            fractions[(model_id, ngl)] = frac["gpu_weight_fraction"]
    return fractions


def write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        return
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def evidence_rows(config: dict, cases: list[dict], summaries: dict,
                  unit_counts: dict, theory: dict) -> list[dict]:
    rows = []
    seen = set()
    for case in cases:
        key = (case["model_id"], case["n_gpu_layers"])
        if key in seen:
            continue
        seen.add(key)
        tag = f"{case['model_id']}_ngl{case['n_gpu_layers']}"
        parsed = extract_actual_offload(config, case["model_id"],
                                      case["n_gpu_layers"], tag)
        requested = case["n_gpu_layers"]
        actual = parsed["actual_offloaded_units"]
        note = ""
        if actual is None:
            note = "offload log lines not found; buffers only"
        elif actual != min(requested, unit_counts[case["model_id"]]):
            note = "requested value exceeds offloadable units"
        rows.append({
            "model_id": case["model_id"],
            "requested_gpu_layers": requested,
            "total_offloadable_layers": parsed["total_offloadable_layers"],
            "actual_offloaded_units": actual,
            "actual_repeating_layers": parsed["actual_repeating_layers"],
            "offload_output_layer": parsed["offload_output_layer"],
            "cpu_model_buffer_mib": parsed["cpu_model_buffer_mib"],
            "gpu_model_buffer_mib": parsed["gpu_model_buffer_mib"],
            "cpu_model_buffer_bytes": int(round(parsed["cpu_model_buffer_mib"] * 1024**2)),
            "gpu_model_buffer_bytes": int(round(parsed["gpu_model_buffer_mib"] * 1024**2)),
            "cpu_kv_buffer_mib": parsed["cpu_kv_buffer_mib"],
            "gpu_kv_buffer_mib": parsed["gpu_kv_buffer_mib"],
            "cpu_kv_buffer_bytes": int(round(parsed["cpu_kv_buffer_mib"] * 1024**2)),
            "gpu_kv_buffer_bytes": int(round(parsed["gpu_kv_buffer_mib"] * 1024**2)),
            "actual_gpu_weight_storage_fraction":
                parsed["actual_gpu_weight_storage_fraction"],
            "theory_gpu_weight_fraction": theory.get((case["model_id"], requested)),
            "requested_vs_actual_note": note,
            "context_size": parsed["context_size"],
            "model_buffers_by_backend":
                json.dumps(parsed["model_buffers_by_backend"]),
            "kv_buffers_by_backend": json.dumps(parsed["kv_buffers_by_backend"]),
            "evidence_command": " ".join(parsed["evidence_command"]),
            "log_file": parsed["log_file"],
            "returncode": parsed["returncode"],
            "parsed_ok": parsed["parsed_ok"],
        })
        print(f"[evidence] {tag} offloaded={actual} "
              f"gpu_weight={parsed['actual_gpu_weight_storage_fraction']}", flush=True)
    return rows


def plot_results(result_rows: list[dict], evidence: list[dict]) -> list[str]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    FIGURES.mkdir(parents=True, exist_ok=True)
    produced = []
    models = [("qwen3-1.7b", "Qwen3-1.7B"), ("qwen3-0.6b", "Qwen3-0.6B")]

    for test_type, name in ([("pp", "offload_pp_throughput"),
                            ("tg", "offload_tg_throughput")] if result_rows else []):
        fig, ax = plt.subplots(figsize=(7, 4.4))
        for model_id, label in models:
            pts = sorted((r["requested_gpu_layers"], float(r["avg_ts"]))
                         for r in result_rows
                         if r["model_id"] == model_id and r["test_type"] == test_type)
            if pts:
                ax.plot([p[0] for p in pts], [p[1] for p in pts], marker="o", label=label)
        ax.set_xlabel("requested -ngl (99 = max)")
        ax.set_ylabel("throughput (tokens/s)")
        ax.set_title(f"CUDA offload {test_type.upper()} throughput")
        ax.grid(alpha=0.3)
        ax.legend()
        path = FIGURES / f"{name}.png"
        fig.tight_layout()
        fig.savefig(path, dpi=140)
        plt.close(fig)
        produced.append(str(path))

    if result_rows:
        fig, axes = plt.subplots(1, 2, figsize=(10, 4.2), sharey=True)
        for ax, test_type in zip(axes, ("pp", "tg")):
            for model_id, label in models:
                pts = sorted((r["requested_gpu_layers"], float(r["speedup_vs_ngl0"]))
                             for r in result_rows
                             if r["model_id"] == model_id and r["test_type"] == test_type
                             and r["speedup_vs_ngl0"] != "")
                if pts:
                    ax.plot([p[0] for p in pts], [p[1] for p in pts], marker="o", label=label)
            ax.set_title(f"{test_type.upper()} speedup vs ngl=0")
            ax.set_xlabel("requested -ngl (99 = max)")
            ax.grid(alpha=0.3)
            ax.legend(fontsize=8)
        axes[0].set_ylabel("speedup (x)")
        path = FIGURES / "offload_speedup.png"
        fig.tight_layout()
        fig.savefig(path, dpi=140)
        plt.close(fig)
        produced.append(str(path))

    if evidence:
        fig, axes = plt.subplots(1, 2, figsize=(11, 4.4))
        for ax, (model_id, label) in zip(axes, models):
            rows = sorted((r for r in evidence if r["model_id"] == model_id),
                          key=lambda r: r["requested_gpu_layers"])
            labels = [str(r["requested_gpu_layers"]) for r in rows]
            cpu = [r["cpu_model_buffer_mib"] for r in rows]
            gpu = [r["gpu_model_buffer_mib"] for r in rows]
            x = range(len(rows))
            ax.bar(x, cpu, label="CPU model buffer")
            ax.bar(x, gpu, bottom=cpu, label="GPU model buffer")
            ax.set_xticks(list(x))
            ax.set_xticklabels(labels)
            ax.set_xlabel("requested -ngl")
            ax.set_ylabel("model buffer (MiB)")
            ax.set_title(label)
            ax.grid(axis="y", alpha=0.3)
            ax.legend(fontsize=8)
        path = FIGURES / "offload_weight_distribution.png"
        fig.tight_layout()
        fig.savefig(path, dpi=140)
        plt.close(fig)
        produced.append(str(path))
    return produced


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="P2-E GPU offload experiments")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG))
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT))
    parser.add_argument("--conditions", help="comma-separated condition ids")
    parser.add_argument("--skip-evidence", action="store_true")
    parser.add_argument("--evidence-only", action="store_true")
    args = parser.parse_args(argv)

    config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    output_dir = Path(args.output_dir)
    (output_dir / "raw").mkdir(parents=True, exist_ok=True)
    runner = BenchmarkRunner(config, output_dir)

    summaries = model_summaries()
    units = get_model_offloadable_layers(summaries)
    cases = generate_offload_cases(summaries)
    wanted = set(args.conditions.split(",")) if args.conditions else None
    if wanted:
        cases = [c for c in cases if c["id"] in wanted]

    result_rows, evidence, failures = [], [], []
    started = utc_now()
    if not args.evidence_only:
        result_rows, raw, failures = run_offload_sweep(runner, cases)
        calculate_offload_speedup(result_rows)
        write_csv(output_dir / "offload_results.csv", result_rows)
        (output_dir / "run_manifest.json").write_text(
            json.dumps({"started_utc": started, "finished_utc": utc_now(),
                        "offloadable_units": units, "runs": raw,
                        "failures": failures}, ensure_ascii=False, indent=2),
            encoding="utf-8")
    if not args.skip_evidence:
        theory = theory_fractions(summaries, sorted({c["n_gpu_layers"] for c in cases}))
        evidence = evidence_rows(config, cases, summaries, units, theory)
        write_csv(output_dir / "offload_evidence.csv", evidence)

    figures = plot_results(result_rows, evidence)
    if result_rows:
        for test_type in ("pp", "tg"):
            base = next((r for r in result_rows if r["model_id"] == "qwen3-1.7b"
                         and r["test_type"] == test_type
                         and r["requested_gpu_layers"] == 0), None)
            max_row = max((r for r in result_rows if r["model_id"] == "qwen3-1.7b"
                           and r["test_type"] == test_type),
                          key=lambda r: r["requested_gpu_layers"])
            if base:
                print(f"1.7B {test_type}: ngl0={base['avg_ts']:.2f} "
                      f"max={max_row['avg_ts']:.2f} "
                      f"speedup={max_row['speedup_vs_ngl0']}")
    print(f"result_rows={len(result_rows)} evidence={len(evidence)} "
          f"failures={len(failures)} figures={len(figures)}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
