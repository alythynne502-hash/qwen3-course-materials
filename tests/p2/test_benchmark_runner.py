import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts" / "p2"
sys.path.insert(0, str(SCRIPTS))

import benchmark_runner as br  # noqa: E402

RECORD = {
    "model_type": "qwen3 1.7B Q4_K - Medium", "model_size": "1.19 GiB",
    "model_n_params": "2.03 B", "backend": "CUDA", "n_threads": 6,
    "n_gpu_layers": 8, "n_prompt": 512, "n_gen": 0, "n_depth": 0,
    "avg_ts": 100.0, "stddev_ts": 2.0, "avg_ns": 5120000000,
    "stddev_ns": 100000000, "samples_ts": [99.0, 101.0, 100.0],
}


class RunnerBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        (root / "cpu.exe").write_bytes(b"MZ")
        (root / "cuda.exe").write_bytes(b"MZ")
        (root / "m.gguf").write_bytes(b"GGUF")
        self.config = {
            "binaries": {"cpu": str(root / "cpu.exe"), "cuda": str(root / "cuda.exe")},
            "models": {"m": {"path": str(root / "m.gguf")}},
            "defaults": {"threads": 6, "n_prompt": 512, "n_gen": 128, "n_depth": 0,
                         "batch_size": 2048, "ubatch_size": 512, "repetitions": 5,
                         "flash_attn": "auto", "no_op_offload": 1},
            "timeout_seconds": 60,
        }
        self.out = root / "out"
        self.runner = br.BenchmarkRunner(self.config, self.out)

    def tearDown(self):
        self.tmp.cleanup()

    def condition(self, **overrides):
        condition = {"id": "c1", "model_id": "m", "backend": "cpu", "n_gpu_layers": 0}
        condition.update(overrides)
        return condition


class CommandTests(RunnerBase):
    def test_backend_selects_binary(self):
        cpu_exe, _ = self.runner._paths(self.condition(backend="cpu"))
        cuda_exe, _ = self.runner._paths(self.condition(backend="cuda"))
        self.assertEqual(cpu_exe.name, "cpu.exe")
        self.assertEqual(cuda_exe.name, "cuda.exe")

    def test_missing_binary_raises(self):
        (Path(self.config["binaries"]["cpu"])).unlink()
        with self.assertRaises(br.BenchmarkError):
            self.runner._paths(self.condition())

    def test_gpu_layers_and_threads(self):
        cmd = br.build_command(Path("b.exe"), Path("m.gguf"),
                               self.condition(n_gpu_layers=8, threads=10), self.config["defaults"])
        self.assertEqual(cmd[cmd.index("-ngl") + 1], "8")
        self.assertEqual(cmd[cmd.index("-t") + 1], "10")

    def test_prompt_generation_and_depth(self):
        cmd = br.build_command(Path("b.exe"), Path("m.gguf"),
                               self.condition(n_prompt=64, n_gen=0, n_depth=1024),
                               self.config["defaults"])
        self.assertEqual(cmd[cmd.index("-p") + 1], "64")
        self.assertEqual(cmd[cmd.index("-n") + 1], "0")
        self.assertEqual(cmd[cmd.index("-d") + 1], "1024")

    def test_depth_zero_omits_flag(self):
        cmd = br.build_command(Path("b.exe"), Path("m.gguf"),
                               self.condition(n_depth=0), self.config["defaults"])
        self.assertNotIn("-d", cmd)

    def test_cpu_mask_and_strict(self):
        cmd = br.build_command(Path("b.exe"), Path("m.gguf"),
                               self.condition(cpu_mask="0x55", cpu_strict=0),
                               self.config["defaults"])
        self.assertEqual(cmd[cmd.index("-C") + 1], "0x55")
        self.assertEqual(cmd[cmd.index("--cpu-strict") + 1], "0")

    def test_no_op_offload_flag(self):
        cmd = br.build_command(Path("b.exe"), Path("m.gguf"),
                               self.condition(), self.config["defaults"])
        self.assertEqual(cmd[cmd.index("-nopo") + 1], "1")


class ParseTests(unittest.TestCase):
    def test_parse_list(self):
        records = br.parse_bench_json(json.dumps([RECORD]))
        self.assertEqual(records[0]["avg_ts"], 100.0)
        self.assertEqual(records[0]["samples_ts"], [99.0, 101.0, 100.0])

    def test_parse_empty_raises(self):
        with self.assertRaises(br.BenchmarkError):
            br.parse_bench_json("  ")

    def test_parse_invalid_raises(self):
        with self.assertRaises(br.BenchmarkError):
            br.parse_bench_json("{not json")

    def test_parse_non_list_raises(self):
        with self.assertRaises(br.BenchmarkError):
            br.parse_bench_json("{}")


class RunTests(RunnerBase):
    def test_pp_tg_distinction(self):
        pp = dict(RECORD, n_prompt=512, n_gen=0)
        tg = dict(RECORD, n_prompt=0, n_gen=128)
        rows = self.runner.result_rows(self.condition(n_gpu_layers=8), [pp, tg])
        self.assertEqual([r["test_type"] for r in rows], ["pp", "tg"])
        self.assertEqual(rows[0]["requested_n_gpu_layers"], 8)

    def test_success_saves_raw_json_and_meta(self):
        completed = subprocess.CompletedProcess([], 0, stdout=json.dumps([RECORD]),
                                                stderr="log line")
        with mock.patch.object(br.subprocess, "run", return_value=completed):
            outcome = self.runner.run(self.condition(), tag="t1")
        self.assertEqual(outcome["records"][0]["avg_ts"], 100.0)
        self.assertTrue((self.out / "raw/t1.json").exists())
        self.assertTrue((self.out / "raw/t1.stderr.txt").exists())
        meta = json.loads((self.out / "raw/t1.meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["returncode"], 0)
        self.assertIn("command", meta)

    def test_timeout_is_failure(self):
        def raise_timeout(*args, **kwargs):
            raise subprocess.TimeoutExpired(cmd="x", timeout=1, output="", stderr="")
        with mock.patch.object(br.subprocess, "run", side_effect=raise_timeout):
            with self.assertRaises(br.BenchmarkError):
                self.runner.run(self.condition(), tag="t_timeout")
        stderr = (self.out / "raw/t_timeout.stderr.txt").read_text(encoding="utf-8")
        self.assertIn("TIMEOUT", stderr)

    def test_nonzero_returncode_is_failure(self):
        completed = subprocess.CompletedProcess([], 2, stdout="", stderr="boom")
        with mock.patch.object(br.subprocess, "run", return_value=completed):
            with self.assertRaises(br.BenchmarkError):
                self.runner.run(self.condition(), tag="t_fail")
        meta = json.loads((self.out / "raw/t_fail.meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["returncode"], 2)
        self.assertEqual((self.out / "raw/t_fail.stderr.txt").read_text(encoding="utf-8"),
                         "boom")

    def test_distinct_tags_do_not_overwrite(self):
        completed = subprocess.CompletedProcess([], 0, stdout=json.dumps([RECORD]), stderr="")
        with mock.patch.object(br.subprocess, "run", return_value=completed):
            self.runner.run(self.condition(), tag="a")
            self.runner.run(self.condition(), tag="b")
        self.assertTrue((self.out / "raw/a.json").exists())
        self.assertTrue((self.out / "raw/b.json").exists())


if __name__ == "__main__":
    unittest.main()
