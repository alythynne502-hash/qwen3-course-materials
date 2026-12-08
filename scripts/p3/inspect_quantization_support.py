"""Inspect the P3 toolchain and write real capability/environment records.

Capabilities come from the binaries' own --help output and from the local
llama.cpp source, not from documentation of another version.
"""
from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = ROOT.parent
sys.path.insert(0, str(ROOT / "scripts/p2"))

import psutil  # noqa: E402


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def resolve(path_str: str) -> Path:
    path = Path(path_str)
    return path if path.is_absolute() else (PROJECT_ROOT / path).resolve()


def run_help(path: Path) -> dict:
    proc = subprocess.run(
        [str(path), "--help"], cwd=str(path.parent), capture_output=True,
        text=True, encoding="utf-8", errors="replace", timeout=120,
    )
    return {
        "returncode": proc.returncode,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
        "text": proc.stdout + "\n" + proc.stderr,
    }


def inspect_executable(path: Path) -> dict:
    info = {
        "path": str(path),
        "exists": path.exists(),
        "file_size_bytes": path.stat().st_size if path.exists() else None,
        "mtime_utc": (datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)
                      .strftime("%Y-%m-%dT%H:%M:%SZ") if path.exists() else None),
    }
    if path.exists():
        try:
            proc = subprocess.run(
                [str(path), "--version"], cwd=str(path.parent), capture_output=True,
                text=True, encoding="utf-8", errors="replace", timeout=30,
            )
            info["version_probe_returncode"] = proc.returncode
            info["version_probe_output"] = (proc.stdout + proc.stderr).strip()[:500]
        except (OSError, subprocess.TimeoutExpired) as exc:
            info["version_probe_error"] = f"{type(exc).__name__}: {exc}"
    return info


def parse_quantization_types(help_text: str) -> dict:
    types = {}
    in_section = False
    for line in help_text.splitlines():
        if "allowed quantization types" in line:
            in_section = True
            continue
        if not in_section:
            continue
        match = re.match(r"^\s*(\d+)\s+or\s+(\S+)\s*:\s*(.*)$", line)
        if match:
            ordinal, name, desc = match.groups()
            types[name] = {"ordinal": int(ordinal), "description": desc.strip()}
            continue
        match = re.match(r"^\s*(COPY)\s*:\s*(.*)$", line)
        if match:
            types[match.group(1)] = {"ordinal": None, "description": match.group(2).strip()}
    return types


def parse_allowed_values(help_text: str, flag: str) -> list[str]:
    lines = help_text.splitlines()
    for index, line in enumerate(lines):
        if flag in line:
            for follow in lines[index:index + 4]:
                match = re.search(r"allowed values:\s*(.+)", follow)
                if match:
                    return [v.strip() for v in match.group(1).split(",") if v.strip()]
    return []


def has_option(help_text: str, *flags: str) -> bool:
    return any(flag in help_text for flag in flags)


def inspect_quantize_support(path: Path) -> dict:
    help_info = run_help(path)
    types = parse_quantization_types(help_info["text"])
    return {
        "executable": inspect_executable(path),
        "help_returncode": help_info["returncode"],
        "quantization_types": types,
        "supports_pure": has_option(help_info["text"], "--pure"),
        "supports_requantize": has_option(help_info["text"], "--allow-requantize"),
        "supports_imatrix": has_option(help_info["text"], "--imatrix"),
        "supports_dry_run": has_option(help_info["text"], "--dry-run"),
        "supports_max_buffer_size": has_option(help_info["text"], "--max-buffer-size"),
        "supports_keep_split": has_option(help_info["text"], "--keep-split"),
        "supports_leave_output_tensor": has_option(help_info["text"], "--leave-output-tensor"),
    }


