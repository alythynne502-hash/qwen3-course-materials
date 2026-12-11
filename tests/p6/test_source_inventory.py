import csv
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def load_module(name):
    path = ROOT / "scripts" / "p6" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"p6_{name}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


check_sources = load_module("check_sources")


def write_csv(path, rows, fields=None):
    fields = fields or list(rows[0].keys())
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def base_row(**overrides):
    row = {
        "asset_id": "x1",
        "asset_name": "example",
        "asset_type": "experiment_data",
        "upstream_url": "",
        "version_or_revision": "measured 2026-12-11",
        "original_filename": "",
        "local_artifact": "README.md",
        "license": "project license pending",
        "license_evidence_url": "",
        "acquisition_method": "project measurement",
        "transformation": "",
        "redistribution_status": "included",
        "notes": "",
    }
    row.update(overrides)
    return row


def test_default_registry_is_valid():
    errors, warnings = check_sources.validate(ROOT / "docs" / "data_sources.csv")
    assert errors == []
    assert warnings == []


def test_missing_license_is_reported(tmp_path):
    path = tmp_path / "sources.csv"
    write_csv(path, [base_row(license="")], check_sources.REQUIRED_FIELDS)
    errors, _ = check_sources.validate(path, root=ROOT)
    assert any("license" in e for e in errors)


def test_missing_artifact_is_reported(tmp_path):
    path = tmp_path / "sources.csv"
    write_csv(path, [base_row(local_artifact="does/not/exist.bin")],
              check_sources.REQUIRED_FIELDS)
    errors, _ = check_sources.validate(path, root=ROOT)
    assert any("does not exist" in e for e in errors)


def test_unknown_type_and_duplicate_id_are_reported(tmp_path):
    path = tmp_path / "sources.csv"
    rows = [
        base_row(asset_id="dup", asset_type="mystery"),
        base_row(asset_id="dup"),
    ]
    write_csv(path, rows, check_sources.REQUIRED_FIELDS)
    errors, _ = check_sources.validate(path, root=ROOT)
    assert any("unknown asset_type" in e for e in errors)
    assert any("duplicate asset_id" in e for e in errors)


def test_missing_required_field_is_reported(tmp_path):
    path = tmp_path / "sources.csv"
    fields = [f for f in check_sources.REQUIRED_FIELDS if f != "license"]
    write_csv(path, [base_row()], fields)
    errors, _ = check_sources.validate(path, root=ROOT)
    assert any("missing required fields" in e for e in errors)


def test_upstream_required_for_dataset(tmp_path):
    path = tmp_path / "sources.csv"
    write_csv(path, [base_row(asset_type="dataset", upstream_url="")],
              check_sources.REQUIRED_FIELDS)
    errors, _ = check_sources.validate(path, root=ROOT)
    assert any("needs upstream_url" in e for e in errors)
