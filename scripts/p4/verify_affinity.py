import argparse
import ctypes
import sys
from ctypes import wintypes

import psutil

from p4_common import LLAMA, MODELS, LlamaServer, ROOT

THREAD_QUERY_LIMITED_INFORMATION = 0x0800


class GROUP_AFFINITY(ctypes.Structure):
    _fields_ = [("Mask", ctypes.c_size_t),
                ("Group", wintypes.WORD),
                ("Reserved", wintypes.WORD * 3)]


kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.OpenThread.restype = wintypes.HANDLE
kernel32.OpenThread.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.GetThreadGroupAffinity.restype = wintypes.BOOL
kernel32.GetThreadGroupAffinity.argtypes = [wintypes.HANDLE, ctypes.POINTER(GROUP_AFFINITY),
                                            ctypes.POINTER(GROUP_AFFINITY)]
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]


def thread_affinities(pid):
    proc = psutil.Process(pid)
    out = {}
    for th in proc.threads():
        h = kernel32.OpenThread(THREAD_QUERY_LIMITED_INFORMATION, False, th.id)
        if not h:
            continue
        try:
            ga = GROUP_AFFINITY()
            if kernel32.GetThreadGroupAffinity(h, ctypes.byref(ga), None):
                out[th.id] = {"mask": int(ga.Mask), "group": int(ga.Group)}
        finally:
            kernel32.CloseHandle(h)
    return out


def summarize(aff):
    masks = {}
    for v in aff.values():
        key = f"0x{v['mask']:X}"
        masks[key] = masks.get(key, 0) + 1
    return masks


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", default="cpu", choices=["cpu", "cuda"])
    ap.add_argument("--threads", type=int, required=True)
    ap.add_argument("--mask", default=None, help="hex string, e.g. 0xFFF")
    ap.add_argument("--tb", type=int, default=None)
    ap.add_argument("--ctx", type=int, default=1024)
    ap.add_argument("--port", type=int, default=18800)
    args = ap.parse_args(argv)

    extra = ["-t", str(args.threads)]
    if args.tb is not None:
        extra += ["-tb", str(args.tb)]
    if args.mask:
        extra += ["-C", args.mask, "-Cb", args.mask]
    model = MODELS / "Qwen3-1.7B" / "Qwen3-1.7B-Q4_K_M.gguf"
    srv = LlamaServer(build=args.build, model=model, port=args.port, extra_args=extra,
                      ctx=args.ctx, log_dir=ROOT / "results" / "p4" / "tmp",
                      tag="verify_affinity")
    try:
        srv.start()
        aff = thread_affinities(srv.proc.pid)
        masks = summarize(aff)
        print(f"pid={srv.proc.pid} args={extra}")
        for m, n in sorted(masks.items()):
            print(f"  threads with affinity {m}: {n}")
        print(f"distinct masks: {sorted(masks)}")
        return 0
    finally:
        srv.stop()


if __name__ == "__main__":
    sys.exit(main())
