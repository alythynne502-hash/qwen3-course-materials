"""Run one P3 llama-bench condition and normalize its JSON output.

This is a thin P3 adapter over the P2 runner conventions. Every condition keeps
its raw stdout/stderr, the exact command, the pass/batch identity and the
before/after GPU state. A failed condition stays a recorded failure.
"""
from __future__ import annotations

import json
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = ROOT.parent

MODEL_PREFIX = {"qwen3-1.7b": "Qwen3-1.7B", "qwen3-0.6b": "Qwen3-0.6B"}

RESULT_FIELDS = [
    "condition_id", "experiment", "model_id", "quantization", "backend",
    "n_gpu_layers_requested", "workload", "n_prompt", "n_gen", "n_depth",
    "n_ctx_expected", "type_k", "type_v", "flash_attn", "pass_index", "batch_id",
    "avg_ns", "stddev_ns", "avg_ts", "stddev_ts", "repetitions",
    "n_threads", "n_gpu_layers_reported", "n_batch", "n_ubatch",
    "type_k_reported", "type_v_reported", "flash_attn_reported",
    "no_op_offload", "build_commit", "build_number", "backends", "gpu_info",
    "model_size", "model_n_params", "test_time", "samples_ts",
    "status", "error", "raw_file", "meta_file", "started_utc", "finished_utc",
    "duration_s", "process_peak_rss_bytes", "gpu_mem_before_mib",
    "gpu_mem_after_mib", "gpu_device_mem_peak_mib",
    "gpu_util_before", "gpu_util_after", "cpu_util_percent_peak",
    "gpu_util_percent_peak", "gpu_power_w_peak", "gpu_temp_c_peak",
]


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def resolve(path_str: str) -> Path:
    path = Path(path_str)
    return path if path.is_absolute() else (PROJECT_ROOT / path).resolve()


def variant_path(model: dict, quantization: str) -> Path:
    if quantization.upper() == "F16":
        return resolve(model["source_gguf"])
    prefix = MODEL_PREFIX.get(model["model_id"], model["model_id"])
    return resolve(model["output_dir"]) / f"{prefix}-{quantization}.gguf"


def model_map(variants: dict) -> dict[str, dict]:
    return {model["model_id"]: model for model in variants["models"]}


