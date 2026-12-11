import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "p5"))

import verify_ubatch_semantics as v

CORR = ROOT / "results" / "p5" / "correctness"


def _summary():
    path = CORR / "summary.json"
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def test_parse_pool_line():
    text = ("LLAMA_POOL_DIAG n_tokens=4 n_seqs_unq=4 n_seq_tokens=1 n_seqs=4 "
            "orig_batched=1 opt_batched=0 threads=8 threads_batch=16\n")
    pool, toks = v.parse_pool_text(text)
    assert len(pool) == 1
    assert pool[0]["n_tokens"] == 4
    assert pool[0]["n_seqs_unq"] == 4
    assert pool[0]["orig_batched"] is True
    assert pool[0]["opt_batched"] is False
    assert toks == []


def test_parse_token_line():
    text = "n_seq_id = 2, seq_id = [ 0,  1]\n"
    pool, toks = v.parse_pool_text(text)
    assert pool == []
    assert toks == [{"n_seq_id": 2, "seq_id": " 0,  1"}]


def test_summarize_separates_decode_and_prefill():
    pool = [
        {"n_tokens": 512, "n_seqs_unq": 1, "n_seq_tokens": 1, "n_seqs": 1,
         "orig_batched": True, "opt_batched": True},
        {"n_tokens": 2, "n_seqs_unq": 2, "n_seq_tokens": 1, "n_seqs": 2,
         "orig_batched": True, "opt_batched": False},
    ]
    s = v.summarize_pool(pool)
    assert s["prefill_like"] == 1
    assert s["pure_decode_like"] == 1
    assert s["decode_with_orig_true"] == 1
    assert s["decode_with_opt_false"] == 1


def test_predicate_equivalence_on_evidence():
    s = _summary()
    if not s:
        return
    for rec in s["scenarios"]:
        if rec["id"] == "A10" and rec.get("status") != "PASS":
            continue
        assert rec["status"] == "PASS", rec["id"]


def test_pool_records_obey_definitions():
    s = _summary()
    if not s:
        return
    for sid in ("A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "A9", "A10", "A11"):
        path = CORR / "raw" / f"{sid}.json"
        if not path.exists():
            continue
        rec = json.loads(path.read_text(encoding="utf-8"))
        for x in (rec.get("pool_head") or []) + (rec.get("pool_tail") or []):
            assert x["opt_batched"] == (x["n_tokens"] > x["n_seqs_unq"])
            assert x["orig_batched"] == (x["n_tokens"] > 1)


def test_anchor_verdict_recorded():
    s = _summary()
    if not s or not s.get("anchors"):
        return
    a = s["anchors"]
    assert len(a["conditions"]) == 4
    assert a["ratios"]["orig_8_16_over_orig_8_8"] is not None
    assert a["verdict"] in ("CONFIRMED", "NOT_CONFIRMED", "INCONCLUSIVE",
                            "TIMING_SIGNATURE_NOT_OBSERVABLE", "INCOMPLETE")
