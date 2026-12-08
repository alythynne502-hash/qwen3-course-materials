"""Run P3-F perplexity evaluations with llama-perplexity.

F1 varies weight quantization with a fixed F16 KV cache; F2 varies KV type on
Q4_K_M. PPL is measured on the same frozen corpus and chunk protocol. NLL is
derived as ln(PPL) and is an average NLL, not token-level uncertainty.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

import p3_benchmark

ROOT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = ROOT.parent

PPL_RE = re.compile(r"Final estimate: PPL = ([\d.]+) \+/- ([\d.]+)")
CTX_RE = re.compile(r"calculating perplexity over (\d+) chunks, n_ctx=(\d+)")
KV_SIZE_RE = re.compile(
    r"size =\s*([\d.]+) MiB \(\s*(\d+) cells,\s*(\d+) layers.*?"
    r"K \((\w+)\):\s*([\d.]+) MiB, V \((\w+)\):\s*([\d.]+) MiB")
FLASH_RE = re.compile(r"llama_context: flash_attn\s*=\s*(\w+)")

FIELDS = [
    "condition_id", "experiment", "model_id", "quantization", "backend",
    "context_length", "type_k", "type_v", "flash_attn",
    "key_type_logged", "value_type_logged", "flash_attn_logged",
    "ppl", "ppl_stderr",
    "nll", "reference_ppl", "delta_nll", "ppl_relative_change",
    "chunks_requested", "chunks_completed", "n_ctx_logged", "evaluated_tokens",
    "tokens_in_file", "duration_s", "exit_code", "status", "error", "raw_file",
]


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def scored_tokens(chunks: int, n_ctx: int) -> int:
    """Tokens actually scored by llama-perplexity b12855 (half-context window)."""
    return chunks * (n_ctx // 2 - 1)


def resolve(path_str: str) -> Path:
    path = Path(path_str)
    return path if path.is_absolute() else (PROJECT_ROOT / path).resolve()


def build_command(exe: Path, model_path: Path, corpus: Path, config: dict,
                  context: int, kv: dict) -> list[str]:
    return [
        str(exe), "-m", str(model_path), "-f", str(corpus),
        "-c", str(context), "--chunks", str(config["max_chunks"]),
        "-t", str(config["threads"]), "-b", "2048", "-ub", "512",
        "-ngl", str(config["gpu_layers"]), "-ctk", kv["type_k"],
        "-ctv", kv["type_v"], "-fa", config["flash_attn"], "-s", "42",
    ]


def evaluate(condition: dict, config: dict, variants: dict,
             raw_dir: Path) -> dict:
    model = next(m for m in variants["models"]
                 if m["model_id"] == condition["model_id"])
    model_path = p3_benchmark.variant_path(model, condition["quantization"])
    build = "cuda" if condition["backend"].startswith("cuda") else "cpu"
    exe = resolve(config["perplexity_binaries"][build])
    corpus = ROOT / "results/p3/quality/data/wikitext-2-raw-v1-test.txt"
    row = {key: None for key in FIELDS}
    row.update({key: condition.get(key) for key in (
        "condition_id", "experiment", "model_id", "quantization", "backend",
        "context_length", "type_k", "type_v", "flash_attn")})
    row.update({"chunks_requested": config["max_chunks"], "status": "failed"})
    if not model_path.exists():
        row["error"] = f"model not found: {model_path}"
        return row
    corpus_statistics = json.loads(
        (ROOT / "results/p3/quality/corpus_statistics.json").read_text(
            encoding="utf-8"))
    row["tokens_in_file"] = corpus_statistics["token_count_no_special_tokens"]

    command = build_command(exe, model_path, corpus, config,
                            condition["context_length"],
                            {"type_k": condition["type_k"],
                             "type_v": condition["type_v"]})
    raw_path = raw_dir / f"{condition['condition_id']}.log"
    started = time.perf_counter()
    try:
        proc = subprocess.run(
            command, cwd=str(PROJECT_ROOT), capture_output=True, text=True,
            encoding="utf-8", errors="replace",
            timeout=int(config.get("timeout_seconds", 7200)))
        output = (proc.stdout or "") + "\n" + (proc.stderr or "")
        returncode = proc.returncode
    except subprocess.TimeoutExpired as exc:
        output = ((exc.stdout or "") if isinstance(exc.stdout, str) else "") + \
            "\nTIMEOUT"
        returncode = -9
    row["duration_s"] = round(time.perf_counter() - started, 3)
    row["exit_code"] = returncode
    raw_dir.mkdir(parents=True, exist_ok=True)
    raw_path.write_text(output, encoding="utf-8")
    row["raw_file"] = raw_path.name

    match = PPL_RE.search(output)
    ctx = CTX_RE.search(output)
    kv = KV_SIZE_RE.search(output)
    flash = FLASH_RE.search(output)
    row.update({
        "key_type_logged": kv.group(4) if kv else None,
        "value_type_logged": kv.group(6) if kv else None,
        "flash_attn_logged": flash.group(1) if flash else None,
    })
    if returncode != 0 or not match or not ctx:
        row["error"] = f"exit code {returncode}; PPL parsed={bool(match)}"
        return row
    chunks, n_ctx = int(ctx.group(1)), int(ctx.group(2))
    ppl = float(match.group(1))
    row.update({
        "ppl": ppl, "ppl_stderr": float(match.group(2)),
        "nll": math.log(ppl), "chunks_completed": chunks,
        "n_ctx_logged": n_ctx,
        "evaluated_tokens": scored_tokens(chunks, n_ctx),
        "status": "ok",
    })
    return row


def conditions(config: dict, variants: dict) -> list[dict]:
    ref = config["reference_kv"]
    quality = config["_experiment_config"]
    conditions = []
    for experiment in ("F1", "F2"):
        if experiment not in quality.get("_only", {"F1", "F2"}):
            continue
        if experiment == "F1":
            for model in variants["models"]:
                for quant in model["target_quantizations"]:
                    conditions.append({
                        "condition_id": f"f1-{model['model_id']}-{quant}-c"
                                        f"{config['context_length']}",
                        "experiment": "F1", "model_id": model["model_id"],
                        "quantization": quant, "backend": "cuda_ngl99",
                        "context_length": config["context_length"],
                        "type_k": ref["type_k"], "type_v": ref["type_v"],
                        "flash_attn": config["flash_attn"],
                    })
        else:
            for context in config["long_context_lengths"]:
                for kv in quality["kv_variants"]:
                    conditions.append({
                        "condition_id": f"f2-qwen3-1.7b-Q4_K_M-{kv['id']}-c{context}",
                        "experiment": "F2", "model_id": "qwen3-1.7b",
                        "quantization": "Q4_K_M", "backend": "cuda_ngl99",
                        "context_length": context,
                        "type_k": kv["type_k"], "type_v": kv["type_v"],
                        "flash_attn": config["flash_attn"],
                    })
    return conditions


def add_relative_metrics(rows: list[dict]) -> None:
    references = {}
    for row in rows:
        if row["status"] != "ok":
            continue
        if row["experiment"] == "F1":
            key = (row["experiment"], row["model_id"])
            if row["quantization"] == "F16":
                references[key] = row["ppl"]
        else:
            key = (row["experiment"], row["context_length"])
            if row["type_k"] == "f16" and row["type_v"] == "f16":
                references[key] = row["ppl"]
    for row in rows:
        if row["status"] != "ok":
            continue
        if row["experiment"] == "F1":
            key = (row["experiment"], row["model_id"])
        else:
            key = (row["experiment"], row["context_length"])
        reference = references.get(key)
        if reference is None or row["ppl"] is None:
            continue
        row["reference_ppl"] = reference
        row["delta_nll"] = math.log(row["ppl"]) - math.log(reference)
        row["ppl_relative_change"] = (row["ppl"] - reference) / reference


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows([{k: row.get(k) for k in FIELDS} for row in rows])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default=str(ROOT / "configs/p3/quality_config.json"))
    parser.add_argument("--experiment-config",
                        default=str(ROOT / "configs/p3/experiment_config.json"))
    parser.add_argument("--variants", default=str(ROOT / "configs/p3/model_variants.json"))
    parser.add_argument("--only", action="append", choices=["F1", "F2"])
    parser.add_argument("--no-reuse", action="store_true")
    args = parser.parse_args(argv)
    config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    experiment_config = json.loads(
        Path(args.experiment_config).read_text(encoding="utf-8"))
    experiment_config["timeout_seconds"] = 7200
    config["perplexity_binaries"] = {
        build: str(Path(path).with_name("llama-perplexity.exe"))
        for build, path in experiment_config["binaries"].items()}
    variants = json.loads(Path(args.variants).read_text(encoding="utf-8"))
    config["_experiment_config"] = experiment_config
    config["_experiment_config"]["_only"] = set(args.only) if args.only else {"F1", "F2"}
    config["timeout_seconds"] = 7200

    out_dir = ROOT / "results/p3/quality"
    raw_dir = out_dir / "raw"
    rows = []
    all_conditions = conditions(config, variants)
    print(f"== quality: {len(all_conditions)} conditions", flush=True)
    for index, condition in enumerate(all_conditions, 1):
        row = evaluate(condition, config, variants, raw_dir)
        rows.append(row)
        print(f"  [{row['status']} {index}/{len(all_conditions)}] "
              f"{row['condition_id']} ppl={row['ppl']}", flush=True)
    add_relative_metrics(rows)
    f1 = [r for r in rows if r["experiment"] == "F1"]
    f2 = [r for r in rows if r["experiment"] == "F2"]
    write_csv(out_dir / "weight_perplexity.csv", f1)
    write_csv(out_dir / "kv_perplexity.csv", f2)
    (out_dir / "quality_results.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    failed = [r for r in rows if r["status"] != "ok"]
    print(f"{len(rows)} conditions, {len(failed)} failed", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
