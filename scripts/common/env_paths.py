"""Portable path and toolchain discovery without hardcoded local drive letters.

All repository scripts should resolve workspace roots, sibling llama.cpp checkouts,
model directories, CUDA toolkits, and Visual Studio build tools through this module
so that cloning the repository to any directory or machine works out of the box.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path


def get_repo_root() -> Path:
    """Return the root directory of qwen3-course-materials."""
    return Path(__file__).resolve().parents[2]


def get_workspace_root() -> Path:
    """Return the parent workspace containing sibling llama.cpp and models/.

    Override with QWEN3_WORKSPACE when repos are placed in a custom layout.
    """
    env = os.environ.get("QWEN3_WORKSPACE")
    return Path(env).resolve() if env else get_repo_root().parent


def get_llama_dir() -> Path:
    """Return the primary llama.cpp checkout directory."""
    env = os.environ.get("LLAMA_CPP_DIR")
    return Path(env).resolve() if env else get_workspace_root() / "llama.cpp"


def get_upstream_pr_dir() -> Path:
    """Return the upstream PR worktree if present (p8 or p6 fallback)."""
    env = os.environ.get("LLAMA_PR_DIR")
    if env:
        return Path(env).resolve()
    ws = get_workspace_root()
    for name in ("llama-p8-pr", "llama-p6-pr"):
        cand = ws / name
        if cand.exists():
            return cand
    return ws / "llama-p8-pr"


def get_models_dir() -> Path:
    """Return the local GGUF model directory (never committed to Git)."""
    env = os.environ.get("QWEN3_MODELS_DIR")
    return Path(env).resolve() if env else get_workspace_root() / "models"


def find_cuda_home() -> Path | None:
    """Locate the CUDA Toolkit root via environment variables or nvcc on PATH."""
    for key in ("CUDA_PATH", "CUDA_HOME"):
        val = os.environ.get(key)
        if val and Path(val).exists():
            return Path(val)
    nvcc = shutil.which("nvcc")
    if nvcc:
        cand = Path(nvcc).resolve().parents[1]
        if cand.exists():
            return cand
    return None


def find_vcvars64() -> Path | None:
    """Locate MSVC vcvars64.bat via VCVARS64, VSINSTALLDIR, or vswhere.exe."""
    env_bat = os.environ.get("VCVARS64")
    if env_bat and Path(env_bat).exists():
        return Path(env_bat)

    candidates: list[Path] = []
    vs_install = os.environ.get("VSINSTALLDIR")
    if vs_install:
        candidates.append(Path(vs_install))

    prog_x86 = os.environ.get("ProgramFiles(x86)")
    if prog_x86:
        vswhere = Path(prog_x86) / "Microsoft Visual Studio" / "Installer" / "vswhere.exe"
        if vswhere.exists():
            try:
                proc = subprocess.run(
                    [str(vswhere), "-latest", "-prerelease", "-products", "*", "-property", "installationPath"],
                    capture_output=True,
                    text=True,
                    timeout=30,
                    check=False,
                )
                install = proc.stdout.strip()
                if proc.returncode == 0 and install:
                    candidates.insert(0, Path(install))
            except OSError:
                pass

    for root in candidates:
        bat = root / "VC" / "Auxiliary" / "Build" / "vcvars64.bat"
        if bat.exists():
            return bat
    return None
