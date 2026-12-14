import importlib.util
import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts" / "p3"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))


def _load_p3_analyze():
    name = "qwen3_p3_analyze_results"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / "analyze_results.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


analysis = _load_p3_analyze()


def perf(condition, avg_ts, raw_file, workload="tg128_d0", backend="cpu"):
    return {"status": "ok", "condition_id": condition, "raw_file": raw_file,
            "avg_ts": avg_ts, "stddev_ts": 1.0, "model_id": "m",
            "quantization": "Q4_K_M", "backend": backend,
            "workload": workload, "experiment": "D1", "pass_index": 0,
            "type_k": "f16", "type_v": "f16"}


class StatisticsTests(unittest.TestCase):
    def test_median_and_dispersion(self):
        stats = analysis.pass_statistics([10.0, 12.0, 14.0])
        self.assertEqual(stats["passes"], 3)
        self.assertEqual(stats["median"], 12.0)
        self.assertAlmostEqual(stats["mean"], 12.0)
        self.assertAlmostEqual(stats["relative_range"], 4.0 / 12.0)

    def test_single_pass_has_no_sd(self):
        stats = analysis.pass_statistics([10.0])
        self.assertIsNone(stats["sd"])
        self.assertIsNone(stats["cv"])

    def test_empty_is_null(self):
        stats = analysis.pass_statistics([])
        self.assertEqual(stats["passes"], 0)
        self.assertIsNone(stats["median"])

    def test_number_parsing(self):
        self.assertEqual(analysis.number("1.5"), 1.5)
        self.assertIsNone(analysis.number(""))
        self.assertIsNone(analysis.number("null"))
        self.assertIsNone(analysis.number(None))


class AggregationTests(unittest.TestCase):
    def test_dedupe_by_raw_file(self):
        rows = [
            perf("c1", 10.0, "r1"),
            perf("c1", 10.0, "r1"),
            perf("c1", 11.0, "r2"),
        ]
        self.assertEqual(len(analysis.dedupe(rows)), 2)

    def test_failures_excluded_from_summary(self):
        rows = [perf("c1", 10.0, "r1"), perf("c1", 12.0, "r2"),
                dict(perf("c1", 99.0, "r3"), status="failed")]
        summary = analysis.summary_rows(
            rows, ("model_id", "quantization", "backend", "workload"))
        self.assertEqual(len(summary), 1)
        self.assertEqual(summary[0]["median"], 11.0)
        self.assertEqual(summary[0]["processes"], 2)

    def test_missing_throughput_not_zero_filled(self):
        rows = [dict(perf("c1", None, "r1"))]
        summary = analysis.summary_rows(
            rows, ("model_id", "quantization", "backend", "workload"))
        self.assertEqual(summary, [])


class ParetoTests(unittest.TestCase):
    def test_dominated_row_removed(self):
        rows = [
            {"analysis_scope": "s", "decode_ts": 10.0, "prefill_ts": 10.0,
             "storage_bytes": 100, "kv_bytes": None, "ppl": 5.0},
            {"analysis_scope": "s", "decode_ts": 12.0, "prefill_ts": 11.0,
             "storage_bytes": 90, "kv_bytes": None, "ppl": 4.9},
        ]
        front = analysis.pareto_front(rows)
        self.assertFalse(front[0]["pareto_optimal"])
        self.assertTrue(front[1]["pareto_optimal"])

    def test_tradeoff_rows_both_kept(self):
        rows = [
            {"analysis_scope": "s", "decode_ts": 20.0, "prefill_ts": 10.0,
             "storage_bytes": 90, "kv_bytes": None, "ppl": 5.0},
            {"analysis_scope": "s", "decode_ts": 10.0, "prefill_ts": 20.0,
             "storage_bytes": 100, "kv_bytes": None, "ppl": 5.1},
        ]
        self.assertTrue(all(r["pareto_optimal"]
                            for r in analysis.pareto_front(rows)))

    def test_scopes_do_not_dominate_each_other(self):
        rows = [
            {"analysis_scope": "a", "decode_ts": 1.0, "prefill_ts": 1.0,
             "storage_bytes": 100, "kv_bytes": None, "ppl": 5.0},
            {"analysis_scope": "b", "decode_ts": 9.0, "prefill_ts": 9.0,
             "storage_bytes": 100, "kv_bytes": None, "ppl": 5.0},
        ]
        self.assertTrue(all(r["pareto_optimal"]
                            for r in analysis.pareto_front(rows)))


if __name__ == "__main__":
    unittest.main()
