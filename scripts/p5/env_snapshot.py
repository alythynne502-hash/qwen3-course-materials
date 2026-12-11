"""P5-0 environment and build-consistency snapshot."""
from __future__ import annotations

import hashlib
import json
import platform
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT.parent
LLAMA = PROJECT / "llama.cpp"
MODELS = PROJECT / "models"
ENV = ROOT / "results" / "p5" / "environment"

IGNORE_CACHE = re.compile(
    r"(CMAKE_CACHEFILE_DIR|CMAKE_HOME_DIRECTORY|CMAKE_MAKE_PROGRAM|"
    r"CMAKE_COMMAND|CMAKE_GENERATOR_INSTANCE|.*_BINARY_DIR|.*_SOURCE_DIR|"
    r".*_DIR$|CMAKE_PROJECT_TOP_LEVEL_INCLUDES|CMAKE_TRY_COMPILE_PLATFORM_VARIABLES)")

# keys whose values differ between configure runs but do not affect codegen or
# runtime numerics: resource-tool autodetection, CUDA package bookkeeping and
# the web-UI asset source (prebuilt zip vs source tree)
BENIGN_CACHE = re.compile(
    r"^(CMAKE_MT|CMAKE_RC_COMPILER|LLAMA_USE_PREBUILT_UI|"
    r"FIND_PACKAGE_MESSAGE_DETAILS_.*|_cmake_CUDAToolkit_.*)$")


def run(cmd, cwd=None):
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                           timeout=120)
        return (p.stdout or "") + (p.stderr or "")
    except Exception as e:
        return f"ERROR: {e!r}"


def parse_cache(path):
    out = {}
    if not Path(path).exists():
        return out
    for line in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        if "=" not in line or line.startswith("//"):
            continue
        key, val = line.split("=", 1)
        key = key.split(":", 1)[0]
        out[key] = val
    return out


def cache_view(cache):
    keys = ("CMAKE_GENERATOR", "CMAKE_GENERATOR_PLATFORM",
            "CMAKE_BUILD_TYPE", "CMAKE_CXX_COMPILER", "CMAKE_CXX_FLAGS_RELEASE",
            "CMAKE_CUDA_COMPILER", "CMAKE_CUDA_FLAGS_RELEASE",
            "CMAKE_CUDA_ARCHITECTURES", "BUILD_SHARED_LIBS", "GGML_NATIVE",
            "GGML_OPENMP", "GGML_CUDA", "LLAMA_BUILD_SERVER",
            "LLAMA_BUILD_TESTS", "GGML_CUDA_FORCE_MMQ", "GGML_CUDA_FA",
            "GGML_CUDA_FA_ALL_QUANTS", "GGML_BACKEND_DL", "GGML_CPU_ALL_VARIANTS")
    return {k: cache.get(k) for k in keys}


def toolchain():
    info = {
        "cmake": run(["cmake", "--version"]).splitlines()[:1],
        "nvcc": [l for l in run(["nvcc", "--version"]).splitlines() if "release" in l.lower()],
        "python": sys.version.split()[0],
        "platform": platform.platform(),
    }
    for cli in (LLAMA / "build-cpu/bin/Release/llama-cli.exe",
                LLAMA / "build-cuda/bin/Release/llama-cli.exe",
                LLAMA / "build-p4-cpu/bin/Release/llama-cli.exe",
                LLAMA / "build-p4-cuda/bin/Release/llama-cli.exe"):
        if cli.exists():
            info[f"version_{cli.parents[2].name}"] = run([str(cli), "--version"]).strip().splitlines()[:2]
    smi = shutil.which("nvidia-smi")
    if smi:
        info["gpu"] = run([smi, "--query-gpu=name,driver_version,memory.total,"
                                 "clocks.max.sm,power.limit",
                           "--format=csv,noheader"]).strip()
    return info


