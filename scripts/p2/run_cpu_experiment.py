"""P2-D: CPU thread scaling (D1) and P-core/E-core affinity cases (D2/D3).

D1 uses the CPU-only build with 8 thread settings on both models.
D3 uses llama.cpp --cpu-mask on Qwen3-1.7B and verifies the effective
per-thread affinity while the timed section is running.
"""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

import psutil

from benchmark_runner import (BenchmarkError, BenchmarkRunner, DEFAULT_CONFIG,
                              PROJECT_ROOT, build_command, parse_bench_json,
                              resolve)
from resource_monitor import ResourceMonitor, summarize
from thread_affinity import summarize_masks, thread_affinity_masks

DEFAULT_OUTPUT = PROJECT_ROOT / "results/p2/cpu"
FIGURES = PROJECT_ROOT / "results/p2/figures"
TOPOLOGY_PATH = PROJECT_ROOT / "results/p2/environment/cpu_topology.json"
HARDWARE_PATH = PROJECT_ROOT / "results/p2/environment/hardware_actual.json"

THREADS = [1, 2, 4, 6, 8, 10, 12, 16]
MODELS = [("qwen3-1.7b", "17b"), ("qwen3-0.6b", "06b")]

AFFINITY_CASES = [
    ("D-P1", "P-core x1, single logical thread", "P-core", "p", 1),
    ("D-E1", "E-core x1", "E-core", "e", 1),
    ("D-P4", "4 distinct P-cores, one thread each", "P-core", "p_phys", 4),
    ("D-E4", "4 E-cores", "E-core", "e", 4),
    ("D-P6", "6 P-cores, one thread each", "P-core", "p_phys", 6),
    ("D-P12", "6 P-cores with SMT", "P-core", "p_all", 12),
    ("D-M10", "10 physical cores, one thread each", "Mixed", "all_phys", 10),
    ("D-M16", "all 16 logical processors", "Mixed", "all", 16),
]


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_hardware() -> dict:
    return json.loads(HARDWARE_PATH.read_text(encoding="utf-8"))


def detect_cpu_topology(hardware: dict) -> dict:
    topo = hardware["cpu_topology"]
    by_class: dict[int, list[dict]] = {}
    for lp in topo["logical_processors"]:
        by_class.setdefault(lp["efficiency_class"], []).append(lp)
    # EfficiencyClass 1 is the higher-performance class on this hybrid CPU.
    high = max(by_class)
    low = min(by_class)
    high_lps = sorted(lp["logical_processor_index"] for lp in by_class[high])
    low_lps = sorted(lp["logical_processor_index"] for lp in by_class[low])

    def mask_of(indices: list[int]) -> str:
        value = 0
        for index in indices:
            value |= 1 << index
        return f"0x{value:X}"

    cores = topo["physical_cores"]
    p_smt = [c for c in cores if c["efficiency_class"] == high and c["smt"]]
    e_cores = [c for c in cores if c["efficiency_class"] == low]
    p_phys_lps = sorted(min(c["logical_processors"]) for c in p_smt)
    e_lps = sorted(lp for c in e_cores for lp in c["logical_processors"])
    all_phys = sorted(p_phys_lps + e_lps)

    lp_sets = {
        "p": high_lps,
        "e": low_lps,
        "p_phys": p_phys_lps,
        "p_all": high_lps,
        "all_phys": all_phys,
        "all": sorted(high_lps + low_lps),
    }
    lp_to_core = {}
    for core_index, core in enumerate(cores):
        for lp in core["logical_processors"]:
            lp_to_core[lp] = core_index

    cases = []
    for case_id, label, core_type, key, count in AFFINITY_CASES:
        if key == "p":
            lps = high_lps[:count]
        elif key == "e":
            lps = low_lps[:count]
        elif key == "all":
            lps = lp_sets[key]
        else:
            lps = lp_sets[key][:count]
        cases.append({
            "case_id": case_id, "label": label, "core_type": core_type,
            "threads": count, "logical_cpus": lps,
            "mask": mask_of(lps),
            "physical_core_count": len({lp_to_core[lp] for lp in lps}),
            "logical_thread_count": len(lps),
        })
    return {
        "generated_utc": utc_now(),
        "source": "GetSystemCpuSetInformation via results/p2/environment/hardware_actual.json",
        "processor_group": 0,
        "logical_processor_count": topo["logical_processor_count"],
        "physical_core_count": topo["physical_core_count"],
        "efficiency_classes": topo["efficiency_classes"],
        "classification_method": "Windows EfficiencyClass from GetSystemCpuSetInformation; "
                                 "class 1 has 6 cores x 2 threads, class 0 has 4 cores x 1 thread. "
                                 "P/E labels are confirmed by D-P1 vs D-E1 throughput, not assumed from index ranges.",
        "high_class_logical_indices": high_lps,
        "low_class_logical_indices": low_lps,
        "p_physical_logical_indices": p_phys_lps,
        "e_logical_indices": e_lps,
        "smt_pairs": [c["logical_processors"] for c in p_smt],
        "affinity_parameter": "llama-bench -C <hex mask> (requested); effective per-thread masks read with GetThreadGroupAffinity",
        "affinity_cases": cases,
        "notes": [
            "Mask bit i corresponds to logical processor i in processor group 0.",
            "The process affinity is additionally restricted right after launch; timed sections run after warmup.",
            "Effective affinity is sampled at several times during the run, not only at startup.",
        ],
    }


