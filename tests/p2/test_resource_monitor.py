import csv
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts" / "p2"
sys.path.insert(0, str(SCRIPTS))

import resource_monitor as rm  # noqa: E402


class GpuSampleTests(unittest.TestCase):
    def test_parses_all_fields(self):
        proc = subprocess.CompletedProcess([], 0, stdout="95, 3302, 53.30, 66, 1770\n",
                                           stderr="")
        with mock.patch.object(rm.subprocess, "run", return_value=proc):
            sample = rm._gpu_sample(0)
        self.assertEqual(sample["gpu_util_percent"], 95.0)
        self.assertEqual(sample["gpu_mem_used_mib"], 3302.0)
        self.assertEqual(sample["gpu_power_w"], 53.3)
        self.assertEqual(sample["gpu_temp_c"], 66.0)
        self.assertEqual(sample["gpu_clock_sm_mhz"], 1770.0)
        self.assertEqual(sample["gpu_error"], "")

    def test_missing_gpu_reports_error(self):
        proc = subprocess.CompletedProcess([], 1, stdout="", stderr="no devices")
        with mock.patch.object(rm.subprocess, "run", return_value=proc):
            sample = rm._gpu_sample(0)
        self.assertIn("no devices", sample["gpu_error"])
        self.assertIsNone(sample.get("gpu_util_percent"))

    def test_unexpected_output_reports_error(self):
        proc = subprocess.CompletedProcess([], 0, stdout="95, 3302\n", stderr="")
        with mock.patch.object(rm.subprocess, "run", return_value=proc):
            sample = rm._gpu_sample(0)
        self.assertIn("unexpected", sample["gpu_error"])

    def test_timeout_reports_error(self):
        with mock.patch.object(rm.subprocess, "run",
                               side_effect=subprocess.TimeoutExpired(cmd="nvidia-smi",
                                                                     timeout=5)):
            sample = rm._gpu_sample(0)
        self.assertTrue(sample["gpu_error"])


class SummarizeTests(unittest.TestCase):
    def test_ignores_missing_values(self):
        samples = [{"x": 1.0}, {"x": None}, {"x": 3.0}, {"y": 5}, {"x": "bad"}]
        result = rm.summarize(samples, "x")
        self.assertEqual(result["count"], 2)
        self.assertEqual(result["mean"], 2.0)
        self.assertEqual(result["max"], 3.0)
        self.assertEqual(result["min"], 1.0)

    def test_empty(self):
        self.assertEqual(rm.summarize([], "x"),
                         {"count": 0, "mean": None, "max": None, "min": None})


class MonitorLifecycleTests(unittest.TestCase):
    def test_start_stop_writes_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "monitor.csv"
            monitor = rm.ResourceMonitor(path, interval_s=0.02, include_gpu=False).start()
            time.sleep(0.12)
            samples = monitor.stop()
            monitor.stop()  # idempotent
            self.assertGreaterEqual(len(samples), 2)
            with open(path, encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(list(rows[0].keys()), rm.FIELDS)
            self.assertGreaterEqual(len(rows), 2)
            self.assertTrue(rows[0]["timestamp_utc"].endswith("Z"))
            for sample in samples:
                self.assertIsNone(sample["gpu_util_percent"])
                self.assertEqual(sample["gpu_error"], "")

    def test_system_and_process_cpu_separate(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "monitor.csv"
            monitor = rm.ResourceMonitor(path, interval_s=0.02, include_gpu=False).start()
            time.sleep(0.06)
            samples = monitor.stop()
            self.assertIn("cpu_percent_total", samples[0])
            self.assertIn("cpu_percent_process", samples[0])
            self.assertIsNotNone(samples[0]["cpu_percent_total"])
            self.assertIsNotNone(samples[0]["cpu_percent_process"])
            elapsed = [s["elapsed_s"] for s in samples]
            self.assertEqual(elapsed, sorted(elapsed))

    def test_can_disable_process_metrics(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "monitor.csv"
            monitor = rm.ResourceMonitor(path, interval_s=0.02, include_gpu=False,
                                         include_process=False).start()
            time.sleep(0.06)
            samples = monitor.stop()
            self.assertIsNone(samples[0]["cpu_percent_process"])
            self.assertIsNone(samples[0]["process_rss_bytes"])


if __name__ == "__main__":
    unittest.main()
