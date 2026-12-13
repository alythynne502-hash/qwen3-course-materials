#!/usr/bin/env python3
"""Generate the six P7-B mechanism and research-flow diagrams.

The diagrams are drawn from verified source locations in the course worktrees
and from the native tests in llama-p6-pr/tests/test-batch-alloc.cpp. They are
schematic: box positions and arrow paths are illustrative, while every code
expression, file name and example row is taken from the actual sources.

Outputs SVG (editable) and 300-dpi PNG under figures/p7/mechanism/.
"""

from __future__ import annotations

import textwrap
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "figures" / "p7" / "mechanism"
OUT_DIR.mkdir(parents=True, exist_ok=True)

plt.rcParams.update(
    {
        "font.size": 9,
        "font.family": "DejaVu Sans",
        "svg.fonttype": "none",
        "savefig.dpi": 300,
    }
)

C_BLUE = "#0072B2"
C_ORANGE = "#D55E00"
C_GREEN = "#009E73"
C_PURPLE = "#7B5AA6"
C_GREY = "#555555"
C_LIGHT = "#EEF3F8"
C_RED = "#B2182B"
C_YELLOW = "#F6E8B1"
C_TEAL = "#D9F0EA"
C_VIOLET = "#EFE7F7"
C_ORANGE_L = "#FBE7DC"


def box(ax, x, y, w, h, text, fc=C_LIGHT, ec=C_GREY, fs=9, lw=1.0, weight="normal",
        ha="center", va="center", color="black", rounding=0.08, z=2):
    p = FancyBboxPatch(
        (x, y), w, h,
        boxstyle=f"round,pad=0.02,rounding_size={rounding}",
        linewidth=lw, edgecolor=ec, facecolor=fc, zorder=z,
    )
    ax.add_patch(p)
    ax.text(x + w / 2, y + h / 2, text, ha=ha, va=va, fontsize=fs,
            weight=weight, color=color, zorder=z + 1, linespacing=1.35)
    return p


def arrow(ax, xy0, xy1, color=C_GREY, lw=1.3, style="-|>", ls="-", rad=0.0, z=3):
    a = FancyArrowPatch(
        xy0, xy1, arrowstyle=style, mutation_scale=12, linewidth=lw,
        color=color, linestyle=ls, connectionstyle=f"arc3,rad={rad}", zorder=z,
    )
    ax.add_patch(a)


def note(ax, x, y, text, fs=7.5, color=C_GREY, ha="left", va="top", style="normal"):
    ax.text(x, y, text, fontsize=fs, color=color, ha=ha, va=va,
            style=style, linespacing=1.35, zorder=5)


def save(fig, name):
    fig.savefig(OUT_DIR / f"{name}.svg", bbox_inches="tight", facecolor="white")
    fig.savefig(OUT_DIR / f"{name}.png", bbox_inches="tight", facecolor="white", dpi=300)
    plt.close(fig)
    print(f"saved {name}")


def canvas(w, h):
    fig, ax = plt.subplots(figsize=(w, h))
    ax.set_xlim(0, w)
    ax.set_ylim(0, h)
    ax.axis("off")
    return fig, ax