def gpu_state() -> dict:
    query = "utilization.gpu,memory.used,power.draw,temperature.gpu"
    try:
        proc = subprocess.run(
            ["nvidia-smi", f"--query-gpu={query}", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=5)
        if proc.returncode != 0:
            return {"error": proc.stderr.strip()[:200]}
        parts = [p.strip() for p in proc.stdout.strip().splitlines()[0].split(",")]
        if len(parts) != 4:
            return {"error": f"unexpected nvidia-smi output: {proc.stdout.strip()[:200]}"}
        return {"util_percent": float(parts[0]), "mem_used_mib": float(parts[1]),
                "power_w": float(parts[2]), "temp_c": float(parts[3])}
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        return {"error": str(exc)[:200]}


def build_benchmark_command(exe: Path, model_path: Path, condition: dict,
                            config: dict) -> list[str]:
    args = [
        str(exe), "-m", str(model_path),
        "-p", str(condition["n_prompt"]), "-n", str(condition["n_gen"]),
        "-t", str(config["threads"]),
        "-b", str(config["batch_size"]), "-ub", str(config["ubatch_size"]),
        "-r", str(config["repetitions"]),
        "-ngl", str(condition["n_gpu_layers"]),
        "-ctk", condition.get("type_k", config["kv_reference"]["type_k"]),
        "-ctv", condition.get("type_v", config["kv_reference"]["type_v"]),
        "-fa", condition.get("flash_attn", config["flash_attn"]),
        "-nopo", str(config["no_op_offload"]),
        "--no-host", "1",
        "-o", "json",
    ]
    n_depth = int(condition.get("n_depth", 0))
    if n_depth:
        args += ["-d", str(n_depth)]
    return args


def parse_benchmark_output(text: str) -> list[dict]:
    text = text.strip()
    if not text:
        raise ValueError("llama-bench produced empty stdout")
    data = json.loads(text)
    if not isinstance(data, list) or not data:
        raise ValueError("llama-bench JSON is not a non-empty list")
    return data


def result_rows(condition: dict, records: list[dict], meta: dict,
                raw_file: str, meta_file: str) -> list[dict]:
    rows = []
    for record in records:
        samples = record.get("samples_ts", [])
        row = {
            "condition_id": condition["id"],
            "experiment": condition.get("experiment"),
            "model_id": condition["model_id"],
            "quantization": condition["quantization"],
            "backend": condition["backend"],
            "n_gpu_layers_requested": condition["n_gpu_layers"],
            "workload": condition.get("workload"),
            "n_prompt": int(record.get("n_prompt", 0)),
            "n_gen": int(record.get("n_gen", 0)),
            "n_depth": int(record.get("n_depth", 0)),
            "n_ctx_expected": (int(record.get("n_prompt", 0))
                               + int(record.get("n_gen", 0))
                               + int(record.get("n_depth", 0))),
            "type_k": condition.get("type_k"),
            "type_v": condition.get("type_v"),
            "flash_attn": condition.get("flash_attn", "on"),
            "pass_index": condition.get("pass_index"),
            "batch_id": condition.get("batch_id"),
            "avg_ns": record.get("avg_ns"),
            "stddev_ns": record.get("stddev_ns"),
            "avg_ts": record.get("avg_ts"),
            "stddev_ts": record.get("stddev_ts"),
            "repetitions": len(samples),
            "n_threads": record.get("n_threads"),
            "n_gpu_layers_reported": record.get("n_gpu_layers"),
            "n_batch": record.get("n_batch"),
            "n_ubatch": record.get("n_ubatch"),
            "type_k_reported": record.get("type_k"),
            "type_v_reported": record.get("type_v"),
            "flash_attn_reported": record.get("flash_attn"),
            "no_op_offload": record.get("no_op_offload"),
            "build_commit": record.get("build_commit"),
            "build_number": record.get("build_number"),
            "backends": record.get("backends"),
            "gpu_info": record.get("gpu_info"),
            "model_size": record.get("model_size"),
            "model_n_params": record.get("model_n_params"),
            "test_time": record.get("test_time"),
            "samples_ts": ";".join(f"{v:.6f}" for v in samples),
            "status": "ok", "error": None,
            "raw_file": raw_file, "meta_file": meta_file,
            "started_utc": meta.get("started_utc"),
            "finished_utc": meta.get("finished_utc"),
            "duration_s": meta.get("duration_s"),
            "process_peak_rss_bytes": meta.get("process_peak_rss_bytes"),
            "gpu_mem_before_mib": meta.get("gpu_before", {}).get("mem_used_mib"),
            "gpu_mem_after_mib": meta.get("gpu_after", {}).get("mem_used_mib"),
            "gpu_device_mem_peak_mib": meta.get("gpu_device_mem_peak_mib"),
            "gpu_util_before": meta.get("gpu_before", {}).get("util_percent"),
            "gpu_util_after": meta.get("gpu_after", {}).get("util_percent"),
            "cpu_util_percent_peak": meta.get("cpu_util_percent_peak"),
            "gpu_util_percent_peak": meta.get("gpu_util_percent_peak"),
            "gpu_power_w_peak": meta.get("gpu_power_w_peak"),
            "gpu_temp_c_peak": meta.get("gpu_temp_c_peak"),
        }
        rows.append({key: row.get(key) for key in RESULT_FIELDS})
    return rows


class ResourceSampler:
    """Samples process-tree RSS and device-wide GPU memory while a benchmark runs.

    GPU memory is device-wide under WDDM and also includes other workloads, so it
    is kept separate from the benchmark process RSS.
    """

    def __init__(self) -> None:
        self.proc = None
        self.peak_rss = 0
        self.peak_gpu_mib = None
        self.peak_cpu_percent = None
        self.peak_gpu_util = None
        self.peak_power_w = None
        self.peak_temp_c = None
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, daemon=True)

    def _loop(self) -> None:
        import psutil
        ps_proc = None
        ps_pid = None
        while not self._stop.wait(0.5):
            proc = self.proc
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
            try:
                self.peak_cpu_percent = max(
                    self.peak_cpu_percent or 0.0, psutil.cpu_percent(interval=None))
            except Exception:
                pass
            state = gpu_state()
            mem = state.get("mem_used_mib")
            if mem is not None:
                self.peak_gpu_mib = max(self.peak_gpu_mib or 0, mem)
            util = state.get("util_percent")
            if util is not None:
                self.peak_gpu_util = max(self.peak_gpu_util or 0, util)
            power = state.get("power_w")
            if power is not None:
                self.peak_power_w = max(self.peak_power_w or 0, power)
            temp = state.get("temp_c")
            if temp is not None:
                self.peak_temp_c = max(self.peak_temp_c or 0, temp)

    def start(self) -> "ResourceSampler":
        self._thread.start()
        return self

    def stop(self) -> dict:
        self._stop.set()
        self._thread.join(timeout=5)
        return {
            "process_peak_rss_bytes": self.peak_rss or None,
            "gpu_device_mem_peak_mib": self.peak_gpu_mib,
            "cpu_util_percent_peak": self.peak_cpu_percent,
            "gpu_util_percent_peak": self.peak_gpu_util,
            "gpu_power_w_peak": self.peak_power_w,
            "gpu_temp_c_peak": self.peak_temp_c,
        }


