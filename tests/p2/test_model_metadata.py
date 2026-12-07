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
        self.assertGreater(total, 1_000_000_000)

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
