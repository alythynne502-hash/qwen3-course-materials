"""Collect actual hardware facts through Windows, psutil, nvidia-smi and nvcc."""
from __future__ import annotations

import ctypes
import json
import re
import subprocess
import sys
from pathlib import Path

import psutil

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def run(cmd: list[str], timeout: int = 60) -> str:
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=timeout)
        return proc.stdout.strip()
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"__error__: {exc}"


def ps_json(script: str):
    text = run(["powershell.exe", "-NoProfile", "-Command",
                f"{script} | ConvertTo-Json -Compress"], timeout=90)
    if text.startswith("__error__") or not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def cpu_set_topology() -> dict | None:
    """Read logical processor/core/efficiency data via GetSystemCpuSetInformation."""
    if sys.platform != "win32":
        return None
    kernel32 = ctypes.windll.kernel32
    func = kernel32.GetSystemCpuSetInformation
    func.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong),
                     ctypes.c_void_p, ctypes.c_ulong]
    func.restype = ctypes.c_int
    kernel32.GetCurrentProcess.restype = ctypes.c_void_p
    process = kernel32.GetCurrentProcess()

    length = ctypes.c_ulong(0)
    func(None, 0, ctypes.byref(length), process, 0)
    if length.value == 0:
        return None
    buffer = ctypes.create_string_buffer(length.value)
    if not func(buffer, length.value, ctypes.byref(length), process, 0):
        return None

    logical = []
    offset = 0
    raw = buffer.raw[:length.value]
    while offset + 8 <= len(raw):
        # SYSTEM_CPU_SET_INFORMATION: DWORD Size; DWORD Type; union CpuSet
        size = int.from_bytes(raw[offset:offset + 4], "little")
        info_type = int.from_bytes(raw[offset + 4:offset + 8], "little")
        if size < 24:
            break
        if info_type == 0:
            base = offset + 8
            entry = {
                "id": int.from_bytes(raw[base:base + 4], "little"),
                "group": int.from_bytes(raw[base + 4:base + 6], "little"),
                "logical_processor_index": raw[base + 6],
                "core_index": raw[base + 7],
                "last_level_cache_index": raw[base + 8],
                "numa_node_index": raw[base + 9],
                "efficiency_class": raw[base + 10],
                "smt": bool(raw[base + 11] & 1),
            }
            logical.append(entry)
        offset += size

    cores = {}
    for entry in logical:
        key = (entry["group"], entry["core_index"])
        cores.setdefault(key, {"group": entry["group"], "core_index": entry["core_index"],
                               "efficiency_class": entry["efficiency_class"],
                               "logical_processors": []})
        cores[key]["logical_processors"].append(entry["logical_processor_index"])
        cores[key]["smt"] = len(cores[key]["logical_processors"]) > 1

    classes = sorted({entry["efficiency_class"] for entry in logical})
    high = [e["logical_processor_index"] for e in logical
            if e["efficiency_class"] == max(classes)] if classes else []
    low = [e["logical_processor_index"] for e in logical
           if classes and e["efficiency_class"] < max(classes)]
    return {
        "source": "GetSystemCpuSetInformation",
        "logical_processor_count": len(logical),
        "physical_core_count": len(cores),
        "efficiency_classes": classes,
        "high_efficiency_class": max(classes) if classes else None,
        "low_efficiency_class": min(classes) if classes and len(classes) > 1 else None,
        "logical_processors": logical,
        "physical_cores": list(cores.values()),
        "high_efficiency_logical_indices": high,
        "low_efficiency_logical_indices": low,
    }


def ggml_features() -> dict | None:
    log_dir = PROJECT_ROOT / "results/p1/inference"
    for path in sorted(log_dir.glob("*_stderr.txt")):
        text = path.read_text(encoding="utf-8", errors="replace")
        for line in text.splitlines():
            if "system_info:" in line and "CPU :" in line:
                features = {}
                for match in re.finditer(r"([A-Z0-9_]+) = (\d+)", line.split("CPU :", 1)[1]):
                    features[match.group(1)] = int(match.group(2))
                features["source_log"] = str(path)
                return features
    return None


