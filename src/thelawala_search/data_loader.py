"""Validated loading and normalization for catalogue, inventory, and logs."""

import json
import math
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import pandas as pd

from .config import (
    CATALOG_COLUMNS,
    DEMO_DATA_DIR,
    EVENT_COLUMNS,
    INVENTORY_COLUMNS,
    LOG_COLUMNS,
    DataValidationError,
)


@dataclass
class Dataset:
    """Loaded input tables, searchable products, and data-quality diagnostics."""

    directory: Path
    catalog_rows: list[dict[str, str]]
    inventory_rows: list[dict[str, str]]
    latest_inventory: dict[str, dict[str, str]]
    search_logs: list[dict[str, Any]]
    products: dict[str, dict[str, Any]]
    price_factors: dict[str, float]
    diagnostics: dict[str, Any] = field(default_factory=dict)


def _read_csv(path: Path, required: tuple[str, ...]) -> list[dict[str, str]]:
    if not path.is_file():
        raise DataValidationError(f"Required data file is missing: {path}")
    try:
        frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    except (OSError, UnicodeError, pd.errors.ParserError) as error:
        raise DataValidationError(f"Could not read {path.name}: {error}") from error
    missing = [column for column in required if column not in frame.columns]
    if missing:
        raise DataValidationError(
            f"{path.name} is missing required columns: {', '.join(missing)}"
        )
    return frame.to_dict(orient="records")


def _parse_timestamp(value: str) -> Optional[datetime]:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except ValueError:
        return None


def _read_logs(path: Path) -> tuple[list[dict[str, Any]], int]:
    if not path.is_file():
        raise DataValidationError(f"Required data file is missing: {path}")
    logs: list[dict[str, Any]] = []
    malformed = 0
    try:
        with path.open(encoding="utf-8") as source:
            for line in source:
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    malformed += 1
                    continue
                if not isinstance(row, dict) or any(column not in row for column in LOG_COLUMNS):
                    malformed += 1
                    continue
                if not isinstance(row.get("events"), list) or any(
                    not isinstance(event, dict)
                    or any(column not in event for column in EVENT_COLUMNS)
                    for event in row["events"]
                ):
                    malformed += 1
                    continue
                logs.append(row)
    except (OSError, UnicodeError) as error:
        raise DataValidationError(f"Could not read {path.name}: {error}") from error
    return logs, malformed


