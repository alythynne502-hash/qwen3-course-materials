#!/usr/bin/env python3
"""Unified CLI entry point for the Qwen3 heterogeneous inference optimization project.

Usage examples:
    python run.py check-env
    python run.py test
    python run.py demo
    python run.py build --backend cpu --parallel 1
    python run.py reproduce --stage analysis
    python run.py build-docs
    python run.py audit
"""
from __future__ import annotations

import argparse
import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "scripts" / "common"))
import env_paths  # noqa: E402


def _run(cmd: list[str], cwd: Path | None = None) -> int:
    print(f"$ {' '.join(cmd)}")
    proc = subprocess.run(cmd, cwd=str(cwd or ROOT))
    return int(proc.returncode)


def cmd_check_env(_args: argparse.Namespace) -> int:
    print("=== Environment & Path Discovery ===")
    print(f"OS              : {platform.platform()}")
    print(f"Python          : {sys.version.split()[0]} ({sys.executable})")
    print(f"Repo root       : {env_paths.get_repo_root()}")
    print(f"Workspace root  : {env_paths.get_workspace_root()}")
    llama_dir = env_paths.get_llama_dir()
    pr_dir = env_paths.get_upstream_pr_dir()
    models_dir = env_paths.get_models_dir()
    cuda_home = env_paths.find_cuda_home()
    vcvars = env_paths.find_vcvars64()
    print(f"llama.cpp dir   : {llama_dir} (exists={llama_dir.exists()})")
    print(f"PR worktree dir : {pr_dir} (exists={pr_dir.exists()})")
    print(f"Models dir      : {models_dir} (exists={models_dir.exists()})")
    print(f"git             : {shutil.which('git') or 'NOT FOUND'}")
    print(f"cmake           : {shutil.which('cmake') or 'NOT FOUND'}")
    print(f"nvcc            : {shutil.which('nvcc') or 'NOT FOUND'}")
    print(f"CUDA home       : {cuda_home or 'NOT FOUND (set CUDA_PATH if building CUDA)'}")
    print(f"MSVC vcvars64   : {vcvars or 'NOT FOUND (set VCVARS64 on Windows)'}")
    return 0


def cmd_build(args: argparse.Namespace) -> int:
    backends = ["cpu", "cuda"] if args.backend == "all" else [args.backend]
    for b in backends:
        script = ROOT / "scripts" / "p1" / f"build_{b}.ps1"
        cmd = [
            "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
            "-File", str(script), "-Parallel", str(args.parallel),
        ]
        rc = _run(cmd, cwd=env_paths.get_workspace_root())
        if rc != 0:
            return rc
    return 0


def cmd_reproduce(args: argparse.Namespace) -> int:
    cmd = [sys.executable, str(ROOT / "scripts" / "p6" / "reproduce.py"),
           "--stage", args.stage]
    if args.only:
        cmd.extend(["--only", args.only])
    if args.config:
        cmd.extend(["--config", args.config])
    if args.output_dir:
        cmd.extend(["--output-dir", args.output_dir])
    return _run(cmd)


def cmd_demo(_args: argparse.Namespace) -> int:
    rc1 = _run([sys.executable, str(ROOT / "scripts" / "p7" / "demo_ubatch_predicate.py")])
    rc2 = _run([sys.executable, str(ROOT / "scripts" / "p7" / "demo_experiment_evidence.py")])
    return rc1 or rc2


def cmd_test(args: argparse.Namespace) -> int:
    cmd = [sys.executable, "-m", "pytest", "-q"]
    if args.pytest_args:
        cmd.extend(args.pytest_args)
    return _run(cmd)


def cmd_build_docs(args: argparse.Namespace) -> int:
    builders = {
        "submission": ["build_official_template_report.py", "--pdf"],
        "archive": ["build_report.py"],
        "slides": ["build_defense_ppt.py"],
    }
    tasks = builders.values() if args.scope == "all" else [builders[args.scope]]
    results = [_run([sys.executable, str(ROOT / "scripts" / "p7" / name), *flags])
               for name, *flags in tasks]
    return next((rc for rc in results if rc), 0)


def cmd_audit(_args: argparse.Namespace) -> int:
    steps = [
        [sys.executable, str(ROOT / "scripts" / "p7" / "verify_submission_report.py")],
        [sys.executable, str(ROOT / "scripts" / "p7" / "verify_report_data.py")],
        [sys.executable, str(ROOT / "scripts" / "p7" / "audit_report_pdf.py")],
        [sys.executable, str(ROOT / "scripts" / "p7" / "audit_defense_materials.py")],
        [sys.executable, str(ROOT / "scripts" / "p6" / "check_sources.py")],
        [sys.executable, "-m", "pytest", "-q", "tests/p6/test_portability.py"],
    ]
    rc_all = 0
    for cmd in steps:
        rc = _run(cmd)
        if rc != 0:
            rc_all = rc
    return rc_all


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="run.py",
        description="Unified entry point for Qwen3 heterogeneous inference analysis & verification.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_env = sub.add_parser("check-env", help="Inspect toolchain and workspace paths.")
    p_env.set_defaults(func=cmd_check_env)

    p_build = sub.add_parser("build", help="Build llama.cpp CPU and/or CUDA binaries.")
    p_build.add_argument("--backend", choices=["cpu", "cuda", "all"], default="cpu")
    p_build.add_argument("--parallel", type=int, default=1)
    p_build.set_defaults(func=cmd_build)

    p_repro = sub.add_parser("reproduce", help="Run smoke, performance, or offline analysis reproduction.")
    p_repro.add_argument("--stage", choices=["smoke", "performance", "analysis", "all"], default="analysis")
    p_repro.add_argument("--only", default="", help="Optional scenario prefix filter (e.g. R, PM1).")
    p_repro.add_argument("--config", help="Use an alternate pinned binary and workload configuration.")
    p_repro.add_argument("--output-dir", help="Write measurements to a new directory.")
    p_repro.set_defaults(func=cmd_reproduce)

    p_demo = sub.add_parser("demo", help="Run offline ubatch predicate demo and experiment evidence summary.")
    p_demo.set_defaults(func=cmd_demo)

    p_test = sub.add_parser("test", help="Run the full unit test suite with pytest.")
    p_test.add_argument("pytest_args", nargs="*", help="Optional extra arguments forwarded to pytest.")
    p_test.set_defaults(func=cmd_test)

    p_docs = sub.add_parser("build-docs", help="Rebuild the submission PDF, technical archive, or slides.")
    p_docs.add_argument("--scope", choices=["all", "submission", "archive", "slides"], default="all")
    p_docs.set_defaults(func=cmd_build_docs)

    p_audit = sub.add_parser("audit", help="Run all data, PDF, slides, source, and portability audits.")
    p_audit.set_defaults(func=cmd_audit)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