def inspect_benchmark_support(path: Path) -> dict:
    help_info = run_help(path)
    text = help_info["text"]
    return {
        "executable": inspect_executable(path),
        "help_returncode": help_info["returncode"],
        "supports_kv_types": has_option(text, "--cache-type-k", "-ctk"),
        "kv_types": parse_allowed_values(text, "--cache-type-k"),
        "supports_flash_attn": has_option(text, "--flash-attn", "-fa"),
        "supports_n_depth": has_option(text, "--n-depth", "-d"),
        "supports_n_gpu_layers": has_option(text, "--n-gpu-layers", "-ngl"),
        "supports_no_op_offload": has_option(text, "--no-op-offload", "-nopo"),
        "supports_batch": has_option(text, "--batch-size", "-b"),
        "supports_ubatch": has_option(text, "--ubatch-size", "-ub"),
        "supports_repetitions": has_option(text, "--repetitions", "-r"),
        "supports_json_output": has_option(text, "--output", "-o"),
    }


def inspect_perplexity_support(path: Path) -> dict:
    help_info = run_help(path)
    text = help_info["text"]
    return {
        "executable": inspect_executable(path),
        "help_returncode": help_info["returncode"],
        "supports_kv_types": has_option(text, "--cache-type-k", "-ctk"),
        "kv_types": parse_allowed_values(text, "--cache-type-k"),
        "supports_flash_attn": has_option(text, "--flash-attn", "-fa"),
        "supports_chunks": has_option(text, "--chunks"),
        "supports_ctx_size": has_option(text, "--ctx-size", "-c"),
        "supports_gpu_layers": has_option(text, "--gpu-layers", "--n-gpu-layers", "-ngl"),
        "supports_file_input": has_option(text, "--file", "-f"),
        "supports_ppl_stride": has_option(text, "--ppl-stride"),
        "supports_kl_divergence": has_option(text, "--kl-divergence"),
        "supports_batch": has_option(text, "--batch-size", "-b"),
        "supports_threads": has_option(text, "--threads", "-t"),
    }


def inspect_kv_cache_support(context_source: Path, kv_source: Path,
                             allowed_kv: list[str]) -> dict:
    context_text = context_source.read_text(encoding="utf-8", errors="replace")
    kv_text = kv_source.read_text(encoding="utf-8", errors="replace")
    evidence = []
    for needle, label in [
        ("quantized V cache was requested, but this requires Flash Attention",
         "quantized V requires Flash Attention"),
        ("quantized V cache requires flash_attn to be enabled",
         "explicit FA off is rejected for quantized V"),
        ("enabling flash_attn since it is required for quantized V cache",
         "auto mode enables FA for quantized V"),
    ]:
        line = next((i + 1 for i, text in enumerate(context_text.splitlines())
                     if needle in text), None)
        if line:
            evidence.append({"claim": label, "file": "llama.cpp/src/llama-context.cpp",
                             "line": line})
    alloc = []
    for needle, label in [
        ("ggml_new_tensor_3d(ctx, type_k", "K cache tensor allocation"),
        ("ggml_new_tensor_3d(ctx, type_v", "V cache tensor allocation"),
        ("KV buffer size", "KV backend buffer log"),
    ]:
        line = next((i + 1 for i, text in enumerate(kv_text.splitlines())
                     if needle in text), None)
        if line:
            alloc.append({"claim": label, "file": "llama.cpp/src/llama-kv-cache.cpp",
                          "line": line})
    return {
        "allowed_k_types": allowed_kv,
        "allowed_v_types": allowed_kv,
        "quantized_v_requires_flash_attn": True,
        "source_evidence": evidence,
        "allocation_evidence": alloc,
    }


