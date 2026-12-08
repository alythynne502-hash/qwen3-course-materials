"""Sequential P3 stage runner.

Large conversion, quantization, benchmark, and perplexity stages are run one
at a time on this shared laptop. Each stage writes its own log; a failed stage
is recorded and later stages still run so secondary failures do not discard
completed measurements.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts/p3"
LOGS = ROOT / "results/p3/logs"

STAGES = {
    "prepare": ["prepare_models.py"],
    "quantize": ["quantize_models.py"],
    "inspect": ["inspect_quantized_models.py"],
    "storage": ["inspect_quantized_models.py"],
    "weight": ["run_weight_experiment.py"],
    "kv": ["run_kv_experiment.py"],
    "theory": ["build_theory_tables.py"],
    "quality": ["run_quality_evaluation.py"],
    "joint": ["run_joint_experiment.py"],
    "generation": ["run_generation_checks.py"],
    "aux": ["build_aux_tables.py"],
    "analysis": ["analyze_results.py"],
    "analyze": ["analyze_results.py"],
    "plot": ["plot_results.py"],
}
ORDER = ["prepare", "quantize", "inspect", "weight", "kv", "theory",
         "quality", "joint", "generation", "aux", "analyze", "plot"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stages", default=None,
                        help="comma-separated subset, default: all")
    parser.add_argument("--stage", action="append", default=None,
                        help="single stage name; may be repeated")
    parser.add_argument("--extra-args", default=None,
                        help="extra arguments passed to every stage")
    args = parser.parse_args(argv)
    selected = ([s.strip() for s in args.stages.split(",") if s.strip()]
                if args.stages else [])
    selected += args.stage or []
    selected = selected or ORDER
    unknown = [s for s in selected if s not in STAGES]
    if unknown:
        parser.error(f"unknown stages: {unknown}")
    extra = args.extra_args.split() if args.extra_args else []
    LOGS.mkdir(parents=True, exist_ok=True)
    results = []
    for stage in selected:
        command = [sys.executable, str(SCRIPTS / STAGES[stage][0])] + extra
        log_path = LOGS / f"{stage}.log"
        print(f"== stage {stage}: {' '.join(command)}", flush=True)
        started = time.perf_counter()
        with open(log_path, "w", encoding="utf-8") as log:
            process = subprocess.run(
                command, cwd=str(ROOT), stdout=log,
                stderr=subprocess.STDOUT, text=True)
        elapsed = round(time.perf_counter() - started, 1)
        results.append({"stage": stage, "exit_code": process.returncode,
                        "duration_s": elapsed, "log": str(log_path)})
        print(f"   exit={process.returncode} duration={elapsed}s "
              f"log={log_path}", flush=True)
    print("== stage summary")
    for item in results:
        print(f"  {item['stage']}: exit={item['exit_code']} "
              f"{item['duration_s']}s")
    return 0 if all(item["exit_code"] == 0 for item in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
