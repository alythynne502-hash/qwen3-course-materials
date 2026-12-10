import argparse
import json
import shutil
import subprocess
import time
from datetime import datetime
from pathlib import Path

import psutil

from p4_common import ROOT

BUSY_MARKERS = ("train_fiov_masac.py", "run_experiment.py")


def gpu_state():
    exe = shutil.which("nvidia-smi")
    if not exe:
        return None
    try:
        out = subprocess.run(
            [exe, "--query-gpu=utilization.gpu,memory.used,memory.total",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=10).stdout.strip().splitlines()
        util, used, total = [float(x) for x in out[0].split(",")]
        return {"util": util, "mem_used_mib": used, "mem_total_mib": total,
                "mem_free_mib": total - used}
    except Exception:
        return None


def busy_processes():
    hits = []
    for p in psutil.process_iter(["pid", "name"]):
        try:
            if p.info["name"] != "python.exe":
                continue
            cmd = " ".join(p.cmdline())
            if any(m in cmd for m in BUSY_MARKERS):
                hits.append(p.pid)
        except Exception:
            pass
    return hits


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--interval", type=float, default=15.0)
    ap.add_argument("--need-ticks", type=int, default=12)
    ap.add_argument("--cpu-limit", type=float, default=25.0)
    ap.add_argument("--mem-min-mb", type=float, default=4000.0)
    ap.add_argument("--vram-min-mb", type=float, default=4500.0)
    ap.add_argument("--log", default=str(ROOT / "results" / "p4" / "wait_idle.log"))
    args = ap.parse_args(argv)

    log_path = Path(args.log)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    good = 0
    while True:
        procs = busy_processes()
        cpu = psutil.cpu_percent(interval=2)
        mem = psutil.virtual_memory().available / 2 ** 20
        gpu = gpu_state()
        gpu_ok = gpu is None or gpu["mem_free_mib"] >= args.vram_min_mb
        ok = (not procs) and cpu < args.cpu_limit and mem >= args.mem_min_mb and gpu_ok
        good = good + 1 if ok else 0
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps({
                "t": datetime.now().strftime("%H:%M:%S"),
                "cpu": round(cpu, 1), "mem_free_mb": round(mem),
                "gpu": gpu, "busy_pids": procs, "good_ticks": good,
            }, ensure_ascii=False) + "\n")
        if good >= args.need_ticks:
            print(f"P4_RESUME_READY cpu={cpu:.1f}% mem_free={mem:.0f}MB "
                  f"gpu={gpu} busy_procs=0 after {good} ticks", flush=True)
            return 0
        time.sleep(args.interval)


if __name__ == "__main__":
    raise SystemExit(main())