class P3Benchmark:
    def __init__(self, config: dict, variants: dict, output_dir: Path):
        self.config = config
        self.models = model_map(variants)
        self.output_dir = Path(output_dir)
        self.raw_dir = self.output_dir / "raw"
        self.raw_dir.mkdir(parents=True, exist_ok=True)

    def _binary(self, backend: str) -> Path:
        spec = next((b for b in self.config["backends"] if b["id"] == backend), None)
        build = spec["build"] if spec else (
            "cuda" if backend.startswith("cuda") else "cpu")
        return resolve(self.config["binaries"][build])

    def _paths(self, condition: dict) -> tuple[Path, Path]:
        model = self.models[condition["model_id"]]
        exe = self._binary(condition["backend"])
        model_path = variant_path(model, condition["quantization"])
        if not exe.exists():
            raise FileNotFoundError(f"benchmark binary not found: {exe}")
        if not model_path.exists():
            raise FileNotFoundError(f"model not found: {model_path}")
        return exe, model_path

    def _tag(self, condition: dict) -> str:
        pass_index = condition.get("pass_index", 0)
        return f"{condition['id']}_p{pass_index}"

    def run(self, condition: dict, reuse: bool = True) -> dict:
        exe, model_path = self._paths(condition)
        tag = self._tag(condition)
        stdout_path = self.raw_dir / f"{tag}.json"
        stderr_path = self.raw_dir / f"{tag}.stderr.txt"
        meta_path = self.raw_dir / f"{tag}.meta.json"
        if reuse and stdout_path.exists() and meta_path.exists():
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if meta.get("returncode") == 0:
                try:
                    records = parse_benchmark_output(stdout_path.read_text(encoding="utf-8"))
                    meta["reused"] = True
                    return {"condition": condition, "records": records, "meta": meta,
                            "rows": result_rows(condition, records, meta,
                                                stdout_path.name, meta_path.name)}
                except ValueError:
                    pass

        command = build_benchmark_command(exe, model_path, condition, self.config)
        started = utc_now()
        gpu_before = gpu_state()
        t0 = time.perf_counter()
        timed_out = False
        sampler = ResourceSampler().start()
        try:
            process = subprocess.Popen(
                command, cwd=str(PROJECT_ROOT), stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, text=True, encoding="utf-8",
                errors="replace")
            sampler.proc = process
            stdout, stderr = process.communicate(
                timeout=int(self.config.get("timeout_seconds", 3600)))
            returncode = process.returncode
        except subprocess.TimeoutExpired:
            timed_out = True
            process.kill()
            stdout, stderr = process.communicate()
            returncode = -9
        finally:
            peaks = sampler.stop()
        stdout = stdout or ""
        stderr = stderr or ""
        if timed_out:
            stderr += "\nTIMEOUT"
        duration = time.perf_counter() - t0
        finished = utc_now()
        stdout_path.write_text(stdout, encoding="utf-8")
        stderr_path.write_text(stderr, encoding="utf-8")
        meta = {
            "condition_id": condition["id"], "tag": tag,
            "experiment": condition.get("experiment"),
            "pass_index": condition.get("pass_index"),
            "batch_id": condition.get("batch_id"),
            "command": command, "model_path": str(model_path),
            "started_utc": started, "finished_utc": finished,
            "duration_s": round(duration, 3), "returncode": returncode,
            "timed_out": timed_out, "reused": False,
            "process_peak_rss_bytes": peaks["process_peak_rss_bytes"],
            "gpu_device_mem_peak_mib": peaks["gpu_device_mem_peak_mib"],
            "cpu_util_percent_peak": peaks["cpu_util_percent_peak"],
            "gpu_util_percent_peak": peaks["gpu_util_percent_peak"],
            "gpu_power_w_peak": peaks["gpu_power_w_peak"],
            "gpu_temp_c_peak": peaks["gpu_temp_c_peak"],
            "stdout_file": stdout_path.name, "stderr_file": stderr_path.name,
            "gpu_before": gpu_before, "gpu_after": gpu_state(),
            "stderr_tail": stderr[-2000:],
        }
        records: list[dict] = []
        rows: list[dict] = []
        if returncode != 0:
            meta["error"] = f"exit code {returncode}"
            rows = [self.failure_row(condition, meta, stdout_path.name, meta_path.name)]
        else:
            try:
                records = parse_benchmark_output(stdout)
                rows = result_rows(condition, records, meta,
                                   stdout_path.name, meta_path.name)
                meta["records"] = len(records)
            except ValueError as exc:
                meta["error"] = f"parse error: {exc}"
                rows = [self.failure_row(condition, meta, stdout_path.name,
                                         meta_path.name)]
        meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2),
                             encoding="utf-8")
        return {"condition": condition, "records": records, "meta": meta,
                "rows": rows}

    @staticmethod
    def failure_row(condition: dict, meta: dict, raw_file: str,
                    meta_file: str) -> dict:
        row = {key: None for key in RESULT_FIELDS}
        row.update({
            "condition_id": condition["id"],
            "experiment": condition.get("experiment"),
            "model_id": condition["model_id"],
            "quantization": condition["quantization"],
            "backend": condition["backend"],
            "n_gpu_layers_requested": condition["n_gpu_layers"],
            "workload": condition.get("workload"),
            "n_prompt": condition.get("n_prompt"),
            "n_gen": condition.get("n_gen"),
            "n_depth": condition.get("n_depth", 0),
            "type_k": condition.get("type_k"),
            "type_v": condition.get("type_v"),
            "flash_attn": condition.get("flash_attn", "on"),
            "pass_index": condition.get("pass_index"),
            "batch_id": condition.get("batch_id"),
            "status": "failed", "error": meta.get("error"),
            "raw_file": raw_file, "meta_file": meta_file,
            "started_utc": meta.get("started_utc"),
            "finished_utc": meta.get("finished_utc"),
            "duration_s": meta.get("duration_s"),
            "process_peak_rss_bytes": meta.get("process_peak_rss_bytes"),
            "gpu_mem_before_mib": meta.get("gpu_before", {}).get("mem_used_mib"),
            "gpu_mem_after_mib": meta.get("gpu_after", {}).get("mem_used_mib"),
            "gpu_device_mem_peak_mib": meta.get("gpu_device_mem_peak_mib"),
            "gpu_util_before": meta.get("gpu_before", {}).get("util_percent"),
            "gpu_util_after": meta.get("gpu_after", {}).get("util_percent"),
            "cpu_util_percent_peak": meta.get("cpu_util_percent_peak"),
            "gpu_util_percent_peak": meta.get("gpu_util_percent_peak"),
            "gpu_power_w_peak": meta.get("gpu_power_w_peak"),
            "gpu_temp_c_peak": meta.get("gpu_temp_c_peak"),
        })
        return {key: row.get(key) for key in RESULT_FIELDS}
