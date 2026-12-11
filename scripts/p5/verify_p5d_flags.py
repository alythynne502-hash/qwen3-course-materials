"""Launch short-lived servers with -lv 4 to capture KV/offload/FA log lines.

Verification only; no requests are sent and no performance is recorded.
"""
from __future__ import annotations

import re
import sys

from server_runner import (P5, ROOT, ServerRunner, load_config, resolve)

PAT = re.compile(
    r"(llama_kv_cache|flash_attn|offload|buffer size|type_k|type_v|"
    r"converting K|FA)", re.I)


def capture(tag, side, backend, model_key, extra, ctx=16384):
    cfg = load_config()
    build = resolve(cfg["binaries"][side][backend])
    args = ["-np", "4", "-t", "8", "-tb", "16", "-b", "2048", "-ub", "512",
            "-fa", "on", "-lv", "4", *extra]
    srv = ServerRunner(build, resolve(cfg["models"][model_key]), 19990,
                       args, ctx, P5 / "logs" / "generalization",
                       tag=f"verify_{tag}")
    try:
        srv.start(timeout=300)
        srv.stop()
    finally:
        srv.stop()
    text = srv.log_path.read_text(encoding="utf-8", errors="replace")
    lines = [ln for ln in text.splitlines() if PAT.search(ln)]
    print(f"== {tag} ({srv.log_path.name})")
    for ln in lines:
        print(ln)
    print()
    return srv.log_path


def main():
    model = "qwen3-1.7b-q4_k_m"
    capture("cpu_kv_q8_q4", "opt", "cpu", model,
            ["-ngl", "0", "-ctk", "q8_0", "-ctv", "q4_0"], ctx=18432)
    capture("cuda_ngl8", "opt", "cuda", model, ["-ngl", "8"])
    capture("cuda_ngl99", "opt", "cuda", model, ["-ngl", "99"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
