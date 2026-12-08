import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "p3"))

import quantization_model as qm  # noqa: E402

METADATA = {
    "block_count": 28,
    "attention_head_count_kv": 8,
    "key_head_dimension": 128,
    "value_head_dimension": 128,
}


class StorageTests(unittest.TestCase):
    def test_block_layouts(self):
        self.assertEqual(qm.type_bytes_per_element("q8_0"), 34 / 32)
        self.assertEqual(qm.type_bytes_per_element("q4_0"), 18 / 32)
        self.assertEqual(qm.type_bytes_per_element("f16"), 2.0)
        self.assertEqual(qm.type_block_layout("q4_1")["bytes"], 20)

    def test_unknown_type_rejected(self):
        with self.assertRaises(ValueError):
            qm.type_bytes_per_element("q9_9")

    def test_effective_bpw_uses_storage_not_nominal(self):
        self.assertAlmostEqual(qm.effective_storage_bpw(34, 32), 8.5)
        self.assertAlmostEqual(qm.effective_storage_bpw(18, 32), 4.5)

    def test_file_bpw(self):
        self.assertAlmostEqual(
            qm.effective_file_bits_per_logical_parameter(1_000_000, 500_000),
            16.0)

    def test_compression_and_reduction(self):
        self.assertAlmostEqual(qm.compression_ratio(1000, 250), 4.0)
        self.assertAlmostEqual(qm.storage_reduction(1000, 250), 0.75)

    def test_positive_guards(self):
        with self.assertRaises(ValueError):
            qm.compression_ratio(0, 10)
        with self.assertRaises(ValueError):
            qm.effective_storage_bpw(10, 0)


class KVTests(unittest.TestCase):
    def test_bytes_per_token_f16(self):
        self.assertEqual(qm.kv_bytes_per_token(METADATA, "f16", "f16"),
                         28 * 8 * (128 * 2 + 128 * 2))

    def test_bytes_per_token_mixed(self):
        expected = 28 * 8 * (128 * (34 / 32) + 128 * (18 / 32))
        self.assertEqual(qm.kv_bytes_per_token(METADATA, "q8_0", "q4_0"),
                         int(expected))

    def test_capacity(self):
        result = qm.estimate_kv_capacity(METADATA, 4096, "f16", "f16", 0)
        self.assertEqual(result["cells"], 4096)
        self.assertEqual(result["bytes_per_token"], 28 * 8 * 512)
        self.assertEqual(result["total_bytes"], 28 * 8 * 512 * 4096)

    def test_capacity_padding(self):
        plain = qm.estimate_kv_capacity(METADATA, 100, "f16", "f16")
        padded = qm.estimate_kv_capacity(METADATA, 100, "f16", "f16", 28)
        self.assertEqual(padded["cells"], 128)
        self.assertGreater(padded["total_bytes"], plain["total_bytes"])

    def test_invalid_context(self):
        with self.assertRaises(ValueError):
            qm.estimate_kv_capacity(METADATA, 0, "f16", "f16")

    def test_compare_actual(self):
        result = qm.compare_kv_capacity(1000, 1100)
        self.assertAlmostEqual(result["relative_error"], 0.1)
        self.assertEqual(result["difference_bytes"], 100)
        missing = qm.compare_kv_capacity(1000, None)
        self.assertIsNone(missing["actual_bytes"])


if __name__ == "__main__":
    unittest.main()
