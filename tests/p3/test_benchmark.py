import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "p3"))

import p3_benchmark as bench  # noqa: E402

CONFIG = {
    "threads": 6, "batch_size": 2048, "ubatch_size": 512, "repetitions": 5,
    "flash_attn": "on", "no_op_offload": 1,
    "kv_reference": {"type_k": "f16", "type_v": "f16"},
}


def condition(**overrides):
    base = {
        "id": "d1-17b-Q4_K_M-cpu-pp512", "model_id": "qwen3-1.7b",
        "quantization": "Q4_K_M", "backend": "cpu", "n_gpu_layers": 0,
        "n_prompt": 512, "n_gen": 0, "n_depth": 0, "type_k": "f16",
        "type_v": "f16", "flash_attn": "on", "pass_index": 0,
        "batch_id": "d1-pass0", "experiment": "D1", "workload": "pp512",
    }
    base.update(overrides)
    return base


class CommandTests(unittest.TestCase):
    def test_command_contains_required_flags(self):
        command = bench.build_benchmark_command(
            Path("llama-bench.exe"), Path("m.gguf"), condition(), CONFIG)
        joined = " ".join(command)
        self.assertIn("-p 512", joined)
        self.assertIn("-n 0", joined)
        self.assertIn("-ngl 0", joined)
        self.assertIn("-ctk f16", joined)
        self.assertIn("-ctv f16", joined)
        self.assertIn("-fa on", joined)
        self.assertIn("-nopo 1", joined)
        self.assertIn("--no-host 1", joined)
        self.assertIn("-o json", joined)
        self.assertNotIn("-d 0", joined)

    def test_depth_flag_only_when_positive(self):
        command = bench.build_benchmark_command(
            Path("llama-bench.exe"), Path("m.gguf"),
            condition(n_prompt=0, n_gen=128, n_depth=4096), CONFIG)
        self.assertIn("-d", command)
        self.assertEqual(command[command.index("-d") + 1], "4096")

    def test_kv_and_flash_overrides(self):
        command = bench.build_benchmark_command(
            Path("llama-bench.exe"), Path("m.gguf"),
            condition(type_k="q8_0", type_v="q4_0", flash_attn="on"), CONFIG)
        self.assertEqual(command[command.index("-ctk") + 1], "q8_0")
        self.assertEqual(command[command.index("-ctv") + 1], "q4_0")


class ParseTests(unittest.TestCase):
    def test_parse_json(self):
        records = bench.parse_benchmark_output(json.dumps([{"avg_ts": 1.5}]))
        self.assertEqual(records[0]["avg_ts"], 1.5)

    def test_empty_rejected(self):
        with self.assertRaises(ValueError):
            bench.parse_benchmark_output("")

    def test_non_list_rejected(self):
        with self.assertRaises(ValueError):
            bench.parse_benchmark_output("{}")

    def test_result_rows(self):
        record = {
            "n_prompt": 512, "n_gen": 0, "n_depth": 0, "avg_ns": 1,
            "stddev_ns": 0, "avg_ts": 100.0, "stddev_ts": 1.0,
            "samples_ts": [99.0, 100.0, 101.0], "n_threads": 6,
            "n_gpu_layers": 0, "n_batch": 2048, "n_ubatch": 512,
            "type_k": "f16", "type_v": "f16", "flash_attn": 1,
            "no_op_offload": 1, "model_size": "1 GiB",
            "model_n_params": "1.7 B", "backends": "CPU",
        }
        meta = {"started_utc": "a", "finished_utc": "b", "duration_s": 2.0,
                "gpu_before": {"mem_used_mib": 10, "util_percent": 1},
                "gpu_after": {"mem_used_mib": 11, "util_percent": 2}}
        rows = bench.result_rows(condition(), [record], meta, "r", "m")
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["repetitions"], 3)
        self.assertEqual(row["samples_ts"], "99.000000;100.000000;101.000000")
        self.assertEqual(row["gpu_mem_before_mib"], 10)
        self.assertEqual(row["status"], "ok")
        self.assertEqual(set(row), set(bench.RESULT_FIELDS))


class PathTests(unittest.TestCase):
    def test_variant_path_f16_uses_source(self):
        model = {"model_id": "qwen3-1.7b", "source_gguf": "a/F16.gguf",
                 "output_dir": "a"}
        self.assertEqual(bench.variant_path(model, "F16").name, "F16.gguf")

    def test_variant_path_quantized(self):
        model = {"model_id": "qwen3-0.6b", "source_gguf": "a/F16.gguf",
                 "output_dir": "a"}
        path = bench.variant_path(model, "Q4_K_M")
        self.assertEqual(path.name, "Qwen3-0.6B-Q4_K_M.gguf")


if __name__ == "__main__":
    unittest.main()