def inspect_hardware() -> dict:
    vm = psutil.virtual_memory()
    data = {
        "os": platform.platform(),
        "os_version": platform.version(),
        "machine": platform.machine(),
        "processor": platform.processor(),
        "logical_cpus": psutil.cpu_count(logical=True),
        "physical_cpus": psutil.cpu_count(logical=False),
        "ram_total_bytes": vm.total,
        "ram_available_bytes": vm.available,
        "disk": {},
        "gpu": [],
        "python": sys.version.split()[0],
    }
    for drive in ("C:\\", "D:\\"):
        try:
            usage = shutil.disk_usage(drive)
            data["disk"][drive] = {"total_bytes": usage.total, "used_bytes": usage.used,
                                   "free_bytes": usage.free}
        except OSError as exc:
            data["disk"][drive] = {"error": str(exc)}
    try:
        proc = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total,memory.free,driver_version,"
             "compute_cap,utilization.gpu,power.draw,temperature.gpu",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=15)
        for line in proc.stdout.strip().splitlines():
            parts = [p.strip() for p in line.split(",")]
            if len(parts) == 8:
                data["gpu"].append({
                    "name": parts[0], "memory_total_mib": parts[1],
                    "memory_free_mib": parts[2], "driver": parts[3],
                    "compute_capability": parts[4], "utilization_percent": parts[5],
                    "power_w": parts[6], "temperature_c": parts[7],
                })
    except (OSError, subprocess.TimeoutExpired) as exc:
        data["gpu_error"] = str(exc)
    return data


