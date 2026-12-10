import argparse
import json
import random
import sys
import time
from pathlib import Path

from p4_common import (ROOT, LlamaServer, MODELS, ResourceSampler, completion,
                       make_prompt, result_row, tokenize)

P4 = ROOT / "results" / "p4"
E2 = P4 / "e2"
RAW = E2 / "raw"
PROC = E2 / "processed"
LOGS = E2 / "logs"
TMP = P4 / "tmp"

Q4 = MODELS / "Qwen3-1.7B" / "Qwen3-1.7B-Q4_K_M.gguf"
Q8 = MODELS / "p3" / "Qwen3-1.7B" / "gguf" / "Qwen3-1.7B-Q8_0.gguf"

BASE_TEXT = (
    "The quick brown fox jumps over the lazy dog. In a distant valley, engineers measured "
    "latency, throughput, and energy while autumn leaves fell. 机器学习推理性能取决于线程调度、"
    "内存带宽与缓存局部性。The model processes tokens sequentially, and each layer transforms "
    "hidden states with attention and feed-forward networks. 基准测试必须固定输入长度、生成长度、"
    "线程数与卸载配置，并记录环境温度与频率。A reproducible experiment repeats warmups and "
    "interleaves conditions to reduce drift from background load. 数据采集包括每核利用率、"
    "进程常驻内存、显卡显存与功耗。"
)


def cond(cid, suite, extra, prompt_len=512, n_predict=128, model=Q4, ctx=4608):
    return {
        "condition_id": cid,
        "suite": suite,
        "model": str(model),
        "extra_args": list(extra),
        "prompt_len": prompt_len,
        "n_predict": n_predict,
        "ctx": max(ctx, prompt_len + 256),
    }


def build_conditions():
    conds = []
    for t in (1, 2, 4, 6, 8, 12, 16):
        conds.append(cond(f"A1_t{t}", "A1", ["-t", str(t)]))
    conds += [
        cond("A2_P12", "A2", ["-t", "12", "-tb", "12", "-C", "0xFFF", "-Cb", "0xFFF"]),
        cond("A2_E4", "A2", ["-t", "4", "-tb", "4", "-C", "0xF000", "-Cb", "0xF000"]),
        cond("A2_PE16", "A2", ["-t", "16", "-tb", "16", "-C", "0xFFFF", "-Cb", "0xFFFF"]),
        cond("A2_default", "A2", []),
        cond("A2_P6", "A2", ["-t", "6", "-tb", "6", "-C", "0x555", "-Cb", "0x555"]),
    ]
    for pp, tg in ((6, 6), (8, 8), (16, 8), (16, 6), (8, 6)):
        conds.append(cond(f"A3_pp{pp}_tg{tg}", "A3", ["-tb", str(pp), "-t", str(tg)]))
    for depth in (512, 2048, 4096):
        conds.append(cond(f"A4_d{depth}", "A4", ["-tb", "16", "-t", "8"],
                          prompt_len=depth, ctx=depth + 256))
    for t in (1, 2, 4, 6, 8, 12, 16):
        conds.append(cond(f"Q8_A1_t{t}", "Q8-A1", ["-t", str(t)], model=Q8))
    return conds


