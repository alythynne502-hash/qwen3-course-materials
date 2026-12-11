"""Comparison helpers for token sequences, text and top-k logprob surfaces."""
from __future__ import annotations

import math


def first_divergence(a, b):
    n = min(len(a), len(b))
    for i in range(n):
        if a[i] != b[i]:
            return i
    return None if len(a) == len(b) else n


def compare_sequences(seq_a, seq_b, text_a="", text_b=""):
    div = first_divergence(seq_a, seq_b)
    return {
        "len_a": len(seq_a), "len_b": len(seq_b),
        "equal_tokens": seq_a == seq_b,
        "first_divergence": div,
        "text_equal": text_a == text_b,
        "text_len_a": len(text_a), "text_len_b": len(text_b),
    }


def is_finite(x):
    try:
        return math.isfinite(float(x))
    except (TypeError, ValueError):
        return False


def topk_compare(pa, pb):
    """Compare one step's probability entries.

    Entry shape: {"id": chosen_id, "logprob": chosen_lp,
    "top_logprobs": [{"id", "logprob"}, ...]}.
    Returns chosen-token and top-k set metrics; missing data yields None.
    """
    if not pa or not pb:
        return None
    ta = pa.get("top_logprobs") or []
    tb = pb.get("top_logprobs") or []
    if isinstance(ta, dict):
        ta = [ta]
    if isinstance(tb, dict):
        tb = [tb]
    ids_a = [int(t.get("id")) for t in ta if t.get("id") is not None]
    ids_b = [int(t.get("id")) for t in tb if t.get("id") is not None]
    chosen_a = pa.get("id", ids_a[0] if ids_a else None)
    chosen_b = pb.get("id", ids_b[0] if ids_b else None)
    lp_a = pa.get("logprob")
    lp_b = pb.get("logprob")
    if not is_finite(lp_a) and ta:
        lp_a = ta[0].get("logprob")
    if not is_finite(lp_b) and tb:
        lp_b = tb[0].get("logprob")
    inter = len(set(ids_a) & set(ids_b))
    union = len(set(ids_a) | set(ids_b))
    nonfinite = sum(1 for t in list(ta) + list(tb)
                    if t.get("logprob") is not None
                    and not is_finite(t.get("logprob")))
    diffs = []
    map_b = {int(t.get("id")): t.get("logprob") for t in tb
             if t.get("id") is not None and is_finite(t.get("logprob"))}
    for t in ta:
        tid = t.get("id")
        if tid is not None and int(tid) in map_b and is_finite(t.get("logprob")):
            diffs.append(abs(float(t.get("logprob")) - float(map_b[int(tid)])))
    return {
        "top1_a": chosen_a,
        "top1_b": chosen_b,
        "top1_equal": (chosen_a is not None and chosen_a == chosen_b),
        "chosen_logprob_diff": (abs(float(lp_a) - float(lp_b))
                                if is_finite(lp_a) and is_finite(lp_b) else None),
        "topk_overlap": inter / union if union else None,
        "common_logprob_max_abs_diff": max(diffs) if diffs else None,
        "common_logprob_mean_abs_diff": (sum(diffs) / len(diffs)) if diffs else None,
        "nan_inf_count": nonfinite,
    }


def aggregate_topk(pairs):
    valid = [p for p in pairs if p]
    diffs = [p["chosen_logprob_diff"] for p in valid
             if p.get("chosen_logprob_diff") is not None]
    common = [p["common_logprob_max_abs_diff"] for p in valid
              if p.get("common_logprob_max_abs_diff") is not None]
    return {
        "steps": len(valid),
        "top1_agreement": (sum(1 for p in valid if p["top1_equal"]) / len(valid)
                           if valid else None),
        "mean_topk_overlap": (sum(p["topk_overlap"] for p in valid
                                  if p.get("topk_overlap") is not None) /
                              max(1, sum(1 for p in valid
                                         if p.get("topk_overlap") is not None))),
        "chosen_logprob_max_abs_diff": max(diffs) if diffs else None,
        "chosen_logprob_mean_abs_diff": (sum(diffs) / len(diffs)) if diffs else None,
        "common_logprob_max_abs_diff": max(common) if common else None,
        "nan_inf_count": sum(p.get("nan_inf_count") or 0 for p in valid),
    }


def anomalies(tokens, text, ngram=8):
    toks = list(tokens or [])
    if not toks:
        return {"empty": True}
    grams = {}
    for i in range(max(0, len(toks) - ngram + 1)):
        g = tuple(toks[i:i + ngram])
        grams[g] = grams.get(g, 0) + 1
    return {
        "empty": not text,
        "length": len(toks),
        "max_repeated_ngram": max(grams.values()) if grams else 0,
        "has_replacement_char": "\ufffd" in (text or ""),
    }
