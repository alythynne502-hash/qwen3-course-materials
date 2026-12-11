"""P5-C thread-configuration ablation (16 cells: 8 impl/config x 2 parallel).

Cells with t=8,tb=16 at np1/np4 reuse the P5-B CPU l512 windows after an
equality check on every relevant parameter; all other cells are measured with
the same paired-window protocol.
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
import time
from pathlib import Path

from server_runner import (P5, ROOT, execute_window, load_config,
                           run_condition, token_cache_path)
from run_main_experiment import CsvSink, WINDOW_FIELDS, window_row

ABL = P5 / "ablation"
RAW = ABL / "raw"
LOGS = P5 / "logs" / "ablation"
MAIN_CSV = P5 / "main" / "window_metrics.csv"
RERUN_CSV = ABL / "ablation_metrics_rerun.csv"

CELLS = [
    ("C1", "orig", 8, 8), ("C2", "opt", 8, 8),
    ("C3", "orig", 8, 16), ("C4", "opt", 8, 16),
    ("C5", "orig", 16, 8), ("C6", "opt", 16, 8),
    ("C7", "orig", 16, 16), ("C8", "opt", 16, 16),
]

FIELDS = ["window_id", "cell", "test_id", "implementation", "threads",
          "threads_batch", "parallel", "pair_id", "source",
          "aggregate_output_throughput", "mean_tpot_ms", "mean_e2e_ms",
          "mean_ttft_ms", "valid_requests", "total_requests",
          "ctx_total", "model", "quantization", "kv_type_k", "kv_type_v",
          "input_length", "server_log", "error"]

CELL_SIDE = {"C1": "orig", "C2": "opt", "C3": "orig", "C4": "opt",
             "C5": "orig", "C6": "opt", "C7": "orig", "C8": "opt"}


def build_conditions(cfg):
    a = cfg["ablation"]
    out = []
    for cell, impl, t, tb in CELLS:
        for np_ in a["parallel"]:
            out.append({
                "scenario_id": f"{cell}_np{np_}", "cell": cell,
                "side": impl, "backend": "cpu", "model": a["model"],
                "quantization": "Q4_K_M", "kv_type_k": a["kv_type_k"],
                "kv_type_v": a["kv_type_v"], "flash_attn": a["flash_attn"],
                "threads": t, "threads_batch": tb,
                "n_batch": cfg["generic"]["n_batch"],
                "n_ubatch": cfg["generic"]["n_ubatch"],
                "np": np_, "length": a["input_length"],
                "gen": a["generated_tokens"], "ngl": 0,
                "ctx": cfg["context_policy"]["default_total"],
                "prompt_seed": 61 * len(out) + 7,
            })
    return out


def load_main_reuse(cfg, pairs):
    """Return ablation rows for t8/tb16 cells from P5-B, if parameters match."""
    if not MAIN_CSV.exists():
        return {}
    a = cfg["ablation"]
    need = {
        "model": a["model"], "quantization": "Q4_K_M",
        "kv_type_k": a["kv_type_k"], "kv_type_v": a["kv_type_v"],
        "input_length": a["input_length"], "n_threads": 8, "n_threads_batch": 16,
        "n_batch": cfg["generic"]["n_batch"], "n_ubatch": cfg["generic"]["n_ubatch"],
        "ctx_total": cfg["context_policy"]["default_total"],
        "flash_attn": a["flash_attn"],
    }
    rows = list(csv.DictReader(open(MAIN_CSV, encoding="utf-8")))
    reuse = {}
    for cell, impl, t, tb in CELLS:
        if (t, tb) != (8, 16):
            continue
        for np_ in a["parallel"]:
            sel = [r for r in rows
                   if r["scenario_id"] == f"cpu_l512_np{np_}"
                   and r["implementation"] == impl]
            ok = []
            for r in sel:
                if all(str(r.get(k)) == str(v) for k, v in need.items()):
                    ok.append(r)
            if len(ok) >= pairs:
                reuse[(cell, np_)] = sorted(
                    ok, key=lambda r: int(r["pair_id"]))[:pairs]
    return reuse


def reuse_rows(cell, np_, main_rows):
    out = []
    for r in main_rows:
        out.append({
            "window_id": f"{cell}_np{np_}_{r['implementation']}_p{r['pair_id']}_reused",
            "cell": cell, "test_id": f"{cell}_np{np_}",
            "implementation": r["implementation"], "threads": 8,
            "threads_batch": 16, "parallel": np_, "pair_id": int(r["pair_id"]),
            "source": "reused_p5b", "aggregate_output_throughput":
            float(r["aggregate_output_throughput"]) if r["aggregate_output_throughput"] else None,
            "mean_tpot_ms": float(r["mean_tpot_ms"]) if r["mean_tpot_ms"] else None,
            "mean_e2e_ms": float(r["mean_e2e_ms"]) if r["mean_e2e_ms"] else None,
            "mean_ttft_ms": float(r["mean_ttft_ms"]) if r["mean_ttft_ms"] else None,
            "valid_requests": r["valid_requests"], "total_requests": r["total_requests"],
            "ctx_total": r["ctx_total"], "model": r["model"],
            "quantization": r["quantization"], "kv_type_k": r["kv_type_k"],
            "kv_type_v": r["kv_type_v"], "input_length": r["input_length"],
            "server_log": r["server_log"], "error": r["error"],
        })
    return out


def ab_row(rec):
    cond = rec["condition"]
    return {
        "window_id": f"{cond['cell']}_np{cond['np']}_{rec['side']}_p{rec['pair_id']}",
        "cell": cond["cell"], "test_id": f"{cond['cell']}_np{cond['np']}",
        "implementation": rec["side"], "threads": cond["threads"],
        "threads_batch": cond["threads_batch"], "parallel": cond["np"],
        "pair_id": rec["pair_id"], "source": "measured",
        "aggregate_output_throughput": rec.get("aggregate_output_throughput"),
        "mean_tpot_ms": rec.get("mean_tpot_ms"),
        "mean_e2e_ms": rec.get("mean_e2e_ms"),
        "mean_ttft_ms": rec.get("mean_ttft_ms"),
        "valid_requests": rec.get("valid_requests"),
        "total_requests": rec.get("total_requests"),
        "ctx_total": cond["ctx"], "model": cond["model"],
        "quantization": cond.get("quantization"),
        "kv_type_k": cond.get("kv_type_k"), "kv_type_v": cond.get("kv_type_v"),
        "input_length": cond["length"],
        "server_log": rec.get("server_log"), "error": rec.get("error"),
    }


def paired_ratios(rows, num_key, den_key, np_):
    by = {}
    for r in rows:
        if int(r["parallel"]) != np_:
            continue
        by.setdefault(int(r["pair_id"]), {})[(r["cell"], r["implementation"])] = r
    out = []
    for pair, d in sorted(by.items()):
        a = d.get(num_key)
        b = d.get(den_key)
        if a and b and a["aggregate_output_throughput"] and b["aggregate_output_throughput"]:
            out.append(a["aggregate_output_throughput"] /
                       b["aggregate_output_throughput"])
    return out


def stats(xs):
    if not xs:
        return {}
    xs = sorted(xs)
    m = statistics.median(xs)
    mean = statistics.mean(xs)
    sd = statistics.stdev(xs) if len(xs) > 1 else 0.0
    q1 = xs[len(xs) // 4]
    q3 = xs[(3 * len(xs)) // 4]
    return {"n": len(xs), "median": m, "mean": mean, "sd": sd,
            "iqr": q3 - q1, "cv": sd / mean if mean else None,
            "min": xs[0], "max": xs[-1],
            "positive": sum(1 for x in xs if x > 1)}


def interaction(rows):
    out = []
    for np_ in (1, 4):
        src = stats(paired_ratios(rows, ("C4", "opt"), ("C3", "orig"), np_))
        cfg8 = stats(paired_ratios(rows, ("C3", "orig"), ("C1", "orig"), np_))
        joint = stats(paired_ratios(rows, ("C4", "opt"), ("C1", "orig"), np_))
        opt_cfg = stats(paired_ratios(rows, ("C4", "opt"), ("C2", "opt"), np_))
        ratio = (opt_cfg["median"] / cfg8["median"]
                 if cfg8.get("median") and opt_cfg.get("median") else None)
        out.append({
            "parallel": np_,
            "source_gain_opt_8_16_over_orig_8_16": src,
            "config_gain_orig_8_16_over_orig_8_8": cfg8,
            "joint_gain_opt_8_16_over_orig_8_8": joint,
            "opt_config_ratio_opt_8_16_over_opt_8_8": opt_cfg,
            "interaction_ratio": ratio,
        })
    return out


def hypotheses(rows):
    res = {}
    for np_ in (1, 4):
        res[f"np{np_}"] = {
            "H1_C2_over_C1": stats(paired_ratios(rows, ("C2", "opt"), ("C1", "orig"), np_)),
            "H1_C8_over_C7": stats(paired_ratios(rows, ("C8", "opt"), ("C7", "orig"), np_)),
            "H2_C4_over_C3": stats(paired_ratios(rows, ("C4", "opt"), ("C3", "orig"), np_)),
            "H3_C6_over_C5": stats(paired_ratios(rows, ("C6", "opt"), ("C5", "orig"), np_)),
            "H4_C1_over_C3": stats(paired_ratios(rows, ("C1", "orig"), ("C3", "orig"), np_)),
            "H4_C4_over_C1": stats(paired_ratios(rows, ("C4", "opt"), ("C1", "orig"), np_)),
            "H4_C4_over_C7": stats(paired_ratios(rows, ("C4", "opt"), ("C7", "orig"), np_)),
        }
    return res


def read_numeric(path):
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    num = ("aggregate_output_throughput", "mean_tpot_ms", "mean_e2e_ms",
           "mean_ttft_ms")
    for r in rows:
        r["parallel"] = int(r["parallel"])
        r["pair_id"] = int(r["pair_id"])
        for k in num:
            r[k] = float(r[k]) if r[k] else None
    return rows


def merged_rows():
    """Designated-side measurements with rerun cells replacing old windows."""
    rows = read_numeric(ABL / "ablation_metrics.csv")
    rerun = []
    if RERUN_CSV.exists():
        rerun = read_numeric(RERUN_CSV)
        cells = {(r["cell"], r["parallel"]) for r in rerun}
        rows = [r for r in rows if (r["cell"], r["parallel"]) not in cells]
        rows += rerun
    rows = [r for r in rows if CELL_SIDE.get(r["cell"]) == r["implementation"]]
    return rows, sorted({(r["cell"], r["parallel"]) for r in rerun})


def write_summaries(rows, pairs, reused_cells, rerun_cells=()):
    inter = interaction(rows)
    hyp = hypotheses(rows)
    with open(ABL / "interaction_effects.csv", "w", newline="", encoding="utf-8") as f:
        fields = ["parallel", "effect", "n", "median", "mean", "sd", "iqr",
                  "cv", "min", "max", "positive"]
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for block in inter:
            for name in ("source_gain_opt_8_16_over_orig_8_16",
                         "config_gain_orig_8_16_over_orig_8_8",
                         "joint_gain_opt_8_16_over_orig_8_8",
                         "opt_config_ratio_opt_8_16_over_opt_8_8"):
                row = {"parallel": block["parallel"], "effect": name,
                       **{k: block[name].get(k) for k in fields
                          if k not in ("effect", "parallel")}}
                w.writerow(row)
            w.writerow({"parallel": block["parallel"],
                        "effect": "interaction_ratio",
                        "median": block["interaction_ratio"]})
    (ABL / "summary.json").write_text(json.dumps({
        "pairs": pairs,
        "reused_cells": [f"{c}_np{n}" for c, n in reused_cells],
        "rerun_cells": [f"{c}_np{n}" for c, n in rerun_cells],
        "interaction": inter, "hypotheses": hyp, "rows": len(rows),
    }, ensure_ascii=False, indent=1), encoding="utf-8")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--pairs", type=int, default=None)
    ap.add_argument("--only", default=None)
    ap.add_argument("--port-base", type=int, default=19700)
    ap.add_argument("--analyze-only", action="store_true")
    ap.add_argument("--rerun", action="store_true",
                    help="remeasure selected cells into ablation_metrics_rerun.csv")
    ap.add_argument("--interleave", action="store_true",
                    help="measure pair-major across all selected cells to "
                         "balance slow background drift")
    ap.add_argument("--seed", type=int, default=None,
                    help="override prompt seed for every cell so cross-cell "
                         "pairs use identical prompts")
    args = ap.parse_args(argv)
    cfg = load_config()
    work = json.loads((ROOT / "configs/p5/workload_config.json")
                      .read_text(encoding="utf-8"))
    pairs = args.pairs or cfg["ablation"]["pairs"]
    for d in (RAW, LOGS):
        d.mkdir(parents=True, exist_ok=True)
    if args.analyze_only:
        rows, rerun_cells = merged_rows()
        write_summaries(rows, pairs,
                        sorted({(r["cell"], r["parallel"]) for r in rows
                                if r["source"] == "reused_p5b"}),
                        rerun_cells)
        return 0
    if args.rerun and not args.only:
        print("--rerun requires --only CELLS|all", file=sys.stderr)
        return 2
    conds = build_conditions(cfg)
    if args.seed is not None:
        for c in conds:
            c["prompt_seed"] = args.seed
    reuse = load_main_reuse(cfg, pairs)
    if args.seed is not None:
        reuse = {}
    if args.rerun:
        if RERUN_CSV.exists():
            hist = ABL / "history"
            hist.mkdir(parents=True, exist_ok=True)
            stamp = time.strftime("%Y%m%d_%H%M%S")
            RERUN_CSV.replace(hist / f"ablation_metrics_rerun_{stamp}.csv")
        sink = CsvSink(RERUN_CSV, FIELDS)
    else:
        sink = CsvSink(ABL / "ablation_metrics.csv", FIELDS)
    all_rows = []
    if not args.rerun:
        for cell, impl, t, tb in CELLS:
            for np_ in cfg["ablation"]["parallel"]:
                key = (cell, np_)
                if key in reuse:
                    rows = reuse_rows(cell, np_, reuse[key])
                    for r in rows:
                        sink.write(r)
                        all_rows.append(r)
    if args.only:
        keys = [k.strip() for k in args.only.split(",")]
        if not (len(keys) == 1 and keys[0].lower() == "all"):
            conds = [c for c in conds if any(k in c["scenario_id"] for k in keys)]

    fail_path = ABL / "failures.jsonl"
    port = [args.port_base]

    def port_alloc():
        port[0] += 1
        return port[0]

    def record_failure(row, rec):
        if rec.get("error") or any(not r.get("ok")
                                   for r in rec.get("requests") or []):
            with open(fail_path, "a", encoding="utf-8") as f:
                f.write(json.dumps({"test_id": row["test_id"],
                                    "implementation": row["implementation"],
                                    "pair_id": row["pair_id"],
                                    "error": rec.get("error")},
                                   ensure_ascii=False) + "\n")

    if args.rerun and args.interleave:
        base_ids = None
        cache = token_cache_path(conds[0]["model"])
        if cache.exists():
            base_ids = json.loads(cache.read_text(encoding="utf-8"))
        for pair_id in range(pairs):
            order = conds if pair_id % 2 == 0 else list(reversed(conds))
            for cond in order:
                rec = execute_window(
                    cond, cond["side"], pair_id, cfg, RAW, LOGS,
                    port_alloc(), base_ids, work["base_text"])
                if base_ids is None and rec.get("error") is None and cache.exists():
                    base_ids = json.loads(cache.read_text(encoding="utf-8"))
                row = ab_row(rec)
                sink.write(row)
                all_rows.append(row)
                record_failure(row, rec)
                agg = rec.get("aggregate_output_throughput")
                print(f"    p{pair_id} {cond['scenario_id']} "
                      f"agg={agg:.2f} err={rec.get('error')}" if agg
                      else f"    p{pair_id} {cond['scenario_id']} "
                           f"agg=None err={rec.get('error')}", flush=True)
        sink.close()
        rows, rerun_cells = merged_rows()
        write_summaries(rows, pairs,
                        sorted({(r["cell"], r["parallel"]) for r in rows
                                if r["source"] == "reused_p5b"}),
                        rerun_cells)
        print(f"done rerun rows={len(all_rows)} merged={len(rows)}", flush=True)
        return 0

    for i, cond in enumerate(conds):
        if (not args.rerun and (cond["cell"], cond["np"]) in reuse
                and cond["threads"] == 8 and cond["threads_batch"] == 16):
            print(f"[{cond['scenario_id']}] reused from P5-B", flush=True)
            continue
        print(f"[{i+1}/{len(conds)}] {cond['scenario_id']} t{cond['threads']}"
              f"/tb{cond['threads_batch']}", flush=True)

        def on_window(rec, cond=cond):
            row = ab_row(rec)
            sink.write(row)
            all_rows.append(row)
            record_failure(row, rec)

        run_condition(cond, cfg, RAW, LOGS, pairs, port_alloc,
                      work["base_text"], on_window=on_window,
                      sides=(cond["side"],))

    sink.close()
    if args.rerun:
        rows, rerun_cells = merged_rows()
        write_summaries(rows, pairs,
                        sorted({(r["cell"], r["parallel"]) for r in rows
                                if r["source"] == "reused_p5b"}),
                        rerun_cells)
        print(f"done rerun rows={len(all_rows)} merged={len(rows)}", flush=True)
        return 0
    write_summaries(all_rows, pairs, reuse)
    print(f"done rows={len(all_rows)}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
