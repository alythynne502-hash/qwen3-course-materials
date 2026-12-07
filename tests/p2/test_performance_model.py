import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts" / "p2"
sys.path.insert(0, str(SCRIPTS))

import performance_model as pm  # noqa: E402


PARAMS = {
    "d": 4, "h": 2, "h_kv": 1, "d_k": 2, "d_v": 2,
    "f": 8, "layers": 2, "vocab": 10,
}


class ProjectionTests(unittest.TestCase):
    def test_projection_flops(self):
        result = pm.estimate_projection_flops(4, 2, 1, 2, 2)
        self.assertEqual(result, {"q": 32, "k": 16, "v": 16, "o": 32, "total": 96})

    def test_gqa_uses_kv_heads(self):
        mha = pm.estimate_projection_flops(4, 2, 2, 2, 2)
        gqa = pm.estimate_projection_flops(4, 2, 1, 2, 2)
        self.assertEqual(mha["k"], 32)
        self.assertEqual(gqa["k"], 16)
        self.assertLess(gqa["total"], mha["total"])

    def test_ffn_flops(self):
        self.assertEqual(pm.estimate_ffn_flops(4, 8), 192)


class AttentionTests(unittest.TestCase):
    def test_causal_prefill(self):
        # 2 heads * (2 + 2) * 3 * 4 = 96
        self.assertEqual(pm.estimate_attention_flops_prefill(2, 2, 2, 3), 96.0)

    def test_single_token_prefill_matches_decode(self):
        prefill_one = pm.estimate_attention_flops_prefill(2, 2, 2, 1)
        decode_one = pm.estimate_attention_flops_decode(2, 2, 2, 1)
        self.assertEqual(prefill_one, decode_one)

    def test_decode_linear_in_context(self):
        self.assertEqual(pm.estimate_attention_flops_decode(2, 2, 2, 5), 80.0)
        self.assertEqual(pm.estimate_attention_flops_decode(2, 2, 2, 10), 160.0)

    def test_output_flops(self):
        self.assertEqual(pm.estimate_output_flops(4, 10), 80)


class FullPassTests(unittest.TestCase):
    def test_prefill_total(self):
        result = pm.estimate_prefill_flops(PARAMS, 2)
        self.assertEqual(result["projection"], 2 * 96 * 2)
        self.assertEqual(result["ffn"], 2 * 192 * 2)
        self.assertEqual(result["attention"], 48 * 2)
        self.assertEqual(result["output"], 80)
        self.assertEqual(result["total"], 1328)

    def test_decode_total(self):
        result = pm.estimate_decode_flops(PARAMS, 3)
        self.assertEqual(result["attention"], 48 * 2)
        self.assertEqual(result["total"], 752)

    def test_decode_sequence_sums_steps(self):
        total = pm.estimate_decode_sequence_flops(PARAMS, 10, 2)
        manual = (pm.estimate_decode_flops(PARAMS, 11)["total"] +
                  pm.estimate_decode_flops(PARAMS, 12)["total"])
        self.assertEqual(total, manual)


class KvCacheTests(unittest.TestCase):
    def test_kv_bytes(self):
        rows = pm.estimate_kv_cache_bytes(PARAMS, 3)
        # 2 layers * 3 tokens * 1 kv head * (2 + 2) elements * 2 B = 48
        self.assertEqual(rows, 48)

    def test_kv_bytes_custom_type(self):
        rows = pm.estimate_kv_cache_bytes(PARAMS, 3, 1.0, 1.0)
        self.assertEqual(rows, 24)


