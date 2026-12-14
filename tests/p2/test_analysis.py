import csv
import importlib.util
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts" / "p2"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))


def _load_p2_analyze():
    name = "qwen3_p2_analyze_results"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / "analyze_results.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


ar = _load_p2_analyze()


def metadata(layers=28):
    return {
        "embedding_length": 2048, "attention_head_count": 16,
        "attention_head_count_kv": 8, "key_head_dimension": 128,
        "value_head_dimension": 128, "feed_forward_length": 6144,
        "block_count": layers, "vocabulary_size": 151936,
    }


def inventory():
    return [
        {"tensor_name": "token_embd.weight", "layer_index": "", "storage_bytes": "50"},
        {"tensor_name": "blk.0.attn_q.weight", "layer_index": "0", "storage_bytes": "100"},
        {"tensor_name": "output.weight", "layer_index": "", "storage_bytes": "100"},
    ]


def ref(model, backend, ngl, test_type, ts, **overrides):
    row = {
        "model_id": model, "backend": backend, "requested_n_gpu_layers": ngl,
        "test_type": test_type, "n_threads": 6, "n_prompt": 512, "n_gen": 0,
        "n_depth": 0, "no_op_offload": 1, "avg_ts": ts, "stddev_ts": 1.0,
    }
    if test_type == "tg":
        row.update({"n_prompt": 0, "n_gen": 128})
    row.update(overrides)
    return row


def fake_data(**overrides):
    base = dict(reference=[], repeatability=[], cpu=[], affinity=[], affinity_rerun=[],
                offload=[], evidence=[], prefill=[], depth=[], generation=[], aux=[],
                kv=[], cpu_mb=[], gpu_mb=[], pcie=[], resource=[], overhead=[],
                hardware={"cpu": {}, "gpu": {}}, models={}, inventory={})
    base.update(overrides)
    return SimpleNamespace(**base)


def theory_data(reference=None, prefill=None, depth=None, aux=None,
                hardware=None, models=None):
    return fake_data(
        reference=reference or [],
        prefill=prefill or [],
        depth=depth or [],
        aux=aux or [],
        hardware=hardware or {"cpu": {}, "gpu": {}},
        models=models or {"qwen3-1.7b": metadata(), "qwen3-0.6b": metadata()},
        inventory={"qwen3-1.7b": inventory(), "qwen3-0.6b": inventory()},
    )


def theory_row(rows, model_id, mode, workload):
    return next(r for r in rows if r["model_id"] == model_id
                and r["mode"] == mode and r["workload_name"] == workload)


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

    def test_thread_count_can_be_intended_variable(self):
        a = ref("qwen3-1.7b", "cpu", 0, "tg", 10, n_threads=6)
        b = ref("qwen3-1.7b", "cpu", 0, "tg", 20, n_threads=8)
        ar.validate_pair(a, b, ignore=("n_threads",))

    def test_offload_count_can_be_intended_variable(self):
        a = ref("qwen3-1.7b", "cuda", 0, "pp", 10)
        b = ref("qwen3-1.7b", "cuda", 99, "pp", 20)
        ar.validate_pair(a, b, ignore=("requested_n_gpu_layers", "n_gpu_layers"))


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
            ref("qwen3-1.7b", "cpu", 0, "tg", 20),
            ref("qwen3-1.7b", "cuda", 0, "tg", 40),
            ref("qwen3-1.7b", "cuda", 99, "tg", 80),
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
        self.assertTrue(all(r["same_batch"] for r in comparison))

    def test_speedup_uses_same_batch(self):
        numerator = ref("qwen3-1.7b", "cuda", 99, "pp", 200,
                        condition_id="ngl99")
        denominator = ref("qwen3-1.7b", "cuda", 0, "pp", 100,
                          condition_id="ngl0")
        row = ar.calculate_speedup(
            fake_data(), numerator, denominator, "test", "ratio", "batch1",
            ignore=("requested_n_gpu_layers",))
        self.assertTrue(row["same_batch"])
        self.assertEqual(row["batch"], "batch1")
        self.assertEqual(row["denominator_condition_id"], "ngl0")
        self.assertEqual(row["value"], 2.0)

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


