"""P5-E model quality and numerical correctness.

E1 deterministic single-request generation (token ids and text)
E2 concurrent numerical stability (np4, 5 repeats per side)
E3 top-k logprob comparison on the concurrent decode path (server API surface)
E4 perplexity on the frozen WikiText-2 test corpus (3 model/backend conditions)
E5 real-log evidence that requested KV types and FA state took effect
"""
from __future__ import annotations

import argparse
import csv
import http.client
import json
import math
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

from compare_outputs import (aggregate_topk, anomalies, compare_sequences,
                             topk_compare)
from server_runner import (LLAMA, P5, ROOT, ServerRunner, get_base_ids,
                           load_config, make_prompt, resolve)

QUAL = P5 / "quality"
LOGS = P5 / "logs" / "quality"
PPL_RE = re.compile(r"Final estimate: PPL = ([\d.]+) \+/- ([\d.]+)")
KV_RE = re.compile(r"K \((\w+)\):\s*([\d.]+) MiB, V \((\w+)\):\s*([\d.]+) MiB")
FLASH_RE = re.compile(r"flash_attn\s*=\s*(\w+)")


def plain_completion(port, prompt, n_predict, seed=42, n_probs=0,
                     return_tokens=True, timeout=1800, ignore_eos=False):
    payload = {
        "prompt": prompt, "n_predict": n_predict, "seed": seed,
        "temperature": 0.0, "top_k": 1, "top_p": 1.0, "min_p": 0.0,
        "typical_p": 1.0, "repeat_penalty": 1.0,
        "ignore_eos": ignore_eos, "cache_prompt": False,
        "stream": False, "return_tokens": bool(return_tokens),
    }
    if n_probs:
        payload["n_probs"] = n_probs
    t0 = time.perf_counter()
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        conn.request("POST", "/completion", body=json.dumps(payload),
                     headers={"Content-Type": "application/json"})
        resp = conn.getresponse()
        raw = resp.read().decode("utf-8", "replace")
        wall = time.perf_counter() - t0
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError:
            obj = {"error": raw[:500]}
        return {"status": resp.status, "obj": obj, "wall_s": wall}
    finally:
        conn.close()


def clean_resp(obj):
    tokens = [int(t) for t in (obj.get("tokens") or [])]
    return {
        "tokens": tokens,
        "content": obj.get("content") or "",
        "tokens_predicted": obj.get("tokens_predicted"),
        "tokens_evaluated": obj.get("tokens_evaluated"),
        "timings": obj.get("timings") or {},
        "completion_probabilities": obj.get("completion_probabilities") or [],
    }


def run_group_plain(port, prompts, n_predict, n_probs=0, ignore_eos=False,
                    timeout=1800):
    n = len(prompts)
    res = [None] * n
    barrier = threading.Barrier(n)

    def worker(i, p):
        barrier.wait()
        try:
            res[i] = plain_completion(port, p, n_predict, seed=42 + i,
                                      n_probs=n_probs,
                                      ignore_eos=ignore_eos, timeout=timeout)
        except Exception as e:
            res[i] = {"status": None, "obj": {"error": repr(e)}, "wall_s": None}

    ths = [threading.Thread(target=worker, args=(i, p))
           for i, p in enumerate(prompts)]
    t0 = time.perf_counter()
    for t in ths:
        t.start()
    for t in ths:
        t.join()
    return res, time.perf_counter() - t0


def start_server(build, model, port, ctx, np_, t, tb, ngl=0, tag="q",
                 log_dir=LOGS):
    args = ["-np", str(np_), "-t", str(t), "-tb", str(tb), "-ngl", str(ngl),
            "-b", "2048", "-ub", "512", "-fa", "on"]
    srv = ServerRunner(build, resolve(model), port, args, ctx, log_dir, tag=tag)
    srv.start()
    return srv


def load_prompts(work, cfg):
    data = json.loads((ROOT / "experiments/p3/quality_prompts.json")
                      .read_text(encoding="utf-8"))
    wanted = cfg["generation"]["prompts"]
    sel = [p for pid in wanted for p in data["prompts"] if p["id"] == pid]
    base = work["base_text"]
    sel.append({"id": "synthetic-long-context", "category": "long-context",
                "language": "en", "prompt": (base + " ") * 14 +
                "\nSummarize the recurring themes of the text above in five sentences."})
    return sel


