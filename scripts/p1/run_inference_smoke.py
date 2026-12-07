"""Run the P1-G inference validation matrix with real llama-cli processes."""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

RESULT_FIELDS = (
    "model_architecture",
    "model_quantization",
    "model_load_status",
    "backend",
    "gpu_device",
    "requested_gpu_layers",
    "actual_offloaded_layers",
    "total_offloadable_layers",
    "prompt_tokens",
    "generated_tokens",
    "prompt_eval_time_ms",
    "prompt_eval_tokens_per_second",
    "generation_time_ms",
    "generation_tokens_per_second",
)

MATRIX = [
    {"id": "G1", "model": "qwen3-1.7b", "build": "cpu", "ngl": 0, "prompt": "p1_en_basic"},
    {"id": "G2", "model": "qwen3-1.7b", "build": "cuda", "ngl": 0, "prompt": "p1_en_basic"},
    {"id": "G3", "model": "qwen3-1.7b", "build": "cuda", "ngl": 8, "prompt": "p1_en_basic"},
    {"id": "G4", "model": "qwen3-1.7b", "build": "cuda", "ngl": 99, "prompt": "p1_en_basic"},
    {"id": "G5", "model": "qwen3-0.6b", "build": "cpu", "ngl": 0, "prompt": "p1_en_basic"},
    {"id": "G6", "model": "qwen3-0.6b", "build": "cuda", "ngl": 99, "prompt": "p1_en_basic"},
    {"id": "G1_zh", "model": "qwen3-1.7b", "build": "cpu", "ngl": 0, "prompt": "p1_zh_basic"},
    {"id": "G4_zh", "model": "qwen3-1.7b", "build": "cuda", "ngl": 99, "prompt": "p1_zh_basic"},
]