# ---------------------------------------------------------------------------
# Mech01: CPU-GPU heterogeneous inference architecture
# ---------------------------------------------------------------------------
def mech01():
    fig, ax = canvas(16, 9.2)

    box(ax, 0.5, 7.9, 2.1, 0.8, "Input text", fc="#F2F2F2")
    box(ax, 3.2, 7.9, 2.5, 0.8, "Tokenizer\nllama_tokenize()", fc="#F2F2F2")
    box(ax, 6.3, 7.9, 2.6, 0.8, "Token sequence\n(token ids + pos)", fc="#F2F2F2")
    arrow(ax, (2.6, 8.3), (3.2, 8.3))
    arrow(ax, (5.7, 8.3), (6.3, 8.3))
    arrow(ax, (7.6, 7.9), (7.6, 7.2))

    # inference container
    box(ax, 0.5, 1.25, 15.0, 5.95, "", fc="#FBFBFB", ec=C_BLUE, lw=1.4)
    ax.text(0.75, 6.95, "llama.cpp inference execution  —  llama_decode() / llama_context::decode()",
            fontsize=10.5, weight="bold", color=C_BLUE, ha="left", va="center", zorder=6)

    box(ax, 0.9, 5.85, 4.2, 0.75, "Graph build\nllama_model::build_graph()", fc=C_LIGHT, fs=8.2)
    box(ax, 5.5, 5.85, 4.1, 0.75, "Backend scheduler\nggml_backend_sched", fc=C_LIGHT, fs=8.2)
    box(ax, 10.0, 5.85, 5.1, 0.75,
        "Layers assigned by n_gpu_layers\n(not all ops run on both backends)", fc="#FFF3CD", fs=8.0)
    arrow(ax, (5.1, 6.22), (5.5, 6.22))

    # CPU side
    box(ax, 0.9, 2.05, 6.35, 3.35, "", fc=C_TEAL, ec=C_GREEN, lw=1.2)
    ax.text(1.1, 5.2, "CPU backend", fontsize=10, weight="bold", color=C_GREEN,
            ha="left", va="center", zorder=6)
    box(ax, 1.1, 4.25, 2.85, 0.7, "Host RAM\nGGUF weights (mmap/load)", fc="white", fs=8.0)
    box(ax, 4.2, 4.25, 2.8, 0.7, "Host KV cache\nllama_kv_cache", fc="white", fs=8.0)
    box(ax, 1.1, 3.2, 2.85, 0.7, "threadpool\nn_threads (decode)", fc="white", fs=8.0)
    box(ax, 4.2, 3.2, 2.8, 0.7, "threadpool_batch\nn_threads_batch (prefill)", fc="white", fs=8.0)
    ax.text(4.08, 2.35, "ggml CPU kernels execute non-offloaded layers",
            fontsize=7.8, color=C_GREY, ha="center", va="center", zorder=6)

    # GPU side
    box(ax, 8.55, 2.05, 6.6, 3.35, "", fc=C_VIOLET, ec=C_PURPLE, lw=1.2)
    ax.text(8.75, 5.2, "CUDA backend", fontsize=10, weight="bold", color=C_PURPLE,
            ha="left", va="center", zorder=6)
    box(ax, 8.75, 4.25, 2.95, 0.7, "Device VRAM\nGGUF weights of offloaded layers", fc="white", fs=7.8)
    box(ax, 11.95, 4.25, 3.0, 0.7, "Device KV cache\n(K/V tensors on GPU)", fc="white", fs=8.0)
    box(ax, 8.75, 3.2, 2.95, 0.7, "CUDA kernels\nmatmul / attention", fc="white", fs=8.0)
    box(ax, 11.95, 3.2, 3.0, 0.7, "Backend events\n+ synchronization", fc="white", fs=8.0)
    ax.text(11.85, 2.35, "GPU layers are selected at load time by n_gpu_layers",
            fontsize=7.8, color=C_GREY, ha="center", va="center", zorder=6)

    # PCIe
    arrow(ax, (7.3, 3.55), (8.5, 3.55), color=C_ORANGE, lw=1.6, style="<|-|>")
    ax.text(7.9, 3.72, "PCIe\nH2D / D2H", fontsize=7.8, color=C_ORANGE, ha="center",
            va="bottom", weight="bold", zorder=6)
    ax.text(7.9, 1.62, "PCIe: H2D input/weight copies and D2H logits; KV placement follows the assigned backend.",
            fontsize=7.4, color=C_GREY, ha="center", va="center", zorder=6)

    # outputs and loop
    box(ax, 2.1, 0.25, 3.0, 0.68, "Logits\n(llama_output)", fc="#F2F2F2", fs=8.2)
    box(ax, 6.4, 0.25, 3.1, 0.68, "Sampling\nllama_sampler_sample()", fc="#F2F2F2", fs=8.2)
    box(ax, 10.6, 0.25, 3.0, 0.68, "Output token\n→ next decode step", fc="#F2F2F2", fs=8.2)
    arrow(ax, (5.1, 0.59), (6.4, 0.59))
    arrow(ax, (9.5, 0.59), (10.6, 0.59))
    arrow(ax, (4.0, 1.25), (4.0, 0.93))
    arrow(ax, (12.1, 0.93), (12.1, 1.15), color=C_BLUE, ls="--")
    ax.text(12.3, 1.05, "loop", fontsize=7.5, color=C_BLUE, ha="left", va="center", zorder=6)

    note(ax, 0.5, 0.02,
         "Source: llama.cpp src/llama.cpp (llama_model_load_from_file, llama_backend_init), "
         "src/llama-context.cpp (llama_decode, build_graph, graph_compute),\n"
         "ggml backend scheduler. Schematic; not a claim that every operator executes on both devices.",
         fs=7.2)
    save(fig, "Mech01_cpu_gpu_architecture")