def nvidia_smi() -> dict:
    fields = ["name", "memory.total", "driver_version", "compute_cap",
              "temperature.gpu", "power.draw", "power.limit",
              "clocks.current.sm", "clocks.current.memory",
              "clocks.max.sm", "clocks.max.memory", "utilization.gpu"]
    out = run(["nvidia-smi", f"--query-gpu={','.join(fields)}",
               "--format=csv,noheader,nounits"], timeout=30)
    if out.startswith("__error__") or not out:
        return {"raw": out or None}
    values = [v.strip() for v in out.splitlines()[0].split(",")]
    result = dict(zip(fields, values))
    for key in ("memory.total", "temperature.gpu", "power.draw", "power.limit",
                "clocks.current.sm", "clocks.current.memory",
                "clocks.max.sm", "clocks.max.memory", "utilization.gpu"):
        try:
            result[key + "_value"] = float(result[key])
        except (ValueError, KeyError):
            result[key + "_value"] = None
    return result


def cuda_version() -> dict:
    env_file = PROJECT_ROOT / "results/p1/environment/cuda_environment.txt"
    result = {"nvcc": None, "release": None, "path": None}
    text = env_file.read_text(encoding="utf-8", errors="replace") if env_file.exists() else ""
    match = re.search(r"release ([\d.]+), V([\d.]+)", text)
    if match:
        result["release"], result["nvcc"] = match.group(1), match.group(2)
    path_match = re.search(r"cuda_path=(.+)", text)
    if path_match:
        result["path"] = path_match.group(1).strip()
    return result


def main(argv: list[str] | None = None) -> int:
    parser = __import__("argparse").ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", default=str(PROJECT_ROOT))
    args = parser.parse_args(argv)
    root = Path(args.project_root).resolve()
    out_dir = root / "results/p2/environment"
    out_dir.mkdir(parents=True, exist_ok=True)

    processors = ps_json("Get-CimInstance Win32_Processor | "
                         "Select-Object Name,NumberOfCores,NumberOfLogicalProcessors,"
                         "MaxClockSpeed,CurrentClockSpeed,Manufacturer")
    if isinstance(processors, dict):
        processors = [processors]
    memory_modules = ps_json("Get-CimInstance Win32_PhysicalMemory | "
                             "Select-Object Capacity,Speed,ConfiguredClockSpeed,Manufacturer,"
                             "PartNumber,DeviceLocator,SMBIOSMemoryType")
    if isinstance(memory_modules, dict):
        memory_modules = [memory_modules]
    power = run(["powercfg", "/getactivescheme"], timeout=30)

    memory = psutil.virtual_memory()
    frequency = psutil.cpu_freq()
    topology = cpu_set_topology()

    data = {
        "timestamp_utc": __import__("datetime").datetime.now(
            __import__("datetime").timezone.utc).isoformat(),
        "cpu": {
            "model": (processors or [{}])[0].get("Name") if processors else None,
            "reported_cores": (processors or [{}])[0].get("NumberOfCores") if processors else None,
            "reported_logical": (processors or [{}])[0].get("NumberOfLogicalProcessors") if processors else None,
            "max_clock_mhz": (processors or [{}])[0].get("MaxClockSpeed") if processors else None,
            "current_clock_mhz": (processors or [{}])[0].get("CurrentClockSpeed") if processors else None,
            "psutil_physical_cores": psutil.cpu_count(logical=False),
            "psutil_logical_cores": psutil.cpu_count(logical=True),
            "psutil_current_freq_mhz": frequency.current if frequency else None,
            "psutil_max_freq_mhz": frequency.max if frequency else None,
            "sysfs_min_freq_mhz": frequency.min if frequency else None,
        },
        "cpu_topology": topology,
        "cpu_features_ggml": ggml_features(),
        "memory": {
            "total_bytes": memory.total,
            "available_bytes": memory.available,
            "modules": memory_modules,
        },
        "gpu": nvidia_smi(),
        "cuda": cuda_version(),
        "power": {
            "active_scheme": power or None,
        },
        "notes": [
            "GPU utilization and memory from nvidia-smi are device-level under Windows WDDM.",
            "Theoretical memory/PCIe bandwidth is not inferred from the model name.",
        ],
    }
    path = out_dir / "hardware_actual.json"
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({
        "cpu": data["cpu"]["model"],
        "topology_cores": (topology or {}).get("physical_core_count"),
        "topology_classes": (topology or {}).get("efficiency_classes"),
        "memory_gib": round(memory.total / 1024 ** 3, 2),
        "gpu": data["gpu"].get("name"),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
