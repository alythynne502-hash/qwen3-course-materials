import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts" / "p1"
sys.path.insert(0, str(SCRIPTS))

import run_inference_smoke as ri  # noqa: E402

HELP = """usage: llama-cli -m FNAME -p PROMPT -n N -c N -t N -ngl N --seed N --temp N -st -rea off -v"""

SAMPLE_LOG = """
llama_model_loader: general.architecture = qwen3
llama_model_loader: file type = Q4_K - Medium
load_tensors: offloaded 29/29 layers to GPU
ggml_cuda_init: found 1 CUDA devices
llama_model_load_from_file_impl: using device CUDA0 (NVIDIA GeForce RTX 4060 Laptop GPU) (0000:01:00.0) - 5040 MiB free
llama_perf_context_print: prompt eval time =     200.00 ms /    10 tokens (   20.00 ms per token,    50.00 tokens per second)
llama_perf_context_print:        eval time =    1000.00 ms /    20 tokens (   50.00 ms per token,    20.00 tokens per second)
"""


class CommandTests(unittest.TestCase):
    def test_cpu_command_uses_cpu_executable(self):
        exe = Path("D:/proj/llama.cpp/build-cpu/bin/Release/llama-cli.exe")
        cmd = ri.build_inference_command(exe, Path("m.gguf"), "hi", 64, 2048, 6, 0, HELP)
        self.assertEqual(cmd[0], str(exe))
        self.assertEqual(cmd[cmd.index("-ngl") + 1], "0")

    def test_cuda_and_gpu_layers_passed(self):
        exe = Path("D:/proj/llama.cpp/build-cuda/bin/Release/llama-cli.exe")
        cmd = ri.build_inference_command(exe, Path("m.gguf"), "hi", 64, 2048, 6, 8, HELP)
        self.assertIn("build-cuda", cmd[0])
        self.assertEqual(cmd[cmd.index("-ngl") + 1], "8")

    def test_chinese_prompt_is_single_argument(self):
        cmd = ri.build_inference_command(Path("x.exe"), Path("m.gguf"),
                                         "请用两句话解释CPU与GPU的区别。", 64, 2048, 6, 0, HELP)
        self.assertEqual(cmd[cmd.index("-p") + 1], "请用两句话解释CPU与GPU的区别。")

    def test_unknown_flag_raises(self):
        with self.assertRaisesRegex(ValueError, "expected flags"):
            ri.build_inference_command(Path("x.exe"), Path("m.gguf"), "hi", 64, 2048, 6, 0, "usage: nothing")


class ParseTests(unittest.TestCase):
    def test_parses_offload_and_timings(self):
        parsed = ri.parse_runtime_log(SAMPLE_LOG)
        self.assertEqual(parsed["model_architecture"], "qwen3")
        self.assertEqual(parsed["actual_offloaded_layers"], 29)
        self.assertEqual(parsed["total_offloadable_layers"], 29)
        self.assertEqual(parsed["backend"], "GPU")
        self.assertIn("RTX 4060", parsed["gpu_device"])
        self.assertEqual(parsed["prompt_tokens"], 10)
        self.assertEqual(parsed["generated_tokens"], 20)
        self.assertEqual(parsed["generation_tokens_per_second"], 20.0)
        self.assertAlmostEqual(parsed["prompt_eval_time_ms"], 200.0)

    def test_missing_fields_stay_none(self):
        parsed = ri.parse_runtime_log("nothing useful")
        for field in ri.RESULT_FIELDS:
            self.assertIsNone(parsed[field], field)

    def test_requested_layers_not_inferred_as_actual(self):
        parsed = ri.parse_runtime_log("load_tensors: offloaded 0/29 layers to GPU")
        self.assertEqual(parsed["actual_offloaded_layers"], 0)
        self.assertEqual(parsed["backend"], "CPU")
        self.assertIsNone(parsed["requested_gpu_layers"])

    def test_cpu_build_backend_from_warning(self):
        parsed = ri.parse_runtime_log("warning: no usable GPU found, --gpu-layers option will be ignored")
        self.assertEqual(parsed["backend"], "CPU")
        self.assertIsNone(parsed["actual_offloaded_layers"])

    def test_generated_tokens_not_n_predict(self):
        parsed = ri.parse_runtime_log(SAMPLE_LOG)
        self.assertEqual(parsed["generated_tokens"], 20)
        self.assertNotEqual(parsed["generated_tokens"], 128)


class _FakeProc:
    def __init__(self, code=0, out="", err="", timeout=False):
        self.returncode = code
        self._out = out
        self._err = err
        self._timeout = timeout
        self.killed = False

    def communicate(self, timeout=None):
        if self._timeout and not self.killed:
            raise subprocess.TimeoutExpired(cmd="x", timeout=timeout)
        return self._out, self._err

    def kill(self):
        self.killed = True
        self.returncode = -9


class ExecutionTests(unittest.TestCase):
    def run_case(self, fake):
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.object(ri.subprocess, "Popen", return_value=fake), \
             mock.patch.object(ri, "_nvidia_smi_sample", return_value={"memory_used_mib": 1}), \
             mock.patch.object(ri.threading.Thread, "start", return_value=None), \
             mock.patch.object(ri.threading.Thread, "join", return_value=None):
            case = {"id": "T1", "model": "qwen3-1.7b", "build": "cpu", "ngl": 0, "prompt": "p1_en_basic"}
            return ri.run_inference_case(case, Path("cli.exe"), Path("m.gguf"), "hi",
                                         Path(tmp), 64, 2048, 6, 10, HELP)

    def test_nonzero_exit_is_failure(self):
        result = self.run_case(_FakeProc(code=1))
        self.assertEqual(result["status"], "failed")

    def test_timeout_is_recorded(self):
        result = self.run_case(_FakeProc(timeout=True))
        self.assertTrue(result["timed_out"])
        self.assertEqual(result["status"], "failed")


if __name__ == "__main__":
    unittest.main()
