"""P6-D unified reproduction entry.

Stages:
  smoke        functional R1-R5 on the course pair, L1/L4 on the latest pair
  performance  PM1 latest CPU np4 (3 pairs), PM2 latest CPU np1, PM3 course CUDA np4
  analysis     recompute P5 summaries from raw CSV into results/p6/reproduction/derived
  all          smoke + performance + analysis

Reuses the P5 paired-window engine (scripts/p5/server_runner.py) and the P5
analysis helpers; writes only under results/p6/reproduction.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT.parent
sys.path.insert(0, str(ROOT / "scripts" / "p5"))

import server_runner as sr  # noqa: E402
import run_main_experiment as rme  # noqa: E402

CONFIG = ROOT / "configs" / "p6" / "reproduction.json"
P6 = ROOT / "results" / "p6" / "reproduction"
DERIVED = P6 / "derived"


def load_config(path=None):
    return json.loads(Path(path or CONFIG).read_text(encoding="utf-8"))


def stable_seed(text):
    return sum(ord(c) for c in text) % 100000


def make_cond(sc, gen, length, generic):
    backend = sc["backend"]
    return {
        "scenario_id": sc["scenario_id"],
        "backend": backend,
        "model": sc["model"],
        "quantization": "Q4_K_M",
        "kv_type_k": generic["kv_type_k"],
        "kv_type_v": generic["kv_type_v"],
        "flash_attn": generic["flash_attn"],
        "threads": generic["threads"],
        "threads_batch": generic["threads_batch"],
        "n_batch": generic["n_batch"],
        "n_ubatch": generic["n_ubatch"],
        "np": sc["parallel"],
        "length": length,
        "gen": gen,
        "ngl": generic["ngl_cpu"] if backend == "cpu" else generic["ngl_cuda"],
        "ctx": generic["ctx_total"],
        "prompt_seed": sc.get("prompt_seed", stable_seed(sc["scenario_id"])),
    }


class Ports:
    def __init__(self, base):
        self.value = base

    def __call__(self):
        self.value += 1
        if self.value > 20000:
            raise RuntimeError("port range exhausted")
        return self.value


def run_block(name, cfg, scenario_block, version, out_root, only=None,
              pairs_override=None, port_base=None):
    generic = cfg["generic"]
    version_cfg = cfg[version]
    exec_cfg = {
        "binaries": version_cfg["binaries"],
        "models": cfg["models"],
        "generic": generic,
    }
    pairs = pairs_override or scenario_block["pairs"]
    length = scenario_block["input_length"]
    gen = scenario_block["generated_tokens"]

    scenarios = scenario_block["scenarios"] if "scenarios" in scenario_block else scenario_block["workloads"]
    if only:
        keys = [k.strip() for k in only.split(",") if k.strip()]
        scenarios = [s for s in scenarios
                     if any(k == s["scenario_id"] or k in s["scenario_id"] for k in keys)]

    raw_dir = out_root / "raw"
    log_dir = out_root / "logs"
    raw_dir.mkdir(parents=True, exist_ok=True)
    log_dir.mkdir(parents=True, exist_ok=True)
    req_sink = rme.CsvSink(out_root / "request_metrics.csv", rme.REQUEST_FIELDS)
    win_sink = rme.CsvSink(out_root / "window_metrics.csv", rme.WINDOW_FIELDS)
    ports = Ports(port_base or generic["port_base"])
    failures = []
    completed = 0

    def on_window(rec):
        nonlocal completed
        win_sink.write(rme.window_row(rec))
        for r in rec.get("requests") or []:
            req_sink.write(rme.request_row(r))
        if rec.get("error"):
            failures.append({"scenario_id": rec["scenario_id"],
                             "side": rec["side"], "pair_id": rec["pair_id"],
                             "error": rec["error"]})
        completed += 1

    base_text = json.loads((ROOT / "configs" / "p5" / "workload_config.json")
                           .read_text(encoding="utf-8"))["base_text"]
    t0 = time.time()
    for s in scenarios:
        cond = make_cond(s, gen, length, generic)
        for pair_id in range(pairs):
            order = ("orig", "opt") if pair_id % 2 == 0 else ("opt", "orig")
            for side in order:
                print(f"[{name}] {cond['scenario_id']} p{pair_id} {side} ...",
                      flush=True)
                rec = sr.execute_window(
                    cond, side, pair_id, exec_cfg, raw_dir, log_dir, ports(),
                    None, base_text)
                on_window(rec)
                oks = sum(1 for r in rec.get("requests") or [] if r.get("ok"))
                print(f"    ok={oks}/{len(rec.get('requests') or [])} "
                      f"wall={rec.get('wall_s')} agg={rec.get('aggregate_output_throughput')} "
                      f"err={rec.get('error')}", flush=True)
    req_sink.close()
    win_sink.close()
    manifest = {
        "block": name,
        "version": version,
        "orig_commit": version_cfg.get("orig_commit"),
        "opt_commit": version_cfg.get("opt_commit"),
        "pairs": pairs,
        "input_length": length,
        "generated_tokens": gen,
        "scenario_ids": [s["scenario_id"] for s in scenarios],
        "windows_completed": completed,
        "failures": failures,
        "elapsed_s": round(time.time() - t0, 1),
        "finished": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
    (out_root / "run_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[{name}] done windows={completed} failures={len(failures)}", flush=True)
    return manifest


def stage_smoke(cfg, output_dir, only=None, port_base=None):
    a = run_block("smoke_course", cfg, cfg["smoke_course"], "course",
                  output_dir / "smoke" / "course", only=only, port_base=port_base)
    b = run_block("smoke_latest", cfg, cfg["smoke_latest"], "latest",
                  output_dir / "smoke" / "latest", only=only, port_base=port_base)
    return a, b


def stage_performance(cfg, output_dir, only=None, port_base=None):
    block = dict(cfg["performance"])
    block["pairs"] = max(w["pairs"] for w in block["workloads"])
    # run per version: workloads are split by their version tag
    results = []
    base_port = port_base or cfg["generic"]["port_base"]
    for version in ("latest", "course"):
        workloads = [w for w in block["workloads"] if w["version"] == version]
        if not workloads:
            continue
        sub = dict(block)
        sub["workloads"] = workloads
        sub["pairs"] = 1
        # each workload carries its own pairs count; run_block uses the block value,
        # so run one workload at a time
        for w in workloads:
            wblock = dict(sub)
            wblock["workloads"] = [w]
            wblock["pairs"] = w["pairs"]
            out = output_dir / "performance" / w["scenario_id"]
            results.append(run_block(w["scenario_id"], cfg, wblock, version,
                                     out, only=only, port_base=base_port))
            base_port += 100
    return results


def read_csv(path):
    import csv
    p = Path(path)
    if not p.exists():
        return []
    return list(csv.DictReader(open(p, encoding="utf-8")))


def write_csv(path, rows, fields=None):
    import csv
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fields = fields or list(rows[0].keys())
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def load_p5_script(name):
    # scripts/p4/analyze_results.py shadows the P5 module on sys.path
    import importlib.util
    path = ROOT / "scripts" / "p5" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"p5_{name}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def stage_analysis(cfg):
    ar = load_p5_script("analyze_results")
    pr = load_p5_script("plot_results")

    DERIVED.mkdir(parents=True, exist_ok=True)
    p5_main = ROOT / "results" / "p5" / "main" / "window_metrics.csv"
    rows = read_csv(p5_main)
    if not rows:
        raise SystemExit(f"missing P5 raw metrics: {p5_main}")

    tps, blk = ar.main_summary(rows, archived_upper_middle=True)
    write_csv(DERIVED / "main_paired_windows.csv", tps)
    write_csv(DERIVED / "main_summary.csv", blk)
    write_csv(DERIVED / "main_latency_pairs.csv", ar.latency_rows(rows))

    ref = read_csv(ROOT / "results" / "p5" / "analysis" / "main_summary.csv")
    ref_by_sid = {r["scenario_id"]: r for r in ref}
    cmp_rows = []
    for r in blk:
        sid = r["scenario_id"]
        old = ref_by_sid.get(sid)
        if not old:
            continue
        row = {"scenario_id": sid}
        for key in ("ratio_median", "ci95_low", "ci95_high", "n_pairs",
                    "orig_median", "opt_median"):
            a = float(r[key]) if r.get(key) not in (None, "") else None
            b = float(old[key]) if old.get(key) not in (None, "") else None
            row[f"{key}_recomputed"] = a
            row[f"{key}_p5_analysis"] = b
            row[f"{key}_abs_diff"] = (abs(a - b) if a is not None and b is not None else None)
        cmp_rows.append(row)
    write_csv(DERIVED / "p5_recompute_comparison.csv", cmp_rows)
    max_diff = 0.0
    for row in cmp_rows:
        for key, value in row.items():
            if key.endswith("_abs_diff") and value is not None:
                max_diff = max(max_diff, value)
    (DERIVED / "p5_recompute_comparison.json").write_text(json.dumps({
        "input": str(p5_main.relative_to(ROOT)),
        "reference": "results/p5/analysis/main_summary.csv",
        "bootstrap": "archived upper-middle resample statistic for exact historical comparison",
        "scenarios_compared": len(cmp_rows),
        "max_abs_diff": max_diff,
        "status": "match" if max_diff < 1e-9 else "mismatch",
    }, ensure_ascii=False, indent=1), encoding="utf-8")

    p6_rows = []
    for wm in sorted((P6 / "performance").glob("*/window_metrics.csv")):
        p6_rows.extend(read_csv(wm))
    if p6_rows:
        ptps = ar.paired_rows(p6_rows, ["scenario_id"])
        pblk = ar.block_from_rows(ptps, ["scenario_id"],
                                  "aggregate_output_throughput")
        write_csv(DERIVED / "p6_performance_pairs.csv", ptps)
        write_csv(DERIVED / "p6_performance_summary.csv", pblk)

    fig_dir = DERIVED / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)
    pr.ANA = DERIVED
    pr.FIG = fig_dir
    fg = pr.Fig()
    pr.throughput_by_backend(fg, "cpu")
    pr.throughput_by_backend(fg, "cuda")
    pr.fig_speedup(fg)
    (fig_dir / "manifest.json").write_text(
        json.dumps(fg.manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[analysis] scenarios compared: {len(cmp_rows)}, "
          f"max abs diff: {max_diff}", flush=True)
    return max_diff


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", default="all",
                    choices=["smoke", "performance", "analysis", "all"])
    ap.add_argument("--config", default=None)
    ap.add_argument("--only", default=None)
    ap.add_argument("--port-base", type=int, default=None)
    ap.add_argument("--output-dir", type=Path, help="New directory for measured windows")
    args = ap.parse_args(argv)

    cfg = load_config(args.config)
    rc = 0
    failures = 0
    if args.stage != "analysis":
        output_dir = args.output_dir or P6 / "reruns" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        output_dir.mkdir(parents=True, exist_ok=False)
        print(f"New measurement run: {output_dir}", flush=True)
    if args.stage in ("smoke", "all"):
        for m in stage_smoke(cfg, output_dir, args.only, args.port_base):
            failures += len(m["failures"])
    if args.stage in ("performance", "all"):
        for m in stage_performance(cfg, output_dir, args.only, args.port_base):
            failures += len(m["failures"])
    if failures:
        rc = 1
    if args.stage in ("analysis", "all"):
        max_diff = stage_analysis(cfg)
        if max_diff >= 1e-9:
            rc = 1
    return rc


if __name__ == "__main__":
    sys.exit(main())
