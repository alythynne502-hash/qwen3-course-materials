import http.client
import json
import os
import shutil
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[2]
LLAMA = ROOT.parent / "llama.cpp"
MODELS = ROOT.parent / "models"


def nvidia_snapshot():
    exe = shutil.which("nvidia-smi")
    if not exe:
        return {}
    query = "utilization.gpu,memory.used,temperature.gpu,power.draw,clocks.sm"
    try:
        out = subprocess.run(
            [exe, f"--query-gpu={query}", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5,
        ).stdout.strip().splitlines()
    except Exception:
        return {}
    if not out:
        return {}
    parts = [p.strip() for p in out[0].split(",")]

    def num(v):
        try:
            return float(v)
        except ValueError:
            return None

    return {
        "gpu_util_percent": num(parts[0]),
        "gpu_mem_used_mib": num(parts[1]),
        "gpu_temp_c": num(parts[2]),
        "gpu_power_w": num(parts[3]),
        "gpu_clock_sm_mhz": num(parts[4]),
    }


class ResourceSampler:
    def __init__(self, pid, interval=0.5, workdir=None):
        self.pid = pid
        self.interval = interval
        self.workdir = Path(workdir or ROOT / "results" / "p4" / "tmp")
        self.workdir.mkdir(parents=True, exist_ok=True)
        self._stop = threading.Event()
        self._thread = None
        self.samples = []
        self.bg = {}
        self._proc = None
        self._typeperf = None
        self._typeperf_csv = self.workdir / f"perf_{int(time.time()*1000)}_{pid}.csv"

    def _typeperf_start(self):
        exe = shutil.which("typeperf")
        if not exe:
            return
        cmd = [exe,
               r"\Processor Information(_Total)\% Processor Performance",
               r"\Thermal Zone Information(*)\Temperature",
               "-si", "1", "-f", "CSV", "-o", str(self._typeperf_csv)]
        try:
            self._typeperf = subprocess.Popen(cmd, stdout=subprocess.DEVNULL,
                                              stderr=subprocess.DEVNULL,
                                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except Exception:
            self._typeperf = None

    def _typeperf_stop(self):
        perf = []
        therm = []
        if self._typeperf is not None:
            try:
                self._typeperf.terminate()
                self._typeperf.wait(timeout=5)
            except Exception:
                try:
                    self._typeperf.kill()
                except Exception:
                    pass
        if self._typeperf_csv.exists():
            try:
                lines = self._typeperf_csv.read_text(encoding="utf-8", errors="replace").splitlines()
                for line in lines[2:]:
                    cols = [c.strip().strip('"') for c in line.split(",")]
                    if len(cols) >= 3:
                        try:
                            perf.append(float(cols[1]))
                        except ValueError:
                            pass
                        try:
                            t = float(cols[2])
                            therm.append(t - 273.15 if t > 200 else t)
                        except ValueError:
                            pass
            except Exception:
                pass
        return perf, therm

    def _loop(self):
        while not self._stop.is_set():
            rec = {"t": time.time()}
            try:
                rec["cpu_total"] = psutil.cpu_percent(interval=None)
                rec["cpu_per_core"] = psutil.cpu_percent(interval=None, percpu=True)
            except Exception:
                rec["cpu_total"] = None
                rec["cpu_per_core"] = []
            if self._proc is not None:
                try:
                    rec["rss_mb"] = self._proc.memory_info().rss / (1024 * 1024)
                except Exception:
                    rec["rss_mb"] = None
                try:
                    rec["cpu_process"] = self._proc.cpu_percent(interval=None)
                except Exception:
                    rec["cpu_process"] = None
            rec.update(nvidia_snapshot())
            self.samples.append(rec)
            self._stop.wait(self.interval)

    def start(self):
        try:
            self._proc = psutil.Process(self.pid)
            self._proc.cpu_percent(interval=None)
        except Exception:
            self._proc = None
        try:
            psutil.cpu_percent(interval=None)
            psutil.cpu_percent(interval=None, percpu=True)
        except Exception:
            pass
        self.bg = {
            "cpu_total_percent": psutil.cpu_percent(interval=0.2),
            "mem_available_mb": psutil.virtual_memory().available / (1024 * 1024),
            "mem_percent": psutil.virtual_memory().percent,
            **nvidia_snapshot(),
        }
        self._typeperf_start()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        return self

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
        perf, therm = self._typeperf_stop()

        def vals(key):
            return [s[key] for s in self.samples if s.get(key) is not None]

        def mean(xs):
            return sum(xs) / len(xs) if xs else None

        per_core_max = []
        per_core_mean = []
        if self.samples:
            n = max((len(s.get("cpu_per_core") or []) for s in self.samples), default=0)
            for i in range(n):
                col = [s["cpu_per_core"][i] for s in self.samples
                       if s.get("cpu_per_core") and len(s["cpu_per_core"]) > i]
                per_core_max.append(max(col) if col else None)
                per_core_mean.append(mean(col))

        base_mhz = 2400.0
        summary = {
            "samples": len(self.samples),
            "cpu_total_mean": mean(vals("cpu_total")),
            "cpu_total_max": max(vals("cpu_total")) if vals("cpu_total") else None,
            "cpu_process_mean": mean(vals("cpu_process")),
            "cpu_process_max": max(vals("cpu_process")) if vals("cpu_process") else None,
            "cpu_per_core_max": per_core_max,
            "cpu_per_core_mean": per_core_mean,
            "rss_mean_mb": mean(vals("rss_mb")),
            "rss_max_mb": max(vals("rss_mb")) if vals("rss_mb") else None,
            "gpu_util_mean": mean(vals("gpu_util_percent")),
            "gpu_util_max": max(vals("gpu_util_percent")) if vals("gpu_util_percent") else None,
            "gpu_mem_max_mib": max(vals("gpu_mem_used_mib")) if vals("gpu_mem_used_mib") else None,
            "gpu_temp_max_c": max(vals("gpu_temp_c")) if vals("gpu_temp_c") else None,
            "gpu_power_max_w": max(vals("gpu_power_w")) if vals("gpu_power_w") else None,
            "gpu_clock_max_mhz": max(vals("gpu_clock_sm_mhz")) if vals("gpu_clock_sm_mhz") else None,
            "cpu_perf_pct_mean": mean(perf),
            "cpu_perf_pct_max": max(perf) if perf else None,
            "cpu_freq_mhz_mean": mean([base_mhz * p / 100.0 for p in perf]),
            "cpu_freq_mhz_max": base_mhz * max(perf) / 100.0 if perf else None,
            "cpu_thermal_zone_c_max": max(therm) if therm else None,
            "cpu_thermal_zone_note": "ACPI Thermal Zone counter; not a per-core CPU temperature",
            "background": self.bg,
        }
        try:
            if self._typeperf_csv.exists():
                self._typeperf_csv.unlink()
        except Exception:
            pass
        return summary


class LlamaServer:
    def __init__(self, build="cpu", model=None, port=18081, extra_args=None,
                 ctx=4608, log_dir=None, tag="srv", build_dir=None):
        self.build = build
        if build_dir is not None:
            exe_dir = Path(build_dir) / "bin" / "Release"
        else:
            exe_dir = LLAMA / ("build-cpu" if build == "cpu" else "build-cuda") / "bin" / "Release"
        self.exe = exe_dir / "llama-server.exe"
        self.model = Path(model or MODELS / "Qwen3-1.7B" / "Qwen3-1.7B-Q4_K_M.gguf")
        self.port = port
        self.ctx = ctx
        self.extra_args = list(extra_args or [])
        self.log_dir = Path(log_dir or ROOT / "results" / "p4" / "tmp")
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.tag = tag
        self.proc = None
        self.log_path = self.log_dir / f"{tag}_{int(time.time()*1000)}.log"
        self.startup_s = None
        self.health = None

    def base_args(self):
        return [
            str(self.exe),
            "-m", str(self.model),
            "--host", "127.0.0.1",
            "--port", str(self.port),
            "-c", str(self.ctx),
            "--no-warmup",
            "--metrics",
            *self.extra_args,
        ]

    def start(self, timeout=300):
        if not self.exe.exists():
            raise RuntimeError(f"missing {self.exe}")
        t0 = time.time()
        self._log = open(self.log_path, "wb")
        self.proc = subprocess.Popen(
            self.base_args(), cwd=str(self.exe.parent),
            stdout=self._log, stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        deadline = t0 + timeout
        while time.time() < deadline:
            if self.proc.poll() is not None:
                raise RuntimeError(f"server exited rc={self.proc.returncode}; see {self.log_path}")
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/health", timeout=2) as r:
                    body = r.read().decode("utf-8", "replace")
                if r.status == 200:
                    self.health = json.loads(body)
                    self.startup_s = time.time() - t0
                    return self
            except Exception:
                pass
            time.sleep(0.25)
        self.stop()
        raise RuntimeError(f"server startup timeout; see {self.log_path}")

    def stop(self):
        if self.proc is not None and self.proc.poll() is None:
            try:
                self.proc.terminate()
                self.proc.wait(timeout=20)
            except Exception:
                try:
                    self.proc.kill()
                except Exception:
                    pass
        try:
            if getattr(self, "_log", None):
                self._log.close()
        except Exception:
            pass
        self.proc = None


def http_json(port, path, payload=None, timeout=1800):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        if payload is None:
            conn.request("GET", path)
        else:
            conn.request("POST", path, body=json.dumps(payload),
                         headers={"Content-Type": "application/json"})
        resp = conn.getresponse()
        data = resp.read()
        return resp.status, json.loads(data.decode("utf-8", "replace"))
    finally:
        conn.close()


def tokenize(port, text):
    status, obj = http_json(port, "/tokenize", {"content": text, "add_special": False}, timeout=60)
    if status != 200:
        raise RuntimeError(f"tokenize failed: {status} {obj}")
    return [int(t) for t in obj["tokens"]]


def make_prompt(base_ids, length, seed=0):
    if not base_ids:
        raise ValueError("empty base ids")
    ids = []
    shift = seed % len(base_ids)
    rotated = base_ids[shift:] + base_ids[:shift]
    while len(ids) < length:
        ids.extend(rotated)
    return ids[:length]


def completion(port, tokens, n_predict=128, seed=42, timeout=1800):
    payload = {
        "prompt": tokens,
        "n_predict": n_predict,
        "temperature": 0.0,
        "top_k": 1,
        "top_p": 1.0,
        "min_p": 0.0,
        "typical_p": 1.0,
        "ignore_eos": True,
        "cache_prompt": False,
        "stream": False,
        "seed": seed,
    }
    t0 = time.perf_counter()
    status, obj = http_json(port, "/completion", payload, timeout=timeout)
    wall_ms = (time.perf_counter() - t0) * 1000.0
    return status, obj, wall_ms


def run_concurrent(port, token_lists, n_predict=128, timeout=1800):
    results = [None] * len(token_lists)
    barrier = threading.Barrier(len(token_lists))

    def worker(i, toks):
        barrier.wait()
        try:
            results[i] = completion(port, toks, n_predict=n_predict, seed=1000 + i, timeout=timeout)
        except Exception as e:
            results[i] = (None, {"error": repr(e)}, float("nan"))

    threads = [threading.Thread(target=worker, args=(i, t)) for i, t in enumerate(token_lists)]
    t0 = time.perf_counter()
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    wall_s = time.perf_counter() - t0
    return results, wall_s


def result_row(cond, rep, status, obj, wall_ms):
    timings = (obj or {}).get("timings") or {}
    ok = status == 200 and bool((obj or {}).get("tokens_predicted") is not None)
    return {
        "condition_id": cond,
        "rep": rep,
        "http_status": status,
        "ok": ok,
        "error": None if ok else str((obj or {}).get("error") or "http")[:500],
        "wall_ms": wall_ms,
        "n_prompt_tokens": timings.get("prompt_n"),
        "n_predicted": timings.get("predicted_n"),
        "prompt_ms": timings.get("prompt_ms"),
        "prompt_per_token_ms": timings.get("prompt_per_token_ms"),
        "pp_tps": timings.get("prompt_per_second"),
        "predicted_ms": timings.get("predicted_ms"),
        "tpot_ms": timings.get("predicted_per_token_ms"),
        "tg_tps": timings.get("predicted_per_second"),
        "tokens_predicted": (obj or {}).get("tokens_predicted"),
        "tokens_evaluated": (obj or {}).get("tokens_evaluated"),
        "timings": timings,
        "response": {k: v for k, v in (obj or {}).items() if k not in ("content", "timings")},
    }