class WorkloadSelectionTests(unittest.TestCase):
    def base_data(self):
        ref_rows = [
            ref("qwen3-1.7b", "cpu", 0, "pp", 100, condition_id="ref_pp"),
            ref("qwen3-1.7b", "cpu", 0, "tg", 50, condition_id="ref_tg"),
            ref("qwen3-1.7b", "cuda", 99, "pp", 100, condition_id="ref_cuda_pp"),
            ref("qwen3-1.7b", "cuda", 99, "tg", 50, condition_id="ref_cuda_tg"),
        ]
        prefill = [
            {"condition_id": "prefill_512", "model_id": "qwen3-1.7b",
             "backend": "cuda", "n_gpu_layers": "99", "n_prompt": "512",
             "n_gen": "0", "n_depth": "0", "test_type": "pp",
             "avg_ts": "200", "no_op_offload": "1"},
        ]
        depth = [
            {"condition_id": "depth512", "model_id": "qwen3-1.7b",
             "backend": "cpu", "n_gpu_layers": "0", "n_prompt": "0",
             "n_gen": "128", "n_depth": "512", "avg_ts": "40",
             "no_op_offload": "1"},
            {"condition_id": "depth4096", "model_id": "qwen3-1.7b",
             "backend": "cpu", "n_gpu_layers": "0", "n_prompt": "0",
             "n_gen": "128", "n_depth": "4096", "avg_ts": "20",
             "no_op_offload": "1"},
        ]
        return theory_data(reference=ref_rows, prefill=prefill, depth=depth)

    def test_independent_tg_not_matched_to_depth_512(self):
        rows = ar.compare_theory_and_measurement(self.base_data())
        depth0 = theory_row(rows, "qwen3-1.7b", "cpu", "TG128_depth0")
        self.assertEqual(depth0["measured_tokens_per_s"], 50)
        self.assertEqual(depth0["measurement_condition_id"], "ref_tg")
        self.assertNotEqual(depth0["measurement_condition_id"], "depth512")

    def test_decode_depth_512_uses_correct_measurement(self):
        rows = ar.compare_theory_and_measurement(self.base_data())
        row = theory_row(rows, "qwen3-1.7b", "cpu", "TG128_depth512")
        self.assertEqual(row["measured_tokens_per_s"], 40)
        self.assertEqual(row["measurement_condition_id"], "depth512")
        self.assertEqual(row["measurement_status"], "measured")

    def test_decode_depth_4096_uses_correct_measurement(self):
        rows = ar.compare_theory_and_measurement(self.base_data())
        row = theory_row(rows, "qwen3-1.7b", "cpu", "TG128_depth4096")
        self.assertEqual(row["measured_tokens_per_s"], 20)
        self.assertEqual(row["measurement_condition_id"], "depth4096")

    def test_prefill_uses_prompt_length(self):
        rows = ar.compare_theory_and_measurement(self.base_data())
        row = theory_row(rows, "qwen3-1.7b", "cuda_ngl99", "PP512")
        self.assertEqual(row["n_prompt"], 512)
        self.assertEqual(row["n_gen"], 0)
        self.assertEqual(row["measured_tokens_per_s"], 200)
        self.assertEqual(row["measurement_source"],
                         "context/prefill_length_results.csv")

    def test_missing_depth_measurement_remains_null(self):
        data = self.base_data()
        data.depth = [row for row in data.depth
                      if row["condition_id"] != "depth512"]
        rows = ar.compare_theory_and_measurement(data)
        row = theory_row(rows, "qwen3-1.7b", "cpu", "TG128_depth512")
        self.assertEqual(row["measurement_status"], "measurement_unavailable")
        self.assertIsNone(row["measured_tokens_per_s"])
        self.assertIsNone(row["estimated_effective_bandwidth_gbps"])
        self.assertEqual(row["estimated_memory_bytes"] > 0, True)

    def test_variable_generation_length_context_semantics(self):
        definition = ar.decode_workload_definition(512, 32)
        self.assertEqual(definition["initial_context_depth"], 512)
        self.assertEqual(definition["final_context_depth"], 544)
        self.assertAlmostEqual(definition["mean_visible_context"], 528.5)

    def test_measurement_model_id_mismatch_rejected(self):
        row = ref("qwen3-0.6b", "cpu", 0, "pp", 100)
        with self.assertRaises(ValueError):
            ar.validate_measurement_row(row, "qwen3-1.7b", "cpu", "PP512")

    def test_measurement_backend_mismatch_rejected(self):
        row = ref("qwen3-1.7b", "cuda", 0, "pp", 100)
        with self.assertRaises(ValueError):
            ar.validate_measurement_row(row, "qwen3-1.7b", "cpu", "PP512")

    def test_measurement_workload_mismatch_rejected(self):
        row = ref("qwen3-1.7b", "cpu", 0, "tg", 100)
        with self.assertRaises(ValueError):
            ar.validate_measurement_row(row, "qwen3-1.7b", "cpu", "PP512")

    def test_source_row_provenance_preserved(self):
        rows = ar.compare_theory_and_measurement(self.base_data())
        row = theory_row(rows, "qwen3-1.7b", "cpu", "TG128_depth0")
        self.assertEqual(row["measurement_condition_id"], "ref_tg")
        self.assertIn('"condition_id": "ref_tg"', row["measurement_provenance"])
        self.assertIn('"avg_ts": 50', row["measurement_provenance"])


