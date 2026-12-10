import argparse
import json
import random
import sys
import time

from p4_common import (ROOT, LlamaServer, MODELS, ResourceSampler, make_prompt,
                       result_row, run_concurrent, tokenize)

P4 = ROOT / "results" / "p4"
OUT = P4 / "e5" / "c1_ab"
RAW = OUT / "raw"
LOGS = OUT / "logs"
TMP = P4 / "tmp"

Q4 = MODELS / "Qwen3-1.7B" / "Qwen3-1.7B-Q4_K_M.gguf"

BASE_TEXT = (
    "The quick brown fox jumps over the lazy dog. In a distant valley, engineers measured "
    "latency, throughput, and energy while autumn leaves fell. 机器学习推理性能取决于线程调度、"
    "内存带宽与缓存局部性。The model processes tokens sequentially, and each layer transforms "
    "hidden states with attention and feed-forward networks. 基准测试必须固定输入长度、生成长度、"
    "线程数与卸载配置，并记录环境温度与频率。A reproducible experiment repeats warmups and "
    "interleaves conditions to reduce drift from background load. 数据采集包括每核利用率、"
    "进程常驻内存、显卡显存与功耗。"
)

CTX = 4608
NP = 4
PROMPT = 512
N_PREDICT = 128
CONFIGS = {
    "X": {"t": 8, "tb": 16},
    "Y": {"t": 16, "tb": 8},
    "N": {"t": 8, "tb": 8},
    "Z": {"t": 16, "tb": 16},
}


def run_block(cfg_id, cfg, cycle, port, warmups, reps):
    extra = ["-np", str(NP), "-t", str(cfg["t"]), "-tb", str(cfg["tb"])]
    srv = LlamaServer(build="cpu", model=Q4, port=port, extra_args=extra, ctx=CTX,
                      log_dir=LOGS, tag=f"{cfg_id}_c{cycle}")
    srv.start()
    try:
        base_ids = tokenize(port, BASE_TEXT)
        rounds = []
        for phase, n_rounds, n_predict in (("warmup", warmups, 16), ("run", reps, N_PREDICT)):
            for rep in range(n_rounds):
                toks = [make_prompt(base_ids, PROMPT, seed=7000 + 97 * rep + 13 * i)
                        for i in range(NP)]
                sampler = ResourceSampler(srv.proc.pid, workdir=TMP).start()
                try:
                    results, wall_s = run_concurrent(port, toks, n_predict=n_predict,
                                                     timeout=1800)
                finally:
                    res = sampler.stop()
                rows = []
                for i, (status, obj, wall_ms) in enumerate(results):
                    row = result_row(f"{cfg_id}_c4_l512", rep, status, obj, wall_ms)
                    row["queue"] = i
                    rows.append(row)
                payload = {
                    "config": cfg_id, "threads": cfg["t"], "threads_batch": cfg["tb"],
                    "cycle": cycle, "rep": rep, "phase": phase,
                    "wall_s": wall_s, "startup_s": srv.startup_s, "resource": res,
                    "requests": rows, "server_args": srv.base_args(),
                    "server_log": str(srv.log_path),
                }
                (RAW / f"{cfg_id}_c{cycle}_{phase}{rep}.json").write_text(
                    json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
                rounds.append(payload)
        return rounds
    finally:
        srv.stop()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--cycles", type=int, default=3)
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--warmups", type=int, default=1)
    ap.add_argument("--port-base", type=int, default=18500)
    ap.add_argument("--order-seed", type=int, default=20261210)
    args = ap.parse_args(argv)

    for d in (RAW, LOGS, TMP):
        d.mkdir(parents=True, exist_ok=True)

    manifest = {
        "started": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "cycles": args.cycles, "reps": args.reps, "warmups": args.warmups,
        "ctx": CTX, "np": NP, "prompt": PROMPT, "n_predict": N_PREDICT,
        "configs": CONFIGS, "order_seed": args.order_seed,
    }
    print(f"C1 A/B: {args.cycles} cycles x ({'/'.join(CONFIGS)}) x "
          f"({args.warmups} warmup + {args.reps} reps)", flush=True)

    rng = random.Random(args.order_seed)
    port = args.port_base
    for cycle in range(args.cycles):
        order = list(CONFIGS)
        rng.shuffle(order)
        print(f"-- cycle {cycle}: {' '.join(order)}", flush=True)
        for cfg_id in order:
            t0 = time.time()
            rounds = run_block(cfg_id, CONFIGS[cfg_id], cycle, port,
                               args.warmups, args.reps)
            for p in rounds:
                if p["phase"] != "run":
                    continue
                oks = [r for r in p["requests"] if r["ok"]]
                gen = sum((r["n_predicted"] or 0) for r in oks)
                tps = gen / p["wall_s"] if p["wall_s"] else 0
                print(f"   {cfg_id} cycle{cycle} rep{p['rep']} ok={len(oks)}/{NP} "
                      f"wall={p['wall_s']:.2f}s total_tps={tps:.2f}", flush=True)
            print(f"   block {cfg_id} cycle{cycle} took {time.time()-t0:.0f}s", flush=True)
            port += 1

    manifest["completed"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    (RAW / "run_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1),
                                           encoding="utf-8")
    print("done", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