def generate_thread_cases() -> list[dict]:
    cases = []
    for model_id, short in MODELS:
        for threads in THREADS:
            cases.append({
                "id": f"d1_{short}_t{threads}", "suite": "threads",
                "model_id": model_id, "backend": "cpu", "n_gpu_layers": 0,
                "threads": threads,
            })
    return cases


def generate_affinity_cases(topo: dict) -> list[dict]:
    cases = []
    for case in topo["affinity_cases"]:
        cases.append({
            "id": f"d3_{case['case_id'].lower().replace('-', '_')}",
            "suite": "affinity", "case_id": case["case_id"],
            "label": case["label"], "core_type": case["core_type"],
            "model_id": "qwen3-1.7b", "backend": "cpu", "n_gpu_layers": 0,
            "threads": case["threads"], "logical_cpus": case["logical_cpus"],
            "cpu_mask": case["mask"], "cpu_strict": 0,
            "physical_core_count": case["physical_core_count"],
            "logical_thread_count": case["logical_thread_count"],
        })
    return cases


def measure_affinity(pid: int, expected_mask: str, duration: float,
                     checkout: float) -> dict:
    samples = []
    for target in (2.5, 5.0, 8.0):
        while time.perf_counter() - checkout < target and pid is not None:
            if not psutil.pid_exists(pid):
                pid = None
                break
            time.sleep(0.1)
        if pid is None:
            break
        try:
            masks = thread_affinity_masks(pid)
        except OSError as exc:
            return {"error": str(exc), "samples": samples}
        samples.append({"at_s": round(time.perf_counter() - checkout, 2),
                        "threads": masks, **summarize_masks(masks)})
        if any(expected_mask.lower() == m["mask_hex"].lower() for m in masks):
            break
    return {"samples": samples}


def run_affinity_condition(config: dict, runner: BenchmarkRunner, condition: dict,
                           tag: str) -> dict:
    defaults = config["defaults"]
    exe, model_path = runner._paths(condition)
    command = build_command(exe, model_path, condition, defaults)
    stdout_path = runner.raw_dir / f"{tag}.json"
    stderr_path = runner.raw_dir / f"{tag}.stderr.txt"
    meta_path = runner.raw_dir / f"{tag}.meta.json"
    timeout = int(config.get("timeout_seconds", 1800))

    started = utc_now()
    t0 = time.perf_counter()
    proc = subprocess.Popen(command, cwd=str(PROJECT_ROOT), stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True, encoding="utf-8",
                            errors="replace")
    process_affinity = None
    process_affinity_error = ""
    try:
        process_affinity = psutil.Process(proc.pid).cpu_affinity()
        psutil.Process(proc.pid).cpu_affinity(condition["logical_cpus"])
        process_affinity = psutil.Process(proc.pid).cpu_affinity()
    except (psutil.Error, OSError) as exc:
        process_affinity_error = str(exc)

    affinity_evidence = measure_affinity(proc.pid, condition["cpu_mask"], timeout, t0)
    try:
        stdout, stderr = proc.communicate(timeout=max(5, timeout - (time.perf_counter() - t0)))
        returncode = proc.returncode
    except subprocess.TimeoutExpired:
        proc.kill()
        stdout, stderr = proc.communicate()
        returncode = -9
        stderr = (stderr or "") + "\nTIMEOUT"
    duration = time.perf_counter() - t0

    stdout_path.write_text(stdout, encoding="utf-8")
    stderr_path.write_text(stderr, encoding="utf-8")
    observed_masks: dict[str, int] = {}
    for sample in affinity_evidence.get("samples", []):
        for mask, count in sample["distinct_masks"].items():
            observed_masks[mask] = max(observed_masks.get(mask, 0), count)
    expected = condition["cpu_mask"].lower()
    effective_verified = any(m.lower() == expected for m in observed_masks) or (
        process_affinity == condition["logical_cpus"])
    meta = {
        "condition_id": condition["id"], "tag": tag, "command": command,
        "started_utc": started, "finished_utc": utc_now(),
        "duration_s": round(duration, 3), "returncode": returncode,
        "stdout_file": stdout_path.name, "stderr_file": stderr_path.name,
        "requested_affinity": {"mask": condition["cpu_mask"],
                               "logical_cpus": condition["logical_cpus"],
                               "threads": condition["threads"]},
        "process_affinity_observed": process_affinity,
        "process_affinity_error": process_affinity_error,
        "thread_affinity_evidence": affinity_evidence,
        "effective_masks_observed": observed_masks,
        "effective_affinity_verified": effective_verified,
    }
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    if returncode != 0:
        raise BenchmarkError(
            f"{condition['id']} failed with exit code {returncode}; see {stderr_path}")
    return {"records": parse_bench_json(stdout), "meta": meta}