def run_one(server, c, base_ids, rep, phase, out_dir):
    toks = make_prompt(base_ids, c["prompt_len"], seed=1000 * rep + len(c["condition_id"]))
    sampler = ResourceSampler(server.proc.pid, workdir=TMP).start()
    try:
        status, obj, wall_ms = completion(server.port, toks, n_predict=c["n_predict"],
                                          seed=2000 + rep)
    finally:
        res = sampler.stop()
    row = result_row(c["condition_id"], rep, status, obj, wall_ms)
    if row["ok"] and row.get("n_prompt_tokens") not in (None, c["prompt_len"]):
        row["prompt_len_mismatch"] = True
    row.update({
        "phase": phase,
        "suite": c["suite"],
        "model": c["model"],
        "server_args": server.base_args(),
        "server_startup_s": server.startup_s,
        "server_log": str(server.log_path),
        "resource": res,
        "prompt_tokens_requested": c["prompt_len"],
        "n_predict_requested": c["n_predict"],
    })
    path = out_dir / f"{c['condition_id']}_{phase}{rep}.json"
    path.write_text(json.dumps(row, ensure_ascii=False, indent=1), encoding="utf-8")
    return row


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--suite", default="all",
                    choices=["A1", "A2", "A3", "A4", "Q8-A1", "all"])
    ap.add_argument("--reps", type=int, default=5)
    ap.add_argument("--warmups", type=int, default=2)
    ap.add_argument("--port-base", type=int, default=18100)
    ap.add_argument("--shuffle-seed", type=int, default=20261208)
    ap.add_argument("--only", default=None, help="comma-separated condition ids")
    ap.add_argument("--rep-offset", type=int, default=0,
                    help="start measured reps at this index (append mode)")
    ap.add_argument("--manifest-suffix", default="", help="suffix for manifest filename")
    args = ap.parse_args(argv)

    for d in (RAW, PROC, LOGS, TMP):
        d.mkdir(parents=True, exist_ok=True)

    conds = build_conditions()
    if args.suite != "all":
        conds = [c for c in conds if c["suite"] == args.suite]
    if args.only:
        wanted = {x.strip() for x in args.only.split(",") if x.strip()}
        conds = [c for c in conds if c["condition_id"] in wanted]
    random.Random(args.shuffle_seed).shuffle(conds)

    topo_src = ROOT / "results" / "p2" / "environment" / "cpu_topology.json"
    topo = json.loads(topo_src.read_text(encoding="utf-8"))
    topo["p4_note"] = "Copied from tested P2 Windows topology; P/E classes from GetSystemCpuSetInformation"
    (E2 / "cpu_topology.json").write_text(json.dumps(topo, ensure_ascii=False, indent=1),
                                          encoding="utf-8")

    manifest = {
        "started": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "reps": args.reps,
        "warmups": args.warmups,
        "shuffle_seed": args.shuffle_seed,
        "order": [c["condition_id"] for c in conds],
        "conditions": conds,
        "base_text_chars": len(BASE_TEXT),
    }

    rows = []
    seq = 0
    try:
        for idx, c in enumerate(conds):
            seq += 1
            port = args.port_base + idx
            server = LlamaServer(build="cpu", model=c["model"], port=port,
                                 extra_args=c["extra_args"], ctx=c["ctx"],
                                 log_dir=LOGS, tag=c["condition_id"])
            print(f"[{idx+1}/{len(conds)}] start {c['condition_id']} port={port}", flush=True)
            t_start = time.time()
            server.start()
            base_ids = tokenize(port, BASE_TEXT)
            info = {"condition_id": c["condition_id"], "tokenize_len": len(base_ids)}
            print(f"    ready in {server.startup_s:.1f}s tokens={len(base_ids)}", flush=True)
            for w in range(args.warmups):
                r = run_one(server, c, base_ids, w, "warmup", RAW)
                if not r["ok"]:
                    print(f"    warmup{w} FAILED {r['error']}", flush=True)
            for rep in range(args.reps):
                r = run_one(server, c, base_ids, rep + args.rep_offset, "run", RAW)
                rows.append(r)
                print(f"    rep{rep + args.rep_offset} pp={r['pp_tps']} tg={r['tg_tps']} "
                      f"ttft={r['prompt_ms']} tpot={r['tpot_ms']} wall={r['wall_ms']:.0f}ms",
                      flush=True)
            server.stop()
            info["elapsed_s"] = time.time() - t_start
            (RAW / f"{c['condition_id']}_meta.json").write_text(
                json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    finally:
        try:
            server.stop()
        except Exception:
            pass
    manifest["completed"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    manifest["rows"] = len(rows)
    (E2 / "raw" / f"run_manifest{args.manifest_suffix}.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"done rows={len(rows)}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
