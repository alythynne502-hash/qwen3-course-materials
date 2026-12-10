import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
P4 = ROOT / "results" / "p4"


def test_core_configs_present():
    rounds = json.loads((P4 / "e5/processed/summary.json").read_text(encoding="utf-8"))
    for backend in ("cpu", "cuda"):
        for np_ in (1, 2, 4):
            for length in (512, 4096):
                cid = f"core_{backend}_c{np_}_l{length}"
                assert cid in rounds, cid
                assert rounds[cid]["failed"] == 0, cid


def test_requests_used_requested_tokens():
    for f in (P4 / "e5/raw").glob("*_run*.json"):
        d = json.loads(f.read_text(encoding="utf-8"))
        cfg = d["config"]
        assert len(d["requests"]) == cfg["np"], f.name
        for r in d["requests"]:
            assert r["ok"], f"{f.name}: {r.get('error')}"
            assert r["n_prompt_tokens"] == cfg["length"], f.name
            assert r["n_predicted"] == cfg["n_predict"], f.name


def test_c1_matrix():
    rounds = json.loads((P4 / "e5/processed/summary.json").read_text(encoding="utf-8"))
    ids = {k for k in rounds if k.startswith("C1_")}
    assert len(ids) == 4, ids
    for cid in ids:
        assert rounds[cid]["failed"] == 0


def test_batch_variants():
    rounds = json.loads((P4 / "e5/processed/summary.json").read_text(encoding="utf-8"))
    for backend in ("cpu", "cuda"):
        for b, ub in ((2048, 1024), (512, 128)):
            assert f"batch_{backend}_b{b}_ub{ub}_c4_l512" in rounds