def system_info():
    import psutil
    cpu = run(["powershell", "-NoProfile", "-Command",
               "(Get-CimInstance Win32_Processor).Name"]).strip()
    mem = psutil.virtual_memory()
    return {
        "cpu_name": cpu, "logical_cpus": psutil.cpu_count(),
        "physical_cpus": psutil.cpu_count(logical=False),
        "ram_total_mib": mem.total / (1024 * 1024),
        "ram_available_mib": mem.available / (1024 * 1024),
        "os": platform.platform(),
    }


def model_inventory():
    rows = []
    for p in sorted(MODELS.rglob("*.gguf")):
        st = p.stat()
        rows.append({"path": str(p.relative_to(PROJECT)),
                     "size_bytes": st.st_size, "mtime": st.st_mtime})
    return rows


def git_info(repo):
    return {
        "branch": run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=repo).strip(),
        "head": run(["git", "rev-parse", "HEAD"], cwd=repo).strip(),
        "status_short": run(["git", "status", "--short"], cwd=repo).strip().splitlines(),
        "log5": run(["git", "log", "-5", "--oneline"], cwd=repo).strip().splitlines(),
    }


def build_rows():
    rows = []
    for build in ("build-cpu", "build-cuda", "build-p4-cpu", "build-p4-cuda"):
        bdir = LLAMA / build
        cache = parse_cache(bdir / "CMakeCache.txt")
        exe = bdir / "bin" / "Release" / "llama-server.exe"
        rows.append({
            "build": build, "exe": str(exe), "exists": exe.exists(),
            "exe_size": exe.stat().st_size if exe.exists() else None,
            "exe_mtime": time.strftime(
                "%Y-%m-%dT%H:%M:%S", time.localtime(exe.stat().st_mtime))
            if exe.exists() else None,
            "cache": cache_view(cache),
            "cache_all": cache,
        })
    comparisons = {}
    for orig, opt, label in (("build-cpu", "build-p4-cpu", "cpu"),
                             ("build-cuda", "build-p4-cuda", "cuda")):
        a = next(r for r in rows if r["build"] == orig)["cache_all"]
        b = next(r for r in rows if r["build"] == opt)["cache_all"]
        keys = sorted(set(a) | set(b))
        diffs = []
        benign = []
        for k in keys:
            if IGNORE_CACHE.search(k):
                continue
            if a.get(k) != b.get(k):
                row = {"key": k, "orig": a.get(k), "opt": b.get(k)}
                (benign if BENIGN_CACHE.match(k) else diffs).append(row)
        comparisons[label] = {"orig": orig, "opt": opt,
                              "differing_perf_keys": diffs,
                              "differing_benign_keys": benign,
                              "consistent": len(diffs) == 0}
    return rows, comparisons


def main():
    ENV.mkdir(parents=True, exist_ok=True)
    snapshot = {
        "generated": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "system": system_info(),
        "toolchain": toolchain(),
        "git_llama": git_info(LLAMA),
        "git_materials": git_info(ROOT),
        "models": model_inventory(),
    }
    (ENV / "environment_snapshot.json").write_text(
        json.dumps(snapshot, ensure_ascii=False, indent=1), encoding="utf-8")
    rows, comparisons = build_rows()
    (ENV / "build_comparison.json").write_text(
        json.dumps({"builds": [{k: v for k, v in r.items() if k != "cache_all"}
                               for r in rows],
                    "comparisons": comparisons},
                   ensure_ascii=False, indent=1), encoding="utf-8")
    lines = []
    for repo, name in ((LLAMA, "llama.cpp"), (ROOT, "qwen3-course-materials")):
        g = git_info(repo)
        lines += [f"== {name} ==", f"branch: {g['branch']}",
                  f"HEAD: {g['head']}", "status --short:"]
        lines += [f"  {x}" for x in g["status_short"]] or ["  (clean)"]
        lines += ["log -5 --oneline:"] + [f"  {x}" for x in g["log5"]] + [""]
    (ENV / "git_status.txt").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({"builds": len(rows),
                      "consistent": {k: v["consistent"] for k, v in comparisons.items()},
                      "git_llama_head": snapshot["git_llama"]["head"],
                      "git_materials_head": snapshot["git_materials"]["head"]},
                     indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
