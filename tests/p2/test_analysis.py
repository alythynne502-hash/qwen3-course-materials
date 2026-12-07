import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts" / "p2"
sys.path.insert(0, str(SCRIPTS))

import analyze_results as ar  # noqa: E402


def ref(model, backend, ngl, test_type, ts, **overrides):
    row = {
        "model_id": model, "backend": backend, "requested_n_gpu_layers": ngl,
        "test_type": test_type, "n_threads": 6, "n_prompt": 512, "n_gen": 0,
        "n_depth": 0, "no_op_offload": 1, "avg_ts": ts, "stddev_ts": 1.0,
    }
    row.update(overrides)
    return row


def fake_data(**overrides):
    base = dict(reference=[], repeatability=[], cpu=[], affinity=[], offload=[],
                evidence=[], prefill=[], depth=[], generation=[], aux=[], kv=[],
                cpu_mb=[], gpu_mb=[], pcie=[], resource=[], overhead=[],
                hardware={"cpu": {}, "gpu": {}}, models={}, inventory={})
    base.update(overrides)
    return SimpleNamespace(**base)


class ValidationTests(unittest.TestCase):
    def test_comparable(self):
        a = ref("qwen3-1.7b", "cpu", 0, "pp", 100)
        b = ref("qwen3-1.7b", "cuda", 0, "pp", 90)
        ar.validate_pair(a, b)  # must not raise

    def test_model_mismatch_rejected(self):
        a = ref("qwen3-1.7b", "cpu", 0, "pp", 100)
        b = ref("qwen3-0.6b", "cuda", 0, "pp", 90)
        with self.assertRaises(ValueError):
            ar.validate_pair(a, b)

    def test_pp_tg_mismatch_rejected(self):
        a = ref("qwen3-1.7b", "cpu", 0, "pp", 100)
        b = ref("qwen3-1.7b", "cuda", 0, "tg", 90, n_prompt=0, n_gen=128)
        with self.assertRaises(ValueError):
            ar.validate_pair(a, b)

    def test_depth_mismatch_rejected(self):
        a = ref("qwen3-1.7b", "cpu", 0, "tg", 100, n_prompt=0, n_gen=128,
                n_depth=128)
        b = ref("qwen3-1.7b", "cuda", 99, "tg", 100, n_prompt=0, n_gen=128,
                n_depth=4096)
        with self.assertRaises(ValueError):
            ar.validate_pair(a, b)

    def test_nopo_mismatch_rejected(self):
        a = ref("qwen3-1.7b", "cpu", 0, "pp", 100)
        b = ref("qwen3-1.7b", "cuda", 0, "pp", 90, no_op_offload=0)
        with self.assertRaises(ValueError):
            ar.validate_pair(a, b)


class NumericHelpersTests(unittest.TestCase):
    def test_num_missing_is_none_not_zero(self):
        self.assertIsNone(ar.num(""))
        self.assertIsNone(ar.num(None))
        self.assertIsNone(ar.num("bad"))
        self.assertEqual(ar.num("0"), 0.0)

    def test_ratio_guards(self):
        self.assertIsNone(ar.ratio(1, None))
        self.assertIsNone(ar.ratio(1, 0))
        self.assertEqual(ar.ratio(4, 2), 2)

    def test_median_ignores_none(self):
        self.assertEqual(ar.median([None, 2.0, 4.0]), 3.0)
        self.assertIsNone(ar.median([None]))


class ReferenceSpeedupTests(unittest.TestCase):
    def data(self):
        rows = [
            ref("qwen3-1.7b", "cpu", 0, "pp", 100),
            ref("qwen3-1.7b", "cuda", 0, "pp", 50),
            ref("qwen3-1.7b", "cuda", 99, "pp", 500),
            ref("qwen3-1.7b", "cpu", 0, "tg", 20, n_prompt=0, n_gen=128),
            ref("qwen3-1.7b", "cuda", 0, "tg", 40, n_prompt=0, n_gen=128),
            ref("qwen3-1.7b", "cuda", 99, "tg", 80, n_prompt=0, n_gen=128),
        ]
        return fake_data(reference=rows)

    def test_speedups(self):
        comparison = []
        ar.calculate_reference_speedup(self.data(), comparison)
        values = {r["condition_id"]: r["value"] for r in comparison}
        self.assertEqual(values["cuda_ngl0_vs_cpu_17b_pp"], 0.5)
        self.assertEqual(values["cuda_ngl99_vs_ngl0_17b_pp"], 10.0)
        self.assertEqual(values["cuda_ngl0_vs_cpu_17b_tg"], 2.0)
        self.assertEqual(values["cuda_ngl99_vs_ngl0_17b_tg"], 2.0)

    def test_mismatched_conditions_raise(self):
        rows = [
            ref("qwen3-1.7b", "cpu", 0, "pp", 100, no_op_offload=1),
            ref("qwen3-1.7b", "cuda", 0, "pp", 50, no_op_offload=0),
        ]
        with self.assertRaises(ValueError):
            ar.calculate_reference_speedup(fake_data(reference=rows), [])


class CpuScalingTests(unittest.TestCase):
    def test_error_rows_are_skipped(self):
        cpu = [
            {"model_id": "qwen3-1.7b", "condition_id": "t1", "test_type": "pp",
             "threads": "1", "avg_ts": "10", "speedup_vs_t1": "1",
             "parallel_efficiency": "1"},
            {"model_id": "qwen3-1.7b", "condition_id": "bad",
             "test_type": "error", "threads": "4", "avg_ts": "",
             "error": "boom"},
        ]
        comparison = []
        ar.analyze_cpu_scaling(fake_data(cpu=cpu), comparison)
        self.assertEqual(len(comparison), 1)
        self.assertEqual(comparison[0]["condition_id"], "t1")

    def test_missing_metric_not_zero(self):
        comparison = []
        ar.analyze_cpu_scaling(fake_data(cpu=[
            {"model_id": "qwen3-1.7b", "condition_id": "t1", "test_type": "pp",
             "threads": "1", "avg_ts": "", "speedup_vs_t1": "",
             "parallel_efficiency": ""}]), comparison)
        self.assertIsNone(comparison[0]["value"])


class TheoryMeasurementTests(unittest.TestCase):
    def test_fields_are_separate(self):
        metadata = {
            "embedding_length": 2048, "attention_head_count": 16,
            "attention_head_count_kv": 8, "key_head_dimension": 128,
            "value_head_dimension": 128, "feed_forward_length": 6144,
            "block_count": 28, "vocabulary_size": 151936,
        }
        data = fake_data(models={"qwen3-1.7b": metadata, "qwen3-0.6b": metadata},
                         inventory={"qwen3-1.7b": [], "qwen3-0.6b": []})
        theory = ar.compare_theory_and_measurement(data)
        self.assertEqual(theory, [])

    def test_bandwidth_helper_keeps_null(self):
        self.assertIsNone(ar.measured_bandwidth_gbps({"cpu": {}}, "cpu"))
        self.assertEqual(ar.measured_bandwidth_gbps(
            {"cpu": {"measured_memory_bandwidth_bytes_s": 50_000_000_000}}, "cpu"), 50.0)


if __name__ == "__main__":
    unittest.main()