# ---------------------------------------------------------------------------
# Mech02: prefill vs decode mechanism
# ---------------------------------------------------------------------------
def mech02():
    fig, ax = canvas(15, 9.0)

    # prefill panel
    box(ax, 0.4, 2.0, 7.1, 6.3, "", fc="#F7FBF9", ec=C_GREEN, lw=1.2)
    ax.text(0.7, 7.95, "Prefill (prompt processing)", fontsize=11, weight="bold",
            color=C_GREEN, ha="left", va="center", zorder=6)
    ax.text(0.7, 7.62, "T prompt tokens processed as one ubatch", fontsize=8.2,
            color=C_GREY, ha="left", va="center", zorder=6)
    for i in range(8):
        box(ax, 0.8 + i * 0.72, 6.55, 0.6, 0.55, f"t{i}", fc="white", fs=7.5)
    ax.text(4.1, 6.15, "token rows 0 .. T-1", fontsize=7.8, color=C_GREY, ha="left", va="top")

    box(ax, 1.0, 4.5, 5.8, 1.15, "L transformer layers\nmatmul over T rows per layer", fc=C_TEAL, fs=8.4)
    arrow(ax, (3.9, 6.5), (3.9, 5.65))
    box(ax, 1.0, 3.25, 2.6, 0.9, "Weights read\nonce per chunk / layer", fc="white", fs=7.8)
    box(ax, 3.9, 3.25, 2.9, 0.9, "KV cache\nappend T positions", fc="white", fs=7.8)
    ax.text(3.9, 2.55, "Large T × weight matmuls dominate;\nmore parallel work per weight read.",
            fontsize=8.4, color=C_GREY, ha="center", va="center", linespacing=1.4)
    arrow(ax, (3.9, 4.5), (2.3, 4.15))
    arrow(ax, (3.9, 4.5), (5.35, 4.15))

    # decode panel
    box(ax, 7.9, 2.0, 6.7, 6.3, "", fc="#FCF7F4", ec=C_ORANGE, lw=1.2)
    ax.text(8.2, 7.95, "Decode (autoregressive)", fontsize=11, weight="bold",
            color=C_ORANGE, ha="left", va="center", zorder=6)
    ax.text(8.2, 7.62, "one new token per sequence per step", fontsize=8.2,
            color=C_GREY, ha="left", va="center", zorder=6)
    for i in range(4):
        box(ax, 8.35 + i * 1.45, 6.55, 1.15, 0.55, f"seq {i}\n1 token", fc="white", fs=7.2)
    ax.text(11.55, 6.15, "batch of concurrent sequences", fontsize=7.8, color=C_GREY,
            ha="left", va="top")

    box(ax, 8.5, 4.5, 5.5, 1.15, "L transformer layers\nmatmul over 1 row per sequence", fc=C_ORANGE_L, fs=8.4)
    arrow(ax, (11.2, 6.5), (11.2, 5.65))
    box(ax, 8.5, 3.25, 2.5, 0.9, "Weights streamed\nevery step", fc="white", fs=7.8)
    box(ax, 11.2, 3.25, 2.8, 0.9, "KV cache\nread history + append 1", fc="white", fs=7.8)
    ax.text(11.2, 2.55, "Few FLOPs per weight byte;\nmemory-bandwidth and KV access dominate.",
            fontsize=8.4, color=C_GREY, ha="center", va="center", linespacing=1.4)
    arrow(ax, (11.2, 4.5), (9.75, 4.15))
    arrow(ax, (11.2, 4.5), (12.6, 4.15))

    ax.text(7.75, 0.65, "Mechanism illustration only — not a hardware performance measurement.\n"
                        "Actual bottleneck depends on model, quantization, backend, batch size and memory system.",
            fontsize=8.3, color=C_RED, ha="center", va="center", linespacing=1.4, weight="bold")
    save(fig, "Mech02_prefill_decode")


