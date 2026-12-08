"""Run P3-G weight x KV joint performance and quality experiments.

Q4_K_M joint conditions are exactly the E2 conditions and reuse the E2 raw
process results. F16 weight conditions are added only to make the four-cell
interaction comparison possible at the same depth and batch protocol.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import random
import statistics
from pathlib import Path

import p3_benchmark
import run_quality_evaluation as quality

ROOT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = ROOT.parent
BACKENDS = {"cpu": 0, "cuda_ngl99": 99}


def condition_id(quant: str, backend: str, kv: str, depth: int) -> str:
    if quant == "Q4_K_M":
        return f"kv-17b-Q4_K_M-{backend}-{kv}-tg128_d{depth}"
    return f"g-17b-{quant}-{backend}-{kv}-tg128_d{depth}"


def perf_conditions(config: dict, variants: dict, pass_index: int) -> list[dict]:
    spec = config["joint_experiment"]
    kv_by_id = {kv["id"]: kv for kv in config["kv_variants"]}
    conditions = []
    for quant in list(spec["primary_quantizations"]) + ["F16"]:
        kv_ids = spec["kv_variants"]
        for backend in ("cpu", "cuda_ngl99"):
            for kv_id in kv_ids:
                kv = kv_by_id[kv_id]
                for depth in spec["depths"]:
                    conditions.append({
                        "id": condition_id(quant, backend, kv_id, depth),
                        "experiment": "G", "model_id": "qwen3-1.7b",
                        "quantization": quant, "backend": backend,
                        "n_gpu_layers": BACKENDS[backend],
                        "workload": f"tg128_d{depth}", "n_prompt": 0,
                        "n_gen": 128, "n_depth": depth,
                        "type_k": kv["type_k"], "type_v": kv["type_v"],
                        "flash_attn": "on", "pass_index": pass_index,
                        "batch_id": f"g-pass{pass_index}",
                    })
    return conditions


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows([{k: row.get(k) for k in fields} for row in rows])


def interaction_analysis(rows: list[dict], config: dict) -> list[dict]:
    groups: dict[tuple, list[dict]] = {}
    for row in rows:
        if row["status"] != "ok" or not row.get("avg_ts"):
            continue
        groups.setdefault((row["backend"], row["n_depth"]), []).append(row)

    def median_ts(backend, depth, quant, type_k, type_v):
        values = [r["avg_ts"] for r in groups.get((backend, depth), [])
                  if r["quantization"] == quant and r["type_k"] == type_k
                  and r["type_v"] == type_v]
        return statistics.median(values) if len(values) >= config["process_passes"] else None

    results = []
    kv_by_id = {kv["id"]: kv for kv in config["kv_variants"]}
    for quant in config["joint_experiment"]["primary_quantizations"]:
        for kv_id in config["joint_experiment"]["kv_variants"]:
            if kv_id == "kv_f16":
                continue
            kv = kv_by_id[kv_id]
            for backend in ("cpu", "cuda_ngl99"):
                for depth in config["joint_experiment"]["depths"]:
                    t00 = median_ts(backend, depth, "F16", "f16", "f16")
                    t10 = median_ts(backend, depth, quant, "f16", "f16")
                    t01 = median_ts(backend, depth, "F16", kv["type_k"],
                                    kv["type_v"])
                    t11 = median_ts(backend, depth, quant, kv["type_k"],
                                    kv["type_v"])
                    ratio = None
                    if None not in (t00, t10, t01, t11) and t10 and t01:
                        ratio = t11 * t00 / (t10 * t01)
                    results.append({
                        "weight_quantization": quant, "kv_variant": kv_id,
                        "backend": backend, "n_depth": depth,
                        "T00_f16_weight_f16_kv_ts": t00,
                        "T10_quant_weight_f16_kv_ts": t10,
                        "T01_f16_weight_quant_kv_ts": t01,
                        "T11_quant_weight_quant_kv_ts": t11,
                        "interaction_ratio": ratio,
                        "status": "ok" if ratio is not None else "incomplete",
                        "note": ("descriptive only; throughput medians from "
                                 "three paired process passes"),
                    })
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default=str(ROOT / "configs/p3/experiment_config.json"))
    parser.add_argument("--quality-config", default=str(ROOT / "configs/p3/quality_config.json"))
    parser.add_argument("--variants", default=str(ROOT / "configs/p3/model_variants.json"))
    parser.add_argument("--passes", type=int, default=None)
    parser.add_argument("--skip-quality", action="store_true")
    parser.add_argument("--no-reuse", action="store_true")
    args = parser.parse_args(argv)
    config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    variants = json.loads(Path(args.variants).read_text(encoding="utf-8"))
    passes = args.passes if args.passes is not None else int(config["process_passes"])
    out_dir = ROOT / "results/p3/joint"
    joint_bench = p3_benchmark.P3Benchmark(config, variants, out_dir)
    kv_bench = p3_benchmark.P3Benchmark(config, variants, ROOT / "results/p3/kv")
    rows = []
    for pass_index in range(passes):
        conditions = perf_conditions(config, variants, pass_index)
        random.Random(int(config["seed"]) + pass_index).shuffle(conditions)
        print(f"== G performance pass {pass_index + 1}/{passes}: "
              f"{len(conditions)} conditions", flush=True)
        for index, condition in enumerate(conditions, 1):
            bench = kv_bench if condition["quantization"] == "Q4_K_M" else joint_bench
            try:
                outcome = bench.run(condition, reuse=not args.no_reuse)
                rows.extend(outcome["rows"])
                state = "reused" if outcome["meta"].get("reused") else "ok"
                print(f"  [{state} {index}/{len(conditions)}] "
                      f"{condition['id']}", flush=True)
            except Exception as exc:
                meta = {"error": f"{type(exc).__name__}: {exc}"}
                rows.append(p3_benchmark.P3Benchmark.failure_row(
                    condition, meta, "", ""))
                print(f"  [fail {index}/{len(conditions)}] "
                      f"{condition['id']}: {exc}", flush=True)
    write_csv(out_dir / "joint_performance.csv", rows, p3_benchmark.RESULT_FIELDS)
    interactions = interaction_analysis(rows, config)
    write_csv(out_dir / "interaction_analysis.csv", interactions, list(interactions[0])
              if interactions else ["status"])

    failed = [r for r in rows if r["status"] != "ok"]
    quality_failed = 0
    if not args.skip_quality:
        quality_config = json.loads(Path(args.quality_config).read_text(encoding="utf-8"))
        quality_config["timeout_seconds"] = 7200
        quality_config["perplexity_binaries"] = {
            build: str(Path(path).with_name("llama-perplexity.exe"))
            for build, path in config["binaries"].items()}
        quality_variants = variants
        raw_dir = ROOT / "results/p3/joint/quality_raw"
        conditions = []
        kv_by_id = {kv["id"]: kv for kv in config["kv_variants"]}
        for quant in config["joint_experiment"]["primary_quantizations"]:
            for kv_id in config["joint_experiment"]["kv_variants"]:
                kv = kv_by_id[kv_id]
                conditions.append({
                    "condition_id": f"gq-17b-{quant}-{kv['id']}-c4096",
                    "experiment": "G", "model_id": "qwen3-1.7b",
                    "quantization": quant, "backend": "cuda_ngl99",
                    "context_length": 4096, "type_k": kv["type_k"],
                    "type_v": kv["type_v"],
                    "flash_attn": quality_config["flash_attn"],
                })
        quality_rows = []
        print(f"== G quality: {len(conditions)} conditions", flush=True)
        for index, condition in enumerate(conditions, 1):
            row = quality.evaluate(condition, quality_config, quality_variants,
                                   raw_dir)
            quality_rows.append(row)
            if row["status"] != "ok":
                quality_failed += 1
            print(f"  [{row['status']} {index}/{len(conditions)}] "
                  f"{row['condition_id']} ppl={row['ppl']}", flush=True)
        write_csv(out_dir / "joint_quality.csv", quality_rows, quality.FIELDS)
        (out_dir / "joint_quality.json").write_text(
            json.dumps(quality_rows, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"G: {len(rows)} performance rows, {len(failed)} failed; "
          f"{len(interactions)} interactions; quality failures={quality_failed}",
          flush=True)
    return 1 if failed or quality_failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
