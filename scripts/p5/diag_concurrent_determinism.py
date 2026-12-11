"""Supplementary E2 control: fixed-prompt determinism under np4 decode.

Official E2 rotates prompt seeds per repeat (to avoid shared-prefix cache),
so its within-side repeat comparison is not an equality test. This control
keeps prompt ids fixed across 3 rounds and checks within-side and cross-side
token equality. Diagnostic only; not part of the paired throughput analysis.
"""
from __future__ import annotations

import json
import sys
import threading

from server_runner import (P5, ServerRunner, get_base_ids, load_config,
                           make_prompt, resolve)

QUAL = P5 / "quality" / "concurrent"
LOGS = P5 / "logs" / "quality"


def completion(port, prompt, n_predict, seed):
    import http.client
    import time
    payload = {
        "prompt": prompt, "n_predict": n_predict, "seed": seed,
        "temperature": 0.0, "top_k": 1, "top_p": 1.0, "min_p": 0.0,
        "typical_p": 1.0, "repeat_penalty": 1.0, "ignore_eos": True,
        "cache_prompt": False, "stream": False, "return_tokens": True,
    }
    t0 = time.perf_counter()
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=1800)
    try:
        conn.request("POST", "/completion", body=json.dumps(payload),
                     headers={"Content-Type": "application/json"})
        resp = conn.getresponse()
        obj = json.loads(resp.read().decode("utf-8", "replace"))
        return {"status": resp.status, "tokens": obj.get("tokens") or [],
                "content": obj.get("content") or "",
                "wall_s": time.perf_counter() - t0}
    finally:
        conn.close()


def run_group(port, prompts, n_predict, seeds):
    res = [None] * len(prompts)
    barrier = threading.Barrier(len(prompts))

    def worker(i):
        barrier.wait()
        res[i] = completion(port, prompts[i], n_predict, seeds[i])

    ths = [threading.Thread(target=worker, args=(i,))
           for i in range(len(prompts))]
    for t in ths:
        t.start()
    for t in ths:
        t.join()
    return res


def main():
    cfg = load_config()
    work = json.loads((P5.parents[1] / "configs/p5/workload_config.json")
                      .read_text(encoding="utf-8"))
    model_key = "qwen3-1.7b-q4_k_m"
    all_runs = {}
    for side, idx in (("orig", 0), ("opt", 1)):
        build = resolve(cfg["binaries"][side]["cpu"])
        srv = ServerRunner(build, resolve(cfg["models"][model_key]),
                           19962 + idx, ["-np", "4", "-t", "8", "-tb", "16",
                                         "-ngl", "0", "-b", "2048", "-ub", "512",
                                         "-fa", "on"], 16384, LOGS,
                           tag=f"e2det_{side}")
        try:
            srv.start()
            ids = get_base_ids(srv, model_key, work["base_text"])
            prompts = [make_prompt(ids, 512, seed=4100 + k) for k in range(4)]
            seeds = [42 + k for k in range(4)]
            rounds = [run_group(srv.port, prompts, 64, seeds) for _ in range(3)]
            all_runs[side] = rounds
        finally:
            srv.stop()

    out = {"protocol": {"parallel": 4, "rounds": 3, "prompt_seeds":
                        [4100, 4101, 4102, 4103], "n_predict": 64,
                        "note": "same prompts and seeds in every round"},
           "within_side": {}, "cross_side": {}}
    for side, rounds in all_runs.items():
        out["within_side"][side] = []
        for k in range(4):
            ref = rounds[0][k]["tokens"]
            out["within_side"][side].append({
                "queue": k,
                "equal_rounds": [ref == rounds[r][k]["tokens"]
                                 for r in range(3)],
                "lengths": [len(rounds[r][k]["tokens"]) for r in range(3)],
            })
    out["cross_side"] = []
    for r in range(3):
        for k in range(4):
            a = all_runs["orig"][r][k]
            b = all_runs["opt"][r][k]
            out["cross_side"].append({
                "round": r, "queue": k,
                "equal_tokens": a["tokens"] == b["tokens"],
                "equal_content": a["content"] == b["content"],
                "length_a": len(a["tokens"]), "length_b": len(b["tokens"]),
            })
    QUAL.mkdir(parents=True, exist_ok=True)
    (QUAL / "determinism_supplementary.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