# ---------------------------------------------------------------------------
# Mech03: original and P5 candidate thread-pool selection
# ---------------------------------------------------------------------------
def mech03():
    fig, ax = canvas(15, 9.6)

    box(ax, 4.9, 8.65, 5.2, 0.62, "llama_context::process_ubatch()\nllama-context.cpp:1822", fc="#F2F2F2", fs=8.2)
    ax.text(7.5, 8.35, "select decode vs batch thread pool for the ubatch", fontsize=7.8,
            color=C_GREY, ha="center", va="center")

    # original
    box(ax, 0.6, 6.55, 6.7, 1.6, "", fc="#FDF2F2", ec=C_RED, lw=1.2)
    ax.text(0.85, 7.9, "Original upstream (9a278b02)", fontsize=9.5, weight="bold",
            color=C_RED, ha="left", va="center", zorder=6)
    ax.text(0.85, 7.45, "graph_compute(res->get_gf(),\n"
                        "              ubatch.n_tokens > 1);", fontsize=9.5, family="monospace",
            ha="left", va="center", zorder=6)
    ax.text(0.85, 6.8, "n_tokens counts ubatch rows, not sequences.", fontsize=7.8,
            color=C_GREY, ha="left", va="center", zorder=6)

    # P5 candidate
    box(ax, 7.7, 6.55, 6.7, 1.6, "", fc="#F7F4FC", ec=C_PURPLE, lw=1.2)
    ax.text(7.95, 7.9, "P5 candidate (8326f61)", fontsize=9.5, weight="bold",
            color=C_PURPLE, ha="left", va="center", zorder=6)
    ax.text(7.95, 7.45, "graph_compute(res->get_gf(),\n"
                        "              ubatch.n_tokens > ubatch.n_seqs_unq);",
            fontsize=9.5, family="monospace", ha="left", va="center", zorder=6)
    ax.text(7.95, 6.8, "P5 line 1884; original line 1883.", fontsize=7.8,
            color=C_GREY, ha="left", va="center", zorder=6)

    arrow(ax, (6.4, 8.65), (3.95, 8.15))
    arrow(ax, (8.6, 8.65), (11.0, 8.15))

    # example box
    box(ax, 1.2, 4.75, 12.6, 1.45, "", fc="#FFF8E1", ec="#B8860B", lw=1.2)
    ax.text(1.45, 5.95, "Example: 4 independent sequences, each decoding 1 token",
            fontsize=9.5, weight="bold", color="#8A6500", ha="left", va="center", zorder=6)
    ax.text(1.45, 5.55, "rows = 4   (seq 0, seq 1, seq 2, seq 3)        n_tokens = 4        n_seqs_unq = 4",
            fontsize=8.8, family="monospace", ha="left", va="center", zorder=6)
    ax.text(1.45, 5.05, "Original:  4 > 1  → true  → batch pool  ✗ misclassifies pure decode\n"
                        "P5:        4 > 4  → false → decode pool ✓",
            fontsize=8.6, ha="left", va="center", zorder=6, linespacing=1.45)

    # graph_compute selector
    box(ax, 4.3, 3.1, 6.4, 1.15, "graph_compute(ggml_cgraph * gf, bool batched)\n"
                                 "llama-context.cpp:3145", fc=C_LIGHT, fs=8.6)
    # route around the example panel so the evidence box stays readable
    ax.plot([1.0, 1.0, 5.2], [6.55, 4.45, 4.45], color=C_GREY, lw=1.3, zorder=3)
    arrow(ax, (5.2, 4.45), (5.2, 4.25))
    ax.plot([14.1, 14.1, 9.8], [6.55, 4.45, 4.45], color=C_GREY, lw=1.3, zorder=3)
    arrow(ax, (9.8, 4.45), (9.8, 4.25))

    box(ax, 1.2, 1.05, 5.4, 1.35,
        "batched = true\nn_threads_batch + threadpool_batch\nllama-context.cpp:3146-3147",
        fc=C_ORANGE_L, ec=C_ORANGE, fs=8.3)
    box(ax, 8.4, 1.05, 5.4, 1.35,
        "batched = false\nn_threads + threadpool (decode)\nllama-context.cpp:3146-3147",
        fc=C_TEAL, ec=C_GREEN, fs=8.3)
    arrow(ax, (6.9, 3.1), (3.9, 2.4))
    arrow(ax, (8.1, 3.1), (11.1, 2.4))

    ax.text(7.5, 0.35, "n_tokens > 1 is a prefill test only when a ubatch has a single sequence. "
                       "Multi-sequence decode has n_tokens > 1 but one token per sequence.",
            fontsize=8.5, color=C_RED, ha="center", va="center", weight="bold")
    note(ax, 0.5, 0.0,
         "Sources: llama.cpp worktree at 8326f614d (P5 candidate) and 9a278b02b (upstream parent); "
         "src/llama-context.cpp.", fs=7.0)
    save(fig, "Mech03_threadpool_selection")