def load_prompts(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    prompts = {item["id"]: item for item in data["prompts"]}
    if not prompts:
        raise ValueError("prompts.json contains no prompts")
    return prompts


def resolve_executable(project_root: Path, build: str) -> Path:
    mapping = {"cpu": "build-cpu", "cuda": "build-cuda"}
    if build not in mapping:
        raise ValueError(f"unknown build type: {build}")
    exe = project_root / "llama.cpp" / mapping[build] / "bin" / "Release" / "llama-cli.exe"
    if not exe.exists():
        raise FileNotFoundError(f"llama-cli not found: {exe}")
    return exe


def build_inference_command(exe: Path, model_path: Path, prompt: str, n_predict: int,
                            ctx: int, threads: int, ngl: int, help_text: str) -> list[str]:
    required = ["-m", "-p", "-n", "-c", "-t", "-ngl", "--seed", "--temp", "-st", "-rea", "-v"]
    missing = [flag for flag in required if flag not in help_text]
    if missing:
        raise ValueError(f"llama-cli help does not list expected flags: {missing}")
    return [
        str(exe),
        "-m", str(model_path),
        "-p", prompt,
        "-n", str(n_predict),
        "-c", str(ctx),
        "-t", str(threads),
        "-ngl", str(ngl),
        "--seed", "42",
        "--temp", "0",
        "-rea", "off",
        "-st",
        "-v",
    ]


def _search_float(pattern: str, text: str, group: int = 1):
    match = re.search(pattern, text, re.S)
    return float(match.group(group)) if match else None


def _search_int(pattern: str, text: str, group: int = 1):
    match = re.search(pattern, text, re.S)
    return int(match.group(group)) if match else None


def parse_runtime_log(stderr_text: str, stdout_text: str = "") -> dict:
    text = (stderr_text or "") + "\n" + (stdout_text or "")
    result = {field: None for field in RESULT_FIELDS}

    arch = re.search(r"(?:general\.architecture|model type)\s*=\s*(\S+)", text)
    if arch:
        result["model_architecture"] = arch.group(1)
    quant = re.search(r"file type\s*=\s*(.+)", text)
    if quant:
        result["model_quantization"] = quant.group(1).strip()

    # This line is emitted only when the binary supports GPU offload (CUDA build).
    offload = re.search(r"offloaded\s+(\d+)/(\d+)\s+layers to (GPU|CPU)", text)
    if offload:
        result["actual_offloaded_layers"] = int(offload.group(1))
        result["total_offloadable_layers"] = int(offload.group(2))
        result["backend"] = "GPU" if int(offload.group(1)) > 0 else "CPU"

    device = re.search(r"using device\s+(\S+)\s*\(([^)]+)\)", text)
    if device:
        device_name, device_desc = device.group(1), device.group(2).strip()
        result["gpu_device"] = device_desc if device_name.upper().startswith("CUDA") else device_name
        if result["backend"] is None:
            result["backend"] = "GPU" if device_name.upper().startswith("CUDA") else "CPU"
    elif "no usable GPU found" in text and result["backend"] is None:
        result["backend"] = "CPU"

    result["model_load_status"] = "loaded" if re.search(
        r"llama_model_load|load_tensors|model loaded", text
    ) and "failed to load" not in text.lower() else None

    prompt_eval = re.search(
        r"prompt eval time\s*=\s*([\d.]+)\s*ms\s*/\s*(\d+)\s*tokens.*?([\d.]+)\s*tokens per second",
        text, re.S)
    if prompt_eval:
        result["prompt_eval_time_ms"] = float(prompt_eval.group(1))
        result["prompt_tokens"] = int(prompt_eval.group(2))
        result["prompt_eval_tokens_per_second"] = float(prompt_eval.group(3))

    eval_match = re.search(
        r"(?<!prompt )eval time\s*=\s*([\d.]+)\s*ms\s*/\s*(\d+)\s*tokens.*?([\d.]+)\s*tokens per second",
        text, re.S)
    if eval_match:
        result["generation_time_ms"] = float(eval_match.group(1))
        result["generated_tokens"] = int(eval_match.group(2))
        result["generation_tokens_per_second"] = float(eval_match.group(3))
    return result


def _nvidia_smi_sample() -> dict:
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.used,memory.total,utilization.gpu,temperature.gpu",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=10, check=False)
        if out.returncode != 0:
            return {"error": out.stderr.strip()}
        used, total, util, temp = [part.strip() for part in out.stdout.strip().split(",")]
        return {"memory_used_mib": int(used), "memory_total_mib": int(total),
                "utilization_percent": int(util), "temperature_c": int(temp)}
    except Exception as exc:
        return {"error": f"{type(exc).__name__}: {exc}"}


def _sample_while(proc: subprocess.Popen, stop: threading.Event, samples: list) -> None:
    while not stop.is_set():
        samples.append({"t": round(time.time(), 3), **_nvidia_smi_sample()})
        stop.wait(1.0)


def run_inference_case(case: dict, exe: Path, model_path: Path, prompt: str, out_dir: Path,
                       n_predict: int, ctx: int, threads: int, timeout_s: int,
                       help_text: str) -> dict:
    cmd = build_inference_command(exe, model_path, prompt, n_predict, ctx, threads, case["ngl"], help_text)
    started = time.time()
    start_iso = datetime.now(timezone.utc).isoformat()
    pre_gpu = _nvidia_smi_sample()

    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, encoding="utf-8", errors="replace")
    samples: list = []
    stop = threading.Event()
    sampler = threading.Thread(target=_sample_while, args=(proc, stop, samples), daemon=True)
    sampler.start()
    timed_out = False
    try:
        stdout, stderr = proc.communicate(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        timed_out = True
        proc.kill()
        stdout, stderr = proc.communicate()
    finally:
        stop.set()
        sampler.join(timeout=5)

    wall = time.time() - started
    post_gpu = _nvidia_smi_sample()
    parsed = parse_runtime_log(stderr, stdout)
    parsed["requested_gpu_layers"] = case["ngl"]

    result = {
        "case_id": case["id"],
        "model_id": case["model"],
        "build_type": case["build"],
        "prompt_id": case["prompt"],
        "command": cmd,
        "started_utc": start_iso,
        "wall_time_s": round(wall, 3),
        "exit_code": proc.returncode,
        "timed_out": timed_out,
        "status": "success" if (proc.returncode == 0 and not timed_out) else "failed",
        "gpu_snapshot_before": pre_gpu,
        "gpu_snapshot_after": post_gpu,
        **parsed,
    }

    (out_dir / f"{case['id']}_stdout.txt").write_text(stdout or "", encoding="utf-8")
    (out_dir / f"{case['id']}_stderr.txt").write_text(stderr or "", encoding="utf-8")
    (out_dir / f"{case['id']}_result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / f"{case['id']}_gpu_samples.json").write_text(
        json.dumps(samples, indent=2), encoding="utf-8")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", default=str(Path(__file__).resolve().parents[3]))
    parser.add_argument("--only", action="append", default=None)
    parser.add_argument("--n-predict", type=int, default=128)
    parser.add_argument("--ctx", type=int, default=2048)
    parser.add_argument("--threads", type=int, default=6)
    parser.add_argument("--timeout", type=int, default=600)
    args = parser.parse_args(argv)

    project_root = Path(args.project_root).resolve()
    prompts = load_prompts(project_root / "qwen3-course-materials/experiments/p1/prompts.json")
    models = json.loads((project_root / "qwen3-course-materials/configs/p1/models.json")
                        .read_text(encoding="utf-8"))["models"]
    model_paths = {m["model_id"]: project_root / m["local_dir"] / m["filename"] for m in models}
    out_dir = project_root / "qwen3-course-materials/results/p1/inference"
    out_dir.mkdir(parents=True, exist_ok=True)

    cases = MATRIX if not args.only else [c for c in MATRIX if c["id"] in set(args.only)]
    rows = []
    for case in cases:
        exe = resolve_executable(project_root, case["build"])
        help_text = subprocess.run([str(exe), "--help"], capture_output=True, text=True,
                                   encoding="utf-8", errors="replace", timeout=60).stdout
        model_path = model_paths[case["model"]]
        prompt = prompts[case["prompt"]]["text"]
        print(f"== {case['id']}: {case['model']} {case['build']} ngl={case['ngl']}")
        try:
            result = run_inference_case(case, exe, model_path, prompt, out_dir,
                                        args.n_predict, args.ctx, args.threads,
                                        args.timeout, help_text)
        except Exception as exc:
            result = {"case_id": case["id"], "model_id": case["model"], "build_type": case["build"],
                      "requested_gpu_layers": case["ngl"], "status": "failed",
                      "error": f"{type(exc).__name__}: {exc}", "exit_code": None,
                      "wall_time_s": None}
            (out_dir / f"{case['id']}_result.json").write_text(
                json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        rows.append(result)
        print(f"   status={result.get('status')} exit={result.get('exit_code')} "
              f"offloaded={result.get('actual_offloaded_layers')}/{result.get('total_offloadable_layers')} "
              f"tg={result.get('generation_tokens_per_second')}")

    import csv
    fields = ["case_id", "model_id", "build_type", "requested_gpu_layers", "actual_offloaded_layers",
              "total_offloadable_layers", "backend", "gpu_device", "prompt_tokens", "generated_tokens",
              "prompt_eval_tokens_per_second", "generation_tokens_per_second",
              "prompt_eval_time_ms", "generation_time_ms", "wall_time_s", "exit_code", "status"]
    with open(out_dir / "inference_results.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    failed = sum(1 for row in rows if row.get("status") != "success")
    print(f"Completed {len(rows)} cases, {failed} failed.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
