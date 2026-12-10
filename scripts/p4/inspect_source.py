import json
import re
import time
from pathlib import Path

from p4_common import LLAMA, ROOT

PROBES = [
    ("stage_batch_flag", "src/llama-context.cpp",
     r"graph_compute\(res->get_gf\(\), ubatch\.n_tokens > 1\)"),
    ("graph_compute_pool_select", "src/llama-context.cpp",
     r"ggml_threadpool_t tp = batched \? threadpool_batch\s*: threadpool;"),
    ("attach_threadpool_fallback", "src/llama-context.cpp",
     r"this->threadpool_batch = threadpool_batch \? threadpool_batch : threadpool;"),
    ("ubatch_token_def", "src/llama-batch.h",
     r"n_tokens;.*total tokens"),
    ("two_pool_creation", "common/common.cpp",
     r"if \(!ggml_threadpool_params_match\(&tpp, &tpp_batch\)\)"),
    ("server_context_init", "tools/server/server-context.cpp",
     r"common_init_from_params\(params_base\)"),
    ("bench_forces_equal_threads", "tools/llama-bench/llama-bench.cpp",
     r"llama_set_n_threads\(ctx, n_threads, n_threads\)"),
]

OUT = ROOT / "results" / "p4" / "source_audit"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    report = {"commit": read_commit(), "probes": []}
    for name, rel, pattern in PROBES:
        path = LLAMA / rel
        text = path.read_text(encoding="utf-8", errors="replace")
        hits = []
        for i, line in enumerate(text.splitlines(), 1):
            if re.search(pattern, line):
                hits.append({"line": i, "text": line.strip()})
        report["probes"].append({"name": name, "file": rel, "pattern": pattern,
                                 "hits": hits, "found": bool(hits)})
    (OUT / "source_probe.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    for p in report["probes"]:
        status = "ok" if p["found"] else "MISSING"
        print(f"{status:8s} {p['name']:32s} {p['file']}")
    print(f"commit {report['commit']}")


def read_commit():
    head = (LLAMA / ".git" / "HEAD").read_text(encoding="utf-8").strip()
    if head.startswith("ref: "):
        ref = LLAMA / ".git" / head.split(" ", 1)[1]
        return ref.read_text(encoding="utf-8").strip()
    return head


if __name__ == "__main__":
    main()
