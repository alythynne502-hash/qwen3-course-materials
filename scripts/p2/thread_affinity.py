"""Read per-thread CPU affinity masks on Windows.

llama.cpp applies --cpu-mask per worker thread, so the process-wide affinity
mask is not evidence. We enumerate the target process' threads and read each
thread's group affinity with GetThreadGroupAffinity.
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes

ULONG_PTR = ctypes.c_size_t
TH32CS_SNAPTHREAD = 0x00000004
THREAD_QUERY_LIMITED_INFORMATION = 0x0800
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value


class THREADENTRY32(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ThreadID", wintypes.DWORD),
        ("th32OwnerProcessID", wintypes.DWORD),
        ("tpBasePri", wintypes.LONG),
        ("tpDeltaPri", wintypes.LONG),
        ("dwFlags", wintypes.DWORD),
    ]


class GROUP_AFFINITY(ctypes.Structure):
    _fields_ = [
        ("Mask", ULONG_PTR),
        ("Group", wintypes.WORD),
        ("Reserved", wintypes.WORD * 3),
    ]


def _thread_ids(pid: int) -> list[int]:
    kernel32 = ctypes.windll.kernel32
    snapshot = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0)
    if snapshot == INVALID_HANDLE_VALUE:
        raise OSError("CreateToolhelp32Snapshot failed")
    entry = THREADENTRY32()
    entry.dwSize = ctypes.sizeof(THREADENTRY32)
    ids = []
    try:
        ok = kernel32.Thread32First(snapshot, ctypes.byref(entry))
        while ok:
            if entry.th32OwnerProcessID == pid:
                ids.append(int(entry.th32ThreadID))
            ok = kernel32.Thread32Next(snapshot, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snapshot)
    return ids


def thread_affinity_masks(pid: int) -> list[dict]:
    if not hasattr(ctypes, "windll"):
        raise OSError("Windows-only API")
    kernel32 = ctypes.windll.kernel32
    result = []
    for tid in _thread_ids(pid):
        handle = kernel32.OpenThread(THREAD_QUERY_LIMITED_INFORMATION, False, tid)
        if not handle:
            continue
        try:
            affinity = GROUP_AFFINITY()
            if kernel32.GetThreadGroupAffinity(handle, ctypes.byref(affinity)):
                result.append({
                    "thread_id": tid,
                    "group": int(affinity.Group),
                    "mask": int(affinity.Mask),
                    "mask_hex": f"0x{int(affinity.Mask):X}",
                })
        finally:
            kernel32.CloseHandle(handle)
    return result


def summarize_masks(masks: list[dict]) -> dict:
    """Return distinct masks and how many threads carry each mask."""
    counts: dict[str, int] = {}
    for item in masks:
        counts[item["mask_hex"]] = counts.get(item["mask_hex"], 0) + 1
    return {
        "thread_count": len(masks),
        "distinct_masks": dict(sorted(counts.items(), key=lambda kv: -kv[1])),
    }