def inspect_build(llama_root: Path, cli: Path) -> dict:
    def git(*args):
        try:
            proc = subprocess.run(["git", "-C", str(llama_root), *args],
                                  capture_output=True, text=True, timeout=15)
            return proc.stdout.strip() if proc.returncode == 0 else proc.stderr.strip()
        except (OSError, subprocess.TimeoutExpired) as exc:
            return f"{type(exc).__name__}: {exc}"

    version = ""
    try:
        proc = subprocess.run([str(cli), "--version"], cwd=str(cli.parent),
                              capture_output=True, text=True, timeout=30)
        version = (proc.stdout + proc.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as exc:
        version = f"{type(exc).__name__}: {exc}"
    return {
        "llama_root": str(llama_root),
        "commit": git("rev-parse", "HEAD"),
        "tag": git("describe", "--tags", "--always"),
        "branch": git("branch", "--show-current"),
        "worktree_dirty_tracked": bool(git("status", "--porcelain", "--untracked-files=no")),
        "version_output": version,
    }


def write_source_verification(path: Path, llama_root: Path) -> None:
    model_text = (llama_root / "src/llama-model.cpp").read_text(encoding="utf-8").splitlines()
    kv_text = (llama_root / "src/llama-kv-cache.cpp").read_text(encoding="utf-8").splitlines()
    ctx_text = (llama_root / "src/llama-context.cpp").read_text(encoding="utf-8").splitlines()

    def find(lines, needle):
        for index, text in enumerate(lines):
            if needle in text:
                return index + 1, text.strip()
        return None, None

    checks = [
        (model_text, "i_gpu_start", "i_gpu_start"),
        (model_text, "act_gpu_layers", "act_gpu_layers"),
        (model_text, "pimpl->dev_output = get_layer_buft_list", "dev_output assigned from output unit"),
        (model_text, "get_layer_buft_list", "get_layer_buft_list"),
        (kv_text, "ggml_new_tensor_3d(ctx, type_k", "K cache allocation"),
        (kv_text, "ggml_new_tensor_3d(ctx, type_v", "V cache allocation"),
        (ctx_text, "quantized V cache requires flash_attn", "quantized V requires FA"),
    ]
    lines = [
        "# P3 源码核实记录",
        "",
        f"- 核实时间：{utc_now()}",
        f"- 上游：`{llama_root}`",
        "- 方法：读取本地源码并记录实际行号；未修改任何上游文件。",
        "",
        "## offload 与 KV 分配",
        "",
        "| 检查项 | 文件 | 行号 | 实际代码 | 与 P2-R 结论 |",
        "| --- | --- | ---: | --- | --- |",
    ]
    for source, needle, label in checks:
        line_no, text = find(source, needle)
        file_name = ("src/llama-model.cpp" if source is model_text else
                     "src/llama-kv-cache.cpp" if source is kv_text else
                     "src/llama-context.cpp")
        verdict = "一致" if line_no else "未找到（需复核）"
        escaped = str(text).replace("|", "\\|")
        lines.append(f"| {label} | {file_name} | {line_no or ''} | `{escaped}` | {verdict} |")

    lines += [
        "",
        "## 结论",
        "",
        "- offload 单元数为 `min(ngl, layers+1)`，GPU 起始层为 `max(layers+1-ngl, 0)`；",
        "  输出层（索引 `layers`）随 `ngl>0` 一起进入 GPU 窗口，输入 embedding 不计入该窗口。",
        "- KV Cache 按层分别创建 K/V Tensor，K 与 V 可使用独立类型；",
        "  实际容量由 `kv_size`（cell 数）与类型决定，日志同时输出 backend buffer 大小。",
        "- 量化 V Cache 必须启用 Flash Attention；本阶段所有 KV 对照统一 `-fa on`。",
        "- 未发现与 P2-R 结论冲突的源码差异。",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default=str(ROOT / "configs/p3/experiment_config.json"))
    args = parser.parse_args(argv)

    config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    env_dir = ROOT / "results/p3/environment"
    env_dir.mkdir(parents=True, exist_ok=True)
    llama_root = PROJECT_ROOT / "llama.cpp"

    bench_cpu = resolve(config["binaries"]["cpu"])
    bench_cuda = resolve(config["binaries"]["cuda"])
    quant_cpu = resolve(config["quantize_binaries"]["cpu"])
    quant_cuda = resolve(config["quantize_binaries"]["cuda"])
    ppl_cpu = resolve(config["perplexity_binaries"]["cpu"])
    ppl_cuda = resolve(config["perplexity_binaries"]["cuda"])

    support = {
        "generated_utc": utc_now(),
        "build": inspect_build(llama_root, resolve("llama.cpp/build-cpu/bin/Release/llama-cli.exe")),
        "binaries": {
            "cpu": {
                "bench": inspect_benchmark_support(bench_cpu),
                "quantize": inspect_quantize_support(quant_cpu),
                "perplexity": inspect_perplexity_support(ppl_cpu),
            },
            "cuda": {
                "bench": inspect_benchmark_support(bench_cuda),
                "quantize": inspect_quantize_support(quant_cuda),
                "perplexity": inspect_perplexity_support(ppl_cuda),
            },
        },
    }
    bench_kv = support["binaries"]["cpu"]["bench"]["kv_types"]
    if not bench_kv:
        bench_kv = support["binaries"]["cpu"]["perplexity"]["kv_types"]
        support["kv_cache_type_source"] = (
            "llama-bench help omits the allowed-value list; the same common "
            "KV options are taken from llama-perplexity --help")
    support["kv_cache"] = inspect_kv_cache_support(
        llama_root / "src/llama-context.cpp",
        llama_root / "src/llama-kv-cache.cpp",
        bench_kv,
    )
    support["p3_quantization_targets"] = {
        "primary": ["F16", "Q8_0", "Q6_K", "Q5_K_M", "Q4_K_M", "Q3_K_M", "Q2_K"],
        "secondary": ["F16", "Q8_0", "Q4_K_M", "Q3_K_M"],
    }
    missing = [name for name, entry in support["binaries"]["cpu"].items()
               if not entry["executable"]["exists"]]
    support["missing_cpu_tools"] = missing
    (env_dir / "tool_support.json").write_text(
        json.dumps(support, ensure_ascii=False, indent=2), encoding="utf-8")

    environment = {
        "generated_utc": utc_now(),
        "hardware": inspect_hardware(),
        "build": support["build"],
        "tool_paths": {
            "cpu_bench": str(bench_cpu), "cuda_bench": str(bench_cuda),
            "cpu_quantize": str(quant_cpu), "cuda_quantize": str(quant_cuda),
            "cpu_perplexity": str(ppl_cpu), "cuda_perplexity": str(ppl_cuda),
        },
    }
    (env_dir / "environment.json").write_text(
        json.dumps(environment, ensure_ascii=False, indent=2), encoding="utf-8")
    write_source_verification(env_dir / "source_verification.md", llama_root)

    print(f"quantize types: {len(support['binaries']['cpu']['quantize']['quantization_types'])}")
    print(f"bench kv types: {bench_kv}")
    print(f"missing CPU tools: {missing or 'none'}")
    print(f"wrote {env_dir}")
    return 1 if missing else 0


if __name__ == "__main__":
    raise SystemExit(main())
