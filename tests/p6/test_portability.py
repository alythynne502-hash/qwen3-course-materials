"""Portability guard: ensure no personal machine drive paths leak into tracked files."""
from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

FORBIDDEN_PATTERNS = [
    re.compile(r"D:\\Qwen3-course-project", re.IGNORECASE),
    re.compile(r"D:/Qwen3-course-project", re.IGNORECASE),
    re.compile(r"D:\\tool\\NVDIA", re.IGNORECASE),
    re.compile(r"D:/tool/NVDIA", re.IGNORECASE),
    re.compile(r"D:\\Program Files\\", re.IGNORECASE),
    re.compile(r"D:/Program Files/", re.IGNORECASE),
    re.compile(r"C:\\Users\\[^\\/\s]+\\", re.IGNORECASE),
    re.compile(r"C:/Users/[^\\/\s]+/", re.IGNORECASE),
]

SCAN_FILES = [
    ROOT / "README.md",
    ROOT / "QUICK_START.md",
    ROOT / "REPRODUCIBILITY.md",
    ROOT / "SUBMISSION_README.md",
    ROOT / "run.py",
    ROOT / "report" / "report.md",
]

SCAN_DIRS = [
    ROOT / "scripts",
    ROOT / "configs",
    ROOT / "docs",
    ROOT / "slides",
]

ALLOWED_EXTS = {".py", ".ps1", ".json", ".md", ".txt", ".cpp", ".cu"}
EXCLUDED_NAMES = {"test_portability.py", "verify_submission.py"}


def _iter_targets() -> list[Path]:
    seen: set[Path] = set()
    targets: list[Path] = []
    for f in SCAN_FILES:
        if f.exists() and f not in seen:
            seen.add(f)
            targets.append(f)
    for d in SCAN_DIRS:
        if not d.exists():
            continue
        for p in sorted(d.rglob("*")):
            if p.is_file() and p.suffix.lower() in ALLOWED_EXTS and p.name not in EXCLUDED_NAMES:
                if p not in seen:
                    seen.add(p)
                    targets.append(p)
    return targets


class PortabilityTests(unittest.TestCase):
    def test_no_personal_machine_paths(self):
        violations: list[str] = []
        for path in _iter_targets():
            text = path.read_text(encoding="utf-8", errors="replace")
            for idx, line in enumerate(text.splitlines(), 1):
                for pat in FORBIDDEN_PATTERNS:
                    if pat.search(line):
                        rel = path.relative_to(ROOT)
                        violations.append(f"{rel}:{idx}: {line.strip()[:120]}")
                        break
        self.assertEqual(
            violations,
            [],
            "Hardcoded personal machine paths found:\n" + "\n".join(violations),
        )


if __name__ == "__main__":
    unittest.main()
