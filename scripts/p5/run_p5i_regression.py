"""P5-I functional regression: ORIG vs OPT output equality on P1-P4 models.

Reuses the P4-H harness (4 models x CPU/CUDA x default/t8-tb16 x orig twice
+ opt once) but writes under results/p5/p5i, never overwriting P4 artifacts.
Also records background GPU/memory snapshots before and after the run.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "p4"))
import run_p4h_regression as p4r  # noqa: E402
from p4_common import nvidia_snapshot  # noqa: E402

OUT = ROOT / "results" / "p5" / "p5i"
STDOUT = OUT / "stdout"
PROMPT = "The meaning of life is"
N_PREDICT = 32

MODELS_LIST = [
    ("1.7b_q4", p4r.MODELS / "Qwen3-1.7B" / "Qwen3-1.7B-Q4_K_M.gguf"),
    ("1.7b_q8", p4r.MODELS / "p3" / "Qwen3-1.7B" / "gguf" / "Qwen3-1.7B-Q8_0.gguf"),
    ("0.6b_q4", p4r.MODELS / "Qwen3-0.6B" / "Qwen3-0.6B-Q4_K_M.gguf"),
    ("0.6b_f16", p4r.MODELS / "p3" / "Qwen3-0.6B" / "gguf" / "Qwen3-0.6B-F16.gguf"),
]


def snapshot():
    try:
        gpu = nvidia_snapshot()
    except Exception as e:
        gpu = {"error": repr(e)}
    return {"time": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "gpu": gpu}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    STDOUT.mkdir(parents=True, exist_ok=True)
    p4r.OUT = OUT
    p4r.STDOUT = STDOUT
    before = snapshot()
    rows = []
    for model_key, model_path in MODELS_LIST:
        for backend in ("cpu", "cuda"):
            for mode in p4r.MODES:
                for side in ("orig", "orig2", "opt"):
                    real = "orig" if side.startswith("orig") else "opt"
                    row = p4r.run_one(backend, real, model_key, model_path,
                                      mode, label=side)
                    row["run_label"] = side
                    rows.append(row)
                    print(f"{model_key:8s} {backend:4s} {mode:7s} {side:5s} "
                          f"rc={row['rc']} {row['elapsed_s']:6.2f}s "
                          f"sha1={row['stdout_sha1'][:12]}", flush=True)

    checks = {}
    for model_key, _ in MODELS_LIST:
        for backend in ("cpu", "cuda"):
            for mode in p4r.MODES:
                key = f"{model_key}/{backend}/{mode}"
                by = {r["run_label"]: r for r in rows
                      if r["model"] == model_key and r["backend"] == backend
                      and r["mode"] == mode}
                a, b, o = by["orig"], by["orig2"], by["opt"]
                checks[key] = {
                    "orig_deterministic": a["stdout_sha1"] == b["stdout_sha1"],
                    "opt_matches_orig": a["stdout_sha1"] == o["stdout_sha1"],
                    "all_rc_zero": all(r["rc"] == 0 for r in (a, b, o)),
                }

    summary = {
        "prompt": PROMPT, "n_predict": N_PREDICT, "ctx": 2048, "seed": 42,
        "before": before, "after": snapshot(), "rows": rows, "checks": checks,
        "n_checks": len(checks),
        "n_opt_mismatch": sum(1 for v in checks.values()
                              if not v["opt_matches_orig"]),
        "n_nondeterministic_orig": sum(1 for v in checks.values()
                                       if not v["orig_deterministic"]),
        "n_nonzero_rc": sum(1 for r in rows if r["rc"] != 0),
    }
    (OUT / "regression.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"checks={summary['n_checks']} "
          f"opt_mismatch={summary['n_opt_mismatch']} "
          f"orig_nondeterministic={summary['n_nondeterministic_orig']} "
          f"rc_nonzero={summary['n_nonzero_rc']}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
