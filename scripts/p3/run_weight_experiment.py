"""Run P3-D weight-quantization experiments (D1, D2 and D3).

Conditions are canonical so D2/D3 can reuse an exactly identical D1 process
result instead of pretending it was measured again. Every pass is a separate
process; condition order is deterministically shuffled per pass.
"""
from __future__ import annotations

import argparse
import csv
import json
import random
from pathlib import Path

import p3_benchmark

ROOT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = ROOT.parent
BACKENDS = {"cpu": 0, "cuda_ngl99": 99, "cuda_ngl8": 8, "cuda_ngl0": 0}


def short_model(model_id: str) -> str:
    return {"qwen3-1.7b": "17b", "qwen3-0.6b": "06b"}.get(model_id, model_id)


def condition_id(model_id: str, quant: str, backend: str, workload: str) -> str:
    return f"wgt-{short_model(model_id)}-{quant}-{backend}-{workload}"


def base_condition(experiment: str, model_id: str, quant: str, backend: str,
                   workload: str, n_prompt: int, n_gen: int,
                   n_depth: int, pass_index: int, batch_id: str) -> dict:
    return {
        "id": condition_id(model_id, quant, backend, workload),
        "experiment": experiment,
        "model_id": model_id,
        "quantization": quant,
        "backend": backend,
        "n_gpu_layers": BACKENDS[backend],
        "workload": workload,
        "n_prompt": n_prompt, "n_gen": n_gen, "n_depth": n_depth,
        "type_k": "f16", "type_v": "f16", "flash_attn": "on",
        "pass_index": pass_index, "batch_id": batch_id,
    }


def d1_conditions(config: dict, pass_index: int) -> list[dict]:
    conditions = []
    for model in config["_variants"]["models"]:
        for quant in model["target_quantizations"]:
            for backend in ("cpu", "cuda_ngl99"):
                conditions.append(base_condition(
                    "D1", model["model_id"], quant, backend, "pp512", 512, 0, 0,
                    pass_index, f"d1-pass{pass_index}"))
                conditions.append(base_condition(
                    "D1", model["model_id"], quant, backend, "tg128_d0", 0, 128, 0,
                    pass_index, f"d1-pass{pass_index}"))
    return conditions


def d2_conditions(config: dict, pass_index: int) -> list[dict]:
    spec = config["weight_experiment"]
    conditions = []
    for quant in spec["context_quantizations"]:
        for backend in ("cpu", "cuda_ngl99"):
            for length in spec["context_prefills"]:
                conditions.append(base_condition(
                    "D2", "qwen3-1.7b", quant, backend, f"pp{length}",
                    length, 0, 0, pass_index, f"d2-pass{pass_index}"))
            for depth in spec["context_depths"]:
                conditions.append(base_condition(
                    "D2", "qwen3-1.7b", quant, backend, f"tg128_d{depth}",
                    0, 128, depth, pass_index, f"d2-pass{pass_index}"))
    return conditions


def d3_conditions(config: dict, pass_index: int) -> list[dict]:
    spec = config["weight_experiment"]
    conditions = []
    for quant in spec["offload_quantizations"]:
        for ngl in spec["offload_ngl"]:
            backend = "cuda_ngl99" if ngl == 99 else f"cuda_ngl{ngl}"
            for workload, n_prompt, n_gen in (
                    ("pp512", 512, 0), ("tg128_d0", 0, 128)):
                conditions.append(base_condition(
                    "D3", "qwen3-1.7b", quant, backend, workload,
                    n_prompt, n_gen, 0, pass_index, f"d3-pass{pass_index}"))
    return conditions


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=p3_benchmark.RESULT_FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def run_experiment(name: str, builder, passes: int, seed: int,
                   config: dict, variants: dict, bench_dir: Path,
                   reuse: bool) -> list[dict]:
    bench = p3_benchmark.P3Benchmark(config, variants, bench_dir)
    all_rows = []
    for pass_index in range(passes):
        conditions = builder(config, pass_index)
        random.Random(seed + pass_index).shuffle(conditions)
        print(f"== {name} pass {pass_index + 1}/{passes}: "
              f"{len(conditions)} conditions", flush=True)
        for index, condition in enumerate(conditions, 1):
            try:
                outcome = bench.run(condition, reuse=reuse)
                all_rows.extend(outcome["rows"])
                state = "reused" if outcome["meta"].get("reused") else "ok"
                print(f"  [{state} {index}/{len(conditions)}] "
                      f"{condition['id']} p{pass_index}", flush=True)
            except Exception as exc:
                meta = {"started_utc": None, "finished_utc": None,
                        "duration_s": None, "error": f"{type(exc).__name__}: {exc}"}
                all_rows.append(p3_benchmark.P3Benchmark.failure_row(
                    condition, meta, "", ""))
                print(f"  [fail {index}/{len(conditions)}] "
                      f"{condition['id']}: {exc}", flush=True)
    return all_rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default=str(ROOT / "configs/p3/experiment_config.json"))
    parser.add_argument("--variants", default=str(ROOT / "configs/p3/model_variants.json"))
    parser.add_argument("--passes", type=int, default=None)
    parser.add_argument("--only", choices=["D1", "D2", "D3"])
    parser.add_argument("--no-reuse", action="store_true")
    args = parser.parse_args(argv)

    config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    variants = json.loads(Path(args.variants).read_text(encoding="utf-8"))
    config["_variants"] = variants
    passes = args.passes if args.passes is not None else int(config["process_passes"])
    seed = int(config["seed"])
    out_dir = ROOT / "results/p3/weight"
    bench = out_dir
    plans = [("D1", d1_conditions, "weight_performance.csv"),
             ("D2", d2_conditions, "context_performance.csv"),
             ("D3", d3_conditions, "offload_performance.csv")]
    failures = 0
    for name, builder, filename in plans:
        if args.only and args.only != name:
            continue
        rows = run_experiment(name, builder, passes, seed, config, variants,
                              bench, not args.no_reuse)
        write_csv(out_dir / filename, rows)
        failed = [r for r in rows if r["status"] != "ok"]
        failures += len(failed)
        print(f"{name}: {len(rows)} rows, {len(failed)} failed, "
              f"written to {out_dir / filename}", flush=True)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
