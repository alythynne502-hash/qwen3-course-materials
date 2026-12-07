import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts" / "p1"
sys.path.insert(0, str(SCRIPTS))

import download_models as dm  # noqa: E402


def write_config(root: Path, models: list) -> Path:
    path = root / "models.json"
    path.write_text(json.dumps({"models": models}), encoding="utf-8")
    return path


def valid_model() -> dict:
    return {
        "model_id": "qwen3-1.7b",
        "role": "primary",
        "repo_id": "lmstudio-community/Qwen3-1.7B-GGUF",
        "quantization": "Q4_K_M",
        "filename": "Qwen3-1.7B-Q4_K_M.gguf",
        "revision": "6dbdb2e3a34cb53d8da7f5b238643e24b2bb26d4",
        "local_dir": "models/Qwen3-1.7B",
        "required": True,
    }


class LoadConfigTests(unittest.TestCase):
    def test_valid_config_resolves_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = write_config(root, [valid_model()])
            models = dm.load_model_config(path, root)
            self.assertEqual(len(models), 1)
            self.assertEqual(models[0]["local_path"], root / "models/Qwen3-1.7B/Qwen3-1.7B-Q4_K_M.gguf")

    def test_missing_field_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            model = valid_model()
            del model["revision"]
            path = write_config(root, [model])
            with self.assertRaisesRegex(dm.ModelConfigError, "revision"):
                dm.load_model_config(path, root)

    def test_path_escape_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "project"
            root.mkdir()
            model = valid_model()
            model["local_dir"] = "../../outside"
            path = write_config(Path(tmp), [model])
            with self.assertRaisesRegex(dm.ModelConfigError, "escapes project root"):
                dm.load_model_config(path, root)

    def test_missing_file_is_not_reported_downloaded(self):
        with tempfile.TemporaryDirectory() as tmp:
            info = dm.inspect_local_model(Path(tmp) / "absent.gguf")
            self.assertFalse(info["exists"])
            self.assertEqual(info["file_size_bytes"], 0)
            self.assertFalse(info["gguf_magic_ok"])


class ResolveFileTests(unittest.TestCase):
    def _payload(self, files: list) -> dict:
        return {"Data": {"Files": files}}

    def test_unique_quantization_match(self):
        files = [{"Path": "Qwen3-1.7B-Q4_K_M.gguf", "Size": 10},
                 {"Path": "Qwen3-1.7B-Q8_0.gguf", "Size": 20}]
        with mock.patch.object(dm, "_fetch_json", return_value=self._payload(files)):
            entry = dm.resolve_model_file("repo", "Q4_K_M")
        self.assertEqual(entry["Path"], "Qwen3-1.7B-Q4_K_M.gguf")

    def test_ambiguous_candidates_rejected(self):
        files = [{"Path": "a-Q4_K_M.gguf"}, {"Path": "a-Q4_K_M-extra.gguf"}]
        with mock.patch.object(dm, "_fetch_json", return_value=self._payload(files)):
            with self.assertRaisesRegex(dm.ModelConfigError, "ambiguous"):
                dm.resolve_model_file("repo", "Q4_K_M")

    def test_sharded_file_rejected(self):
        files = [{"Path": "model-Q4_K_M-00001-of-00002.gguf"}]
        with mock.patch.object(dm, "_fetch_json", return_value=self._payload(files)):
            with self.assertRaisesRegex(dm.ModelConfigError, "sharded"):
                dm.resolve_model_file("repo", "Q4_K_M")


if __name__ == "__main__":
    unittest.main()
