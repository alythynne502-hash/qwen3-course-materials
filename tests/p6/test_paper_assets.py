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


exporter = load_module("export_paper_assets")


def read(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_export_counts_and_fields(tmp_path):
    counts = exporter.export_all(tmp_path)
    expected = {
        "architecture_results.csv": 22,
        "weight_quantization_results.csv": 86,
        "kv_quantization_results.csv": 60,
        "joint_quantization_results.csv": 24,
        "optimization_results.csv": 80,
        "ablation_results.csv": 16,
        "quality_results.csv": 36,
        "stability_results.csv": 80,
        "figure_index.csv": 47,
    }
    assert counts == expected
    for name in expected:
        rows = read(tmp_path / name)
        assert rows, name
        for field in exporter.BASE_FIELDS:
            if name == "figure_index.csv":
                continue
            assert field in rows[0], (name, field)


def test_sources_exist_and_ids_are_unique(tmp_path):
    exporter.export_all(tmp_path)
    for path in tmp_path.glob("*.csv"):
        rows = read(path)
        ids = [r["asset_id"] for r in rows if "asset_id" in r]
        assert len(ids) == len(set(ids)), path.name
        for row in rows:
            source = row.get("source_file", "")
            if source:
                assert (ROOT / source).exists(), (path.name, source)
            png = row.get("png_path", "")
            if png:
                assert (ROOT / png).exists(), png


def test_p4_and_p5_are_separated(tmp_path):
    exporter.export_all(tmp_path)
    rows = read(tmp_path / "optimization_results.csv")
    assert {r["stage"] for r in rows} == {"P4", "P5"}
    p4 = [r for r in rows if r["stage"] == "P4"]
    p5 = [r for r in rows if r["stage"] == "P5"]
    assert len(p4) == 32 and len(p5) == 48
    assert all("p4/e7" in r["source_file"] for r in p4)
    assert all("p5/analysis" in r["source_file"] for r in p5)


def test_weight_rows_keep_reference_and_n(tmp_path):
    exporter.export_all(tmp_path)
    rows = read(tmp_path / "weight_quantization_results.csv")
    for row in rows:
        assert row["n"] == "3"
        if row["quantization"] == "F16":
            assert row["reference_group"] == "F16 (self)"
        else:
            assert row["reference_group"] == "F16"
    assert any(abs(float(r["value"]) - 33.15) < 0.01 for r in rows)


def test_quality_keeps_stage_and_evidence(tmp_path):
    exporter.export_all(tmp_path)
    rows = read(tmp_path / "quality_results.csv")
    assert {r["stage"] for r in rows} == {"P3", "P5"}
    assert all(r["evidence_limit"] for r in rows)
    assert any(r["experiment"] == "E1 greedy equality" for r in rows)
    assert any(r["experiment"] == "F1" for r in rows)


def test_figure_index_has_all_stages(tmp_path):
    exporter.export_all(tmp_path)
    rows = read(tmp_path / "figure_index.csv")
    assert {r["stage"] for r in rows} == {"P3", "P4", "P5", "P6"}
    assert all(len(r["sha256"]) == 64 for r in rows)