# ---------------------------------------------------------------------------
# Mech04: P6 final predicate and three native-test examples
# ---------------------------------------------------------------------------
def mech04():
    fig, ax = canvas(15.6, 9.8)
    ax.set_ylim(2.45, 9.8)

    # code block
    box(ax, 0.5, 8.25, 14.6, 1.55, "", fc="#F5F7FA", ec=C_BLUE, lw=1.2)
    ax.text(0.75, 9.5, "P6 final predicate — src/llama-batch.h:38-39", fontsize=9.5,
            weight="bold", color=C_BLUE, ha="left", va="center", zorder=6)
    ax.text(0.75, 8.95, "bool needs_batch_threads() const {\n"
                        "    return n_seq_tokens_total > n_seqs_unq;\n"
                        "}", fontsize=10, family="monospace", ha="left", va="center", zorder=6)
    ax.text(8.4, 9.15, "n_seq_tokens_total = Σ_i n_seq_id[i]\n"
                       "accumulated in llama-batch.cpp:1062\n"
                       "(also initialized for reserve/synthetic ubatches)",
            fontsize=8.2, ha="left", va="center", zorder=6)

    # table header
    cols = [
        ("Native test example", 0.45, 4.3),
        ("Rows → sequence ids", 4.75, 2.55),
        ("n_tokens", 7.30, 0.95),
        ("n_seqs_unq", 8.25, 1.05),
        ("n_seq_tokens_total", 9.30, 1.65),
        ("P5 candidate\nn_tokens > n_seqs_unq", 10.95, 2.0),
        ("P6 final\nΣ n_seq_id > n_seqs_unq", 12.95, 2.0),
        ("Pool", 14.95, 0.55),
    ]
    y0 = 7.45
    hh = 0.7
    box(ax, 0.45, y0, 15.05, hh, "", fc=C_BLUE, ec=C_BLUE, lw=0)
    for title, x, w in cols:
        ax.text(x + w / 2, y0 + hh / 2, title, fontsize=7.6, color="white",
                ha="center", va="center", weight="bold", zorder=7, linespacing=1.3)

    rows = [
        ("1  single sequence, multi-token\n(test: multi-token prefill)",
         "[{0}, {0}, {0}]", "3", "1", "3", "3 > 1  → true", "3 > 1  → true", "batch"),
        ("2  two sequences, one token each\n(test: two-sequence decode)",
         "[{0}, {1}]", "2", "2", "2", "2 > 2  → false", "2 > 2  → false", "decode"),
        ("3  shared row + one more row\n(test: one shared token plus one token)",
         "[{0,1}, {0}]", "2", "2", "3", "2 > 2  → false  ✗", "3 > 2  → true", "batch"),
    ]
    rh = 1.15
    for i, (name, seqs, ntok, nseq, total, p5, p6, pool) in enumerate(rows):
        y = y0 - (i + 1) * rh
        fc = "#FFF1F0" if i == 2 else ("white" if i % 2 == 0 else "#F7F7F7")
        ec = C_RED if i == 2 else "#CCCCCC"
        box(ax, 0.45, y, 15.05, rh, "", fc=fc, ec=ec, lw=1.1 if i == 2 else 0.7)
        vals = [
            (name, 0.6, "left"),
            (seqs, 4.85, "center"),
            (ntok, 7.30, "center"),
            (nseq, 8.25, "center"),
            (total, 9.30, "center"),
            (p5, 10.95, "center"),
            (p6, 12.95, "center"),
            (pool, 14.95, "center"),
        ]
        for text, x, ha in vals:
            color = C_RED if (i == 2 and text in (p5, pool)) else "black"
            weight = "bold" if i == 2 and text == p5 else "normal"
            ax.text(x, y + rh / 2, text, fontsize=7.9, ha=ha, va="center",
                    color=color, weight=weight, zorder=7, linespacing=1.35)

    ax.text(0.55, 3.35,
            "Example 3 is the P5 false negative: sequence 0 appears in both rows, so it has two tokens, "
            "but n_tokens == n_seqs_unq == 2.\n"
            "The P5 candidate selects the decode pool although the ubatch is a multi-token prefill for sequence 0. "
            "P6 counts sequence-token pairs instead.",
            fontsize=8.7, color=C_RED, ha="left", va="center", linespacing=1.5)
    note(ax, 0.5, 2.65,
         "Examples 1–3 are constructed by the native tests at llama-p6-pr/tests/test-batch-alloc.cpp:751-757, "
         "761-767 and 823-833.\n"
         "Data structure constraints are respected: each row has 1 or 2 associated sequence ids; "
         "n_tokens is the number of rows; n_seq_tokens_total is the sum of n_seq_id per row.",
         fs=7.4)
    save(fig, "Mech04_p6_predicate")


