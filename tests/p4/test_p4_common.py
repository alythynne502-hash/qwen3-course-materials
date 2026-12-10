import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "p4"))

import p4_common


def test_make_prompt_exact_length():
    base = list(range(1, 101))
    for length in (1, 7, 64, 512):
        ids = p4_common.make_prompt(base, length, seed=13)
        assert len(ids) == length
        assert set(ids) <= set(base)


def test_make_prompt_seed_rotates():
    base = list(range(1, 11))
    a = p4_common.make_prompt(base, 20, seed=0)
    b = p4_common.make_prompt(base, 20, seed=3)
    assert a != b
    assert sorted(set(a)) == sorted(set(b))


def test_make_prompt_empty_raises():
    try:
        p4_common.make_prompt([], 4)
    except ValueError:
        pass
    else:
        raise AssertionError("expected ValueError")


def test_result_row_maps_server_timings():
    obj = {
        "tokens_predicted": 8,
        "tokens_evaluated": 16,
        "timings": {
            "prompt_n": 16,
            "predicted_n": 8,
            "prompt_ms": 40.0,
            "prompt_per_token_ms": 2.5,
            "prompt_per_second": 400.0,
            "predicted_ms": 80.0,
            "predicted_per_token_ms": 10.0,
            "predicted_per_second": 100.0,
        },
        "content": "x" * 8,
    }
    row = p4_common.result_row("c", 0, 200, obj, 130.0)
    assert row["ok"] is True
    assert row["pp_tps"] == 400.0
    assert row["tg_tps"] == 100.0
    assert row["prompt_ms"] == 40.0
    assert row["tpot_ms"] == 10.0
    assert row["n_prompt_tokens"] == 16
    assert row["n_predicted"] == 8
    assert "content" not in row["response"]


def test_result_row_rejects_error():
    row = p4_common.result_row("c", 1, 500, {"error": "boom"}, 5.0)
    assert row["ok"] is False
    assert row["error"] == "boom"


def test_result_row_ok_requires_tokens_predicted():
    row = p4_common.result_row("c", 2, 200, {"timings": {}}, 5.0)
    assert row["ok"] is False
