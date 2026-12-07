import json
import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts" / "p2"
sys.path.insert(0, str(SCRIPTS))

import inspect_model as im  # noqa: E402


class FakeField:
    def __init__(self, value):
        self.value = value

    def contents(self):
        return self.value


class FakeReader:
    def __init__(self, fields):
        self.fields = fields


class LayerIndexTests(unittest.TestCase):
    def test_block_tensor(self):
        self.assertEqual(im.layer_index("blk.17.attn_q.weight"), 17)

    def test_non_block_tensor(self):
        self.assertIsNone(im.layer_index("token_embd.weight"))
        self.assertIsNone(im.layer_index("output.weight"))

    def test_malformed_block(self):
        self.assertIsNone(im.layer_index("blk.x.weight"))


class ContentsTests(unittest.TestCase):
    def test_scalar_unwrapped(self):
        reader = FakeReader({"k": FakeField([28])})
        self.assertEqual(im._contents(reader, "k"), 28)

    def test_vector_kept(self):
        reader = FakeReader({"k": FakeField([1, 2, 3])})
        self.assertEqual(im._contents(reader, "k"), [1, 2, 3])

    def test_missing_metadata_returns_none(self):
        self.assertIsNone(im._contents(FakeReader({}), "missing"))


class ParameterStatisticsTests(unittest.TestCase):
    def tensors(self):
        return [
            {"tensor_name": "token_embd.weight", "parameter_count": 100,
             "storage_bytes": 50},
            {"tensor_name": "blk.0.attn_q.weight", "parameter_count": 20,
             "storage_bytes": 10},
            {"tensor_name": "output.weight", "parameter_count": 100,
             "storage_bytes": 60},
        ]

    def test_tied_stored_minus_output(self):
        stats = im.parameter_statistics(self.tensors(), True)
        self.assertEqual(stats["stored_tensor_elements"], 220)
        self.assertEqual(stats["logical_parameter_count"], 120)
        self.assertIn("does not imply", stats["logical_parameter_count_basis"])

    def test_untied_keeps_stored(self):
        stats = im.parameter_statistics(self.tensors(), False)
        self.assertEqual(stats["logical_parameter_count"], 220)

    def test_unknown_tie_stays_null(self):
        stats = im.parameter_statistics(self.tensors(), None)
        self.assertIsNone(stats["logical_parameter_count"])

    def test_missing_output_tied_keeps_stored(self):
        tensors = [t for t in self.tensors()
                   if t["tensor_name"] != "output.weight"]
        stats = im.parameter_statistics(tensors, True)
        self.assertEqual(stats["logical_parameter_count"], 120)

    def test_missing_output_untied_adds_embedding(self):
        tensors = [t for t in self.tensors()
                   if t["tensor_name"] != "output.weight"]
        stats = im.parameter_statistics(tensors, False)
        self.assertEqual(stats["logical_parameter_count"], 220)

    def test_nominal_scale(self):
        self.assertEqual(im.nominal_parameter_scale("qwen3-1.7b"), "1.7B")
        self.assertEqual(im.nominal_parameter_scale("qwen3-0.6b"), "0.6B")
        self.assertIsNone(im.nominal_parameter_scale("qwen3"))

    def test_same_shape_does_not_prove_weight_sharing(self):
        # token_embd and output have identical element counts, but without the
        # source tie flag the logical count must remain unknown.
        stats = im.parameter_statistics(self.tensors(), None)
        self.assertEqual(stats["embedding_tensor_elements"],
                         stats["output_tensor_elements"])
        self.assertIsNone(stats["logical_parameter_count"])

    def test_storage_bytes_independent_of_logical_parameters(self):
        stats = im.parameter_statistics(self.tensors(), True)
        self.assertEqual(stats["logical_parameter_count"], 120)
        self.assertEqual(
            sum(t["storage_bytes"] for t in self.tensors()), 120)


class RealModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(__file__).resolve().parents[2]
        cls.config = json.loads((cls.root / "configs/p1/models.json").read_text(
            encoding="utf-8"))
        cls.model = next(m for m in cls.config["models"]
                         if m["model_id"] == "qwen3-1.7b")
        cls.path = cls.root.parent / cls.model["local_dir"] / cls.model["filename"]
        if not cls.path.exists():
            raise unittest.SkipTest("Qwen3-1.7B GGUF not present")
        cls.metadata, cls.tensors = im.inspect_model(cls.model)

    def test_magic_and_architecture(self):
        self.assertEqual(self.metadata["gguf_magic"], "47475546")
        self.assertEqual(self.metadata["architecture"], "qwen3")

    def test_metadata_fields(self):
        self.assertEqual(self.metadata["block_count"], 28)
        self.assertEqual(self.metadata["attention_head_count"], 16)
        self.assertEqual(self.metadata["attention_head_count_kv"], 8)
        self.assertEqual(self.metadata["key_head_dimension"], 128)
        self.assertEqual(self.metadata["value_head_dimension"], 128)

    def test_parameter_count_sums_tensors(self):
        total = sum(t["parameter_count"] for t in self.tensors)
        self.assertEqual(total, self.metadata["parameter_count"])
        self.assertEqual(total, self.metadata["stored_tensor_elements"])
        self.assertGreater(total, 1_000_000_000)

    def test_tied_original_model_parameter_count(self):
        self.assertIs(self.metadata["tie_word_embeddings"], True)
        self.assertEqual(self.metadata["embedding_tensor_elements"],
                         self.metadata["output_tensor_elements"])
        self.assertEqual(
            self.metadata["logical_parameter_count"],
            self.metadata["stored_tensor_elements"]
            - self.metadata["output_tensor_elements"])
        self.assertLess(self.metadata["logical_parameter_count"],
                        self.metadata["stored_tensor_elements"])
        self.assertIn("does not imply", self.metadata[
            "logical_parameter_count_basis"])

    def test_embedding_and_output_statistics(self):
        self.assertGreater(self.metadata["embedding_tensor_elements"], 0)
        self.assertGreater(self.metadata["embedding_tensor_bytes"], 0)
        self.assertGreater(self.metadata["output_tensor_bytes"], 0)
        self.assertTrue(self.metadata["has_output_weight"])
        self.assertEqual(self.metadata["nominal_parameter_scale"], "1.7B")
        self.assertTrue(self.metadata["source_config_path"].endswith(
            "_config.json"))
        self.assertIsNone(self.metadata["source_config_reason"])

    def test_storage_bytes_differ_from_file_size(self):
        self.assertNotEqual(self.metadata["tensor_storage_bytes"],
                            self.metadata["file_size_bytes"])
        self.assertLess(self.metadata["tensor_storage_bytes"],
                        self.metadata["file_size_bytes"])

    def test_quantization_is_mixed(self):
        counts = self.metadata["tensor_type_counts"]
        self.assertGreater(len(counts), 1)
        self.assertNotEqual(list(counts), ["Q4_K"])
        self.assertIn("Q6_K", counts)

    def test_output_weight_present(self):
        self.assertTrue(self.metadata["has_output_weight"])

    def test_layer_indexes_cover_blocks(self):
        layers = {t["layer_index"] for t in self.tensors if t["layer_index"] is not None}
        self.assertEqual(layers, set(range(28)))


if __name__ == "__main__":
    unittest.main()
