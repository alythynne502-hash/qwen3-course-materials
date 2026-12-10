import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
P4 = ROOT / "results" / "p4"


def test_scenarios_have_both_sides():
    rows = list(csv.DictReader(open(P4 / "e7/processed/e7_rounds.csv", encoding="utf-8")))
    scen = {}
    for r in rows:
        scen.setdefault(r["scenario_id"], set()).add(r["side"])
        assert int(r["failed_requests"]) == 0, r
    assert scen
    for sid, sides in scen.items():
        assert sides == {"orig", "opt"}, sid


def test_five_interleaved_reps():
    rows = list(csv.DictReader(open(P4 / "e7/processed/e7_rounds.csv", encoding="utf-8")))
    counts = {}
    for r in rows:
        counts.setdefault((r["scenario_id"], r["side"]), set()).add(int(r["rep"]))
    for key, reps in counts.items():
        assert len(reps) >= 5, key


def test_workload_tokens():
    for f in (P4 / "e7/raw").glob("*_run*.json"):
        d = json.loads(f.read_text(encoding="utf-8"))
        sc = d["scenario"]
        for r in d["requests"]:
            assert r["ok"], f.name
            assert r["n_prompt_tokens"] == sc["length"], f.name
            assert r["n_predicted"] == sc["n_predict"], f.name


def test_long_context_and_q8_covered():
    man = json.loads((P4 / "e7/raw/run_manifest.json").read_text(encoding="utf-8"))
    ids = {s["scenario_id"] for s in man["scenarios"]}
    assert any("l4096" in s for s in ids)
    assert any("q8" in s for s in ids)
    assert man.get("failures") == []