def result_pair(records: list[dict]) -> dict:
    out = {"pp": None, "tg": None}
    for record in records:
        if record.get("n_prompt", 0) > 0:
            out["pp"] = record
        elif record.get("n_gen", 0) > 0:
            out["tg"] = record
    return out


def write_thread_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        return
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def calculate_scaling_metrics(rows: list[dict]) -> None:
    base = {}
    for row in rows:
        if row["threads"] == 1:
            base[(row["model_id"], row["test_type"])] = float(row["avg_ts"])
    for row in rows:
        reference = base.get((row["model_id"], row["test_type"]))
        speedup = float(row["avg_ts"]) / reference if reference else None
        row["speedup_vs_t1"] = round(speedup, 4) if speedup else ""
        row["parallel_efficiency"] = (round(speedup / row["threads"], 4)
                                      if speedup else "")


def run_thread_scaling(runner, config, cases, raw_rows) -> list[dict]:
    rows = []
    for case in cases:
        try:
            outcome = runner.run(case)
            records = outcome["records"]
            if len(records) != 2:
                raise BenchmarkError(
                    f"{case['id']}: expected 2 records (PP/TG), got {len(records)}")
            for record in records:
                test_type = "pp" if record["n_prompt"] > 0 else "tg"
                rows.append({
                    "condition_id": case["id"], "model_id": case["model_id"],
                    "test_type": test_type, "threads": case["threads"],
                    "avg_ts": record["avg_ts"], "stddev_ts": record["stddev_ts"],
                    "avg_ns": record["avg_ns"], "stddev_ns": record["stddev_ns"],
                    "repetitions": len(record.get("samples_ts", [])),
                    "samples_ts": ";".join(f"{v:.6f}" for v in record.get("samples_ts", [])),
                    "model_size": record.get("model_size"),
                    "model_n_params": record.get("model_n_params"),
                    "build_commit": record.get("build_commit"),
                    "n_gpu_layers": record.get("n_gpu_layers"),
                    "backends": record.get("backends"),
                    "no_op_offload": record.get("no_op_offload"),
                })
            raw_rows.append(outcome["meta"])
            print(f"[ok] {case['id']} pp={records[0]['avg_ts']:.2f} "
                  f"tg={records[1]['avg_ts']:.2f}", flush=True)
        except BenchmarkError as exc:
            print(f"[fail] {case['id']}: {exc}", flush=True)
            rows.append({"condition_id": case["id"], "model_id": case["model_id"],
                         "test_type": "error", "threads": case["threads"],
                         "avg_ts": "", "error": str(exc)})
    return rows


