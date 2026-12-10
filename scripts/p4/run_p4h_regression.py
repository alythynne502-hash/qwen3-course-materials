import hashlib
import json
import re
import subprocess
import time
from pathlib import Path

from p4_common import LLAMA, MODELS, ROOT

OUT = ROOT / "results" / "p4" / "p4h"
STDOUT = OUT / "stdout"
PROMPT = "The meaning of life is"
N_PREDICT = 32

MODELS_LIST = [
    ("1.7b_q4", MODELS / "Qwen3-1.7B" / "Qwen3-1.7B-Q4_K_M.gguf"),
    ("1.7b_q8", MODELS / "p3" / "Qwen3-1.7B" / "gguf" / "Qwen3-1.7B-Q8_0.gguf"),
    ("0.6b_q4", MODELS / "Qwen3-0.6B" / "Qwen3-0.6B-Q4_K_M.gguf"),
    ("0.6b_f16", MODELS / "p3" / "Qwen3-0.6B" / "gguf" / "Qwen3-0.6B-F16.gguf"),
]

BUILDS = {
    ("cpu", "orig"): LLAMA / "build-cpu",
    ("cpu", "opt"): LLAMA / "build-p4-cpu",
    ("cuda", "orig"): LLAMA / "build-cuda",
    ("cuda", "opt"): LLAMA / "build-p4-cuda",
}

MODES = {
    "default": [],
    "split": ["-t", "8", "-tb", "16"],
}


def run_one(backend, side, model_key, model_path, mode, label=None):
    exe = BUILDS[(backend, side)] / "bin" / "Release" / "llama-cli.exe"
    args = [str(exe), "-m", str(model_path), "-p", PROMPT,
            "-n", str(N_PREDICT), "-c", "2048", "-s", "42",
            "--temp", "0", "--top-k", "1", "--no-warmup", "-st",
            "-ngl", "0" if backend == "cpu" else "99",
            *MODES[mode]]
    t0 = time.perf_counter()
    p = subprocess.run(args, capture_output=True, timeout=900,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    dt = time.perf_counter() - t0
    tag = f"{model_key}_{backend}_{mode}_{label or side}"
    (STDOUT / f"{tag}.bin").write_bytes(p.stdout)
    # drop the per-run perf line, the only nondeterministic part of stdout
    clean = re.sub(rb"\[ Prompt: [^\]]*\]", b"", p.stdout).strip()
    return {
        "model": model_key, "backend": backend, "mode": mode, "side": side,
        "rc": p.returncode, "elapsed_s": round(dt, 3),
        "stdout_sha1": hashlib.sha1(clean).hexdigest(),
        "stdout_chars": len(clean),
        "stderr_tail": p.stderr.decode("utf-8", "replace")[-400:],
        "preview": clean.decode("utf-8", "replace").replace("\n", " ")[-160:],
    }


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    STDOUT.mkdir(parents=True, exist_ok=True)
    rows = []
    for model_key, model_path in MODELS_LIST:
        for backend in ("cpu", "cuda"):
            for mode in MODES:
                for side in ("orig", "orig2", "opt"):
                    real_side = "orig" if side.startswith("orig") else "opt"
                    row = run_one(backend, real_side, model_key, model_path, mode, label=side)
                    row["run_label"] = side
                    rows.append(row)
                    print(f"{model_key:8s} {backend:4s} {mode:7s} {side:5s} "
                          f"rc={row['rc']} {row['elapsed_s']:6.2f}s sha1={row['stdout_sha1'][:12]}",
                          flush=True)
                    if row["rc"] != 0:
                        print("  stderr:", row["stderr_tail"][-200:], flush=True)

    checks = {}
    for model_key, _ in MODELS_LIST:
        for backend in ("cpu", "cuda"):
            for mode in MODES:
                key = f"{model_key}/{backend}/{mode}"
                by = {r["run_label"]: r for r in rows
                      if r["model"] == model_key and r["backend"] == backend and r["mode"] == mode}
                a, b, o = by["orig"], by["orig2"], by["opt"]
                checks[key] = {
                    "orig_deterministic": a["stdout_sha1"] == b["stdout_sha1"],
                    "opt_matches_orig": a["stdout_sha1"] == o["stdout_sha1"],
                    "all_rc_zero": all(r["rc"] == 0 for r in (a, b, o)),
                }

    summary = {
        "prompt": PROMPT, "n_predict": N_PREDICT, "ctx": 2048, "seed": 42,
        "rows": rows, "checks": checks,
        "n_checks": len(checks),
        "n_opt_mismatch": sum(1 for v in checks.values() if not v["opt_matches_orig"]),
        "n_nondeterministic_orig": sum(1 for v in checks.values() if not v["orig_deterministic"]),
        "n_nonzero_rc": sum(1 for r in rows if r["rc"] != 0),
    }
    (OUT / "regression.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1),
                                         encoding="utf-8")
    print(f"checks={summary['n_checks']} opt_mismatch={summary['n_opt_mismatch']} "
          f"orig_nondeterministic={summary['n_nondeterministic_orig']} rc_nonzero={summary['n_nonzero_rc']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())