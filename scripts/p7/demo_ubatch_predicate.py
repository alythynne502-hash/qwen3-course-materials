"""Constructed ubatch-level predicate demo for the P7 defense.

These examples are constructed from the native test semantics; they are not
end-to-end server traces. Run from the course-materials repository.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
P6_REPO = ROOT.parent / "llama-p6-pr"


def counts(rows: list[list[int]]) -> tuple[int, int, int]:
    n_tokens = len(rows)
    unique = {seq for row in rows for seq in row}
    total = sum(len(row) for row in rows)
    return n_tokens, len(unique), total


def predicates(rows: list[list[int]]) -> dict[str, bool]:
    n_tokens, n_seqs_unq, n_seq_tokens_total = counts(rows)
    return {
        "original: n_tokens > 1": n_tokens > 1,
        "p5: n_tokens > n_seqs_unq": n_tokens > n_seqs_unq,
        "p6: n_seq_tokens_total > n_seqs_unq": n_seq_tokens_total > n_seqs_unq,
    }


def pool(flag: bool) -> str:
    return "batch" if flag else "decode"


CASES = [
    ("single sequence, multi-token", [[0], [0], [0]], True, True, True),
    ("two sequences, one token each", [[0], [1]], True, False, False),
    ("shared row {0,1} plus {0}", [[0, 1], [0]], True, False, True),
    ("four sequences, one token each", [[0], [1], [2], [3]], True, False, False),
    ("single sequence, single token", [[0]], False, False, False),
]


def main() -> None:
    print("P7 ubatch predicate demo")
    print("WARNING: constructed ubatch-level examples; NOT an end-to-end server trace.")
    print()

    if P6_REPO.exists():
        header = (P6_REPO / "src" / "llama-batch.h").read_text(encoding="utf-8", errors="replace")
        source_ok = "n_seq_tokens_total > n_seqs_unq" in header
        print(f"P6 source check: {P6_REPO / 'src' / 'llama-batch.h'}")
        print(f"predicate present in source: {source_ok}")
    else:
        source_ok = None
        print(f"P6 source check skipped: {P6_REPO} not found")
    print()

    header = f"{'case':38} {'n_tok':>5} {'n_unq':>5} {'n_total':>7}  {'orig':>5} {'p5':>5} {'p6':>5}  {'p6 pool':>8}"
    print(header)
    print("-" * len(header))
    failures = 0
    for name, rows, e_orig, e_p5, e_p6 in CASES:
        n_tokens, n_unq, n_total = counts(rows)
        got = predicates(rows)
        g_orig = got["original: n_tokens > 1"]
        g_p5 = got["p5: n_tokens > n_seqs_unq"]
        g_p6 = got["p6: n_seq_tokens_total > n_seqs_unq"]
        ok = (g_orig, g_p5, g_p6) == (e_orig, e_p5, e_p6)
        failures += 0 if ok else 1
        print(f"{name:38} {n_tokens:>5} {n_unq:>5} {n_total:>7}  "
              f"{str(g_orig):>5} {str(g_p5):>5} {str(g_p6):>5}  {pool(g_p6):>8}"
              + ("" if ok else "  <-- UNEXPECTED"))
        print(f"  rows={rows}")

    print()
    print(f"cases: {len(CASES)}  failures: {failures}")
    if source_ok is False:
        print("source predicate check: FAIL")
    print("predicate demo:", "PASS" if failures == 0 else "FAIL")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