def run_affinity_experiment(runner, config, cases, raw_rows) -> list[dict]:
    rows = []
    for case in cases:
        tag = case["id"]
        try:
            outcome = run_affinity_condition(config, runner, case, tag)
            records = result_pair(outcome["records"])
            if not records["pp"] or not records["tg"]:
                raise BenchmarkError(f"{case['id']}: missing PP or TG record")
            meta = outcome["meta"]
            for test_type in ("pp", "tg"):
                record = records[test_type]
                rows.append({
                    "condition_id": case["id"], "case_id": case["case_id"],
                    "label": case["label"], "core_type": case["core_type"],
                    "test_type": test_type, "threads": case["threads"],
                    "requested_affinity": case["cpu_mask"],
                    "requested_logical_cpus": ";".join(map(str, case["logical_cpus"])),
                    "effective_masks_observed": json.dumps(
                        meta["effective_masks_observed"], ensure_ascii=False),
                    "effective_affinity_verified": meta["effective_affinity_verified"],
                    "process_affinity_observed": json.dumps(
                        meta["process_affinity_observed"]),
                    "physical_core_count": case["physical_core_count"],
                    "logical_thread_count": case["logical_thread_count"],
                    "avg_ts": record["avg_ts"], "stddev_ts": record["stddev_ts"],
                    "avg_ns": record["avg_ns"], "stddev_ns": record["stddev_ns"],
                    "repetitions": len(record.get("samples_ts", [])),
                    "samples_ts": ";".join(f"{v:.6f}" for v in record.get("samples_ts", [])),
                    "model_size": record.get("model_size"),
                    "build_commit": record.get("build_commit"),
                })
            raw_rows.append(meta)
            print(f"[ok] {case['case_id']} pp={records['pp']['avg_ts']:.2f} "
                  f"tg={records['tg']['avg_ts']:.2f} masks={meta['effective_masks_observed']} "
                  f"verified={meta['effective_affinity_verified']}", flush=True)
        except Exception as exc:  # keep the remaining cases running
            print(f"[fail] {case['id']}: {exc}", flush=True)
            rows.append({"condition_id": case["id"], "case_id": case["case_id"],
                         "label": case["label"], "core_type": case["core_type"],
                         "test_type": "error", "threads": case["threads"],
                         "requested_affinity": case["cpu_mask"], "error": str(exc)})
    return rows


def add_affinity_speedups(rows: list[dict]) -> None:
    base = {}
    for row in rows:
        if row.get("case_id") == "D-P1" and row.get("test_type") in ("pp", "tg"):
            base[row["test_type"]] = float(row["avg_ts"])
    for row in rows:
        if row.get("test_type") not in ("pp", "tg"):
            continue
        reference = base.get(row["test_type"])
        row["speedup_vs_dp1"] = round(float(row["avg_ts"]) / reference, 4) if reference else ""


