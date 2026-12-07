"""Sample CPU/GPU/memory utilization while a workload runs.

Uses psutil for host and process metrics and nvidia-smi for device metrics.
Sampling never terminates or alters other processes.
"""
from __future__ import annotations

import argparse
import csv
import statistics
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

try:
    import psutil
except ImportError as exc:  # pragma: no cover - environment guard
    raise SystemExit("psutil is required: pip install psutil") from exc

FIELDS = [
    "timestamp_utc", "elapsed_s",
    "cpu_percent_total", "cpu_percent_process", "cpu_percent_process_raw",
    "mem_used_bytes", "mem_available_bytes", "mem_percent", "process_rss_bytes",
    "gpu_util_percent", "gpu_mem_used_mib", "gpu_power_w", "gpu_temp_c",
    "gpu_clock_sm_mhz", "gpu_error",
]


def _gpu_sample(gpu_index: int) -> dict:
    query = ("utilization.gpu,memory.used,power.draw,temperature.gpu,clocks.sm")
    command = ["nvidia-smi", f"--query-gpu={query}", "--format=csv,noheader,nounits",
               "-i", str(gpu_index)]
    try:
        proc = subprocess.run(command, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=5)
        if proc.returncode != 0:
            return {"gpu_error": proc.stderr.strip()[:200] or "nvidia-smi failed"}
        parts = [p.strip() for p in proc.stdout.strip().split(",")]
        if len(parts) != 5:
            return {"gpu_error": f"unexpected nvidia-smi output: {proc.stdout.strip()[:200]}"}
        def num(text: str):
            try:
                return float(text)
            except ValueError:
                return None
        return {
            "gpu_util_percent": num(parts[0]),
            "gpu_mem_used_mib": num(parts[1]),
            "gpu_power_w": num(parts[2]),
            "gpu_temp_c": num(parts[3]),
            "gpu_clock_sm_mhz": num(parts[4]),
            "gpu_error": "",
        }
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"gpu_error": str(exc)[:200]}


class ResourceMonitor:
    def __init__(self, output_csv: Path, interval_s: float = 0.5,
                 gpu_index: int = 0, include_gpu: bool = True,
                 include_process: bool = True):
        if interval_s <= 0:
            raise ValueError("interval_s must be positive")
        self.output_csv = Path(output_csv)
        self.interval_s = interval_s
        self.gpu_index = gpu_index
        self.include_gpu = include_gpu
        self.include_process = include_process
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._file = None
        self._writer = None
        self._t0 = 0.0
        self.samples: list[dict] = []
        self._proc = psutil.Process() if include_process else None
        self._logical_cpus = psutil.cpu_count(logical=True) or 1
        # psutil's Process.cpu_percent returns 0 for freshly built Process
        # objects on this platform, so CPU is derived from cpu_times deltas.
        self._prev_cpu: dict[int, tuple[float, float]] = {}

    def _process_stats(self) -> tuple[float | None, float | None, int | None]:
        """CPU and RSS of the whole process tree (the benchmarked child)."""
        if not self._proc:
            return None, None, None
        now = time.perf_counter()
        try:
            procs = [self._proc] + self._proc.children(recursive=True)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            procs = [self._proc]
        cpu_raw, rss, found = 0.0, 0, False
        alive = set()
        for proc in procs:
            try:
                times = proc.cpu_times()
                cpu_s = times.user + times.system
                rss += proc.memory_info().rss
                found = True
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
            pid = proc.pid
            alive.add(pid)
            prev = self._prev_cpu.get(pid)
            if prev and now > prev[0] and cpu_s >= prev[1]:
                cpu_raw += (cpu_s - prev[1]) / (now - prev[0]) * 100.0
            self._prev_cpu[pid] = (now, cpu_s)
        for pid in list(self._prev_cpu):
            if pid not in alive:
                del self._prev_cpu[pid]
        if not found:
            return None, None, None
        return cpu_raw, cpu_raw / self._logical_cpus, rss

    def _sample(self) -> dict:
        vm = psutil.virtual_memory()
        cpu_raw, cpu_norm, rss = self._process_stats()
        row = {
            "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ"),
            "elapsed_s": round(time.perf_counter() - self._t0, 3),
            "cpu_percent_total": psutil.cpu_percent(interval=None),
            "cpu_percent_process": cpu_norm,
            "cpu_percent_process_raw": cpu_raw,
            "mem_used_bytes": vm.used,
            "mem_available_bytes": vm.available,
            "mem_percent": vm.percent,
            "process_rss_bytes": rss,
            "gpu_util_percent": None, "gpu_mem_used_mib": None, "gpu_power_w": None,
            "gpu_temp_c": None, "gpu_clock_sm_mhz": None, "gpu_error": "",
        }
        if self.include_gpu:
            row.update(_gpu_sample(self.gpu_index))
        return row

    def _loop(self) -> None:
        while not self._stop.wait(self.interval_s):
            row = self._sample()
            self.samples.append(row)
            if self._writer:
                self._writer.writerow(row)
                self._file.flush()

    def start(self) -> "ResourceMonitor":
        self.output_csv.parent.mkdir(parents=True, exist_ok=True)
        self._file = open(self.output_csv, "w", newline="", encoding="utf-8")
        self._writer = csv.DictWriter(self._file, fieldnames=FIELDS)
        self._writer.writeheader()
        self._file.flush()
        # Prime psutil counters so the first real sample is meaningful.
        psutil.cpu_percent(interval=None)
        if self._proc:
            self._proc.cpu_percent(interval=None)
        self._t0 = time.perf_counter()
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        return self

    def stop(self) -> list[dict]:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)
        if self._file:
            self._file.close()
            self._file = None
            self._writer = None
        return self.samples

    def __enter__(self) -> "ResourceMonitor":
        return self.start()

    def __exit__(self, exc_type, exc, tb) -> None:
        self.stop()


def summarize(samples: list[dict], field: str) -> dict:
    values = [s[field] for s in samples
              if s.get(field) is not None and isinstance(s.get(field), (int, float))]
    if not values:
        return {"count": 0, "mean": None, "max": None, "min": None}
    return {"count": len(values), "mean": statistics.fmean(values),
            "max": max(values), "min": min(values)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sample resource utilization")
    parser.add_argument("--output", default="results/p2/resource/monitor_cli.csv")
    parser.add_argument("--duration", type=float, default=10.0)
    parser.add_argument("--interval", type=float, default=0.5)
    parser.add_argument("--gpu-index", type=int, default=0)
    parser.add_argument("--no-gpu", action="store_true")
    args = parser.parse_args(argv)

    output = Path(args.output)
    if not output.is_absolute():
        output = (Path.cwd() / output).resolve()
    monitor = ResourceMonitor(output, interval_s=args.interval,
                              gpu_index=args.gpu_index,
                              include_gpu=not args.no_gpu).start()
    time.sleep(args.duration)
    samples = monitor.stop()
    print(f"samples={len(samples)} file={output}")
    for field in ("cpu_percent_total", "mem_percent", "gpu_util_percent", "gpu_mem_used_mib"):
        print(field, summarize(samples, field))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
