import csv
import json
from pathlib import Path

import pytest

from thelawala_search.config import DEMO_DATA_DIR
from thelawala_search.engine import SearchEngine


@pytest.fixture(scope="session")
def engine():
    return SearchEngine(DEMO_DATA_DIR)


def write_dataset(
    directory: Path,
    catalog: list[dict[str, object]],
    inventory: list[dict[str, object]],
    logs: list[dict[str, object]] | None = None,
    factors: dict[str, object] | None = None,
) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / "catalog.csv").open("w", newline="", encoding="utf-8") as target:
        writer = csv.DictWriter(
            target,
            fieldnames=("sku_id", "name", "brand", "category", "size", "price", "supplier", "description"),
        )
        writer.writeheader()
        writer.writerows(catalog)
    with (directory / "inventory.csv").open("w", newline="", encoding="utf-8") as target:
        writer = csv.DictWriter(
            target,
            fieldnames=("sku_id", "stock_qty", "status", "restock_eta", "updated_at"),
        )
        writer.writeheader()
        writer.writerows(inventory)
    (directory / "price_units.json").write_text(
        json.dumps(factors or {"test": 1.0}), encoding="utf-8"
    )
    with (directory / "search_log.jsonl").open("w", encoding="utf-8") as target:
        for log in logs or []:
            target.write(json.dumps(log, ensure_ascii=False) + "\n")
    return directory


@pytest.fixture
def dataset_writer():
    return write_dataset
