"""Validate the ordinary source registry used by the course materials.

This is a documentation completeness check, not a signature, freeze contract,
runtime gate or provenance proof.
"""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CSV = ROOT / "docs" / "data_sources.csv"

REQUIRED_FIELDS = [
    "asset_id", "asset_name", "asset_type", "upstream_url",
    "version_or_revision", "original_filename", "local_artifact", "license",
    "license_evidence_url", "acquisition_method", "transformation",
    "redistribution_status", "notes",
]

ALLOWED_TYPES = {
    "source_code", "model_weights", "dataset", "experiment_input",
    "experiment_data", "third_party_dependency",
}

# Types whose registry row must point at an upstream source.
UPSTREAM_REQUIRED = {"model_weights", "dataset", "third_party_dependency"}

# Local artifacts with these markers are intentionally outside this repository.
SKIP_MARKERS = ("not tracked", "not vendored", " through ", "UNKNOWN")


def _is_skipped_artifact(value):
    low = value.lower()
    return any(marker.lower().strip() in low for marker in SKIP_MARKERS)


def _artifact_paths(value):
    if not value or _is_skipped_artifact(value):
        return []
    parts = [value]
    if " and " in value:
        parts = value.split(" and ")
    return [p.strip() for p in parts if p.strip()]


def validate(path=DEFAULT_CSV, root=ROOT):
    errors = []
    warnings = []
    path = Path(path)
    if not path.exists():
        return [f"registry not found: {path}"], []

    with open(path, encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        header = reader.fieldnames or []
        rows = list(reader)

    missing = [field for field in REQUIRED_FIELDS if field not in header]
    if missing:
        return [f"missing required fields: {missing}"], warnings
    if len(header) != len(REQUIRED_FIELDS):
        warnings.append(f"unexpected extra fields: {[h for h in header if h not in REQUIRED_FIELDS]}")

    seen = set()
    for i, row in enumerate(rows, start=2):
        aid = (row.get("asset_id") or "").strip()
        prefix = f"row {i} ({aid or 'no id'})"
        if not aid:
            errors.append(f"{prefix}: missing asset_id")
        elif aid in seen:
            errors.append(f"{prefix}: duplicate asset_id")
        seen.add(aid)

        for field in ("asset_name", "asset_type", "license", "acquisition_method",
                      "redistribution_status"):
            if not (row.get(field) or "").strip():
                errors.append(f"{prefix}: missing {field}")

        asset_type = (row.get("asset_type") or "").strip()
        if asset_type and asset_type not in ALLOWED_TYPES:
            errors.append(f"{prefix}: unknown asset_type {asset_type!r}")

        license_value = (row.get("license") or "").strip()
        if not license_value:
            errors.append(f"{prefix}: license missing (mark UNKNOWN or pending explicitly)")
        elif "unknown" not in license_value.lower() and "pending" not in license_value.lower():
            if not (row.get("license_evidence_url") or "").strip():
                warnings.append(f"{prefix}: license has no evidence URL")

        upstream = (row.get("upstream_url") or "").strip()
        version = (row.get("version_or_revision") or "").strip()
        local_only = "this repository" in version.lower() or "project-authored" in version.lower()
        if asset_type in UPSTREAM_REQUIRED and not upstream:
            errors.append(f"{prefix}: {asset_type} needs upstream_url")
        if not local_only and not version:
            errors.append(f"{prefix}: missing version_or_revision")

        for artifact in _artifact_paths(row.get("local_artifact", "")):
            candidate = Path(artifact)
            if not candidate.is_absolute():
                candidate = root / candidate
            if not candidate.exists():
                errors.append(f"{prefix}: local_artifact does not exist: {artifact}")

    if not rows:
        errors.append("registry has no data rows")
    return errors, warnings


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default=str(DEFAULT_CSV))
    ap.add_argument("--strict", action="store_true", help="treat warnings as errors")
    args = ap.parse_args(argv)

    errors, warnings = validate(args.csv)
    for warning in warnings:
        print(f"WARN {warning}")
    for error in errors:
        print(f"ERROR {error}")
    print(f"checked {args.csv}: {len(errors)} errors, {len(warnings)} warnings")
    if errors or (args.strict and warnings):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