class ArithmeticIntensityTests(unittest.TestCase):
    def test_ai(self):
        self.assertEqual(pm.estimate_arithmetic_intensity(100, 10), 10.0)

    def test_zero_bytes(self):
        self.assertIsNone(pm.estimate_arithmetic_intensity(100, 0))

    def test_roofline_compute_bound(self):
        result = pm.estimate_roofline_bound(100, 10, 50, 5)
        self.assertAlmostEqual(result["compute_time_s"], 2.0)
        self.assertAlmostEqual(result["memory_time_s"], 2.0)
        self.assertAlmostEqual(result["lower_bound_s"], 2.0)
        self.assertAlmostEqual(result["upper_throughput"], 0.5)

    def test_roofline_bandwidth_bound(self):
        result = pm.estimate_roofline_bound(100, 10, 1000, 5)
        self.assertAlmostEqual(result["memory_time_s"], 2.0)
        self.assertAlmostEqual(result["compute_time_s"], 0.1)
        self.assertAlmostEqual(result["lower_bound_s"], 2.0)

    def test_missing_peaks_stay_parameterized(self):
        result = pm.estimate_roofline_bound(100, 10, None, None)
        self.assertIsNone(result["lower_bound_s"])
        self.assertIsNone(result["upper_throughput"])

    def test_transfer_time(self):
        self.assertAlmostEqual(pm.estimate_transfer_time(1000, 100), 10.0)
        self.assertIsNone(pm.estimate_transfer_time(1000, None))


class WeightInventoryTests(unittest.TestCase):
    def rows(self):
        return [
            {"tensor_name": "token_embd.weight", "layer_index": "", "storage_bytes": "999"},
            {"tensor_name": "blk.0.attn_q.weight", "layer_index": "0", "storage_bytes": "100"},
            {"tensor_name": "blk.1.attn_q.weight", "layer_index": "1", "storage_bytes": "100"},
            {"tensor_name": "output.weight", "layer_index": "", "storage_bytes": "50"},
            {"tensor_name": "output_norm.weight", "layer_index": "", "storage_bytes": "10"},
        ]

    def test_weight_bytes_exclude_token_embd(self):
        self.assertEqual(pm.tensor_weight_bytes(self.rows()), 260)

    def test_layer_weight_bytes(self):
        self.assertEqual(pm.layer_weight_bytes(self.rows()), {0: 100, 1: 100})

    def test_offload_fraction_counts_output_unit(self):
        frac = pm.offload_weight_fraction(self.rows(), 2, 2)
        self.assertEqual(frac["offload_units"], 2)
        self.assertEqual(frac["gpu_start_layer"], 1)
        self.assertEqual(frac["gpu_weight_bytes"], 160)
        self.assertEqual(frac["cpu_weight_bytes"], 100)
        self.assertAlmostEqual(frac["gpu_weight_fraction"], 160 / 260)

    def test_offload_one_unit_is_output_only(self):
        frac = pm.offload_weight_fraction(self.rows(), 1, 2)
        self.assertEqual(frac["gpu_start_layer"], 2)
        self.assertEqual(frac["gpu_weight_bytes"], 60)

    def test_offload_zero(self):
        frac = pm.offload_weight_fraction(self.rows(), 0, 2)
        self.assertEqual(frac["gpu_weight_bytes"], 0)
        self.assertEqual(frac["gpu_weight_fraction"], 0.0)

    def test_offload_all(self):
        frac = pm.offload_weight_fraction(self.rows(), 99, 2)
        self.assertEqual(frac["gpu_weight_bytes"], 260)
        self.assertEqual(frac["gpu_weight_fraction"], 1.0)

    def test_empty_inventory_has_no_fraction(self):
        frac = pm.offload_weight_fraction([], 4, 2)
        self.assertIsNone(frac["gpu_weight_fraction"])


class MetadataTests(unittest.TestCase):
    def test_model_params_mapping(self):
        metadata = {
            "embedding_length": 2048, "attention_head_count": 16,
            "attention_head_count_kv": 8, "key_head_dimension": 128,
            "value_head_dimension": 128, "feed_forward_length": 6144,
            "block_count": 28, "vocabulary_size": 151936,
        }
        params = pm.model_params(metadata)
        self.assertEqual(params["h_kv"], 8)
        self.assertEqual(params["layers"], 28)
        self.assertEqual(params["f"], 6144)


if __name__ == "__main__":
    unittest.main()