def e1_generation(cfg, work):
    out = {"prompts": [], "sides": {}, "comparisons": {}}
    q = cfg["generation"]
    prompts = load_prompts(work, cfg)
    out["prompts"] = [{"id": p["id"], "category": p.get("category")} for p in prompts]
    model = cfg["models"][q["model"]]
    runs = {}
    for side, idx in (("orig", 0), ("opt", 1)):
        srv = start_server(resolve(cfg["binaries"][side]["cpu"]), model,
                           19900 + idx, 8192, 1, q["threads"],
                           q["threads_batch"], tag=f"e1_{side}")
        try:
            side_runs = []
            for ridx in range(q["repeats_per_side"]):
                rec = {"rep": ridx, "items": []}
                for p in prompts:
                    n = 128 if p["id"] == "synthetic-long-context" else q["n_predict"]
                    res = plain_completion(srv.port, p["prompt"], n,
                                           seed=q["seed"])
                    r = clean_resp(res["obj"])
                    r.update({"prompt_id": p["id"], "status": res["status"],
                              "wall_s": res["wall_s"],
                              "anomaly": anomalies(r["tokens"], r["content"])})
                    rec["items"].append(r)
                side_runs.append(rec)
            runs[side] = side_runs
            out["sides"][side] = {"runs": len(side_runs),
                                  "items": sum(len(r["items"]) for r in side_runs)}
        finally:
            srv.stop()
    (QUAL / "generation" / "generation_raw.json").write_text(
        json.dumps(runs, ensure_ascii=False, indent=1), encoding="utf-8")

    comp = {}
    for pidx, p in enumerate(prompts):
        pid = p["id"]
        o0 = runs["orig"][0]["items"][pidx]
        o1 = runs["orig"][1]["items"][pidx]
        t0 = runs["opt"][0]["items"][pidx]
        t1 = runs["opt"][1]["items"][pidx]
        comp[pid] = {
            "orig_self": compare_sequences(o0["tokens"], o1["tokens"],
                                           o0["content"], o1["content"]),
            "opt_self": compare_sequences(t0["tokens"], t1["tokens"],
                                          t0["content"], t1["content"]),
            "orig_vs_opt": compare_sequences(o0["tokens"], t0["tokens"],
                                             o0["content"], t0["content"]),
            "lengths": {"orig": [len(o0["tokens"]), len(o1["tokens"])],
                        "opt": [len(t0["tokens"]), len(t1["tokens"])]},
        }
    out["comparisons"] = comp
    (QUAL / "generation" / "comparisons.json").write_text(
        json.dumps(comp, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def e2_concurrent(cfg, work):
    q = cfg["concurrent"]
    out = {"repeats": q["repeats_per_side"], "sides": {}, "comparisons": []}
    base_ids = None
    for side, idx in (("orig", 0), ("opt", 1)):
        srv = start_server(resolve(cfg["binaries"][side]["cpu"]),
                           cfg["models"][q["model"]], 19920 + idx, 16384,
                           q["parallel"], 8, 16, tag=f"e2_{side}")
        try:
            if base_ids is None:
                base_ids = get_base_ids(srv, q["model"], work["base_text"])
            reps = []
            for rep in range(q["repeats_per_side"]):
                toks = [make_prompt(base_ids, q["input_length"],
                                    seed=7000 + 101 * k + 1000 * rep)
                        for k in range(q["parallel"])]
                res, wall = run_group_plain(srv.port, toks, q["n_predict"],
                                            ignore_eos=True)
                items = []
                for i, r in enumerate(res):
                    c = clean_resp(r["obj"])
                    c.update({"queue": i,
                              "anomaly": anomalies(c["tokens"], c["content"])})
                    items.append(c)
                reps.append({"rep": rep, "wall_s": wall, "items": items})
            out["sides"][side] = {"reps": len(reps),
                                  "wall_s": [r["wall_s"] for r in reps]}
            (QUAL / "concurrent" / f"{side}_raw.json").write_text(
                json.dumps(reps, ensure_ascii=False, indent=1), encoding="utf-8")
            out.setdefault("_data", {})[side] = reps
        finally:
            srv.stop()

    def seq(side, rep, k):
        it = out["_data"][side][rep]["items"][k]
        return it["tokens"], it["content"]

    for k in range(q["parallel"]):
        within = []
        for rep in range(1, q["repeats_per_side"]):
            a = seq("orig", 0, k)
            b = seq("orig", rep, k)
            within.append(compare_sequences(a[0], b[0], a[1], b[1]))
        between = []
        for rep in range(q["repeats_per_side"]):
            a = seq("orig", rep, k)
            b = seq("opt", rep, k)
            between.append(compare_sequences(a[0], b[0], a[1], b[1]))
        out["comparisons"].append({
            "queue": k,
            "orig_within_equal": sum(1 for c in within if c["equal_tokens"]),
            "orig_within_first_div": [c["first_divergence"] for c in within],
            "orig_vs_opt_equal": sum(1 for c in between if c["equal_tokens"]),
            "orig_vs_opt_first_div": [c["first_divergence"] for c in between],
            "lengths_orig": [len(seq("orig", r, k)[0])
                             for r in range(q["repeats_per_side"])],
            "lengths_opt": [len(seq("opt", r, k)[0])
                            for r in range(q["repeats_per_side"])],
        })
    out.pop("_data", None)
    (QUAL / "concurrent" / "comparisons.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def e3_logits(cfg, work):
    q = cfg["logits"]
    out = {"np4_concurrent": {}, "np1_control": {}}
    base_ids = None
    data = {}
    for side, idx in (("orig", 0), ("opt", 1)):
        srv = start_server(resolve(cfg["binaries"][side]["cpu"]),
                           cfg["models"][q["model"]], 19940 + idx, 16384,
                           q["parallel"], q["threads"], q["threads_batch"],
                           tag=f"e3_{side}")
        try:
            if base_ids is None:
                base_ids = get_base_ids(srv, q["model"], work["base_text"])
            toks = [make_prompt(base_ids, q["input_length"], seed=3100 + k)
                    for k in range(q["parallel"])]
            res, wall = run_group_plain(srv.port, toks, q["n_predict"],
                                        n_probs=q["n_probs"], ignore_eos=True)
            data[side] = [clean_resp(r["obj"]) for r in res]
            (QUAL / "logits" / f"{side}_np4_raw.json").write_text(
                json.dumps(data[side], ensure_ascii=False, indent=1),
                encoding="utf-8")
        finally:
            srv.stop()

    per_request = []
    for k in range(q["parallel"]):
        a = data["orig"][k]
        b = data["opt"][k]
        probs_a = a["completion_probabilities"]
        probs_b = b["completion_probabilities"]
        steps = min(len(probs_a), len(probs_b))
        pairs = [topk_compare(probs_a[i], probs_b[i]) for i in range(steps)]
        per_request.append({
            "queue": k,
            "steps": steps,
            "token_sequences_equal": a["tokens"] == b["tokens"],
            "first_divergence": compare_sequences(a["tokens"], b["tokens"])["first_divergence"],
            "topk": aggregate_topk(pairs),
            "per_step": pairs,
        })
    out["np4_concurrent"] = {
        "config": {"threads": q["threads"], "threads_batch": q["threads_batch"],
                   "parallel": q["parallel"], "n_probs": q["n_probs"]},
        "requests": per_request,
        "probabilities_returned": all(
            bool(data[s][k]["completion_probabilities"])
            for s in ("orig", "opt") for k in range(q["parallel"])),
    }

    cdata = {}
    for side, idx in (("orig", 0), ("opt", 1)):
        srv = start_server(resolve(cfg["binaries"][side]["cpu"]),
                           cfg["models"][q["model"]], 19950 + idx, 8192, 1,
                           8, 8, tag=f"e3ctl_{side}")
        try:
            ids = base_ids or get_base_ids(srv, q["model"], work["base_text"])
            toks = make_prompt(ids, 512, seed=3200)
            res = plain_completion(srv.port, toks, 8, n_probs=q["n_probs"],
                                   ignore_eos=True)
            cdata[side] = clean_resp(res["obj"])
        finally:
            srv.stop()
    pa = cdata["orig"]["completion_probabilities"]
    pb = cdata["opt"]["completion_probabilities"]
    steps = min(len(pa), len(pb))
    pairs = [topk_compare(pa[i], pb[i]) for i in range(steps)]
    out["np1_control"] = {
        "config": {"threads": 8, "threads_batch": 8, "parallel": 1},
        "token_sequences_equal": cdata["orig"]["tokens"] == cdata["opt"]["tokens"],
        "topk": aggregate_topk(pairs),
        "per_step": pairs,
    }
    (QUAL / "logits" / "logits_compare.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def run_ppl(exe, model, corpus, ctx, chunks, threads, ngl, ctk, ctv,
            out_dir, tag):
    out_dir.mkdir(parents=True, exist_ok=True)
    log = out_dir / f"{tag}.log"
    cmd = [str(exe), "-m", str(model), "-f", str(corpus), "-c", str(ctx),
           "--chunks", str(chunks), "-t", str(threads), "-b", "2048",
           "-ub", "512", "-ngl", str(ngl), "-ctk", ctk, "-ctv", ctv,
           "-fa", "on", "-s", "42", "-v"]
    t0 = time.time()
    with open(log, "wb") as f:
        proc = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT,
                              timeout=3600)
    text = log.read_text(encoding="utf-8", errors="replace")
    ppl = PPL_RE.search(text)
    kv = KV_RE.search(text)
    flash = FLASH_RE.search(text)
    chunks_m = re.search(r"calculating perplexity over (\d+) chunks, n_ctx=(\d+)", text)
    return {
        "tag": tag, "cmd": cmd, "exit_code": proc.returncode,
        "ppl": float(ppl.group(1)) if ppl else None,
        "ppl_stderr": float(ppl.group(2)) if ppl else None,
        "nll": math.log(float(ppl.group(1))) if ppl else None,
        "k_type_logged": kv.group(1) if kv else None,
        "v_type_logged": kv.group(3) if kv else None,
        "flash_attn_logged": flash.group(1) if flash else None,
        "chunks_logged": int(chunks_m.group(1)) if chunks_m else None,
        "ctx_logged": int(chunks_m.group(2)) if chunks_m else None,
        "duration_s": time.time() - t0,
        "status": "ok" if proc.returncode == 0 and ppl else "failed",
        "log": str(log), "ctk_requested": ctk, "ctv_requested": ctv,
    }


def e4_ppl(cfg, work):
    q = json.loads((ROOT / "configs/p5/workload_config.json")
                   .read_text(encoding="utf-8"))["quality"]
    corpus = ROOT / q["ppl_corpus"]
    rows = []
    for cond in cfg["ppl"]:
        for side in ("orig", "opt"):
            build = resolve(cfg["binaries"][side][cond["backend"]])
            exe = Path(build) / "bin" / "Release" / "llama-perplexity.exe"
            r = run_ppl(exe, resolve(cfg["models"][cond["model"]]), corpus,
                        q["ppl_context"], q["ppl_chunks"], q["ppl_threads"],
                        cond["ngl"], "f16", "f16",
                        QUAL / "ppl" / "raw",
                        f"{cond['id']}_{side}")
            r.update({"condition_id": cond["id"], "implementation": side,
                      "model": cond["model"], "backend": cond["backend"]})
            rows.append(r)
            print(f"  ppl {cond['id']} {side}: {r['ppl']} ({r['status']})",
                  flush=True)
    fields = ["condition_id", "implementation", "model", "backend", "ppl",
              "ppl_stderr", "nll", "k_type_logged", "v_type_logged",
              "flash_attn_logged", "chunks_logged", "ctx_logged",
              "duration_s", "status", "exit_code", "log"]
    with open(QUAL / "ppl" / "ppl_compare.csv", "w", newline="",
              encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)
    return rows


def e5_kv_evidence(cfg, work):
    rows = []
    model = resolve(cfg["models"]["qwen3-1.7b-q4_k_m"])
    corpus = ROOT / json.loads((ROOT / "configs/p5/workload_config.json")
                               .read_text(encoding="utf-8"))["quality"]["ppl_corpus"]
    for tag, k, v in (("f16", "f16", "f16"), ("q8", "q8_0", "q8_0"),
                      ("q8_q4", "q8_0", "q4_0"), ("q4", "q4_0", "q4_0")):
        for side in ("orig", "opt"):
            build = resolve(cfg["binaries"][side]["cuda"])
            exe = Path(build) / "bin" / "Release" / "llama-perplexity.exe"
            r = run_ppl(exe, model, corpus, 2048, 8, 8, 99, k, v,
                        QUAL / "ppl" / "kv_evidence_raw",
                        f"e5_kv_{tag}_{side}")
            r.update({"implementation": side, "condition_id": f"kv_{tag}"})
            rows.append(r)
    (QUAL / "ppl" / "kv_effectiveness.json").write_text(
        json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default=None)
    args = ap.parse_args(argv)
    cfg = {**load_config(), **load_config("quality_config.json")}
    work = json.loads((ROOT / "configs/p5/workload_config.json")
                      .read_text(encoding="utf-8"))
    for d in (LOGS, QUAL / "generation", QUAL / "concurrent",
              QUAL / "logits", QUAL / "ppl"):
        d.mkdir(parents=True, exist_ok=True)
    summary = {}
    stages = [("e1", lambda: e1_generation(cfg, work)),
              ("e2", lambda: e2_concurrent(cfg, work)),
              ("e3", lambda: e3_logits(cfg, work)),
              ("e4", lambda: e4_ppl(cfg, work)),
              ("e5", lambda: e5_kv_evidence(cfg, work))]
    for name, fn in stages:
        if args.only and name not in [x.strip() for x in args.only.split(",")]:
            continue
        print(f"[{name}] start", flush=True)
        t0 = time.time()
        try:
            summary[name] = fn()
            summary[name + "_status"] = "ok"
        except Exception as e:
            summary[name] = {"error": repr(e)}
            summary[name + "_status"] = "failed"
        summary[name + "_elapsed_s"] = time.time() - t0
        print(f"[{name}] done in {time.time()-t0:.0f}s", flush=True)
    (QUAL / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
