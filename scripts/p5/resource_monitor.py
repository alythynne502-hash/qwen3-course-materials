"""P5 resource monitoring: wraps the P4 sampler and exposes a snapshot API."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "p4"))
from p4_common import ResourceSampler, nvidia_snapshot  # noqa: E402,F401

P5_TMP = ROOT / "results" / "p5" / "tmp"


def start_sampler(pid, interval=0.5):
    return ResourceSampler(pid, interval=interval, workdir=P5_TMP).start()


def snapshot():
    import psutil
    return {
        "cpu_total_percent": psutil.cpu_percent(interval=0.2),
        "mem_available_mb": psutil.virtual_memory().available / (1024 * 1024),
        "mem_percent": psutil.virtual_memory().percent,
        **nvidia_snapshot(),
    }
