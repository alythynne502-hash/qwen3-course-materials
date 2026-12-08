"""Run P3-E KV-cache capacity and performance experiments.

E1 initializes a real llama-cli context per requested capacity and reads the
actual KV cell count and buffer bytes from verbose logs. E2/E3/E4 use
llama-bench with explicit KV types and Flash Attention on. Every condition of
E2/E3/E4 is executed as three independent processes.
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import re
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import p3_benchmark
from quantization_model import compare_kv_capacity, estimate_kv_capacity

ROOT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = ROOT.parent
LLAMA_ROOT = PROJECT_ROOT / "llama.cpp"
import sys
sys.path.insert(0, str(LLAMA_ROOT / "gguf-py"))
import gguf  # noqa: E402

BACKENDS = {"cpu": 0, "cuda_ngl99": 99}
KV_SIZE_RE = re.compile(
    r"size =\s*([\d.]+) MiB \(\s*(\d+) cells,\s*(\d+) layers.*?"
    r"K \((\w+)\):\s*([\d.]+) MiB, V \((\w+)\):\s*([\d.]+) MiB")
BUFFER_RE = re.compile(r"(\w+) KV buffer size =\s*([\d.]+) MiB")
FLASH_RE = re.compile(r"llama_context: flash_attn\s*=\s*(\w+)")

CAPACITY_FIELDS = [
    "condition_id", "model_id", "quantization", "backend", "requested_context",
    "actual_context_capacity", "key_type_requested", "value_type_requested",
    "key_type_actual", "value_type_actual", "theoretical_kv_bytes",
    "actual_kv_bytes", "cpu_kv_buffer_bytes", "gpu_kv_buffer_bytes",
    "padding_bytes", "padding_ratio", "flash_attention", "n_ctx_logged",
    "duration_s", "process_peak_rss_bytes", "gpu_mem_peak_mib",
    "status", "error", "raw_file",
]


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def resolve(path_str: str) -> Path:
    path = Path(path_str)
    return path if path.is_absolute() else (PROJECT_ROOT / path).resolve()


def read_kv_metadata(model_path: Path) -> dict:
    reader = gguf.GGUFReader(str(model_path))
    fields = reader.fields

    def value(key):
        field = fields.get(key)
        if field is None:
            raise KeyError(key)
        contents = field.contents()
        return contents[0] if isinstance(contents, list) else contents

    return {
        "block_count": int(value("qwen3.block_count")),
        "attention_head_count_kv": int(value("qwen3.attention.head_count_kv")),
        "key_head_dimension": int(value("qwen3.attention.key_length")),
        "value_head_dimension": int(value("qwen3.attention.value_length")),
    }


class SampleThread:
    def __init__(self, proc_holder: dict, include_gpu: bool = True):
        self.proc_holder = proc_holder
        self.include_gpu = include_gpu
        self._stop = threading.Event()
        self.peak_rss = 0
        self.peak_gpu_mib = None
        self._thread = threading.Thread(target=self._loop, daemon=True)

    def _loop(self):
        import psutil
        ps_proc = None
        ps_pid = None
        while not self._stop.wait(0.5):
            proc = self.proc_holder.get("proc")
            if proc is not None and proc.pid != ps_pid:
                try:
                    ps_proc = psutil.Process(proc.pid)
                    ps_pid = proc.pid
                except Exception:
                    ps_proc = None
            if ps_proc is not None:
                try:
                    rss = ps_proc.memory_info().rss
                    for child in ps_proc.children(recursive=True):
                        try:
                            rss += child.memory_info().rss
                        except Exception:
                            pass
                    self.peak_rss = max(self.peak_rss, rss)
                except Exception:
                    pass
            if self.include_gpu:
                state = p3_benchmark.gpu_state()
                mem = state.get("mem_used_mib")
                if mem is not None:
                    self.peak_gpu_mib = max(self.peak_gpu_mib or 0, mem)

    def start(self):
        self._thread.start()
        return self

    def stop(self):
        self._stop.set()
        self._thread.join(timeout=5)
        return self.peak_rss, self.peak_gpu_mib


def run_capacity_condition(model: dict, quantization: str, backend: str,
                           context: int, kv: dict, config: dict,
                           raw_dir: Path) -> dict:
    model_path = p3_benchmark.variant_path(model, quantization)
    build = "cuda" if backend.startswith("cuda") else "cpu"
    exe = resolve(config["binaries"][build]).with_name("llama-cli.exe")
    cid = (f"kvcap-{model['model_id']}-{quantization}-{backend}-"
           f"{kv['id']}-c{context}")
    row = {
        "condition_id": cid, "model_id": model["model_id"],
        "quantization": quantization, "backend": backend,
        "requested_context": context,
        "key_type_requested": kv["type_k"], "value_type_requested": kv["type_v"],
        "actual_context_capacity": None, "key_type_actual": None,
        "value_type_actual": None, "theoretical_kv_bytes": None,
        "actual_kv_bytes": None, "cpu_kv_buffer_bytes": None,
        "gpu_kv_buffer_bytes": None, "padding_bytes": None,
        "padding_ratio": None, "flash_attention": None, "n_ctx_logged": None,
        "duration_s": None, "process_peak_rss_bytes": None,
        "gpu_mem_peak_mib": None, "status": "failed", "error": None,
        "raw_file": None,
    }
    if not model_path.exists():
        row["error"] = f"model not found: {model_path}"
        return row
    try:
        metadata = read_kv_metadata(model_path)
        theoretical = estimate_kv_capacity(
            metadata, context, kv["type_k"], kv["type_v"])
        row["theoretical_kv_bytes"] = theoretical["total_bytes"]
    except Exception as exc:
        row["error"] = f"metadata error: {type(exc).__name__}: {exc}"
        return row

    command = [str(exe), "-m", str(model_path), "-p", "Hello", "-n", "1",
               "-c", str(context), "-t", str(config["threads"]),
               "-ngl", str(BACKENDS[backend]), "-ctk", kv["type_k"],
               "-ctv", kv["type_v"], "-fa", config["flash_attn"],
               "--no-warmup", "-v"]
    holder: dict = {}
    log_path = raw_dir / f"{cid}.log"
    started = time.perf_counter()
    sampler = SampleThread(holder, include_gpu=backend != "cpu").start()
    try:
        proc = subprocess.Popen(
            command, cwd=str(PROJECT_ROOT), stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, encoding="utf-8",
            errors="replace")
        holder["proc"] = proc
        output, _ = proc.communicate(timeout=int(config["timeout_seconds"]))
        returncode = proc.returncode
    except subprocess.TimeoutExpired:
        holder.get("proc").kill()
        output = ""
        returncode = -9
    finally:
        peak_rss, peak_gpu = sampler.stop()
    row["duration_s"] = round(time.perf_counter() - started, 3)
    row["process_peak_rss_bytes"] = peak_rss or None
    row["gpu_mem_peak_mib"] = peak_gpu
    log_path.write_text(output, encoding="utf-8")
    row["raw_file"] = log_path.name

    matches = KV_SIZE_RE.findall(output)
    if returncode != 0 or not matches:
        row["error"] = (f"exit code {returncode}; KV summary "
                        f"{'missing' if not matches else 'found'}")
        return row
    total_mib, cells, _layers, actual_k, k_mib, actual_v, v_mib = matches[-1]
    flash = FLASH_RE.search(output)
    buffers = BUFFER_RE.findall(output)
    cpu_values = [float(v) for name, v in buffers
                  if name.upper().startswith("CPU")]
    gpu_values = [float(v) for name, v in buffers
                  if name.upper().startswith("CUDA")]
    cpu_buffer = max(cpu_values) if cpu_values else None
    gpu_buffer = max(gpu_values) if gpu_values else None
    actual_bytes = int(round(float(total_mib) * 1024 * 1024))
    comparison = compare_kv_capacity(theoretical["total_bytes"], actual_bytes)
    row.update({
        "actual_context_capacity": int(cells),
        "key_type_actual": actual_k, "value_type_actual": actual_v,
        "actual_kv_bytes": actual_bytes,
        "cpu_kv_buffer_bytes": (int(round(cpu_buffer * 1024 * 1024))
                                if cpu_buffer is not None else None),
        "gpu_kv_buffer_bytes": (int(round(gpu_buffer * 1024 * 1024))
                                if gpu_buffer is not None else None),
        "padding_bytes": comparison["difference_bytes"],
        "padding_ratio": comparison["relative_error"],
        "flash_attention": flash.group(1) if flash else None,
        "n_ctx_logged": context,
        "status": "ok",
    })
    return row


def capacity_conditions(variants: dict, config: dict) -> list[dict]:
    spec = config["kv_experiment"]
    conditions = []
    for model in variants["models"]:
        for backend in ("cpu", "cuda_ngl99"):
            for context in spec["capacity_contexts"]:
                for kv in config["kv_variants"]:
                    conditions.append({
                        "model_id": model["model_id"],
                        "quantization": spec["capacity_model_quantization"],
                        "backend": backend, "context": context, "kv": kv,
                    })
    return conditions


def fit_check_conditions(variants: dict, config: dict) -> list[dict]:
    """Depth-8192 decode needs capacity for 8192 context + 128 generated tokens."""
    model = next(m for m in variants["models"] if m["model_id"] == "qwen3-1.7b")
    conditions = []
    for backend in ("cpu", "cuda_ngl99"):
        for kv in config["kv_variants"]:
            conditions.append({
                "model_id": model["model_id"],
                "quantization": config["kv_experiment"]["capacity_model_quantization"],
                "backend": backend, "context": 8192 + 128, "kv": kv,
            })
    return conditions


def make_perf_conditions(config: dict, variants: dict, experiment: str,
                         pass_index: int) -> list[dict]:
    spec = config["kv_experiment"]
    kv_by_id = {kv["id"]: kv for kv in config["kv_variants"]}
    conditions = []
    if experiment == "E2":
        model_id = "qwen3-1.7b"
        quant = spec["capacity_model_quantization"]
        for backend in ("cpu", "cuda_ngl99"):
            for kv in config["kv_variants"]:
                for depth in spec["performance_depths"]:
                    conditions.append({
                        "id": (f"kv-17b-{quant}-{backend}-{kv['id']}-"
                               f"tg128_d{depth}"),
                        "experiment": "E2", "model_id": model_id,
                        "quantization": quant, "backend": backend,
                        "n_gpu_layers": BACKENDS[backend],
                        "workload": f"tg128_d{depth}",
                        "n_prompt": 0, "n_gen": 128, "n_depth": depth,
                        "type_k": kv["type_k"], "type_v": kv["type_v"],
                        "flash_attn": "on", "pass_index": pass_index,
                        "batch_id": f"e2-pass{pass_index}",
                    })
    elif experiment == "E3":
        model_id = "qwen3-0.6b"
        quant = spec["supplementary_model_quantization"]
        for backend in ("cpu", "cuda_ngl99"):
            for kv_id in spec["supplementary_variants"]:
                kv = kv_by_id[kv_id]
                for depth in spec["supplementary_depths"]:
                    conditions.append({
                        "id": (f"kv-06b-{quant}-{backend}-{kv_id}-"
                               f"tg128_d{depth}"),
                        "experiment": "E3", "model_id": model_id,
                        "quantization": quant, "backend": backend,
                        "n_gpu_layers": BACKENDS[backend],
                        "workload": f"tg128_d{depth}",
                        "n_prompt": 0, "n_gen": 128, "n_depth": depth,
                        "type_k": kv["type_k"], "type_v": kv["type_v"],
                        "flash_attn": "on", "pass_index": pass_index,
                        "batch_id": f"e3-pass{pass_index}",
                    })
    elif experiment == "E4":
        model_id = "qwen3-1.7b"
        quant = spec["capacity_model_quantization"]
        for backend in ("cpu", "cuda_ngl99"):
            for kv in config["kv_variants"]:
                for length in spec["prefill_prompts"]:
                    conditions.append({
                        "id": (f"kv-17b-{quant}-{backend}-{kv['id']}-"
                               f"pp{length}"),
                        "experiment": "E4", "model_id": model_id,
                        "quantization": quant, "backend": backend,
                        "n_gpu_layers": BACKENDS[backend],
                        "workload": f"pp{length}",
                        "n_prompt": length, "n_gen": 0, "n_depth": 0,
                        "type_k": kv["type_k"], "type_v": kv["type_v"],
                        "flash_attn": "on", "pass_index": pass_index,
                        "batch_id": f"e4-pass{pass_index}",
                    })
    return conditions


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows([{k: r.get(k) for k in fields} for r in rows])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default=str(ROOT / "configs/p3/experiment_config.json"))
    parser.add_argument("--variants", default=str(ROOT / "configs/p3/model_variants.json"))
    parser.add_argument("--passes", type=int, default=None)
    parser.add_argument("--only", action="append",
                        choices=["E1", "E2", "E3", "E4"])
    parser.add_argument("--no-reuse", action="store_true")
    args = parser.parse_args(argv)
    config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    variants = json.loads(Path(args.variants).read_text(encoding="utf-8"))
    passes = args.passes if args.passes is not None else int(config["process_passes"])
    only = set(args.only) if args.only else {"E1", "E2", "E3", "E4"}
    out_dir = ROOT / "results/p3/kv"
    raw_capacity = out_dir / "capacity_raw"
    raw_capacity.mkdir(parents=True, exist_ok=True)
    failures = 0

    if "E1" in only:
        rows = []
        conditions = capacity_conditions(variants, config)
        random.Random(int(config["seed"])).shuffle(conditions)
        print(f"== E1 capacity: {len(conditions)} conditions", flush=True)
        for index, item in enumerate(conditions, 1):
            model = next(m for m in variants["models"]
                         if m["model_id"] == item["model_id"])
            row = run_capacity_condition(
                model, item["quantization"], item["backend"], item["context"],
                item["kv"], config, raw_capacity)
            rows.append(row)
            if row["status"] != "ok":
                failures += 1
            print(f"  [{row['status']} {index}/{len(conditions)}] "
                  f"{row['condition_id']}", flush=True)
        write_csv(out_dir / "kv_capacity_results.csv", rows, CAPACITY_FIELDS)
        with open(out_dir / "kv_capacity_results.json", "w", encoding="utf-8") as handle:
            json.dump(rows, handle, ensure_ascii=False, indent=2)

        fit_rows = []
        fit_conditions = fit_check_conditions(variants, config)
        print(f"== context fit check: {len(fit_conditions)} conditions "
              f"(8192 + 128 tokens)", flush=True)
        for index, item in enumerate(fit_conditions, 1):
            model = next(m for m in variants["models"]
                         if m["model_id"] == item["model_id"])
            row = run_capacity_condition(
                model, item["quantization"], item["backend"], item["context"],
                item["kv"], config, raw_capacity)
            fit_rows.append(row)
            if row["status"] != "ok":
                failures += 1
            print(f"  [{row['status']} {index}/{len(fit_conditions)}] "
                  f"{row['condition_id']} cells="
                  f"{row['actual_context_capacity']}", flush=True)
        write_csv(out_dir / "kv_context_fit_check.csv", fit_rows, CAPACITY_FIELDS)

    bench = p3_benchmark.P3Benchmark(config, variants, out_dir)
    for experiment, filename in (("E2", "kv_decode_performance.csv"),
                                 ("E3", "kv_decode_supplementary.csv"),
                                 ("E4", "kv_prefill_performance.csv")):
        if experiment not in only:
            continue
        all_rows = []
        for pass_index in range(passes):
            conditions = make_perf_conditions(config, variants, experiment,
                                              pass_index)
            random.Random(int(config["seed"]) + pass_index).shuffle(conditions)
            print(f"== {experiment} pass {pass_index + 1}/{passes}: "
                  f"{len(conditions)} conditions", flush=True)
            for index, condition in enumerate(conditions, 1):
                try:
                    outcome = bench.run(condition, reuse=not args.no_reuse)
                    all_rows.extend(outcome["rows"])
                    state = "reused" if outcome["meta"].get("reused") else "ok"
                    print(f"  [{state} {index}/{len(conditions)}] "
                          f"{condition['id']}", flush=True)
                except Exception as exc:
                    meta = {"error": f"{type(exc).__name__}: {exc}"}
                    all_rows.append(p3_benchmark.P3Benchmark.failure_row(
                        condition, meta, "", ""))
                    print(f"  [fail {index}/{len(conditions)}] "
                          f"{condition['id']}: {exc}", flush=True)
                    failures += 1
        write_csv(out_dir / filename, all_rows, p3_benchmark.RESULT_FIELDS)
        failed = [r for r in all_rows if r["status"] != "ok"]
        failures += len(failed)
        print(f"{experiment}: {len(all_rows)} rows, {len(failed)} failed",
              flush=True)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
