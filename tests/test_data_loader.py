import pytest

from thelawala_search.config import DataValidationError
from thelawala_search.data_loader import load_dataset, resolve_data_directory


def row(sku, name="Test Oil", price=100, supplier="test"):
    return {
        "sku_id": sku,
        "name": name,
        "brand": "Acme",
        "category": "Oils",
        "size": "1 litre",
        "price": price,
        "supplier": supplier,
        "description": "",
    }


def stock(sku, quantity=5, status="active", updated="2026-01-01T00:00:00+00:00"):
    return {
        "sku_id": sku,
        "stock_qty": quantity,
        "status": status,
        "restock_eta": "",
        "updated_at": updated,
    }


def test_missing_inventory_discontinued_and_invalid_stock_are_excluded(tmp_path, dataset_writer):
    directory = dataset_writer(
        tmp_path / "data",
        [row("valid"), row("missing"), row("discontinued"), row("bad")],
        [
            stock("valid", 5, updated="2026-01-01T00:00:00+00:00"),
            stock("valid", 0, updated="2026-02-01T00:00:00+00:00"),
            stock("discontinued", status="discontinued"),
            stock("bad", quantity="-2"),
        ],
    )
    dataset = load_dataset(directory)
    assert set(dataset.products) == {"valid"}
    assert dataset.products["valid"]["stock_qty"] == 0
    assert dataset.diagnostics["skipped_missing_inventory"] == 1
    assert dataset.diagnostics["skipped_discontinued"] == 1
    assert dataset.diagnostics["invalid_stock_rows"] == 1


def test_duplicate_inventory_uses_latest_valid_timestamp(tmp_path, dataset_writer):
    directory = dataset_writer(
        tmp_path / "data",
        [row("sku")],
        [
            stock("sku", 3, updated="2026-01-01T00:00:00+00:00"),
            stock("sku", 9, updated="2026-02-01T00:00:00+00:00"),
        ],
    )
    dataset = load_dataset(directory)
    assert dataset.products["sku"]["stock_qty"] == 9


def test_sku_identifier_is_preserved_exactly(tmp_path, dataset_writer):
    directory = dataset_writer(
        tmp_path / "data",
        [row(" SKU ")],
        [stock(" SKU ")],
    )
    dataset = load_dataset(directory)
    assert " SKU " in dataset.products
    assert dataset.products[" SKU "]["sku_id"] == " SKU "


def test_mixed_naive_and_aware_inventory_timestamps_are_comparable(tmp_path, dataset_writer):
    directory = dataset_writer(
        tmp_path / "data",
        [row("sku")],
        [
            stock("sku", 3, updated="2026-01-01T00:00:00+00:00"),
            stock("sku", 9, updated="2026-02-01"),
        ],
    )
    assert load_dataset(directory).products["sku"]["stock_qty"] == 9


def test_missing_required_column_is_reported(tmp_path, dataset_writer):
    directory = dataset_writer(tmp_path / "data", [row("sku")], [stock("sku")])
    (directory / "catalog.csv").write_text("sku_id,name\nsku,Oil\n", encoding="utf-8")
    with pytest.raises(DataValidationError, match="missing required columns"):
        load_dataset(directory)


def test_missing_original_data_never_falls_back_to_demo(tmp_path):
    original = tmp_path / "original"
    original.mkdir()
    assert resolve_data_directory("original", original) == original
    with pytest.raises(DataValidationError, match="catalog.csv"):
        load_dataset(original)


def test_missing_supplier_factor_is_rejected(tmp_path, dataset_writer):
    directory = dataset_writer(
        tmp_path / "data",
        [row("sku", supplier="unverified")],
        [stock("sku")],
        factors={"other": 1},
    )
    with pytest.raises(DataValidationError, match="conversion factors"):
        load_dataset(directory)


def test_malformed_logs_are_skipped_and_counted(tmp_path, dataset_writer):
    directory = dataset_writer(tmp_path / "data", [row("sku")], [stock("sku")])
    with (directory / "search_log.jsonl").open("a", encoding="utf-8") as target:
        target.write("{bad json}\n")
    dataset = load_dataset(directory)
    assert dataset.diagnostics["malformed_search_logs"] == 1


def test_demo_inventory_coverage_has_expected_gap(engine):
    assert len(engine.dataset.catalog_rows) == 1100
    assert len(engine.dataset.inventory_rows) == 1070
    assert engine.dataset.diagnostics["skipped_missing_inventory"] == 30
