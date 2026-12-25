"""P5 paired statistics helpers.

The experimental unit is a paired measurement window.  Ratios are formed
within a pair first, then summarized across pairs; never pool tokens across
windows.
"""
from __future__ import annotations

import math
import random


# scripts/p5 is on sys.path when runners execute, so this module shadows the
# stdlib name.  Provide the three stdlib functions other P5 scripts use.
def median(xs):
    s = sorted(xs)
    n = len(s)
    if n == 0:
        raise ValueError("no data")
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


def mean(xs):
    xs = list(xs)
    if not xs:
        raise ValueError("no data")
    return sum(xs) / len(xs)


def stdev(xs):
    xs = list(xs)
    n = len(xs)
    if n < 2:
        return 0.0 if n else None
    m = sum(xs) / n
    return math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1))

try:
    from scipy import stats as _st
except Exception:  # pragma: no cover
    _st = None


def summarize(xs):
    xs = [x for x in xs if x is not None and not (isinstance(x, float) and math.isnan(x))]
    if not xs:
        return {"n": 0}
    s = sorted(xs)
    n = len(s)
    mean = sum(s) / n
    var = sum((x - mean) ** 2 for x in s) / (n - 1) if n > 1 else 0.0

    def q(p):
        if n == 1:
            return s[0]
        h = (n - 1) * p
        lo = int(math.floor(h))
        hi = min(lo + 1, n - 1)
        return s[lo] + (s[hi] - s[lo]) * (h - lo)

    return {
        "n": n, "mean": mean, "median": q(0.5),
        "sd": math.sqrt(var), "cv": math.sqrt(var) / mean if mean else None,
        "min": s[0], "max": s[-1],
        "q1": q(0.25), "q3": q(0.75), "iqr": q(0.75) - q(0.25),
    }


def bootstrap_median_ci(xs, n_boot=10000, alpha=0.05, seed=20261210, *, archived_upper_middle=False):
    xs = [x for x in xs if x is not None]
    if len(xs) < 3:
        return None
    rng = random.Random(seed)
    meds = []
    n = len(xs)
    for _ in range(n_boot):
        sample = [xs[rng.randrange(n)] for _ in range(n)]
        sample.sort()
        if archived_upper_middle:
            # Reproduce the published historical CSV without altering its method.
            meds.append(sample[n // 2])
        else:
            meds.append((sample[(n - 1) // 2] + sample[n // 2]) / 2)
    meds.sort()
    lo = meds[int((alpha / 2) * n_boot)]
    hi = meds[int((1 - alpha / 2) * n_boot) - 1]
    return [lo, hi]


def paired_ratio(orig, opt):
    """Speed-up of OPT over ORIG, one value per pair (orig != 0)."""
    return (orig / opt) if orig and opt else None


def improvement_pct(orig, opt):
    r = paired_ratio(orig, opt)
    return (r - 1.0) * 100.0 if r is not None else None


def wilcoxon_p(diffs):
    diffs = [d for d in diffs if d is not None and d != 0]
    if _st is None or len(diffs) < 5:
        return None
    try:
        return float(_st.wilcoxon(diffs, alternative="two-sided").pvalue)
    except Exception:
        return None


def signed_rank_effect(diffs):
    """Matched-pairs rank-biserial correlation (descriptive)."""
    diffs = [d for d in diffs if d is not None and d != 0]
    n = len(diffs)
    if n == 0:
        return None
    order = sorted(range(n), key=lambda i: abs(diffs[i]))
    ranks = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and abs(diffs[j + 1]) == abs(diffs[i]):
            j += 1
        avg = (i + j) / 2 + 1
        for k in range(i, j + 1):
            ranks[k] = avg
        i = j + 1
    pos = sum(ranks[i] for i in range(n) if diffs[i] > 0)
    neg = sum(ranks[i] for i in range(n) if diffs[i] < 0)
    total = pos + neg
    return (pos - neg) / total if total else None


def pair_values(pairs):
    """pairs: list of dicts with orig/opt values -> list of ratios."""
    ratios = []
    for p in pairs:
        r = paired_ratio(p.get("orig"), p.get("opt"))
        if r is not None:
            ratios.append(r)
    return ratios


def paired_block(pairs):
    ratios = pair_values(pairs)
    diffs = [r - 1.0 for r in ratios]
    return {
        "n_pairs": len(ratios),
        "ratio": summarize(ratios),
        "ratio_ci95": bootstrap_median_ci(ratios),
        "improvement_pct_mean": (sum(ratios) / len(ratios) - 1) * 100 if ratios else None,
        "improvement_pct_median": (summarize(ratios).get("median", 0) - 1) * 100 if ratios else None,
        "pairs_positive": sum(1 for r in ratios if r > 1),
        "pairs_negative": sum(1 for r in ratios if r < 1),
        "pairs_equal": sum(1 for r in ratios if r == 1),
        "wilcoxon_p": wilcoxon_p(diffs),
        "rank_biserial": signed_rank_effect(diffs),
    }
