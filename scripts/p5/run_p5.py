"""Unified P5 stage runner.

Usage: python scripts/p5/run_p5.py --stages 0,A,B,C,D,E,F,G,H,I
Each stage runs in a subprocess and appends a manifest entry.  Stages are
independent; this wrapper never deletes or rewrites recorded results.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
P5 = ROOT / "results" / "p5"
LOGS = ROOT / "logs"
PY = sys.executable

STAGES = {
    "0": ("env_snapshot.py", ["env_snapshot.py"]),
    "A": ("verify", ["verify_ubatch_semantics.py", "--anchor-reps", "3"]),
    "A5": ("verify", ["verify_ubatch_semantics.py", "--only", "A5,A6,A10"]),
    "B": ("main", ["run_main_experiment.py"]),
    "C": ("ablation", ["run_ablation.py"]),
    "D": ("generalization", ["run_generalization.py"]),
    "E": ("quality", ["run_quality_regression.py"]),
    "F": ("stability", ["run_stability.py"]),
    "G": ("analysis", ["analyze_results.py"]),
    "H": ("figures", ["plot_results.py"]),
}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--stages", default="0,A,B,C,D,E,F,G,H")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    keys = [k.strip().upper() for k in args.stages.split(",") if k.strip()]
    unknown = [k for k in keys if k not in STAGES]
    if unknown:
        print(f"unknown stages: {unknown}", file=sys.stderr)
        return 2
    LOGS.mkdir(parents=True, exist_ok=True)
    entries = []
    for key in keys:
        name, argv_list = STAGES[key]
        log = LOGS / f"p5_stage_{name}.log"
        print(f"[P5-{key}] python {argv_list[0]} -> {log}", flush=True)
        if args.dry_run:
            entries.append({"stage": key, "script": argv_list[0],
                            "dry_run": True})
            continue
        t0 = time.time()
        with open(log, "wb") as f:
            proc = subprocess.run([PY, *[str(ROOT / "scripts" / "p5" / a)
                                         if a.endswith(".py") else a
                                         for a in argv_list]],
                                  cwd=str(ROOT), stdout=f, stderr=subprocess.STDOUT)
        entries.append({"stage": key, "script": argv_list[0],
                        "returncode": proc.returncode,
                        "elapsed_s": time.time() - t0, "log": str(log)})
        print(f"    rc={proc.returncode} elapsed={time.time() - t0:.0f}s",
              flush=True)
        if proc.returncode != 0:
            break
    out = P5 / "run_p5_manifest.json"
    P5.mkdir(parents=True, exist_ok=True)
    prev = []
    if out.exists():
        try:
            prev = json.loads(out.read_text(encoding="utf-8")).get("runs", [])
        except Exception:
            prev = []
    out.write_text(json.dumps({
        "generated": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "runs": prev + [{"started": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                         "stages": entries}],
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0 if all(e.get("returncode", 0) == 0 for e in entries) else 1


if __name__ == "__main__":
    sys.exit(main())