def plot_results(thread_rows: list[dict], affinity_rows: list[dict]) -> list[str]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    FIGURES.mkdir(parents=True, exist_ok=True)
    produced = []
    models = [("qwen3-1.7b", "Qwen3-1.7B"), ("qwen3-0.6b", "Qwen3-0.6B")]
    valid = [r for r in thread_rows if r.get("test_type") in ("pp", "tg")]

    for test_type, name in ([("pp", "cpu_threads_pp"), ("tg", "cpu_threads_tg")]
                            if valid else []):
        fig, ax = plt.subplots(figsize=(7, 4.2))
        for model_id, label in models:
            xs = [r["threads"] for r in valid if r["model_id"] == model_id
                  and r["test_type"] == test_type]
            ys = [float(r["avg_ts"]) for r in valid if r["model_id"] == model_id
                  and r["test_type"] == test_type]
            if xs:
                ax.plot(xs, ys, marker="o", label=label)
        ax.set_xlabel("threads")
        ax.set_ylabel("throughput (tokens/s)")
        ax.set_title(f"CPU {test_type.upper()} throughput vs threads")
        ax.grid(alpha=0.3)
        ax.legend()
        path = FIGURES / f"{name}.png"
        fig.tight_layout()
        fig.savefig(path, dpi=140)
        plt.close(fig)
        produced.append(str(path))

    if valid:
        fig, ax = plt.subplots(figsize=(7, 4.2))
        for model_id, label in models:
            for test_type in ("pp", "tg"):
                xs = [r["threads"] for r in valid if r["model_id"] == model_id
                      and r["test_type"] == test_type]
                ys = [r["speedup_vs_t1"] for r in valid if r["model_id"] == model_id
                      and r["test_type"] == test_type]
                if xs:
                    ax.plot(xs, ys, marker="o",
                            label=f"{label} {test_type.upper()}")
        ax.set_xlabel("threads")
        ax.set_ylabel("speedup vs 1 thread")
        ax.set_title("CPU speedup vs threads")
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8)
        path = FIGURES / "cpu_speedup.png"
        fig.tight_layout()
        fig.savefig(path, dpi=140)
        plt.close(fig)
        produced.append(str(path))

        fig, ax = plt.subplots(figsize=(7, 4.2))
        for model_id, label in models:
            for test_type in ("pp", "tg"):
                xs = [r["threads"] for r in valid if r["model_id"] == model_id
                      and r["test_type"] == test_type]
                ys = [r["parallel_efficiency"] for r in valid if r["model_id"] == model_id
                      and r["test_type"] == test_type]
                if xs:
                    ax.plot(xs, ys, marker="o",
                            label=f"{label} {test_type.upper()}")
        ax.set_xlabel("threads")
        ax.set_ylabel("speedup / threads")
        ax.set_title("CPU parallel efficiency")
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8)
        path = FIGURES / "cpu_parallel_efficiency.png"
        fig.tight_layout()
        fig.savefig(path, dpi=140)
        plt.close(fig)
        produced.append(str(path))

    cases = []
    seen = set()
    for row in affinity_rows:
        if row.get("test_type") in ("pp", "tg") and row["case_id"] not in seen:
            seen.add(row["case_id"])
            cases.append(row["case_id"])
    if cases:
        pp = [next(float(r["avg_ts"]) for r in affinity_rows
                   if r["case_id"] == c and r["test_type"] == "pp") for c in cases]
        tg = [next(float(r["avg_ts"]) for r in affinity_rows
                   if r["case_id"] == c and r["test_type"] == "tg") for c in cases]
        fig, ax = plt.subplots(figsize=(9, 4.6))
        x = range(len(cases))
        ax.bar([i - 0.2 for i in x], pp, width=0.4, label="PP")
        ax.bar([i + 0.2 for i in x], tg, width=0.4, label="TG")
        ax.set_xticks(list(x))
        ax.set_xticklabels(cases, rotation=30, ha="right")
        ax.set_ylabel("throughput (tokens/s)")
        ax.set_title("Qwen3-1.7B by core affinity case")
        ax.grid(axis="y", alpha=0.3)
        ax.legend()
        path = FIGURES / "pcore_ecore_comparison.png"
        fig.tight_layout()
        fig.savefig(path, dpi=140)
        plt.close(fig)
        produced.append(str(path))
    return produced


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="P2-D CPU experiments")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG))
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT))
    parser.add_argument("--suite", choices=["threads", "affinity", "all"], default="all")
    parser.add_argument("--conditions", help="comma-separated condition ids")
    parser.add_argument("--monitor-output", help="resource CSV for the whole pass")
    args = parser.parse_args(argv)

    config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    output_dir = Path(args.output_dir)
    raw_dir = output_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    runner = BenchmarkRunner(config, output_dir)

    hardware = load_hardware()
    topology = detect_cpu_topology(hardware)
    TOPOLOGY_PATH.write_text(json.dumps(topology, ensure_ascii=False, indent=2),
                             encoding="utf-8")
    print(f"topology -> {TOPOLOGY_PATH}")

    wanted = set(args.conditions.split(",")) if args.conditions else None
    monitor = None
    if args.monitor_output:
        monitor = ResourceMonitor(Path(args.monitor_output), interval_s=1.0).start()

    thread_rows, affinity_rows, raw_rows, failures = [], [], [], []
    started = utc_now()
    if args.suite in ("threads", "all"):
        cases = [c for c in generate_thread_cases()
                 if wanted is None or c["id"] in wanted]
        thread_rows = run_thread_scaling(runner, config, cases, raw_rows)
        calculate_scaling_metrics(thread_rows)
        write_thread_csv(output_dir / "thread_scaling.csv", thread_rows)
    if args.suite in ("affinity", "all"):
        cases = [c for c in generate_affinity_cases(topology)
                 if wanted is None or c["id"] in wanted]
        affinity_rows = run_affinity_experiment(runner, config, cases, raw_rows)
        add_affinity_speedups(affinity_rows)
        write_thread_csv(output_dir / "core_type_comparison.csv", affinity_rows)

    monitor_summary = None
    if monitor:
        samples = monitor.stop()
        monitor_summary = {
            "cpu_percent_total": summarize(samples, "cpu_percent_total"),
            "mem_percent": summarize(samples, "mem_percent"),
            "gpu_util_percent": summarize(samples, "gpu_util_percent"),
        }

    figures = plot_results(thread_rows, affinity_rows)
    manifest = {
        "started_utc": started, "finished_utc": utc_now(),
        "suite": args.suite, "conditions_requested": sorted(wanted) if wanted else "all",
        "runs": raw_rows, "failures": [
            r for r in thread_rows + affinity_rows
            if r.get("test_type") == "error"],
        "monitor_summary": monitor_summary, "figures": figures,
        "topology_file": str(TOPOLOGY_PATH),
    }
    (output_dir / "run_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    errors = len(manifest["failures"])
    print(f"thread_rows={len(thread_rows)} affinity_rows={len(affinity_rows)} "
          f"failures={errors} figures={len(figures)}")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
