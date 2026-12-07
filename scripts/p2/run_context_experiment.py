"""P2-F: prefill length, decode depth, generation length, and KV cache checks.

F1 uses -p L -n 0 (PP instance only; verified in llama-bench.cpp: n_gen==0
instances are skipped). F2 uses -p 0 -n 128 -d D: llama-bench clears memory,
prefills D tokens untimed, caches the sequence state, then times a real decode
from depth D (llama-bench.cpp depth-run block). F3 fixes the starting depth at
512 tokens. F4 repeats PP/TG on the 0.6B model. F5 reads the preallocated KV
buffers and K/V types from llama-cli load logs; those are capacities, not live
token usage.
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
from performance_model import estimate_kv_cache_bytes, model_params

DEFAULT_OUTPUT = PROJECT_ROOT / "results/p2/context"
FIGURES = PROJECT_ROOT / "results/p2/figures"

PREFILL_LENGTHS = [128, 512, 1024, 2048, 4096]
DEPTHS = [128, 512, 1024, 2048, 4096]
GEN_LENGTHS = [32, 64, 128, 256]
F3_DEPTH = 512
F4_CONTEXTS = [128, 1024, 4096]
PREFILL_MODES_17B = [("cuda", 0), ("cuda", 8), ("cuda", 99)]
MODES_17B = [("cpu", 0), ("cuda", 8), ("cuda", 99)]
MODES_06B = [("cpu", 0), ("cuda", 99)]

KV_CONDITIONS = [
    ("qwen3-1.7b", "cpu", 0, 1024),
    ("qwen3-1.7b", "cpu", 0, 4096),
    ("qwen3-1.7b", "cuda", 0, 4096),
    ("qwen3-1.7b", "cuda", 8, 4096),
    ("qwen3-1.7b", "cuda", 99, 1024),
    ("qwen3-1.7b", "cuda", 99, 4096),
    ("qwen3-0.6b", "cpu", 0, 4096),
    ("qwen3-0.6b", "cuda", 99, 4096),
]

KV_BUFFER_RE = re.compile(r"(\w+)\s+KV buffer size =\s+([\d.]+) MiB")
KV_TYPE_RE = re.compile(r"K \((\w+)\).*?V \((\w+)\)")
KV_CELLS_RE = re.compile(r"size =\s+[\d.]+ MiB \(\s*(\d+) cells, +(\d+) layers, +(\d+)/(\d+) seqs\)")
PROMPT_EVAL_RE = re.compile(r"prompt eval time =\s+([\d.]+) ms\s*/\s*(\d+) tokens")
GEN_EVAL_RE = re.compile(r"(?<!prompt )eval time =\s+([\d.]+) ms\s*/\s*(\d+) (?:runs|tokens?)")


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def generate_prefill_cases() -> list[dict]:
    return [{
        "id": f"f1_17b_ngl{ngl}_p{length}", "suite": "prefill",
        "model_id": "qwen3-1.7b", "backend": backend, "n_gpu_layers": ngl,
        "n_prompt": length, "n_gen": 0, "n_depth": 0,
        "requested_context": length,
    } for backend, ngl in PREFILL_MODES_17B for length in PREFILL_LENGTHS]


def generate_decode_depth_cases() -> list[dict]:
    return [{
        "id": f"f2_17b_{backend}_ngl{ngl}_d{depth}", "suite": "decode_depth",
        "model_id": "qwen3-1.7b", "backend": backend, "n_gpu_layers": ngl,
        "n_prompt": 0, "n_gen": 128, "n_depth": depth,
        "requested_context": depth + 128,
    } for backend, ngl in MODES_17B for depth in DEPTHS]


def generate_generation_cases() -> list[dict]:
    cases = []
    for ngl in (0, 99):
        for gen in GEN_LENGTHS:
            cases.append({
                "id": f"f3_17b_ngl{ngl}_g{gen}", "suite": "generation",
                "model_id": "qwen3-1.7b", "backend": "cuda", "n_gpu_layers": ngl,
                "n_prompt": 0, "n_gen": gen, "n_depth": F3_DEPTH,
                "requested_context": F3_DEPTH + gen,
            })
    return cases


def generate_06b_cases() -> list[dict]:
    cases = []
    for backend, ngl in MODES_06B:
        for ctx in F4_CONTEXTS:
            cases.append({
                "id": f"f4_06b_{backend}_ngl{ngl}_p{ctx}", "suite": "06b",
                "model_id": "qwen3-0.6b", "backend": backend, "n_gpu_layers": ngl,
                "n_prompt": ctx, "n_gen": 0, "n_depth": 0,
                "requested_context": ctx, "measure": "pp",
            })
            cases.append({
                "id": f"f4_06b_{backend}_ngl{ngl}_d{ctx}", "suite": "06b",
                "model_id": "qwen3-0.6b", "backend": backend, "n_gpu_layers": ngl,
                "n_prompt": 0, "n_gen": 128, "n_depth": ctx,
                "requested_context": ctx + 128, "measure": "tg",
            })
    return cases


def run_cases(runner: BenchmarkRunner, cases: list[dict], failures: list[dict]) -> list[dict]:
    rows, raw = [], []
    for case in cases:
        try:
            outcome = runner.run(case)
            records = outcome["records"]
            if len(records) != 1:
                raise BenchmarkError(
                    f"{case['id']}: expected exactly 1 record, got {len(records)}")
            record = records[0]
            rows.append({
                "condition_id": case["id"], "suite": case["suite"],
                "model_id": case["model_id"], "backend": case["backend"],
                "n_gpu_layers": case["n_gpu_layers"],
                "requested_context": case["requested_context"],
                "n_prompt": record["n_prompt"], "n_gen": record["n_gen"],
                "n_depth": record.get("n_depth"),
                "threads": record.get("n_threads"),
                "avg_ts": record["avg_ts"], "stddev_ts": record["stddev_ts"],
                "avg_ns": record["avg_ns"], "stddev_ns": record["stddev_ns"],
                "avg_ms": round(record["avg_ns"] / 1e6, 3),
                "repetitions": len(record.get("samples_ts", [])),
                "samples_ts": ";".join(f"{v:.6f}" for v in record.get("samples_ts", [])),
                "model_size": record.get("model_size"),
                "build_commit": record.get("build_commit"),
                "no_op_offload": record.get("no_op_offload"),
            })
            raw.append(outcome["meta"])
            print(f"[ok] {case['id']} ts={record['avg_ts']:.2f}", flush=True)
        except Exception as exc:
            print(f"[fail] {case['id']}: {exc}", flush=True)
            failures.append({"condition_id": case["id"], "error": str(exc)})
    return rows, raw


def write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        return
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def extract_kv_cache_metrics(config: dict, summaries: dict,
                             failures: list[dict]) -> list[dict]:
    rows = []
    raw_dir = DEFAULT_OUTPUT / "raw/kv"
    raw_dir.mkdir(parents=True, exist_ok=True)
    cli = resolve(config["binaries"]["cuda_cli"])
    for model_id, backend, ngl, capacity in KV_CONDITIONS:
        tag = f"kv_{model_id}_{backend}_ngl{ngl}_c{capacity}"
        model_path = resolve(config["models"][model_id]["path"])
        command = [
            str(cli), "-m", str(model_path), "-ngl", str(ngl), "-t", "6",
            "-c", str(capacity), "-p", "The quick brown fox jumps over the lazy dog.",
            "-n", "2", "-v",
        ]
        try:
            result = subprocess.run(command, cwd=str(PROJECT_ROOT),
                                    capture_output=True, text=True,
                                    encoding="utf-8", errors="replace",
                                    timeout=int(config.get("timeout_seconds", 1800)))
            log_path = raw_dir / f"{tag}.log"
            log_path.write_text((result.stdout or "") + "\n--- stderr ---\n" +
                                (result.stderr or ""), encoding="utf-8")
            text = (result.stderr or "") + "\n" + (result.stdout or "")
            buffers = {name: float(value) for name, value in KV_BUFFER_RE.findall(text)}
            kv_types = KV_TYPE_RE.search(text)
            cells = KV_CELLS_RE.search(text)
            prompt = PROMPT_EVAL_RE.search(text)
            gen = GEN_EVAL_RE.search(text)
            cpu_bytes = sum(v for k, v in buffers.items()
                            if not k.startswith("CUDA")) * 1024**2
            gpu_bytes = sum(v for k, v in buffers.items()
                            if k.startswith("CUDA")) * 1024**2
            params = model_params(summaries[model_id])
            theory = estimate_kv_cache_bytes(params, capacity)
            prompt_tokens = int(prompt.group(2)) if prompt else None
            gen_tokens = int(gen.group(2)) if gen else None
            depth = (prompt_tokens or 0) + (gen_tokens or 0) if prompt_tokens else None
            rows.append({
                "condition_id": tag, "model_id": model_id, "backend": backend,
                "n_gpu_layers": ngl, "configured_context_capacity": capacity,
                "kv_cells": int(cells.group(1)) if cells else None,
                "kv_layers_logged": int(cells.group(2)) if cells else None,
                "kv_type_k": kv_types.group(1) if kv_types else None,
                "kv_type_v": kv_types.group(2) if kv_types else None,
                "actual_prompt_tokens": prompt_tokens,
                "actual_generated_tokens": gen_tokens,
                "actual_context_depth": depth,
                "theoretical_kv_bytes": theory,
                "actual_allocated_kv_bytes": int(round(cpu_bytes + gpu_bytes)),
                "cpu_kv_bytes": int(round(cpu_bytes)),
                "gpu_kv_bytes": int(round(gpu_bytes)),
                "actual_allocated_kv_mib": round((cpu_bytes + gpu_bytes) / 1024**2, 2),
                "theoretical_kv_mib": round(theory / 1024**2, 2),
                "kv_buffers_by_backend": json.dumps(buffers),
                "note": "actual_allocated is the preallocated KV capacity for -c; "
                        "it is not live token usage",
                "command": " ".join(command), "returncode": result.returncode,
                "log_file": str(log_path),
            })
            print(f"[kv] {tag} buffers={buffers} type={kv_types.groups() if kv_types else None}",
                  flush=True)
        except Exception as exc:
            print(f"[fail] {tag}: {exc}", flush=True)
            failures.append({"condition_id": tag, "error": str(exc)})
    return rows


def plot_results(prefill: list[dict], depth: list[dict], generation: list[dict],
                 kv_rows: list[dict]) -> list[str]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    FIGURES.mkdir(parents=True, exist_ok=True)
    produced = []

    if prefill:
        fig, ax = plt.subplots(figsize=(7, 4.4))
        for ngl in (0, 8, 99):
            pts = sorted((r["requested_context"], float(r["avg_ts"])) for r in prefill
                         if r["n_gpu_layers"] == ngl)
            if pts:
                ax.plot([p[0] for p in pts], [p[1] for p in pts], marker="o",
                        label=f"ngl={ngl}")
        ax.set_xlabel("prompt length (tokens)")
        ax.set_ylabel("prefill throughput (tokens/s)")
        ax.set_title("Qwen3-1.7B prefill throughput vs prompt length (CUDA build)")
        ax.grid(alpha=0.3)
        ax.legend()
        fig.tight_layout()
        path = FIGURES / "prefill_length_throughput.png"
        fig.savefig(path, dpi=140)
        plt.close(fig)
        produced.append(str(path))

        fig, ax = plt.subplots(figsize=(7, 4.4))
        for ngl in (0, 8, 99):
            pts = sorted((r["requested_context"], float(r["avg_ms"])) for r in prefill
                         if r["n_gpu_layers"] == ngl)
            if pts:
                ax.plot([p[0] for p in pts], [p[1] for p in pts], marker="o",
                        label=f"ngl={ngl}")
        ax.set_xlabel("prompt length (tokens)")
        ax.set_ylabel("prefill latency (ms, one repetition)")
        ax.set_title("Qwen3-1.7B prefill latency vs prompt length")
        ax.grid(alpha=0.3)
        ax.legend()
        fig.tight_layout()
        path = FIGURES / "prefill_length_latency.png"
        fig.savefig(path, dpi=140)
        plt.close(fig)
        produced.append(str(path))

    if depth:
        fig, ax = plt.subplots(figsize=(7, 4.4))
        for key, label, style in (("cpu", "CPU only", "tab:blue"),
                                  ("8", "CUDA ngl=8", "tab:orange"),
                                  ("99", "CUDA ngl=99", "tab:green")):
            pts = sorted((r["requested_context"] - 128, float(r["avg_ts"])) for r in depth
                         if str(r["n_gpu_layers"]) == key)
            if pts:
                ax.plot([p[0] for p in pts], [p[1] for p in pts], marker="o", label=label)
        ax.set_xlabel("context depth before decode (tokens)")
        ax.set_ylabel("decode throughput (tokens/s)")
        ax.set_title("Qwen3-1.7B decode throughput vs context depth")
        ax.grid(alpha=0.3)
        ax.legend()
        fig.tight_layout()
        path = FIGURES / "decode_context_depth.png"
        fig.savefig(path, dpi=140)
        plt.close(fig)
        produced.append(str(path))

    if generation:
        fig, ax = plt.subplots(figsize=(7, 4.4))
        for ngl in (0, 99):
            pts = sorted((r["n_gen"], float(r["avg_ts"])) for r in generation
                         if r["n_gpu_layers"] == ngl)
            if pts:
                ax.plot([p[0] for p in pts], [p[1] for p in pts], marker="o",
                        label=f"ngl={ngl}")
        ax.set_xlabel("generated tokens")
        ax.set_ylabel("generation throughput (tokens/s)")
        ax.set_title(f"Qwen3-1.7B generation throughput vs length (depth {F3_DEPTH})")
        ax.grid(alpha=0.3)
        ax.legend()
        fig.tight_layout()
        path = FIGURES / "generation_length_throughput.png"
        fig.savefig(path, dpi=140)
        plt.close(fig)
        produced.append(str(path))

    if kv_rows:
        labels = [r["condition_id"].replace("kv_", "").replace("_", "\n")
                  for r in kv_rows]
        theory = [r["theoretical_kv_mib"] for r in kv_rows]
        actual = [r["actual_allocated_kv_mib"] for r in kv_rows]
        x = range(len(kv_rows))
        fig, ax = plt.subplots(figsize=(11, 4.8))
        ax.bar([i - 0.2 for i in x], theory, width=0.4, label="theoretical (f16)")
        ax.bar([i + 0.2 for i in x], actual, width=0.4, label="preallocated (log)")
        ax.set_xticks(list(x))
        ax.set_xticklabels(labels, fontsize=7)
        ax.set_ylabel("KV cache (MiB)")
        ax.set_title("KV cache: theoretical vs preallocated buffer")
        ax.grid(axis="y", alpha=0.3)
        ax.legend()
        fig.tight_layout()
        path = FIGURES / "kv_cache_theory_vs_actual.png"
        fig.savefig(path, dpi=140)
        plt.close(fig)
        produced.append(str(path))
    return produced


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="P2-F context experiments")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG))
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT))
    parser.add_argument("--suite", default="all",
                        choices=["all", "prefill", "decode", "generation", "06b", "kv"])
    args = parser.parse_args(argv)

    config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    output_dir = Path(args.output_dir)
    (output_dir / "raw").mkdir(parents=True, exist_ok=True)
    runner = BenchmarkRunner(config, output_dir)
    summaries = {m["model_id"]: m for m in json.loads(
        (PROJECT_ROOT / "results/p2/model/model_summary.json").read_text(encoding="utf-8"))}

    failures: list[dict] = []
    manifest = {"started_utc": utc_now(), "runs": [], "failures": failures,
                "depth_semantics": "llama-bench -d D prefills D tokens untimed, "
                                   "stores the sequence state, then times decode from depth D"}
    produced = []

    if args.suite in ("all", "prefill"):
        rows, raw = run_cases(runner, generate_prefill_cases(), failures)
        write_csv(output_dir / "prefill_length_results.csv", rows)
        manifest["runs"] += raw
        produced.append(("prefill", rows))
    if args.suite in ("all", "decode"):
        rows, raw = run_cases(runner, generate_decode_depth_cases(), failures)
        write_csv(output_dir / "decode_depth_results.csv", rows)
        manifest["runs"] += raw
        produced.append(("depth", rows))
    if args.suite in ("all", "generation"):
        rows, raw = run_cases(runner, generate_generation_cases(), failures)
        write_csv(output_dir / "generation_length_results.csv", rows)
        manifest["runs"] += raw
        produced.append(("generation", rows))
    if args.suite in ("all", "06b"):
        rows, raw = run_cases(runner, generate_06b_cases(), failures)
        write_csv(output_dir / "aux_06b_results.csv", rows)
        manifest["runs"] += raw
    kv_rows = []
    if args.suite in ("all", "kv"):
        kv_rows = extract_kv_cache_metrics(config, summaries, failures)
        write_csv(output_dir / "kv_cache_results.csv", kv_rows)

    data = dict(produced)
    figures = plot_results(data.get("prefill", []), data.get("depth", []),
                           data.get("generation", []), kv_rows)
    manifest.update({"finished_utc": utc_now(), "figures": figures})
    (output_dir / "run_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"failures={len(failures)} figures={len(figures)}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
