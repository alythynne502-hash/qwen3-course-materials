"""Supplementary qualitative generation checks for P3.

Greedy decoding with a fixed seed and identical prompts across quantizations.
Outputs are stored verbatim for qualitative comparison; no automatic score is
computed, because string metrics would overstate what was measured.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import subprocess
import time
from pathlib import Path

import p3_benchmark

ROOT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = ROOT.parent

EVAL_RE = re.compile(r"Generation:\s*([\d.]+) t/s")
PROMPT_EVAL_RE = re.compile(r"Prompt:\s*([\d.]+) t/s")

FIELDS = [
    "condition_id", "prompt_id", "category", "language", "model_id",
    "quantization", "backend", "max_new_tokens", "generated_tokens",
    "eval_ms", "tokens_per_second", "duration_s", "status", "error",
    "raw_file", "output_text",
]


def resolve(path_str: str) -> Path:
    path = Path(path_str)
    return path if path.is_absolute() else (PROJECT_ROOT / path).resolve()


def build_command(exe: Path, model_path: Path, prompt: str, max_new_tokens: int,
                  seed: int, config: dict) -> list[str]:
    return [
        str(exe), "-m", str(model_path), "-p", prompt,
        "-n", str(max_new_tokens), "-c", "1024", "-t", str(config["threads"]),
        "-ngl", "99", "-ctk", "f16", "-ctv", "f16",
        "-fa", "on", "--temp", "0", "--top-k", "1", "--seed", str(seed),
        "--no-warmup", "--no-display-prompt", "-st",
    ]


def extract_output(raw: str, prompt: str) -> str:
    body = raw.split("\n\n[ Prompt:")[0]
    index = body.rfind(prompt)
    if index != -1:
        body = body[index + len(prompt):]
    body = body.split("\n\nExiting...")[0]
    return body.strip()


def run_one(prompt_spec: dict, model: dict, quantization: str,
            config: dict, prompts_config: dict, raw_dir: Path) -> dict:
    model_path = p3_benchmark.variant_path(model, quantization)
    exe = resolve(config["binaries"]["cuda"]).with_name("llama-cli.exe")
    cid = f"gen-{model['model_id']}-{quantization}-{prompt_spec['id']}"
    row = {key: None for key in FIELDS}
    row.update({
        "condition_id": cid, "prompt_id": prompt_spec["id"],
        "category": prompt_spec["category"], "language": prompt_spec["language"],
        "model_id": model["model_id"], "quantization": quantization,
        "backend": "cuda_ngl99",
        "max_new_tokens": prompts_config["max_new_tokens"], "status": "failed",
    })
    if not model_path.exists():
        row["error"] = f"model not found: {model_path}"
        return row
    command = build_command(exe, model_path, prompt_spec["prompt"],
                            prompts_config["max_new_tokens"],
                            prompts_config["seed"], config)
    raw_path = raw_dir / f"{cid}.log"
    started = time.perf_counter()
    try:
        proc = subprocess.run(
            command, cwd=str(PROJECT_ROOT), capture_output=True, text=True,
            encoding="utf-8", errors="replace",
            timeout=int(config.get("timeout_seconds", 1800)))
        stdout = proc.stdout or ""
        stderr = proc.stderr or ""
        output = stdout + "\n" + stderr
        returncode = proc.returncode
    except subprocess.TimeoutExpired as exc:
        stdout = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
        stderr = (exc.stderr or "") if isinstance(exc.stderr, str) else ""
        output = stdout + "\n" + stderr + "\nTIMEOUT"
        returncode = -9
    row["duration_s"] = round(time.perf_counter() - started, 3)
    raw_dir.mkdir(parents=True, exist_ok=True)
    raw_path.write_text(output, encoding="utf-8")
    row["raw_file"] = raw_path.name
    row["output_text"] = extract_output(output, prompt_spec["prompt"])
    match = EVAL_RE.search(output)
    if returncode != 0 or not row["output_text"]:
        row["error"] = f"exit code {returncode}; output={bool(row['output_text'])}"
        return row
    if match:
        row["tokens_per_second"] = float(match.group(1))
    row["status"] = "ok"
    return row


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default=str(ROOT / "configs/p3/experiment_config.json"))
    parser.add_argument("--variants", default=str(ROOT / "configs/p3/model_variants.json"))
    parser.add_argument("--prompts", default=str(ROOT / "experiments/p3/quality_prompts.json"))
    parser.add_argument("--quantizations", default="F16,Q4_K_M,Q3_K_M")
    parser.add_argument("--model", action="append", default=None)
    args = parser.parse_args(argv)
    config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    variants = json.loads(Path(args.variants).read_text(encoding="utf-8"))
    prompts_config = json.loads(Path(args.prompts).read_text(encoding="utf-8"))
    quantizations = [q.strip() for q in args.quantizations.split(",") if q.strip()]

    out_dir = ROOT / "results/p3/generation"
    raw_dir = out_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    models = [m for m in variants["models"]
              if not args.model or m["model_id"] in args.model]
    rows = []
    total = len(models) * len(quantizations) * len(prompts_config["prompts"])
    print(f"== generation checks: {total} conditions", flush=True)
    index = 0
    for model in models:
        for quantization in quantizations:
            if quantization not in model["target_quantizations"]:
                continue
            for prompt_spec in prompts_config["prompts"]:
                index += 1
                row = run_one(prompt_spec, model, quantization, config,
                              prompts_config, raw_dir)
                rows.append(row)
                print(f"  [{row['status']} {index}/{total}] "
                      f"{row['condition_id']}", flush=True)
    with open(out_dir / "generation_checks.csv", "w", newline="",
              encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows([{k: r.get(k) for k in FIELDS} for r in rows])
    (out_dir / "generation_checks.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    prompt_map = {item["id"]: item["prompt"]
                  for item in prompts_config["prompts"]}
    examples_dir = ROOT / "results/p3/quality"
    examples_dir.mkdir(parents=True, exist_ok=True)
    with open(examples_dir / "generation_examples.jsonl", "w",
              encoding="utf-8") as handle:
        for row in rows:
            payload = {key: row.get(key) for key in (
                "condition_id", "prompt_id", "category", "language",
                "model_id", "quantization", "backend", "max_new_tokens",
                "generated_tokens", "tokens_per_second", "status")}
            payload["prompt"] = prompt_map.get(row["prompt_id"])
            payload["output_text"] = row.get("output_text")
            payload["temperature"] = prompts_config.get("temperature")
            payload["seed"] = prompts_config.get("seed")
            handle.write(json.dumps(payload, ensure_ascii=False) + "\n")
    failed = [r for r in rows if r["status"] != "ok"]
    print(f"{len(rows)} conditions, {len(failed)} failed", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
