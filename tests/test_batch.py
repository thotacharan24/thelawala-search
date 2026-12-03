import json

import pytest

from thelawala_search.batch import run
from thelawala_search.config import DataValidationError


def test_batch_preserves_unicode_whitespace_blank_lines_and_order(tmp_path, engine):
    source = tmp_path / "input.txt"
    destination = tmp_path / "nested" / "results.jsonl"
    source.write_text(" milk \nపాలు\n\n   \nfish\n", encoding="utf-8")
    run(source, destination)
    rows = [json.loads(line) for line in destination.read_text(encoding="utf-8").splitlines()]
    assert [row["query"] for row in rows] == [" milk ", "పాలు", "", "   ", "fish"]
    assert all(set(row) == {"query", "results"} for row in rows)
    assert rows[1]["results"] == engine.search("పాలు")
    assert rows[2]["results"] == rows[3]["results"] == rows[4]["results"] == []


def test_batch_output_contains_only_unique_valid_ids(tmp_path, engine):
    source = tmp_path / "queries.txt"
    destination = tmp_path / "out.jsonl"
    source.write_text("milk\n", encoding="utf-8")
    run(source, destination)
    row = json.loads(destination.read_text(encoding="utf-8"))
    assert len(row["results"]) <= 10
    assert len(row["results"]) == len(set(row["results"]))
    assert set(row["results"]) <= set(engine.products)


def test_missing_input_path_is_reported(tmp_path):
    with pytest.raises(FileNotFoundError, match="does not exist"):
        run(tmp_path / "missing.txt", tmp_path / "out.jsonl")


def test_batch_refuses_same_input_and_output_file(tmp_path):
    source = tmp_path / "queries.txt"
    source.write_text("milk\n", encoding="utf-8")
    with pytest.raises(DataValidationError, match="must be different"):
        run(source, source)


def test_batch_original_mode_does_not_fall_back(tmp_path):
    source = tmp_path / "queries.txt"
    source.write_text("milk\n", encoding="utf-8")
    with pytest.raises(DataValidationError, match="catalog.csv"):
        run(source, tmp_path / "out.jsonl", tmp_path / "original", mode="original")


def test_batch_initializes_search_engine_once(tmp_path, monkeypatch):
    import thelawala_search.batch as batch_module

    calls = []
    real_engine = batch_module.SearchEngine

    def counting_engine(*args, **kwargs):
        calls.append(1)
        return real_engine(*args, **kwargs)

    monkeypatch.setattr(batch_module, "SearchEngine", counting_engine)
    source = tmp_path / "queries.txt"
    source.write_text("milk\nrice\nshampoo\n", encoding="utf-8")
    run(source, tmp_path / "out.jsonl")
    assert len(calls) == 1
