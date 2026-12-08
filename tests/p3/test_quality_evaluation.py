import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "p3"))

import run_quality_evaluation as quality  # noqa: E402

CONFIG = {"max_chunks": 32, "threads": 6, "gpu_layers": 99, "flash_attn": "on"}


class CommandTests(unittest.TestCase):
    def test_pinned_protocol_flags(self):
        command = quality.build_command(
            Path("llama-perplexity.exe"), Path("m.gguf"), Path("c.txt"),
            CONFIG, 4096, {"type_k": "q8_0", "type_v": "q4_0"})
        joined = " ".join(command)
        for fragment in ("--chunks 32", "-c 4096", "-t 6", "-b 2048",
                         "-ub 512", "-ngl 99", "-ctk q8_0", "-ctv q4_0",
                         "-fa on", "-s 42"):
            self.assertIn(fragment, joined)

    def test_regex_extracts_logged_protocol(self):
        text = ("llama_perf_context_print: calculating perplexity over 31 "
                "chunks, n_ctx=4096, batch 2048\n"
                "llama_context: flash_attn            = enabled\n"
                "llama_kv_cache: size =  476.00 MiB (4096 cells, 28 layers, "
                "1/1 seqs), K (q8_0): 238.00 MiB, V (q8_0): 238.00 MiB\n"
                "Final estimate: PPL = 7.1234 +/- 0.0456\n")
        self.assertIsNotNone(quality.PPL_RE.search(text))
        match = quality.CTX_RE.search(text)
        self.assertEqual((int(match.group(1)), int(match.group(2))), (31, 4096))
        kv = quality.KV_SIZE_RE.search(text)
        self.assertEqual((kv.group(4), kv.group(6)), ("q8_0", "q8_0"))
        self.assertEqual(quality.FLASH_RE.search(text).group(1), "enabled")

    def test_scored_tokens_uses_half_context_window(self):
        self.assertEqual(quality.scored_tokens(32, 512), 32 * 255)
        self.assertEqual(quality.scored_tokens(32, 4096), 32 * 2047)


class RelativeMetricTests(unittest.TestCase):
    def test_f1_relative_to_f16(self):
        rows = [
            {"status": "ok", "experiment": "F1", "model_id": "m",
             "quantization": "F16", "ppl": 5.0},
            {"status": "ok", "experiment": "F1", "model_id": "m",
             "quantization": "Q4_K_M", "ppl": 5.5},
        ]
        quality.add_relative_metrics(rows)
        self.assertEqual(rows[0]["reference_ppl"], 5.0)
        self.assertAlmostEqual(rows[1]["delta_nll"], math.log(5.5 / 5.0))
        self.assertAlmostEqual(rows[1]["ppl_relative_change"], 0.1)

    def test_f2_relative_to_f16_kv_per_context(self):
        rows = [
            {"status": "ok", "experiment": "F2", "context_length": 2048,
             "type_k": "f16", "type_v": "f16", "ppl": 6.0},
            {"status": "ok", "experiment": "F2", "context_length": 2048,
             "type_k": "q8_0", "type_v": "q8_0", "ppl": 6.3},
            {"status": "ok", "experiment": "F2", "context_length": 4096,
             "type_k": "f16", "type_v": "f16", "ppl": 7.0},
        ]
        quality.add_relative_metrics(rows)
        self.assertAlmostEqual(rows[1]["ppl_relative_change"], 0.05)
        self.assertEqual(rows[2]["reference_ppl"], 7.0)
        self.assertEqual(rows[2]["delta_nll"], 0.0)

    def test_reference_never_crosses_models(self):
        rows = [
            {"status": "ok", "experiment": "F1", "model_id": "small",
             "quantization": "F16", "ppl": 9.0},
            {"status": "ok", "experiment": "F1", "model_id": "large",
             "quantization": "F16", "ppl": 5.0},
            {"status": "ok", "experiment": "F1", "model_id": "large",
             "quantization": "Q4_K_M", "ppl": 5.2},
        ]
        quality.add_relative_metrics(rows)
        self.assertEqual(rows[0]["reference_ppl"], 9.0)
        self.assertEqual(rows[1]["reference_ppl"], 5.0)
        self.assertAlmostEqual(rows[2]["ppl_relative_change"], 0.04)
        self.assertEqual(rows[0]["ppl_relative_change"], 0.0)

    def test_failed_rows_untouched(self):
        rows = [{"status": "failed", "experiment": "F1", "model_id": "m",
                 "quantization": "Q4_K_M", "ppl": None,
                 "reference_ppl": None}]
        quality.add_relative_metrics(rows)
        self.assertIsNone(rows[0]["reference_ppl"])


class ConditionTests(unittest.TestCase):
    def test_condition_counts(self):
        variants = {"models": [
            {"model_id": "qwen3-1.7b",
             "target_quantizations": ["F16", "Q8_0", "Q6_K", "Q5_K_M",
                                      "Q4_K_M", "Q3_K_M", "Q2_K"]},
            {"model_id": "qwen3-0.6b",
             "target_quantizations": ["F16", "Q8_0", "Q4_K_M", "Q3_K_M"]},
        ]}
        config = {
            "reference_kv": {"type_k": "f16", "type_v": "f16"},
            "context_length": 512, "long_context_lengths": [2048, 4096],
            "flash_attn": "on",
            "_experiment_config": {
                "_only": {"F1", "F2"},
                "kv_variants": [
                    {"id": "f16", "type_k": "f16", "type_v": "f16"},
                    {"id": "q8_0", "type_k": "q8_0", "type_v": "q8_0"},
                    {"id": "q4_0", "type_k": "q4_0", "type_v": "q4_0"},
                    {"id": "mixed", "type_k": "q8_0", "type_v": "q4_0"},
                ],
            },
        }
        result = quality.conditions(config, variants)
        self.assertEqual(len([r for r in result if r["experiment"] == "F1"]), 11)
        self.assertEqual(len([r for r in result if r["experiment"] == "F2"]), 8)
        self.assertTrue(all(r["type_k"] == "f16" for r in result
                            if r["experiment"] == "F1"))


if __name__ == "__main__":
    unittest.main()
