"""P2-G: build and run the CPU/GPU memory microbenchmarks, update hardware model.

Binaries are built into results/p2/microbench/build (not committed). Raw outputs
are kept verbatim. Medians are computed per test; measured values replace the
null placeholders in configs/p2/hardware_model.json with explicit wording that
they are application-level effective bandwidth, not DRAM counters.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import statistics
import subprocess
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
OUT = PROJECT_ROOT / "results/p2/microbench"
BUILD = OUT / "build"
RAW = OUT / "raw"
HARDWARE = PROJECT_ROOT / "configs/p2/hardware_model.json"
CPU_SRC = PROJECT_ROOT / "tools/p2/cpu_memory_bandwidth.cpp"
CUDA_SRC = PROJECT_ROOT / "tools/p2/cuda_memory_bandwidth.cu"
CUDA_HOME = Path("D:/tool/NVDIA GPU ComputingToolkit/CUDA/v13.2")


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def find_vcvars() -> Path:
    roots = [os.environ.get("VSINSTALLDIR", ""),
             r"D:/Program Files/Microsoft Visual Studio/18/Community",
             r"C:/Program Files/Microsoft Visual Studio/2022/Community",
             r"C:/Program Files/Microsoft Visual Studio/2022/Professional"]
    vswhere = Path(r"C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe")
    if vswhere.exists():
        proc = subprocess.run([str(vswhere), "-latest", "-property", "installationPath"],
                              capture_output=True, text=True, timeout=30)
        if proc.returncode == 0 and proc.stdout.strip():
            roots.insert(0, proc.stdout.strip())
    for root in roots:
        if not root:
            continue
        candidate = Path(root) / "VC/Auxiliary/Build/vcvars64.bat"
        if candidate.exists():
            return candidate
    raise SystemExit("vcvars64.bat not found; cannot build microbenchmarks")


def run_shell(command: str, log_path: Path, timeout: int = 900) -> subprocess.CompletedProcess:
    proc = subprocess.run(command, cwd=str(BUILD), shell=True,
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout)
    log_path.write_text(
        f"$ {command}\n\n--- stdout ---\n{proc.stdout}\n--- stderr ---\n{proc.stderr}",
        encoding="utf-8")
    return proc


def build_all() -> dict:
    BUILD.mkdir(parents=True, exist_ok=True)
    vcvars = find_vcvars()
    cpu_exe = BUILD / "cpu_memory_bandwidth.exe"
    cuda_exe = BUILD / "cuda_memory_bandwidth.exe"
    info = {"vcvars": str(vcvars), "cpu_exe": str(cpu_exe), "cuda_exe": str(cuda_exe)}

    cpu_bat = OUT / "build_cpu.bat"
    cpu_bat.write_text(
        f'@echo off\ncall "{vcvars}" >nul\n'
        f'cl /nologo /O2 /openmp /EHsc /std:c++17 "{CPU_SRC}" '
        f'/Fe:"{cpu_exe}" /Fo:"{BUILD / "cpu_memory_bandwidth.obj"}"\n',
        encoding="utf-8")
    cpu_cmd = f'call "{cpu_bat}"'
    cpu_proc = run_shell(cpu_cmd, OUT / "build_cpu.log")
    info["cpu_compile_returncode"] = cpu_proc.returncode
    if cpu_proc.returncode != 0 or not cpu_exe.exists():
        raise SystemExit(f"CPU microbench build failed; see {OUT / 'build_cpu.log'}")

    cuda_bat = OUT / "build_cuda.bat"
    cuda_bat.write_text(
        f'@echo off\ncall "{vcvars}" >nul\n'
        f'set "PATH={CUDA_HOME / "bin"};%PATH%"\n'
        f'nvcc -O2 -std=c++17 -arch=sm_89 "{CUDA_SRC}" -o "{cuda_exe}"\n',
        encoding="utf-8")
    cuda_cmd = f'call "{cuda_bat}"'
    cuda_proc = run_shell(cuda_cmd, OUT / "build_cuda.log")
    info["cuda_compile_returncode"] = cuda_proc.returncode
    if cuda_proc.returncode != 0 or not cuda_exe.exists():
        raise SystemExit(f"CUDA microbench build failed; see {OUT / 'build_cuda.log'}")
    return info


def parse_cpu_output(text: str, raw_file: str) -> list[dict]:
    rows = []
    header = None
    meta = {}
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("#"):
            parts = line[1:].strip().split()
            for part in parts:
                if "=" in part:
                    key, value = part.split("=", 1)
                    meta[key] = value
            continue
        if not line:
            continue
        if header is None:
            header = line.split(",")
            continue
        values = line.split(",")
        row = dict(zip(header, values))
        if int(row["repetition"]) < 0:
            continue
        array_mib = float(row["array_mib"])
        rows.append({
            "operation": row["operation"], "threads": int(row["threads"]),
            "array_mib": array_mib,
            "array_bytes": int(round(array_mib * 1024**2)),
            "repetition": int(row["repetition"]),
            "elapsed_s": float(row["elapsed_s"]),
            "effective_bandwidth_gbps": float(row["effective_bandwidth_gbps"]),
            "checksum": float(row["checksum"]),
            "raw_file": raw_file,
        })
    if meta:
        rows.append({"_meta": meta})
    return rows


def parse_gpu_output(text: str, raw_file: str, pass_index: int = 1) -> list[dict]:
    rows = []
    header = None
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if header is None:
            header = line.split(",")
            continue
        row = dict(zip(header, line.split(",")))
        rows.append({
            "test": row["test"], "size_mib": float(row["size_mib"]),
            "buffer_bytes": int(float(row["bytes"])),
            "repetition": int(row["repetition"]),
            "event_ms": float(row["event_ms"]), "wall_ms": float(row["wall_ms"]),
            "gbps_event": float(row["gbps_event"]),
            "gbps_wall": float(row["gbps_wall"]),
            "verified": int(row["verified"]),
            "pass": pass_index,
            "raw_file": raw_file,
        })
    return rows


def median(values: list[float]) -> float | None:
    return statistics.median(values) if values else None


def plot_results(cpu_rows: list[dict], gpu_rows: list[dict]) -> list[str]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    figures = PROJECT_ROOT / "results/p2/figures"
    figures.mkdir(parents=True, exist_ok=True)
    produced = []

    fig, ax = plt.subplots(figsize=(7, 4.4))
    for op in ("copy", "scale", "add", "triad"):
        pts = []
        for threads in sorted({r["threads"] for r in cpu_rows}):
            values = [r["effective_bandwidth_gbps"] for r in cpu_rows
                      if r["operation"] == op and r["threads"] == threads]
            if values:
                pts.append((threads, statistics.median(values)))
        if pts:
            ax.plot([p[0] for p in pts], [p[1] for p in pts], marker="o", label=op)
    ax.set_xlabel("threads")
    ax.set_ylabel("effective bandwidth (GB/s)")
    ax.set_title("CPU memory bandwidth, 128 MiB arrays (median)")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    path = figures / "cpu_memory_bandwidth.png"
    fig.savefig(path, dpi=140)
    plt.close(fig)
    produced.append(str(path))

    device = [r for r in gpu_rows if r["test"].startswith("d2d")]
    if device:
        fig, ax = plt.subplots(figsize=(7, 4.4))
        for test in sorted({r["test"] for r in device}):
            pts = []
            for size in sorted({r["size_mib"] for r in device}):
                values = [r["gbps_event"] for r in device
                          if r["test"] == test and r["size_mib"] == size]
                if values:
                    pts.append((size, statistics.median(values)))
            if pts:
                ax.plot([p[0] for p in pts], [p[1] for p in pts], marker="o", label=test)
        ax.set_xlabel("buffer size (MiB)")
        ax.set_ylabel("effective bandwidth (GB/s)")
        ax.set_title("GPU device copy bandwidth (CUDA event time, median)")
        ax.grid(alpha=0.3)
        ax.legend()
        fig.tight_layout()
        path = figures / "gpu_memory_bandwidth.png"
        fig.savefig(path, dpi=140)
        plt.close(fig)
        produced.append(str(path))

    host = [r for r in gpu_rows if not r["test"].startswith("d2d")]
    if host:
        fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
        for ax, field, title in ((axes[0], "gbps_event", "CUDA event time"),
                                 (axes[1], "gbps_wall", "host wall time")):
            for test in sorted({r["test"] for r in host}):
                pts = []
                for size in sorted({r["size_mib"] for r in host}):
                    values = [r[field] for r in host
                              if r["test"] == test and r["size_mib"] == size]
                    if values:
                        pts.append((size, statistics.median(values)))
                if pts:
                    ax.plot([p[0] for p in pts], [p[1] for p in pts], marker="o",
                            label=test)
            ax.set_title(title)
            ax.set_xlabel("buffer size (MiB)")
            ax.set_ylabel("transfer bandwidth (GB/s)")
            ax.grid(alpha=0.3)
            ax.legend(fontsize=7)
        fig.tight_layout()
        path = figures / "pcie_transfer_bandwidth.png"
        fig.savefig(path, dpi=140)
        plt.close(fig)
        produced.append(str(path))
    return produced


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def update_hardware(cpu_rows: list[dict], gpu_rows: list[dict]) -> dict:
    hardware = json.loads(HARDWARE.read_text(encoding="utf-8"))
    triad = [r for r in cpu_rows if r["operation"] == "triad"]
    by_threads = {}
    for row in triad:
        by_threads.setdefault(row["threads"], []).append(row["effective_bandwidth_gbps"])
    medians = {t: median(v) for t, v in by_threads.items()}
    best_threads = max(medians, key=medians.get) if medians else None
    cpu_bw = medians.get(best_threads)
    if cpu_bw:
        hardware["cpu"]["measured_memory_bandwidth_bytes_s"] = int(round(cpu_bw * 1e9))
        hardware["cpu"]["measured_memory_bandwidth_details"] = {
            "source": "results/p2/microbench/cpu_memory_bandwidth.csv",
            "operation": "triad", "threads": best_threads,
            "median_gbps": round(cpu_bw, 3),
            "array_mib": triad[0]["array_mib"],
            "definition": "application-level effective bandwidth = 3 x array bytes / "
                          "elapsed; not a hardware-counter DRAM total",
        }

    def pick(test: str, field: str, size: float = 256.0) -> float | None:
        values = [r[field] for r in gpu_rows
                  if r["test"] == test and r["size_mib"] == size]
        return median(values)

    def per_pass(test: str, field: str, size: float = 256.0) -> list[float]:
        passes = sorted({r["pass"] for r in gpu_rows})
        out = []
        for p in passes:
            values = [r[field] for r in gpu_rows
                      if r["test"] == test and r["size_mib"] == size
                      and r["pass"] == p]
            if values:
                out.append(round(median(values), 3))
        return out

    d2d = pick("d2d_triad", "gbps_event")
    d2d_copy = pick("d2d_copy", "gbps_event")
    if d2d:
        pass_medians = per_pass("d2d_triad", "gbps_event")
        hardware["gpu"]["measured_memory_bandwidth_bytes_s"] = int(round(d2d * 1e9))
        hardware["gpu"]["measured_memory_bandwidth_details"] = {
            "source": "results/p2/microbench/gpu_memory_bandwidth.csv",
            "test": "d2d_triad", "size_mib": 256,
            "median_gbps_event": round(d2d, 3),
            "median_gbps_d2d_copy": round(d2d_copy, 3) if d2d_copy else None,
            "passes": len(pass_medians),
            "per_pass_median_gbps": pass_medians,
            "definition": "effective device copy bandwidth (3 streams for triad); "
                          "not the physical GDDR6 bus peak",
            "aggregation": "median over all repetition samples of all passes; "
                           "the GPU is shared with background desktop/WSL load, "
                           "so per-pass medians are reported to show spread",
        }
        hardware["gpu"]["pcie"]["measured_d2d_bytes_s"] = int(round(d2d_copy * 1e9)) \
            if d2d_copy else None
    for test, key in (("h2d_pinned", "measured_h2d_bytes_s"),
                      ("d2h_pinned", "measured_d2h_bytes_s")):
        gbps = pick(test, "gbps_wall")
        if gbps:
            hardware["gpu"]["pcie"][key] = int(round(gbps * 1e9))
    hardware["gpu"]["pcie"]["measured_details"] = {
        key: {"event_gbps": pick(test, "gbps_event"),
              "wall_gbps": pick(test, "gbps_wall")}
        for test, key in (("h2d_pageable", "h2d_pageable"),
                          ("h2d_pinned", "h2d_pinned"),
                          ("d2h_pageable", "d2h_pageable"),
                          ("d2h_pinned", "d2h_pinned"))
    }
    hardware["gpu"]["pcie"]["measured_note"] = (
        "Pinned values use end-to-end host wall time at 256 MiB; pageable copies "
        "include driver staging. CUDA event time alone underestimates pageable cost. "
        "The PCIe link width was not readable from nvidia-smi; bandwidth is measured, "
        "generation/width is not asserted.")
    hardware["measured_fields_owner"] = f"P2-G microbenchmarks, updated {utc_now()}"
    HARDWARE.write_text(json.dumps(hardware, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8")
    return hardware


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="P2-G microbenchmark runner")
    parser.add_argument("--skip-build", action="store_true")
    parser.add_argument("--cpu-reps", type=int, default=5)
    parser.add_argument("--gpu-reps", type=int, default=5)
    parser.add_argument("--gpu-passes", type=int, default=3)
    args = parser.parse_args(argv)

    OUT.mkdir(parents=True, exist_ok=True)
    RAW.mkdir(parents=True, exist_ok=True)
    build = {"skipped": True} if args.skip_build else build_all()

    cpu_exe = BUILD / "cpu_memory_bandwidth.exe"
    proc = subprocess.run([str(cpu_exe), "--threads", "1,4,6,10,16",
                           "--reps", str(args.cpu_reps)],
                          cwd=str(BUILD), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=1200)
    cpu_raw = RAW / "cpu_memory_bandwidth_raw.csv"
    cpu_raw.write_text(proc.stdout + "\n--- stderr ---\n" + proc.stderr, encoding="utf-8")
    if proc.returncode != 0:
        raise SystemExit("CPU microbench failed; see raw output")
    cpu_rows = parse_cpu_output(proc.stdout, str(cpu_raw))
    meta = next((r["_meta"] for r in cpu_rows if "_meta" in r), {})
    cpu_rows = [r for r in cpu_rows if "_meta" not in r]

    cuda_exe = BUILD / "cuda_memory_bandwidth.exe"
    gpu_rows = []
    raw_texts = []
    for pass_index in range(1, args.gpu_passes + 1):
        proc = subprocess.run([str(cuda_exe), "--reps", str(args.gpu_reps)],
                              cwd=str(BUILD), capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=1200)
        pass_raw = RAW / f"cuda_memory_bandwidth_pass{pass_index}.csv"
        pass_raw.write_text(proc.stdout + "\n--- stderr ---\n" + proc.stderr,
                            encoding="utf-8")
        raw_texts.append(f"### pass {pass_index}\n{proc.stdout}\n--- stderr ---\n"
                         f"{proc.stderr}\n")
        if proc.returncode != 0:
            raise SystemExit(f"CUDA microbench pass {pass_index} failed; "
                             f"see {pass_raw}")
        gpu_rows += parse_gpu_output(proc.stdout, str(pass_raw), pass_index)
        print(f"[gpu] pass {pass_index}/{args.gpu_passes} done", flush=True)
    gpu_raw = RAW / "cuda_memory_bandwidth_raw.csv"
    gpu_raw.write_text("\n".join(raw_texts), encoding="utf-8")

    write_csv(OUT / "cpu_memory_bandwidth.csv", cpu_rows,
              ["operation", "threads", "array_mib", "array_bytes", "repetition",
               "elapsed_s", "effective_bandwidth_gbps", "checksum", "raw_file"])
    device_rows = [r for r in gpu_rows if r["test"].startswith("d2d")]
    host_rows = [r for r in gpu_rows if not r["test"].startswith("d2d")]
    gpu_fields = ["test", "size_mib", "buffer_bytes", "repetition", "pass",
                  "event_ms", "wall_ms", "gbps_event", "gbps_wall", "verified",
                  "raw_file"]
    write_csv(OUT / "gpu_memory_bandwidth.csv", device_rows, gpu_fields)
    write_csv(OUT / "pcie_bandwidth.csv", host_rows, gpu_fields)

    hardware = update_hardware(cpu_rows, gpu_rows)
    figures = plot_results(cpu_rows, gpu_rows)
    summary = {
        "finished_utc": utc_now(), "build": build,
        "cpu_openmp": meta, "cpu_rows": len(cpu_rows), "gpu_rows": len(gpu_rows),
        "figures": figures, "gpu_passes": args.gpu_passes,
        "gpu_verified": all(int(r["verified"]) == 1 for r in gpu_rows),
        "cpu_rows_with_checksum": len(cpu_rows),
        "cpu_measured_gbps": hardware["cpu"].get("measured_memory_bandwidth_details"),
        "gpu_measured_gbps": hardware["gpu"].get("measured_memory_bandwidth_details"),
        "pcie": hardware["gpu"]["pcie"].get("measured_details"),
    }
    (OUT / "run_manifest.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
