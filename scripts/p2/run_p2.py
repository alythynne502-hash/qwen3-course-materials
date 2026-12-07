"""Unified P2 entry point.

Stages map to the standalone scripts. run_p2 refuses to overwrite an existing
stage output unless --resume (skip if present) or --force is given, so raw
measurements are not silently replaced.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PY = sys.executable
SCRIPTS = PROJECT_ROOT / "scripts/p2"

STAGES = {
    "inspect": [
        [PY, str(SCRIPTS / "inspect_model.py")],
        [PY, str(SCRIPTS / "inspect_hardware.py")],
    ],
    "theory": [[PY, str(SCRIPTS / "performance_model.py")]],
    "reference": [[PY, str(SCRIPTS / "run_reference_experiment.py")]],
    "cpu": [[PY, str(SCRIPTS / "run_cpu_experiment.py")]],
    "offload": [[PY, str(SCRIPTS / "run_offload_experiment.py")]],
    "context": [[PY, str(SCRIPTS / "run_context_experiment.py")]],
    "microbench": [[PY, str(SCRIPTS / "run_hardware_microbench.py")]],
    "resource": [[PY, str(SCRIPTS / "run_resource_experiment.py")]],
    "analyze": [[PY, str(SCRIPTS / "analyze_results.py")]],
    "plot": [[PY, str(SCRIPTS / "plot_results.py")]],
}

MODEL_CASES = {
    "reference": {
        "qwen3-1.7b": ["ref_17b_cpu", "ref_17b_cuda_ngl0", "ref_17b_cuda_ngl8",
                       "ref_17b_cuda_ngl99"],
        "qwen3-0.6b": ["ref_06b_cpu", "ref_06b_cuda_ngl0", "ref_06b_cuda_ngl99"],
    },
    "cpu": {
        "qwen3-1.7b": [f"d1_17b_t{t}" for t in (1, 2, 4, 6, 8, 10, 12, 16)],
        "qwen3-0.6b": [f"d1_06b_t{t}" for t in (1, 2, 4, 6, 8, 10, 12, 16)],
    },
    "offload": {
        "qwen3-1.7b": [f"e1_17b_ngl{n}" for n in (0, 4, 8, 12, 16, 20, 24, 28, 99)],
        "qwen3-0.6b": [f"e2_06b_ngl{n}" for n in (0, 7, 14, 22, 99)],
    },
}

STAGE_OUTPUTS = {
    "inspect": PROJECT_ROOT / "results/p2/model/model_summary.json",
    "theory": PROJECT_ROOT / "results/p2/theory/model_compute.csv",
    "reference": PROJECT_ROOT / "results/p2/reference/reference_results.csv",
    "cpu": PROJECT_ROOT / "results/p2/cpu/thread_scaling.csv",
    "offload": PROJECT_ROOT / "results/p2/offload/offload_results.csv",
    "context": PROJECT_ROOT / "results/p2/context/prefill_length_results.csv",
    "microbench": PROJECT_ROOT / "results/p2/microbench/cpu_memory_bandwidth.csv",
    "resource": PROJECT_ROOT / "results/p2/resource/resource_summary.csv",
    "analyze": PROJECT_ROOT / "results/p2/analysis/performance_comparison.csv",
    "plot": PROJECT_ROOT / "results/p2/figures/reference_pp_comparison.png",
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run P2 stages")
    parser.add_argument("--stage", default="all",
                        choices=["all", *STAGES])
    parser.add_argument("--model", help="model id for stages that accept it")
    parser.add_argument("--case", help="single condition id for stages that accept it")
    parser.add_argument("--resume", action="store_true",
                        help="skip a stage whose primary output already exists")
    parser.add_argument("--force", action="store_true",
                        help="rerun even if the stage output exists")
    args = parser.parse_args(argv)

    stages = list(STAGES) if args.stage == "all" else [args.stage]
    for stage in stages:
        output = STAGE_OUTPUTS[stage]
        if output.exists() and not args.force:
            if args.resume:
                print(f"[skip] {stage}: {output} exists (--resume)")
                continue
            print(f"[error] {stage}: {output} exists; use --resume to skip or "
                  f"--force to overwrite raw data", file=sys.stderr)
            return 2
        if args.model and stage not in MODEL_CASES:
            print(f"[error] stage {stage} does not support --model", file=sys.stderr)
            return 2
        if args.case and stage not in ("reference", "cpu", "offload"):
            print(f"[error] stage {stage} does not support --case", file=sys.stderr)
            return 2
        for command in STAGES[stage]:
            extra = []
            if args.case and stage in ("reference", "cpu", "offload"):
                extra = ["--conditions", args.case]
            elif args.model:
                cases = MODEL_CASES[stage].get(args.model)
                if not cases:
                    print(f"[error] unknown model {args.model}", file=sys.stderr)
                    return 2
                extra = ["--conditions", ",".join(cases)]
            full = command + extra
            print(f"[stage {stage}] {' '.join(full)}", flush=True)
            proc = subprocess.run(full, cwd=str(PROJECT_ROOT))
            if proc.returncode != 0:
                print(f"[fail] stage {stage} returned {proc.returncode}", file=sys.stderr)
                return proc.returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
