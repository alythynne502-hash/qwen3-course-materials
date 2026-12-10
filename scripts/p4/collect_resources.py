import argparse
import json
import sys
import time
from pathlib import Path

import psutil

from p4_common import ResourceSampler, ROOT


def main(argv=None):
    ap = argparse.ArgumentParser(description="Sample CPU/GPU resources of a process")
    ap.add_argument("--pid", type=int, required=True)
    ap.add_argument("--seconds", type=float, default=10.0)
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)

    if not psutil.pid_exists(args.pid):
        print(f"pid {args.pid} not found", file=sys.stderr)
        return 1
    sampler = ResourceSampler(args.pid, workdir=ROOT / "results" / "p4" / "tmp").start()
    time.sleep(args.seconds)
    summary = sampler.stop()
    text = json.dumps(summary, ensure_ascii=False, indent=1)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"written {args.out}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
