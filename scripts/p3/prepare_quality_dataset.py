"""Download and freeze the shared P3 perplexity corpus.

The corpus is the complete wikitext-2-raw-v1 test split taken in original order.
Empty lines are removed while article headers are kept; no text is selected
based on model output. The same file is used for every P3 model.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = ROOT.parent


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def resolve(path_str: str) -> Path:
    path = Path(path_str)
    return path if path.is_absolute() else (PROJECT_ROOT / path).resolve()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_quality_dataset(config: dict, destination: Path) -> dict:
    dataset = config["dataset"]
    expected = int(dataset["expected_size_bytes"])
    if destination.exists() and destination.stat().st_size == expected:
        return {"status": "reused", "path": str(destination),
                "bytes": destination.stat().st_size}
    url = (f"https://modelscope.cn/datasets/{dataset['repo_id']}/resolve/"
           f"{dataset['revision']}/{dataset['file_path']}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(
        url, headers={"User-Agent": "qwen3-course-p3/1.0"})
    with urllib.request.urlopen(request, timeout=180) as response:
        data = response.read()
    if len(data) != expected:
        raise ValueError(f"downloaded {len(data)} bytes, expected {expected}")
    if not data.startswith(b"PAR1"):
        raise ValueError("downloaded file is not a parquet file")
    destination.write_bytes(data)
    return {"status": "downloaded", "path": str(destination),
            "bytes": len(data), "url": url}


def prepare_evaluation_text(parquet_path: Path, config: dict) -> dict:
    import pyarrow.parquet as pq

    table = pq.read_table(parquet_path, columns=["text"])
    lines = [str(value) for value in table.column("text").to_pylist()]
    empty = sum(1 for line in lines if not line.strip())
    headers = [line for line in lines if line.strip().startswith("=")]
    kept = [line for line in lines if line.strip()]
    corpus = "\n".join(kept) + "\n"
    return {
        "lines_total": len(lines),
        "lines_empty": empty,
        "lines_kept": len(kept),
        "article_headers": len(headers),
        "article_header_examples": headers[:5],
        "corpus": corpus,
        "context_length": config["context_length"],
        "max_chunks": config["max_chunks"],
        "planned_context_tokens": int(config["context_length"]) * int(config["max_chunks"]),
    }


def describe_evaluation_corpus(path: Path, corpus: str, config: dict) -> dict:
    tokenizer_dir = resolve(config["tokenizer_dir"])
    from transformers import AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(
        str(tokenizer_dir), trust_remote_code=True)
    encoded = tokenizer(corpus, add_special_tokens=False)["input_ids"]
    return {
        "path": str(path),
        "file_bytes": path.stat().st_size,
        "sha256": sha256_file(path),
        "characters": len(corpus),
        "bytes_utf8": len(corpus.encode("utf-8")),
        "tokenizer_dir": str(tokenizer_dir),
        "tokenizer_class": type(tokenizer).__name__,
        "token_count_no_special_tokens": len(encoded),
        "context_length": config["context_length"],
        "max_chunks": config["max_chunks"],
        "planned_context_tokens": int(config["context_length"]) * int(config["max_chunks"]),
        "sufficient_for_long_context": (
            len(encoded) >= int(config["context_length"]) * int(config["max_chunks"])),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default=str(ROOT / "configs/p3/quality_config.json"))
    args = parser.parse_args(argv)
    config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    out_dir = ROOT / "results/p3/quality"
    data_dir = out_dir / "data"
    parquet = data_dir / "wikitext-2-raw-v1-test.parquet"
    download = download_quality_dataset(config, parquet)
    prepared = prepare_evaluation_text(parquet, config)
    corpus_path = data_dir / "wikitext-2-raw-v1-test.txt"
    corpus_path.write_text(prepared.pop("corpus"), encoding="utf-8")
    statistics = describe_evaluation_corpus(corpus_path, corpus_path.read_text(
        encoding="utf-8"), config)

    dataset = config["dataset"]
    sources = {
        "generated_utc": utc_now(),
        "dataset": {
            "repo_id": dataset["repo_id"],
            "subset": dataset["subset"],
            "split": dataset["split"],
            "revision": dataset["revision"],
            "file": dataset["file_path"],
            "license": dataset["license"],
            "source_url": f"https://modelscope.cn/datasets/{dataset['repo_id']}",
            "download": download,
        },
        "preparation": {
            **prepared,
            "order": "original parquet row order",
            "empty_lines": "removed",
            "article_headers": "kept as text",
            "selection": "none; the complete split is used",
        },
        "corpus": statistics,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "dataset_sources.json").write_text(
        json.dumps(sources, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "corpus_statistics.json").write_text(
        json.dumps(statistics, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"corpus: {statistics['token_count_no_special_tokens']} tokens, "
          f"{statistics['file_bytes']} bytes; announced tokens "
          f"{statistics['planned_context_tokens']}; sufficient="
          f"{statistics['sufficient_for_long_context']}")
    return 0 if statistics["sufficient_for_long_context"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