class TheoryMeasurementTests(unittest.TestCase):
    def test_fields_are_separate(self):
        data = theory_data(reference=[ref("qwen3-1.7b", "cpu", 0, "pp", 100)])
        rows = ar.compare_theory_and_measurement(data)
        self.assertEqual(len(rows), 32)
        row = theory_row(rows, "qwen3-1.7b", "cpu", "PP512")
        self.assertEqual(row["workload_type"], "A")
        self.assertEqual(row["estimated_memory_bytes"],
                         row["estimated_gpu_attributed_bytes"] +
                         row["estimated_cpu_attributed_bytes"])
        self.assertEqual(row["microbenchmark_bandwidth_gbps"], None)
        self.assertEqual(row["measurement_status"], "measured")

    def test_bandwidth_helper_keeps_null(self):
        self.assertIsNone(ar.measured_bandwidth_gbps({"cpu": {}}, "cpu"))
        self.assertEqual(ar.measured_bandwidth_gbps(
            {"cpu": {"measured_memory_bandwidth_bytes_s": 50_000_000_000}}, "cpu"), 50.0)

    def test_ratio_above_one_not_compute_bound(self):
        data = theory_data(
            reference=[ref("qwen3-1.7b", "cpu", 0, "tg", 1_000_000)],
            hardware={"cpu": {"measured_memory_bandwidth_bytes_s": 1_000_000}})
        rows = ar.compare_theory_and_measurement(data)
        row = theory_row(rows, "qwen3-1.7b", "cpu", "TG128_depth0")
        self.assertGreater(row["estimated_to_microbenchmark_ratio"], 1)
        self.assertIn("does not prove a compute-bound", row["ratio_note"])
        self.assertNotIn("compute_bound", row)

    def test_partial_offload_not_assigned_all_bytes_to_gpu(self):
        data = theory_data(
            reference=[ref("qwen3-1.7b", "cuda", 8, "tg", 50)])
        rows = ar.compare_theory_and_measurement(data)
        row = theory_row(rows, "qwen3-1.7b", "cuda_ngl8", "TG128_depth0")
        self.assertLess(row["estimated_gpu_attributed_bytes"],
                        row["estimated_memory_bytes"])
        self.assertGreater(row["estimated_cpu_attributed_bytes"], 0)
        self.assertIsNone(row["estimated_to_microbenchmark_ratio"])
        self.assertEqual(row["measurement_status"], "measured")

    def test_roofline_coordinates_use_matching_workload(self):
        data = theory_data(
            reference=[ref("qwen3-1.7b", "cpu", 0, "tg", 50)])
        rows = ar.compare_theory_and_measurement(data)
        row = theory_row(rows, "qwen3-1.7b", "cpu", "TG128_depth0")
        self.assertAlmostEqual(
            row["estimated_arithmetic_intensity"],
            row["estimated_workload_flops"] / row["estimated_memory_bytes"])
        self.assertAlmostEqual(
            row["estimated_compute_throughput_flops_s"],
            row["estimated_workload_flops"] * row["measured_tokens_per_s"] / 128)


class RepeatabilityTests(unittest.TestCase):
    def test_repeatability_summary_preserves_all_batches(self):
        data = fake_data(repeatability=[{
            "condition_id": "ref_17b_cpu", "test_type": "pp",
            "pass1": "100", "repeat1": "120", "repeat2": "", "final": "80",
            "n_passes": "3", "median_ts": "100", "min_ts": "80",
            "max_ts": "120", "range_pct": "40.0",
        }])
        rows, audit = ar.extend_repeatability_summary(data)
        self.assertEqual(rows[0]["pass1"], "100")
        self.assertEqual(rows[0]["repeat1"], "120")
        self.assertEqual(rows[0]["final"], "80")
        self.assertEqual(rows[0]["n_batches"], 3)
        self.assertAlmostEqual(float(rows[0]["mean"]), 100.0)
        self.assertAlmostEqual(float(rows[0]["relative_range"]), 0.4)
        self.assertAlmostEqual(float(rows[0]["max_min_ratio"]), 1.5)
        self.assertEqual(len(audit), 3)

    def test_relative_range_definition(self):
        data = fake_data(repeatability=[{
            "condition_id": "ref_17b_cpu", "test_type": "pp",
            "pass1": "10", "repeat1": "20", "repeat2": "", "final": "",
            "n_passes": "2", "median_ts": "15", "min_ts": "10",
            "max_ts": "20", "range_pct": "66.7",
        }])
        rows, _ = ar.extend_repeatability_summary(data)
        self.assertAlmostEqual(float(rows[0]["relative_range"]), 0.6667)
        self.assertEqual(rows[0]["range_pct_definition"],
                         "(max - min) / median_ts * 100 (original)")

    def test_missing_resource_data_not_inferred(self):
        value = ar._resource_differences("repeat1", "missing_batch")
        self.assertIn("missing_batch: monitor_summary missing", value)


if __name__ == "__main__":
    unittest.main()