# ---------------------------------------------------------------------------
# Mech05: P6 production call path
# ---------------------------------------------------------------------------
def mech05():
    fig, ax = canvas(14.5, 10.0)

    steps = [
        ("(1) llama_context::decode()\nllama-context.cpp:2152",
         "receives llama_batch; builds llama_batch_allocr", C_LIGHT, C_BLUE),
        ("(2) memory->init_batch(*balloc, n_ubatch, embd_all)\nllama-context.cpp:2281",
         "llama_kv_cache::init_batch() llama-kv-cache.cpp:738", C_LIGHT, C_BLUE),
        ("(3) balloc.split_simple() / split_equal() / split_seq()\nllama-kv-cache.cpp:747",
         "splits the batch into llama_ubatch objects", C_LIGHT, C_BLUE),
        ("(4) llama_batch_allocr::ubatch_add()\nllama-batch.cpp:981",
         "copies rows and accumulates n_seq_tokens_total += udata->n_seq_id[i]\n"
         "llama-batch.cpp:1062; also ubatch_reserve() sets total = n_tokens", C_YELLOW, "#8A6500"),
        ("(5) mctx->get_ubatch()\nllama-context.cpp:2372",
         "returns the next constructed ubatch", C_LIGHT, C_BLUE),
        ("(6) llama_context::process_ubatch()\nllama-context.cpp:1822",
         "calls graph_compute(res->get_gf(), ubatch.needs_batch_threads())\n"
         "llama-context.cpp:1878", C_TEAL, C_GREEN),
        ("(7) llama_context::graph_compute(gf, batched)\nllama-context.cpp:3145",
         "n_threads = batched ? n_threads_batch : n_threads\n"
         "tp = batched ? threadpool_batch : threadpool   (lines 3146-3147)", C_ORANGE_L, C_ORANGE),
        ("(8) ggml_backend_scheduler\nllama-context.cpp:3169",
         "ggml_backend_sched_graph_compute_async(sched, gf)\n→ CPU/CUDA compute graph", C_LIGHT, C_BLUE),
    ]
    ys = [9.0 - i * 1.07 for i in range(len(steps))]
    for i, (head, body, fc, ec) in enumerate(steps):
        box(ax, 0.8, ys[i], 13.0, 0.9, "", fc=fc, ec=ec, lw=1.1)
        ax.text(1.0, ys[i] + 0.63, head, fontsize=8.4, family="monospace",
                ha="left", va="center", zorder=7, weight="bold")
        ax.text(1.0, ys[i] + 0.25, body, fontsize=7.8, ha="left", va="center",
                zorder=7, color=C_GREY, linespacing=1.3)
        if i < len(steps) - 1:
            arrow(ax, (7.3, ys[i]), (7.3, ys[i + 1] + 0.9))

    box(ax, 0.8, 0.35, 13.0, 0.7, "", fc="#FFF8E1", ec="#B8860B", lw=1.1)
    ax.text(1.0, 0.70, "Key: the predicate is evaluated on the constructed ubatch, after row → sequence association is counted.\n"
                       "It selects a thread pool; it does not change the graph topology or the measured workload.",
            fontsize=8.2, ha="left", va="center", zorder=7, linespacing=1.4)
    save(fig, "Mech05_p6_call_path")