def load_dataset(directory: Optional[Path] = None) -> Dataset:
    """Load a dataset and exclude listings without trustworthy active inventory."""
    data_dir = Path(directory) if directory is not None else DEMO_DATA_DIR
    catalog = _read_csv(data_dir / "catalog.csv", CATALOG_COLUMNS)
    inventory = _read_csv(data_dir / "inventory.csv", INVENTORY_COLUMNS)
    units_path = data_dir / "price_units.json"
    if not units_path.is_file():
        raise DataValidationError(
            f"Price conversion configuration is missing: {units_path}. "
            "Configure a verified INR factor for every supplier before searching."
        )
    try:
        with units_path.open(encoding="utf-8") as source:
            price_factors = json.load(source)
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise DataValidationError(f"Invalid price_units.json: {error}") from error
    if not isinstance(price_factors, dict):
        raise DataValidationError("price_units.json must contain a supplier-to-factor object.")

    suppliers = {row["supplier"].strip() for row in catalog if row["supplier"].strip()}
    unresolved = sorted(
        supplier
        for supplier in suppliers
        if not isinstance(price_factors.get(supplier), (int, float))
        or not math.isfinite(float(price_factors[supplier]))
        or float(price_factors[supplier]) <= 0
    )
    if unresolved:
        raise DataValidationError(
            "Missing valid INR conversion factors for suppliers: " + ", ".join(unresolved)
        )

    latest_inventory: dict[str, tuple[Optional[datetime], dict[str, str]]] = {}
    raw_inventory_skus = {
        row["sku_id"] for row in inventory if row["sku_id"].strip()
    }
    invalid_stock_rows = 0
    duplicate_inventory_rows = 0
    for row in inventory:
        sku = row["sku_id"]
        if not sku.strip():
            continue
        try:
            stock = int(row["stock_qty"])
            if stock < 0:
                raise ValueError
        except (TypeError, ValueError):
            invalid_stock_rows += 1
            continue
        candidate = (_parse_timestamp(row["updated_at"]), row)
        if sku in latest_inventory:
            duplicate_inventory_rows += 1
            current_timestamp = latest_inventory[sku][0]
            if candidate[0] is not None and (
                current_timestamp is None or candidate[0] > current_timestamp
            ):
                latest_inventory[sku] = candidate
        else:
            latest_inventory[sku] = candidate

    products: dict[str, dict[str, Any]] = {}
    seen_catalog_skus: set[str] = set()
    duplicate_skus = 0
    skipped_discontinued = 0
    skipped_missing_inventory = 0
    skipped_invalid_product = 0
    for row in catalog:
        sku = row["sku_id"]
        if not sku.strip():
            skipped_invalid_product += 1
            continue
        if sku in seen_catalog_skus:
            duplicate_skus += 1
            continue
        seen_catalog_skus.add(sku)
        inventory_entry = latest_inventory.get(sku)
        if inventory_entry is None:
            if sku in raw_inventory_skus:
                skipped_invalid_product += 1
            else:
                skipped_missing_inventory += 1
            continue
        stock_row = inventory_entry[1]
        status = stock_row["status"].strip().casefold()
        if status == "discontinued":
            skipped_discontinued += 1
            continue
        if status != "active":
            skipped_invalid_product += 1
            continue
        try:
            quantity = int(stock_row["stock_qty"])
            price = float(row["price"]) * float(price_factors[row["supplier"].strip()])
            if quantity < 0 or not math.isfinite(price) or price <= 0:
                raise ValueError
        except (KeyError, TypeError, ValueError):
            skipped_invalid_product += 1
            continue
        product = {
            key: row.get(key, "").strip()
            for key in CATALOG_COLUMNS
        }
        product.update(
            sku_id=sku,
            stock_qty=quantity,
            status=status,
            restock_eta=stock_row["restock_eta"].strip(),
            updated_at=stock_row["updated_at"].strip(),
            raw_price=float(row["price"]),
            price=price,
        )
        for key in ("name", "brand", "category", "description"):
            product[key] = " ".join(product[key].split())
        products[sku] = product

    logs, malformed_logs = _read_logs(data_dir / "search_log.jsonl")
    diagnostics = {
        "duplicate_catalog_skus": duplicate_skus,
        "duplicate_inventory_rows": duplicate_inventory_rows,
        "invalid_stock_rows": invalid_stock_rows,
        "skipped_discontinued": skipped_discontinued,
        "skipped_missing_inventory": skipped_missing_inventory,
        "skipped_invalid_product": skipped_invalid_product,
        "malformed_search_logs": malformed_logs,
    }
    return Dataset(
        directory=data_dir,
        catalog_rows=catalog,
        inventory_rows=inventory,
        latest_inventory={
            sku: entry[1] for sku, entry in latest_inventory.items()
        },
        search_logs=logs,
        products=products,
        price_factors={
            key: float(value)
            for key, value in price_factors.items()
            if isinstance(value, (int, float))
        },
        diagnostics=diagnostics,
    )


def resolve_data_directory(mode: str, data_dir: Optional[Path] = None) -> Path:
    """Resolve demo/original inputs without falling back between the two."""
    if mode not in {"demo", "original"}:
        raise DataValidationError("Mode must be either 'demo' or 'original'.")
    if data_dir is not None:
        return Path(data_dir)
    if mode == "demo":
        return DEMO_DATA_DIR
    if mode == "original":
        from .config import ORIGINAL_DATA_DIR

        return ORIGINAL_DATA_DIR
