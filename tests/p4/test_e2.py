import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
P4 = ROOT / "results" / "p4"


def read_csv(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def test_thread_scaling_suites():
    rows = read_csv(P4 / "e2/processed/thread_scaling.csv")
    assert rows, "thread_scaling.csv empty"
    a1 = [r for r in rows if r["suite"] == "A1"]
    q8 = [r for r in rows if r["suite"] == "Q8-A1"]
    assert sorted(int(r["threads"]) for r in a1) == [1, 2, 4, 6, 8, 12, 16]
    assert sorted(int(r["threads"]) for r in q8) == [1, 2, 4, 6, 8, 12, 16]


def test_all_conditions_reached_requested_lengths():
    rows = read_csv(P4 / "e2/processed/resource_metrics.csv")
    assert len(rows) == 27
    raw = {}
    for f in (P4 / "e2/raw").glob("*_run*.json"):
        d = json.loads(f.read_text(encoding="utf-8"))
        if not d.get("ok"):
            raise AssertionError(f"failed E2 request retained: {f.name}: {d.get('error')}")
        assert d["n_prompt_tokens"] == d["prompt_tokens_requested"], f.name
        assert d["n_predicted"] == d["n_predict_requested"], f.name
        assert d["pp_tps"] > 0 and d["tg_tps"] > 0, f.name
        raw[d["condition_id"]] = raw.get(d["condition_id"], 0) + 1
    assert len(raw) == 27
    assert all(v >= 5 for v in raw.values())


def test_affinity_conditions_cover_core_classes():
    rows = read_csv(P4 / "e2/processed/affinity_results.csv")
    ids = {r["condition_id"] for r in rows}
    for cid in ("A2_P12", "A2_E4", "A2_PE16", "A2_default", "A2_P6"):
        assert cid in ids


def test_pp_tg_combos():
    rows = read_csv(P4 / "e2/processed/pp_tg_comparison.csv")
    combos = {(int(r["prefill_threads"]), int(r["decode_threads"])) for r in rows}
    assert combos == {(6, 6), (8, 8), (16, 8), (16, 6), (8, 6)}


def test_context_depth_rows():
    rows = read_csv(P4 / "e2/processed/context_length.csv")
    assert sorted(int(r["depth"]) for r in rows) == [512, 2048, 4096]