# ---------------------------------------------------------------------------
# Mech06: research and experiment flow P1-P7
# ---------------------------------------------------------------------------
def mech06():
    fig, ax = canvas(17, 11.15)

    ax.text(0.6, 10.7, "P1 → P7 research and experiment flow", fontsize=14,
            weight="bold", color=C_BLUE, ha="left", va="center")

    phases = [
        ("P1", "Environment and deployment",
         "CPU/CUDA builds, GGUF models,\nllama-bench smoke runs",
         "Build, deploy, basic inference,\nversion capture",
         "ENVIRONMENT_VALIDATION;\nnot primary source-optimization evidence", C_LIGHT, C_BLUE),
        ("P2", "Architecture performance baseline",
         "CPU/CUDA, thread counts, P/E cores,\noffload, context depth, bandwidth",
         "llama-bench microbenchmarks,\nroofline / bandwidth probes",
         "ARCHITECTURE_MEASUREMENT;\nCPU/CUDA baselines and limits", C_TEAL, C_GREEN),
        ("P3", "Quantization and KV cache",
         "F16…Q2_K weights, Q8_0/Q4_0 KV,\nPPL protocol, joint configs",
         "Throughput, size, memory,\nPPL, Pareto analysis",
         "CONFIGURATION_COMPARISON;\nperformance–quality trade-offs", C_VIOLET, C_PURPLE),
        ("P4", "Parallel-execution problem discovery",
         "multi-request server workload,\noriginal thread-pool selection",
         "E7 exploratory A/B,\nsource call-path inspection",
         "EXPLORATORY; problem discovery only;\n+27.9% not final benefit", C_ORANGE_L, C_ORANGE),
        ("P5", "Formal paired experiment",
         "65 paired units, 130 windows,\n320 requests, 12 main conditions",
         "Original vs candidate patch,\nbootstrap median CI, direction count",
         "FORMAL_PAIRED_EXPERIMENT;\nCPU l512 np4 ratio 1.0417 [1.0118, 1.0741]", C_TEAL, C_GREEN),
        ("P6", "Semantic fix and independent reproduction",
         "rebase on upstream base,\nnative test-batch-alloc",
         "needs_batch_threads(), 42 assertions,\nPM1–PM3 reproduction",
         "INDEPENDENT_REPRODUCTION;\nPM1 neutral; PM2/PM3 single pair; not upstream", C_YELLOW, "#8A6500"),
        ("P7", "Audit, reconciliation and delivery",
         "P1–P6 reports, raw data,\nfigures, source commits",
         "errata, offline recompute,\nfigures, claims, traceability",
         "P7 deliverables;\nreports / figures / claims / index", C_LIGHT, C_BLUE),
    ]

    y_start = 9.35
    row_h = 1.22
    for i, (pid, title, inp, method, out, fc, ec) in enumerate(phases):
        y = y_start - i * row_h
        box(ax, 0.6, y, 15.8, 1.04, "", fc=fc, ec=ec, lw=1.0)
        ax.text(0.82, y + 0.52, pid, fontsize=13, weight="bold", color=ec,
                ha="left", va="center", zorder=7)
        ax.text(1.65, y + 0.78, title, fontsize=9.2, weight="bold",
                ha="left", va="center", zorder=7)
        ax.text(1.65, y + 0.38, inp, fontsize=7.2, color=C_GREY,
                ha="left", va="center", zorder=7, linespacing=1.25)
        ax.text(6.55, y + 0.38, method, fontsize=7.2, color=C_GREY,
                ha="left", va="center", zorder=7, linespacing=1.25)
        ax.text(11.5, y + 0.38, out, fontsize=7.2,
                color=ec if pid in ("P4", "P6") else C_GREY,
                ha="left", va="center", zorder=7, linespacing=1.25,
                weight="bold" if pid in ("P4", "P5", "P6") else "normal")
        if i < len(phases) - 1:
            arrow(ax, (1.2, y), (1.2, y - 0.18))

    note(ax, 0.6, 1.05,
         "Evidence relationships: P4 (EXPLORATORY) motivates the P5 formal paired experiment. "
         "P5 motivates the P6 semantic fix and independent reproduction.\n"
         "P6 does not confirm the P5 4.2% CPU np4 gain (PM1 neutral), PM2/PM3 are single pairs, "
         "and the P6 patch is not merged upstream. P5 and P6 statistics are never pooled.",
         fs=8.0, color=C_RED)
    note(ax, 0.6, 0.35,
         "The flow is methodological, not a timeline. Each phase keeps its own evidence type; "
         "negative and neutral results remain part of the record.",
         fs=7.4, color=C_GREY)
    save(fig, "Mech06_research_flow")


def main():
    mech01()
    mech02()
    mech03()
    mech04()
    mech05()
    mech06()


if __name__ == "__main__":
    main()
