"""P5-A ubatch semantics verification.

Uses a diagnostic CPU build (separate git worktree, env-gated single log line)
that prints, per ubatch: n_tokens, n_seqs_unq, n_seq_tokens, n_seqs, the
original routing decision (n_tokens > 1), the optimized decision
(n_tokens > n_seqs_unq) and the configured thread counts. Upstream
LLAMA_BATCH_DEBUG=2 additionally prints every token's seq association.

The diagnostic build is never used for performance measurement.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

from server_runner import (P5, ROOT, ServerRunner, get_base_ids, load_config,
                           make_prompt, resolve, run_group, stream_completion)

sys.path.insert(0, str(ROOT / "scripts" / "common"))
import env_paths  # noqa: E402

CORR = P5 / "correctness"
LOGS = CORR / "logs"
RAW = CORR / "raw"
DIAG_BUILD = env_paths.get_workspace_root() / "llama-p5-diag" / "build-diag"
PROBE_DIR = CORR / "probe_build"
PROBE_SRC = Path(__file__).with_name("probe_mixed_ubatch.cpp")
VS_VCVARS = env_paths.find_vcvars64()

POOL_RE = re.compile(
    r"LLAMA_POOL_DIAG n_tokens=(\d+) n_seqs_unq=(\d+) n_seq_tokens=(\d+) "
    r"n_seqs=(\d+) orig_batched=(\d+) opt_batched=(\d+) threads=(\d+) "
    r"threads_batch=(\d+)")
TOKEN_RE = re.compile(r"n_seq_id =\s*(\d+), seq_id = \[([^\]]*)\]")
CALL_RE = re.compile(r"PROBE_CALL (\w+) n_tokens=(\d+) rc=(-?\d+)")


def parse_pool_text(text):
    pool = []
    for m in POOL_RE.finditer(text):
        g = [int(x) for x in m.groups()]
        pool.append({
            "n_tokens": g[0], "n_seqs_unq": g[1], "n_seq_tokens": g[2],
            "n_seqs": g[3], "orig_batched": bool(g[4]), "opt_batched": bool(g[5]),
            "threads": g[6], "threads_batch": g[7],
        })
    toks = []
    for m in TOKEN_RE.finditer(text):
        toks.append({"n_seq_id": int(m.group(1)), "seq_id": m.group(2)})
    return pool, toks


def read_segment(path, offset):
    data = Path(path).read_bytes()
    return data[offset:].decode("utf-8", "replace"), len(data)


def run_plan(server, plan, timeout=600):
    n = len(plan)
    results = [None] * n
    barrier = threading.Barrier(n)

    def worker(i, item):
        barrier.wait()
        time.sleep(item.get("start_delay", 0.0))
        try:
            results[i] = stream_completion(
                server.port, item["tokens"], item["n_predict"],
                seed=item.get("seed", 42), timeout=timeout)
        except Exception as e:
            results[i] = {"http_status": None, "error": repr(e)}

    ths = [threading.Thread(target=worker, args=(i, it))
           for i, it in enumerate(plan)]
    t0 = time.perf_counter()
    for t in ths:
        t.start()
    for t in ths:
        t.join()
    return results, time.perf_counter() - t0


def summarize_pool(pool):
    prefill = [p for p in pool if p["n_tokens"] > p["n_seqs_unq"]]
    decode = [p for p in pool if p["n_tokens"] == p["n_seqs"] and p["n_tokens"] > 0
              and p["n_tokens"] == p["n_seqs_unq"]]
    mixed = [p for p in pool if p["n_tokens"] > p["n_seqs_unq"] and p["n_seqs_unq"] > 1]
    return {
        "total_ubatches": len(pool),
        "prefill_like": len(prefill),
        "pure_decode_like": len(decode),
        "mixed_like": len(mixed),
        "orig_batched_true": sum(1 for p in pool if p["orig_batched"]),
        "orig_batched_false": sum(1 for p in pool if not p["orig_batched"]),
        "opt_batched_true": sum(1 for p in pool if p["opt_batched"]),
        "opt_batched_false": sum(1 for p in pool if not p["opt_batched"]),
        "decode_with_orig_true": sum(1 for p in decode if p["orig_batched"]),
        "decode_with_opt_false": sum(1 for p in decode if not p["opt_batched"]),
        "prefill_with_orig_false": sum(1 for p in prefill if not p["orig_batched"]),
        "prefill_with_opt_true": sum(1 for p in prefill if p["opt_batched"]),
        "min_n_tokens": min((p["n_tokens"] for p in pool), default=None),
        "max_n_tokens": max((p["n_tokens"] for p in pool), default=None),
        "max_n_seqs_unq": max((p["n_seqs_unq"] for p in pool), default=None),
    }


class Scenario:
    def __init__(self, sid, title, args, plan_builder, checks, ub_debug=0,
                 env_extra=None, ctx=8192):
        self.sid = sid
        self.title = title
        self.args = args
        self.plan_builder = plan_builder
        self.checks = checks
        self.ub_debug = ub_debug
        self.env_extra = env_extra
        self.ctx = ctx


def run_scenario(sc, base_ids, cfg, model, port, timeout=900):
    env = {"LLAMA_POOL_DIAG": "1"}
    if sc.ub_debug:
        env["LLAMA_BATCH_DEBUG"] = str(sc.ub_debug)
    if sc.env_extra:
        env.update(sc.env_extra)
    args = list(sc.args)
    if sc.ub_debug:
        args = ["--verbose"] + args
    srv = ServerRunner(DIAG_BUILD, resolve(model), port, args, sc.ctx,
                       LOGS, tag=f"{sc.sid}_diag", env_extra=env)
    out = {"id": sc.sid, "title": sc.title, "args": None, "status": "FAIL",
           "error": None, "requests": [], "summary": None, "checks": [],
           "log": None}
    try:
        srv.start(timeout=cfg["generic"]["server_start_timeout_s"])
        out["args"] = srv.base_args()
        ids = base_ids or get_base_ids(srv, "qwen3-1.7b-q4_k_m",
                                       json.loads((ROOT / "configs/p5/workload_config.json")
                                                  .read_text(encoding="utf-8"))["base_text"])
        plan = sc.plan_builder(ids)
        off = srv.log_path.stat().st_size if srv.log_path.exists() else 0
        results, wall = run_plan(srv, plan, timeout=timeout)
        time.sleep(0.3)
        text, _ = read_segment(srv.log_path, off)
        pool, toks = parse_pool_text(text)
        s = summarize_pool(pool)
        s["token_records"] = len(toks)
        s["max_token_n_seq_id"] = max((t["n_seq_id"] for t in toks), default=None)
        s["wall_s"] = wall
        s["http_ok"] = sum(1 for r in results if r.get("http_status") == 200)
        s["requests"] = len(results)
        out["summary"] = s
        out["pool_head"] = pool[:60]
        out["pool_tail"] = pool[-20:]
        out["token_sample"] = toks[:200]
        checks = []
        for name, fn in sc.checks:
            val = bool(fn(s, results, pool, toks))
            checks.append({"check": name, "pass": val})
        out["checks"] = checks
        out["status"] = "PASS" if checks and all(c["pass"] for c in checks) else "FAIL"
        out["log"] = str(srv.log_path)
    except Exception as e:
        out["error"] = repr(e)
        out["log"] = str(srv.log_path)
    finally:
        srv.stop()
    return out


def build_probe():
    """Compile the mixed-ubatch probe against the diagnostic build (MSVC)."""
    exe = PROBE_DIR / "probe_mixed_ubatch.exe"
    if exe.exists() and exe.stat().st_mtime >= PROBE_SRC.stat().st_mtime:
        return exe
    PROBE_DIR.mkdir(parents=True, exist_ok=True)
    bat = PROBE_DIR / "build_probe.bat"
    vcvars = VS_VCVARS or env_paths.find_vcvars64()
    if vcvars is None:
        raise RuntimeError("vcvars64.bat not found; set VCVARS64 or VSINSTALLDIR")
    bat.write_text(
        "@echo off\r\n"
        f'call "{vcvars}" >nul\r\n'
        "if errorlevel 1 exit /b 1\r\n"
        f'pushd "{PROBE_DIR}"\r\n'
        f'cl /nologo /std:c++17 /EHsc /O2 /MD /DNDEBUG '
        f'/I"{DIAG_BUILD.parent / "include"}" '
        f'/I"{DIAG_BUILD.parent / "ggml" / "include"}" '
        f'"{PROBE_SRC}" /Fe:probe_mixed_ubatch.exe '
        f'/Fo:probe_mixed_ubatch.obj '
        f'/link /LIBPATH:"{DIAG_BUILD / "src" / "Release"}" llama.lib\r\n'
        "set RC=%ERRORLEVEL%\r\n"
        "popd\r\n"
        "exit /b %RC%\r\n", encoding="ascii")
    proc = subprocess.run(["cmd", "/c", str(bat)], cwd=PROBE_DIR,
                          capture_output=True, text=True)
    if proc.returncode != 0 or not exe.exists():
        raise RuntimeError(f"probe build failed: {proc.stdout[-800:]} "
                           f"{proc.stderr[-800:]}")
    return exe


def run_probe(cfg, model, mode="A6"):
    """A5/A6: multi-sequence mixed ubatches built through the public llama API.

    llama-server b12855 hands each prompt chunk and each generation token to
    separate llama_decode calls, so multi-sequence multi-token ubatches cannot
    be observed over HTTP; the probe constructs them deterministically.
    """
    exe = build_probe()
    log = LOGS / f"{mode}_probe.log"
    env = dict(os.environ)
    env["LLAMA_POOL_DIAG"] = "1"
    env["PATH"] = str(DIAG_BUILD / "bin" / "Release") + os.pathsep + env["PATH"]
    t0 = time.perf_counter()
    proc = subprocess.run([str(exe), str(resolve(model))],
                          capture_output=True, text=True, env=env, timeout=600)
    wall = time.perf_counter() - t0
    text = proc.stdout + proc.stderr
    log.write_text(text, encoding="utf-8", errors="replace")
    pool, _ = parse_pool_text(text)
    calls = [{"phase": m.group(1), "n_tokens": int(m.group(2)),
              "rc": int(m.group(3))} for m in CALL_RE.finditer(text)]
    mixed_multi = [p for p in pool if p["n_tokens"] == 4 and p["n_seqs_unq"] == 2]
    equalized = [p for p in pool if p["n_tokens"] == 2 and p["n_seqs_unq"] == 2]
    prefill_rem = [p for p in pool if p["n_tokens"] == 7 and p["n_seqs_unq"] == 1]
    prime = [p for p in pool if p["n_tokens"] == 8 and p["n_seqs_unq"] == 1]
    summary = {
        "total_ubatches": len(pool),
        "mixed_multi_ubatches": len(mixed_multi),
        "equalized_ubatches": len(equalized),
        "prefill_remainder_ubatches": len(prefill_rem),
        "calls": len(calls), "calls_ok": sum(1 for c in calls if c["rc"] == 0),
        "wall_s": wall,
    }
    title = ("multiple sequences, multiple tokens each" if mode == "A5"
             else "prefill and decode mixed in one batch")
    out = {"id": mode, "title": title,
           "args": [str(exe), str(resolve(model))], "status": "FAIL",
           "error": None, "summary": summary, "checks": [],
           "pool_head": pool, "calls": calls, "log": str(log),
           "probe_exit": proc.returncode,
           "note": ("llama-server b12855 does not co-schedule a prompt chunk and "
                    "another slot's tokens inside one llama_batch, so this shape "
                    "is constructed through the public llama API")}
    calls_ok = len(calls) == 4 and all(c["rc"] == 0 for c in calls)
    mixed_ok = (len(mixed_multi) == 1 and mixed_multi[0]["orig_batched"]
                and mixed_multi[0]["opt_batched"])
    if mode == "A5":
        checks = [
            ("two sequences with two tokens each form n_tokens=4, "
             "n_seqs_unq=2 and route to batch pool under both predicates",
             mixed_ok),
            ("single-sequence prefill ubatch also routes to batch pool",
             len(prime) == 1 and prime[0]["orig_batched"]
             and prime[0]["opt_batched"]),
            ("all four decode calls succeed", calls_ok),
        ]
    else:
        checks = [
            ("mixed multi-token ubatch (n_tokens=4, n_seqs_unq=2) routes to "
             "batch pool under both predicates", mixed_ok),
            ("1-token decode + 8-token prefill is equalized by split_equal: the "
             "2-token 2-seq ubatch takes the decode pool under the fix "
             "(n_tokens == n_seqs_unq) and the old predicate misroutes it to "
             "the batch pool",
             len(equalized) == 1 and equalized[0]["orig_batched"]
             and not equalized[0]["opt_batched"]),
            ("the 7-token prefill remainder routes to batch pool under both "
             "predicates",
             len(prefill_rem) == 1 and prefill_rem[0]["orig_batched"]
             and prefill_rem[0]["opt_batched"]),
            ("all four decode calls succeed", calls_ok),
        ]
    out["checks"] = [{"check": name, "pass": bool(val)} for name, val in checks]
    out["status"] = "PASS" if all(c["pass"] for c in out["checks"]) else "FAIL"
    return out


def shared_prefix_plan(ids):
    pre = ids[:256]
    a = (pre + ids[:64])[:320]
    b = (pre + ids[64:128])[:320]
    return [
        {"tokens": a, "n_predict": 8, "start_delay": 0.0},
        {"tokens": b, "n_predict": 8, "start_delay": 0.5},
    ]


def dynamic_plan(ids):
    return [
        {"tokens": make_prompt(ids, 128, 11), "n_predict": 8, "start_delay": 0.0},
        {"tokens": make_prompt(ids, 128, 12), "n_predict": 8, "start_delay": 0.4},
        {"tokens": make_prompt(ids, 1024, 13), "n_predict": 32, "start_delay": 0.8},
        {"tokens": make_prompt(ids, 1024, 14), "n_predict": 32, "start_delay": 1.2},
    ]


def run_anchors(cfg, work, reps=3, port_base=19500):
    """A12 timing signature: ORIG follows -tb in multi-seq decode; OPT follows -t."""
    out = {"reps": reps, "conditions": [], "windows": [], "verdict": None}
    model = cfg["models"]["qwen3-1.7b-q4_k_m"]
    base_cond = {
        "scenario_id": "a12", "backend": "cpu", "model": "qwen3-1.7b-q4_k_m",
        "quantization": "Q4_K_M", "kv_type_k": "f16", "kv_type_v": "f16",
        "flash_attn": "on", "threads": 8, "threads_batch": 16,
        "n_batch": 2048, "n_ubatch": 512, "np": 4, "length": 512, "gen": 32,
        "ngl": 0, "ctx": 16384, "prompt_seed": 99,
    }
    combos = [("orig", 8, 16), ("orig", 8, 8), ("opt", 8, 16), ("opt", 8, 8)]
    srv_cache = {}
    for side, t, tb in combos:
        rows = []
        for rep in range(reps):
            args = ["-np", "4", "-t", str(t), "-tb", str(tb), "-ngl", "0",
                    "-b", "2048", "-ub", "512", "-fa", "on"]
            srv = ServerRunner(resolve(cfg["binaries"][side]["cpu"]), resolve(model),
                               19600 + 10 * combos.index((side, t, tb)) + rep,
                               args, 16384, LOGS, tag=f"a12_{side}_{t}_{tb}")
            try:
                srv.start(timeout=cfg["generic"]["server_start_timeout_s"])
                ids = get_base_ids(srv, "qwen3-1.7b-q4_k_m", work["base_text"])
                # short prompts + long generation so wall time is dominated by
                # decode, where the two predicates select different pools
                toks = [make_prompt(ids, 32, seed=99 + 101 * q + 1000 * rep)
                        for q in range(4)]
                warm = [make_prompt(ids, 32,
                                    seed=50099 + 101 * q + 1000 * rep)
                        for q in range(4)]
                _, w = run_group(srv.port, warm, 16, timeout=900)
                res, wall = run_group(srv.port, toks, 64, timeout=900)
                gen = sum((r.get("timings") or {}).get("predicted_n") or 0
                          for r in res if r.get("http_status") == 200)
                rows.append({"rep": rep, "wall_s": wall, "tokens": gen,
                             "aggregate_tps": gen / wall if wall else None})
            finally:
                srv.stop()
        cond = {"implementation": side, "threads": t, "threads_batch": tb,
                "windows": rows,
                "mean_tps": sum(x["aggregate_tps"] for x in rows if x["aggregate_tps"])
                            / max(1, sum(1 for x in rows if x["aggregate_tps"]))}
        out["conditions"].append(cond)
        print(f"  anchor {side} t{t}/tb{tb} mean={cond['mean_tps']:.2f} t/s", flush=True)
    m = {(c["implementation"], c["threads"], c["threads_batch"]): c["mean_tps"]
         for c in out["conditions"]}
    x = m.get(("orig", 8, 16))
    n = m.get(("orig", 8, 8))
    ox = m.get(("opt", 8, 16))
    on = m.get(("opt", 8, 8))
    out["ratios"] = {
        "orig_8_16_over_orig_8_8": (x / n) if x and n else None,
        "opt_8_16_over_opt_8_8": (ox / on) if ox and on else None,
        "opt_8_16_over_orig_8_16": (ox / x) if ox and x else None,
    }
    # Timing is supplementary: decode on this laptop is near memory-bound, so
    # a thread-count change can be hard to see.  Direct LLAMA_POOL_DIAG routing
    # evidence remains primary.  Thresholds below are descriptive (8%/5%).
    sens_orig = abs(x / n - 1) if x and n else None
    sens_opt = abs(ox / on - 1) if ox and on else None
    out["sensitivity_orig_tb"] = sens_orig
    out["sensitivity_opt_tb"] = sens_opt
    if sens_orig is None or sens_opt is None:
        out["verdict"] = "INCOMPLETE"
    elif sens_orig >= 0.08 and sens_opt <= 0.05:
        out["verdict"] = "CONFIRMED"
    elif sens_orig < 0.05:
        out["verdict"] = "TIMING_SIGNATURE_NOT_OBSERVABLE"
    else:
        out["verdict"] = "INCONCLUSIVE"
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default=None)
    ap.add_argument("--anchors", action="store_true")
    ap.add_argument("--anchor-reps", type=int, default=3)
    args = ap.parse_args(argv)
    cfg = load_config()
    work = json.loads((ROOT / "configs/p5/workload_config.json")
                      .read_text(encoding="utf-8"))
    for d in (CORR, LOGS, RAW):
        d.mkdir(parents=True, exist_ok=True)
    model = cfg["models"]["qwen3-1.7b-q4_k_m"]

    base_args = ["-np", "1", "-t", "8", "-tb", "16", "-ngl", "0",
                 "-b", "2048", "-ub", "512", "-fa", "on"]
    p32 = lambda ids: [{"tokens": make_prompt(ids, 32, 1), "n_predict": 4}]
    p512 = lambda ids: [{"tokens": make_prompt(ids, 512, 2), "n_predict": 2}]
    p2 = lambda ids: [{"tokens": make_prompt(ids, 128, 3 + q), "n_predict": 8}
                      for q in range(2)]
    p4 = lambda ids: [{"tokens": make_prompt(ids, 128, 5 + q), "n_predict": 8}
                      for q in range(4)]

    scenarios = [
        Scenario("A1", "single sequence, single token decode",
                 ["-np", "1", "-t", "8", "-tb", "16", "-ngl", "0", "-fa", "on"],
                 p32,
                 [("single-seq decode ubatches have n_tokens == 1 and route to decode pool under both predicates",
                   lambda s, r, p, t: s["decode_with_opt_false"] >= 3 and s["decode_with_orig_true"] == 0),
                  ("prefill routes to batch pool under both predicates",
                   lambda s, r, p, t: s["prefill_with_opt_true"] >= 1 and
                                      s["prefill_with_orig_false"] == 0)]),
        Scenario("A2", "single sequence, multi-token prefill",
                 base_args, p512,
                 [("prefill ubatch routes to batch pool",
                   lambda s, r, p, t: s["prefill_like"] >= 1 and
                                      all(x["opt_batched"] for x in p if x["n_tokens"] > x["n_seqs_unq"])),
                  ("n_seq_tokens quirk under split_simple is 1",
                   lambda s, r, p, t: any(x["n_seq_tokens"] == 1 and x["n_tokens"] > 1 for x in p))],
                 ub_debug=1),
        Scenario("A3", "two sequences, one token each",
                 ["-np", "2", "-t", "8", "-tb", "16", "-ngl", "0", "-fa", "on"],
                 p2,
                 [("2-seq decode ubatches have n_tokens == n_seqs_unq == 2 and route to decode pool",
                   lambda s, r, p, t: any(x["n_tokens"] == 2 and x["n_seqs_unq"] == 2
                                          and not x["opt_batched"] and x["orig_batched"] for x in p))],
                 ub_debug=2),
        Scenario("A4", "four sequences, one token each",
                 ["-np", "4", "-t", "8", "-tb", "16", "-ngl", "0", "-fa", "on"],
                 p4,
                 [("4-seq decode ubatches have n_tokens == n_seqs_unq == 4 and route to decode pool",
                   lambda s, r, p, t: any(x["n_tokens"] == 4 and x["n_seqs_unq"] == 4
                                          and not x["opt_batched"] and x["orig_batched"] for x in p))],
                 ub_debug=2),
        Scenario("A7", "chunked prefill with ubatch 64",
                 ["-np", "1", "-t", "8", "-tb", "16", "-ngl", "0", "-ub", "64", "-fa", "on"],
                 lambda ids: [{"tokens": make_prompt(ids, 512, 31), "n_predict": 2}],
                 [("512-token prompt split into 8 chunks of 64",
                   lambda s, r, p, t: sum(1 for x in p if x["n_tokens"] == 64) >= 8),
                  ("each chunk routes to batch pool despite n_seq_tokens == 1",
                   lambda s, r, p, t: all(x["opt_batched"] for x in p if x["n_tokens"] == 64))]),
        Scenario("A8", "shared prefix across slots with unified KV",
                 ["-np", "2", "-t", "8", "-tb", "16", "-ngl", "0", "-kvu", "-fa", "on"],
                 shared_prefix_plan,
                 [("shared-prefix requests complete",
                   lambda s, r, p, t: s["http_ok"] == 2),
                  ("if multi-seq tokens are observed, routing remains batch-side",
                   lambda s, r, p, t: (s["max_token_n_seq_id"] or 1) == 1 or
                                      all(x["opt_batched"] for x in p if x["n_tokens"] > x["n_seqs_unq"]))],
                 ub_debug=2),
        Scenario("A9", "dynamic join and exit",
                 ["-np", "4", "-t", "8", "-tb", "16", "-ngl", "0", "-fa", "on"],
                 dynamic_plan,
                 [("all dynamic requests complete",
                   lambda s, r, p, t: s["http_ok"] == 4),
                  ("pure decode ubatches appear after prefill and route to decode pool",
                   lambda s, r, p, t: s["decode_with_opt_false"] >= 1),
                  ("at least one decode-only ubatch follows a prefill ubatch in the stream",
                   lambda s, r, p, t: any(
                       not x["opt_batched"] and x["n_tokens"] == x["n_seqs"] and x["n_tokens"] > 1
                       and any(y["opt_batched"] for y in p[:i])
                       for i, x in enumerate(p)))],
                 ub_debug=1),
        Scenario("A10", "speculative decoding verification batch",
                 ["-np", "1", "-t", "8", "-tb", "8", "-ngl", "0", "-fa", "on",
                  "-md", str(resolve(cfg["models"]["qwen3-0.6b-q4_k_m"])),
                  "--spec-type", "draft-simple"],
                 lambda ids: [{"tokens": make_prompt(ids, 256, 41), "n_predict": 32}],
                 [("speculative request completes",
                   lambda s, r, p, t: s["http_ok"] == 1),
                  ("verification ubatches carry multiple tokens per sequence and route to batch pool",
                   lambda s, r, p, t: any(x["n_tokens"] >= 3 and x["n_tokens"] > x["n_seqs_unq"]
                                          and x["opt_batched"] for x in p))]),
        Scenario("A11", "t == tb == 8 default configuration",
                 ["-np", "4", "-t", "8", "-tb", "8", "-ngl", "0", "-fa", "on"],
                 p4,
                 [("t==tb: predicates diverge on decode ubatches but pool widths are equal",
                   lambda s, r, p, t: all(x["threads"] == x["threads_batch"] for x in p)
                                      and any(x["orig_batched"] != x["opt_batched"] for x in p))]),
    ]
    if args.only:
        keys = [k.strip() for k in args.only.split(",")]
        scenarios = [s for s in scenarios if s.sid in keys]

    results = []
    base_ids = None
    for i, sc in enumerate(scenarios):
        print(f"[{sc.sid}] {sc.title}", flush=True)
        rec = run_scenario(sc, base_ids, cfg, model, 19400 + 5 * i)
        if base_ids is None and rec.get("status") != "FAIL":
            cache = P5 / "tmp" / "tokens_qwen3-1.7b-q4_k_m.json"
            if cache.exists():
                base_ids = json.loads(cache.read_text(encoding="utf-8"))
        results.append(rec)
        print(f"  -> {rec['status']} {rec.get('error') or ''}", flush=True)
        (RAW / f"{sc.sid}.json").write_text(
            json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")

    _only = [k.strip() for k in args.only.split(",")] if args.only else None
    if not _only or "A5" in _only or "A6" in _only:
        for mode in ("A5", "A6"):
            if _only and mode not in _only:
                continue
            print(f"[{mode}] {('multiple sequences, multiple tokens each' if mode == 'A5' else 'prefill and decode mixed in one batch')} (probe)", flush=True)
            rec = run_probe(cfg, model, mode=mode)
            results.append(rec)
            print(f"  -> {rec['status']} {rec.get('error') or ''}", flush=True)
            (RAW / f"{mode}.json").write_text(
                json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")

    anchors = None
    if args.only:
        merged = {}
        skip = {"A12_anchors.json", "A6_server_attempts.json", "A5_prev.json"}
        for p in RAW.glob("A*.json"):
            if p.name in skip:
                continue
            d = json.loads(p.read_text(encoding="utf-8"))
            if "id" in d:
                merged[d["id"]] = d
        for rec in results:
            merged[rec["id"]] = rec
        results = [merged[k] for k in
                   sorted(merged, key=lambda s: int(re.sub(r"\D", "", s)))]
        anch_path = RAW / "A12_anchors.json"
        if anch_path.exists():
            anchors = json.loads(anch_path.read_text(encoding="utf-8"))
    if args.anchors or not args.only:
        print("[A12] thread-pool timing anchors", flush=True)
        anchors = run_anchors(cfg, work, reps=args.anchor_reps)
        (RAW / "A12_anchors.json").write_text(
            json.dumps(anchors, ensure_ascii=False, indent=1), encoding="utf-8")

    summary = {
        "generated": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "diag_build": str(DIAG_BUILD),
        "scenarios": [{k: r.get(k) for k in
                       ("id", "title", "status", "error", "summary", "checks")}
                      for r in results],
        "anchors": anchors,
    }
    (CORR / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print("done", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
