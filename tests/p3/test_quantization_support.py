import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "p3"))

import inspect_quantization_support as support  # noqa: E402

HELP = """\
allowed quantization types:
   2  or  Q4_0    :  3.56G, +0.2166 ppl @ LLaMA-v1-7B
   3  or  Q4_1    :  3.90G, +0.1585 ppl @ LLaMA-v1-7B
   COPY          :  only copy tensors
"""


class ParseTests(unittest.TestCase):
    def test_quantization_types(self):
        types = support.parse_quantization_types(HELP)
        self.assertEqual(types["Q4_0"]["ordinal"], 2)
        self.assertIn("3.56G", types["Q4_0"]["description"])
        self.assertIsNone(types["COPY"]["ordinal"])

    def test_allowed_values(self):
        text = "--cache-type-k TYPE\n    allowed values: f32, f16, q8_0, q4_0\n"
        self.assertEqual(support.parse_allowed_values(text, "--cache-type-k"),
                         ["f32", "f16", "q8_0", "q4_0"])

    def test_allowed_values_missing(self):
        self.assertEqual(support.parse_allowed_values("no flags", "-ctk"), [])

    def test_has_option(self):
        self.assertTrue(support.has_option("--flash-attn, -fa", "-fa"))
        self.assertFalse(support.has_option("--threads", "-fa"))

    def test_kv_cache_source_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            context = Path(tmp) / "ctx.cpp"
            kv = Path(tmp) / "kv.cpp"
            context.write_text(
                "error: quantized V cache requires flash_attn to be enabled\n",
                encoding="utf-8")
            kv.write_text("auto buffer = ggml_new_tensor_3d(ctx, type_k);\n"
                          "auto buffer = ggml_new_tensor_3d(ctx, type_v);\n"
                          "LLAMA_LOG_INFO(\"KV buffer size = ...\");\n",
                          encoding="utf-8")
            result = support.inspect_kv_cache_support(context, kv, ["f16", "q8_0"])
        self.assertTrue(result["quantized_v_requires_flash_attn"])
        self.assertTrue(any(e["line"] == 1 for e in result["source_evidence"]))
        self.assertEqual(len(result["allocation_evidence"]), 3)


if __name__ == "__main__":
    unittest.main()
