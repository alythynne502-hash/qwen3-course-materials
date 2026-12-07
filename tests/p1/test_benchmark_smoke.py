import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts" / "p1"
sys.path.insert(0, str(SCRIPTS))

import run_benchmark_smoke as rb  # noqa: E402


HELP = "usage: llama-bench -m FNAME -p N -n N -t N -ngl N -r N -o FORMAT"

RAW = [
    {
        "model_type": "qwen3 1.7B Q4_K - Medium",
        "model_size": "1.19 GiB",
        "model_n_params": "2.03 B",
        "backends": "CUDA",
        "n_threads": 6,
        "n_gpu_layers": 99,
        "n_prompt": 128,
        "n_gen": 0,
        "avg_ts": 100.0,
        "stddev_ts": 1.0,
        "avg_ns": 1280000000,
        "stddev_ns": 10000000,
        "samples_ts": [99.0, 100.0, 101.0],
        "samples_ns": [1270000000, 1280000000, 1290000000],
    },
    {
        "model_type": "qwen3 1.7B Q4_K - Medium",
        "model_size": "1.19 GiB",
        "model_n_params": "2.03 B",
        "backends": "CUDA",
        "n_threads": 6,
        "n_gpu_layers": 99,
        "n_prompt": 0,
        "n_gen": 32,
        "avg_ts": 50.0,
        "stddev_ts": 0.5,
        "avg_ns": 640000000,
        "stddev_ns": 6000000,
        "samples_ts": [49.5, 50.0, 50.5],
        "samples_ns": [630000000, 640000000, 650000000],
    },
]


def execution(**overrides):
    data = {"case_id": "H4", "build_type": "cuda", "requested_gpu_layers": 99,
            "wall_time_s": 12.0, "status": "success", "parse_error": None,
            "repetitions": 3}
    data.update(overrides)
    return data


class CommandTests(unittest.TestCase):
    def test_command_passes_repetitions_and_layers(self):
        cmd = rb.build_benchmark_command(Path("bench.exe"), Path("m.gguf"), 128, 32, 6, 8, 3, HELP)
        self.assertEqual(cmd[cmd.index("-r") + 1], "3")
        self.assertEqual(cmd[cmd.index("-ngl") + 1], "8")
        self.assertEqual(cmd[cmd.index("-o") + 1], "json")


class ParseTests(unittest.TestCase):
    def test_pp_and_tg_are_distinguished(self):
        rows = rb.parse_benchmark_output(RAW, execution(), "qwen3-1.7b", "Q4_K_M")
        self.assertEqual([r["test_type"] for r in rows], ["prompt_processing", "token_generation"])
        self.assertEqual(rows[0]["mean_tokens_per_second"], 100.0)
        self.assertEqual(rows[1]["generation_tokens"], 32)
        self.assertEqual(rows[0]["backend"], "CUDA")

    def test_actual_offload_not_copied_from_request(self):
        rows = rb.parse_benchmark_output(RAW, execution(), "qwen3-1.7b", "Q4_K_M")
        self.assertIsNone(rows[0]["actual_offloaded_layers"])
        self.assertEqual(rows[0]["requested_gpu_layers"], 99)

    def test_missing_metric_stays_none(self):
        raw = [{"n_prompt": 128, "n_gen": 0, "avg_ts": 10.0}]
        rows = rb.parse_benchmark_output(raw, execution(), "qwen3-1.7b", "Q4_K_M")
        self.assertIsNone(rows[0]["std_tokens_per_second"])
        self.assertIsNone(rows[0]["reported_gpu_layers"])

    def test_failed_execution_is_marked_failed(self):
        rows = rb.parse_benchmark_output([], execution(status="failed", parse_error="boom"),
                                         "qwen3-1.7b", "Q4_K_M")
        self.assertEqual(rows, [])


class SpeedupTests(unittest.TestCase):
    def row(self, **overrides):
        data = {"model_id": "qwen3-1.7b", "quantization": "Q4_K_M", "test_type": "token_generation",
                "prompt_tokens": "0", "generation_tokens": "32", "threads": "6",
                "mean_tokens_per_second": "50.0", "status": "success"}
        data.update(overrides)
        return data

    def test_matching_rows_compute_ratio(self):
        cpu = self.row(mean_tokens_per_second="10.0")
        gpu = self.row(mean_tokens_per_second="50.0")
        self.assertAlmostEqual(rb.compute_speedup(cpu, gpu), 5.0)

    def test_different_model_rejected(self):
        with self.assertRaisesRegex(ValueError, "model_id"):
            rb.compute_speedup(self.row(), self.row(model_id="qwen3-0.6b"))

    def test_different_test_type_rejected(self):
        with self.assertRaisesRegex(ValueError, "test_type"):
            rb.compute_speedup(self.row(), self.row(test_type="prompt_processing"))

    def test_failed_row_rejected(self):
        with self.assertRaisesRegex(ValueError, "successful"):
            rb.compute_speedup(self.row(), self.row(status="failed"))


if __name__ == "__main__":
    unittest.main()
