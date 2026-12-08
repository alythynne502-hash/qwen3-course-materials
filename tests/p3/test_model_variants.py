import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "configs" / "p3" / "model_variants.json"


class ModelVariantTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = json.loads(CONFIG.read_text(encoding="utf-8"))
        cls.models = {m["model_id"]: m for m in cls.config["models"]}

    def test_two_models_and_unique_ids(self):
        self.assertEqual(len(self.models), len(self.config["models"]))
        self.assertEqual(set(self.models), {"qwen3-1.7b", "qwen3-0.6b"})

    def test_primary_and_secondary_roles(self):
        self.assertEqual(self.models["qwen3-1.7b"]["role"], "primary")
        self.assertEqual(self.models["qwen3-0.6b"]["role"], "secondary")

    def test_revisions_are_pinned_commit_hashes(self):
        for model in self.config["models"]:
            self.assertRegex(model["source_revision"], r"^[0-9a-f]{40}$")

    def test_targets_include_common_reference(self):
        for model in self.config["models"]:
            self.assertEqual(model["target_quantizations"][0], "F16")
            self.assertIn("Q4_K_M", model["target_quantizations"])
            self.assertEqual(len(model["target_quantizations"]),
                             len(set(model["target_quantizations"])))

    def test_primary_covers_required_range(self):
        targets = set(self.models["qwen3-1.7b"]["target_quantizations"])
        self.assertEqual(targets, {"F16", "Q8_0", "Q6_K", "Q5_K_M",
                                   "Q4_K_M", "Q3_K_M", "Q2_K"})

    def test_secondary_targets(self):
        self.assertEqual(set(self.models["qwen3-0.6b"]["target_quantizations"]),
                         {"F16", "Q8_0", "Q4_K_M", "Q3_K_M"})

    def test_all_variants_share_one_conversion(self):
        self.assertEqual(self.config["conversion"]["outtype"], "f16")
        for model in self.config["models"]:
            self.assertEqual(Path(model["source_gguf"]).parent,
                             Path(model["output_dir"]))
            self.assertTrue(model["source_gguf"].endswith("-F16.gguf"))

    def test_secondary_kv_only_quantizations(self):
        model = self.models["qwen3-1.7b"]
        self.assertEqual(set(model["secondary_quantizations"]), {"Q4_0", "Q8_0"})
        self.assertNotIn("Q4_0", model["target_quantizations"])

    def test_source_paths(self):
        for model in self.config["models"]:
            for key in ("source_dir", "source_gguf", "output_dir"):
                self.assertFalse(Path(model[key]).is_absolute())
            self.assertTrue(re.search(r"Qwen3-[01]\.[67]B", model["source_dir"]))


if __name__ == "__main__":
    unittest.main()
