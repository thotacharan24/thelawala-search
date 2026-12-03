"""Dataset quality analysis and text report generation."""

import argparse
import math
import statistics
from collections import Counter
from pathlib import Path
from typing import Optional

from .aliases import normalize_text
from .config import OUTPUT_DIR, PROJECT_ROOT, DataValidationError
from .data_loader import load_dataset, resolve_data_directory
from .query_parser import parse_pack_size


def build_report(data_dir: Optional[Path] = None, mode: str = "demo") -> str:
    """Return a report derived from the selected dataset, never inferred company facts."""
    dataset = load_dataset(resolve_data_directory(mode, data_dir))
    catalog = dataset.catalog_rows
    raw_inventory = dataset.inventory_rows
    inventory = list(dataset.latest_inventory.values())
    logs = dataset.search_logs
    source_label = "synthetic demo data" if mode == "demo" else "original-data directory"
    try:
        data_directory = dataset.directory.resolve().relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        data_directory = "external directory (path omitted)"
    sku_counts = Counter(row["sku_id"] for row in catalog)
    inventory_counts = Counter(row["sku_id"] for row in raw_inventory)
    duplicates = Counter(
        (
            normalize_text(row["name"]),
            normalize_text(row["brand"]),
            _pack_signature(row["size"]),
        )
        for row in catalog
    )
    duplicate_products = sum(count - 1 for count in duplicates.values() if count > 1)
    missing_values = {
        column: sum(not str(row.get(column, "")).strip() for row in catalog)
        for column in catalog[0]
    } if catalog else {}
    converted_prices: dict[str, list[float]] = {}
    raw_prices: dict[str, list[float]] = {}
    invalid_prices = 0
    for row in catalog:
        supplier = row["supplier"].strip()
        try:
            raw = float(row["price"])
            converted = raw * dataset.price_factors[supplier]
            if not math.isfinite(raw) or raw <= 0:
                raise ValueError
        except (KeyError, TypeError, ValueError):
            invalid_prices += 1
            continue
        raw_prices.setdefault(supplier, []).append(raw)
        converted_prices.setdefault(supplier, []).append(converted)

    missing_inventory = sorted(set(sku_counts) - set(inventory_counts))
    discontinued = sum(
        row["status"].strip().casefold() == "discontinued" for row in inventory
    )
    active_rows = [
        row for row in inventory if row["status"].strip().casefold() == "active"
    ]
    invalid_stock = dataset.diagnostics["invalid_stock_rows"]
    active_oos = sum(
        _valid_stock(row.get("stock_qty", ""))
        and int(row["stock_qty"]) == 0
        for row in active_rows
    )
    available = sum(
        _valid_stock(row.get("stock_qty", ""))
        and int(row["stock_qty"]) > 0
        for row in active_rows
    )
    restock_dates = sum(bool(row.get("restock_eta", "").strip()) for row in inventory)
    unknown_refs = 0
    organic_clicks = organic_carts = sponsored = browse = 0
    valid_skus = set(sku_counts)
    for row in logs:
        for event in row.get("events", []):
            if event.get("sku_id") not in valid_skus:
                unknown_refs += 1
            if event.get("sponsored") is True:
                sponsored += 1
            if event.get("source") == "browse":
                browse += 1
            if event.get("source") == "search" and event.get("sponsored") is False:
                organic_clicks += event.get("action") == "click"
                organic_carts += event.get("action") == "add_to_cart"
    zero_results = sum(
        str(row.get("results_count", "")) == "0" or row.get("results_count") == 0
        for row in logs
    )

    lines = [
        f"Dataset source: {source_label}",
        f"Data directory: {data_directory}",
        "",
        "Record counts",
        f"  Catalogue records: {len(catalog)}",
        f"  Unique SKU IDs: {len(sku_counts)}",
        f"  Inventory records: {len(raw_inventory)}",
        f"  Search log records: {len(logs)}",
        "",
        "Catalogue quality",
        f"  Duplicate SKU IDs beyond first record: {sum(count - 1 for count in sku_counts.values() if count > 1)}",
        f"  Duplicate normalized name/brand/size listings beyond first: {duplicate_products}",
        "  Missing values by catalogue field: "
        + (", ".join(f"{key}={value}" for key, value in missing_values.items()) or "none"),
        f"  Invalid or negative prices: {invalid_prices}",
        "",
        "Supplier prices (normalized INR; factors from this dataset's price_units.json)",
    ]
    for supplier in sorted(raw_prices):
        raw = raw_prices[supplier]
        normalized = converted_prices[supplier]
        median = statistics.median(normalized)
        potential_issue = median > 50000 or (0 < median < 0.1)
        lines.append(
            f"  {supplier}: raw min/median/max={min(raw):.2f}/{statistics.median(raw):.2f}/{max(raw):.2f}; "
            f"INR min/median/max={min(normalized):.2f}/{median:.2f}/{max(normalized):.2f}; "
            f"potential unit anomaly={'yes' if potential_issue else 'not detected'}"
        )
    lines.extend(
        [
            "  Supplier factors are configuration, not independent verification.",
            "",
            "Inventory and availability",
            f"  Missing inventory records: {len(missing_inventory)}",
            f"  Duplicate inventory rows resolved: {dataset.diagnostics['duplicate_inventory_rows']}",
            f"  Discontinued inventory records: {discontinued}",
            f"  Active out-of-stock records: {active_oos}",
            f"  Active available records: {available}",
            f"  Records with restock dates: {restock_dates}",
            f"  Invalid stock quantities: {invalid_stock}",
            f"  Excluded discontinued products: {dataset.diagnostics['skipped_discontinued']}",
            f"  Excluded missing-inventory products: {dataset.diagnostics['skipped_missing_inventory']}",
            f"  Excluded invalid/unresolved products: {dataset.diagnostics['skipped_invalid_product']}",
            "",
            "Search history",
            f"  Organic search clicks: {organic_clicks}",
            f"  Organic search add-to-cart events: {organic_carts}",
            f"  Sponsored events: {sponsored}",
            f"  Browse events: {browse}",
            f"  Unknown SKU references in events: {unknown_refs}",
            f"  Historical zero-result records: {zero_results}",
            f"  Historical zero-result rate: {zero_results / len(logs):.2%}" if logs else "  Historical zero-result rate: n/a",
            f"  Malformed search log records: {dataset.diagnostics['malformed_search_logs']}",
            "",
            "Inventory duplicate policy: latest valid ISO updated_at wins; if timestamps are "
            "unavailable, the first valid row is retained.",
            "Listing policy: discontinued, invalid-stock, and missing-inventory SKUs are excluded "
            "from customer search; exact normalized name/brand/size duplicates collapse at result time.",
        ]
    )
    return "\n".join(lines) + "\n"


def _pack_signature(value: str) -> object:
    parsed = parse_pack_size(value)
    return (parsed.amount, parsed.dimension) if parsed else normalize_text(value)


def _valid_stock(value: object) -> bool:
    try:
        return int(str(value)) >= 0
    except (TypeError, ValueError):
        return False


def write_report(data_dir: Optional[Path] = None, output: Optional[Path] = None, mode: str = "demo") -> Path:
    destination = Path(output) if output else OUTPUT_DIR / "data_analysis.txt"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(build_report(data_dir, mode), encoding="utf-8")
    return destination


def main() -> int:
    parser = argparse.ArgumentParser(description="Analyze grocery input data and report data quality.")
    parser.add_argument("--mode", choices=("demo", "original"), default="demo")
    parser.add_argument("--data-dir", type=Path, default=None)
    parser.add_argument("--output", type=Path, default=OUTPUT_DIR / "data_analysis.txt")
    args = parser.parse_args()
    try:
        destination = write_report(args.data_dir, args.output, args.mode)
    except (OSError, DataValidationError) as error:
        parser.exit(2, f"Data analysis failed: {error}\n")
    print(f"Wrote {destination}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
