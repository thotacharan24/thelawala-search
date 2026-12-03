"""Reproducible, explicitly synthetic grocery data generation."""

import csv
import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SUPPLIERS = ("thela_direct", "local_vendor", "metro_feed")
PRICE_FACTORS = {"thela_direct": 1.0, "local_vendor": 1.0, "metro_feed": 0.01}
QUERY_EXAMPLES = (
    "milk", "rice", "shampoo", "paalu", "दूध", "పాలు", "పెరుగు",
    "kandi pappu", "munagakaya", "panner", "MILK CHOCOLAATE",
    "godavari milk", "deccan gold oil", "oil under 200", "ghee under 500",
    "atta 5kg", "cheap rice", "eggplant", "red lentils", "fish",
    "phone recharge", "xyz123random",
)

SEED_PRODUCTS = [
    ("Milk", "Godavari Dairy", "Dairy & Eggs", "1 litre", 60, "thela_direct"),
    ("Milk", "Thela Fresh", "Dairy & Eggs", "500 ml", 30, "local_vendor"),
    ("Chocolate Milk", "Godavari Dairy", "Dairy & Eggs", "500 ml", 55, "metro_feed"),
    ("Milk Powder", "Thela Select", "Dairy & Eggs", "1 kg", 350, "thela_direct"),
    ("Paneer", "Thela Fresh", "Dairy & Eggs", "200 g", 90, "local_vendor"),
    ("Curd", "Godavari Dairy", "Dairy & Eggs", "500 g", 40, "metro_feed"),
    ("Toor Dal", "Thela Select", "Rice & Dal", "1 kg", 150, "thela_direct"),
    ("Masoor Dal", "Thela Select", "Rice & Dal", "1 kg", 100, "local_vendor"),
    ("Rice", "Thela Select", "Rice & Dal", "1 kg", 65, "metro_feed"),
    ("Rice", "Local Farm", "Rice & Dal", "5 kg", 300, "thela_direct"),
    ("Sunflower Oil", "Deccan Gold", "Oils & Ghee", "1 litre", 140, "local_vendor"),
    ("Sunflower Oil", "Thela Select", "Oils & Ghee", "2 litre", 260, "metro_feed"),
    ("Ghee", "Deccan Gold", "Oils & Ghee", "500 ml", 350, "thela_direct"),
    ("Atta", "Thela Select", "Atta", "5 kg", 240, "local_vendor"),
    ("Atta", "Local Farm", "Atta", "1 kg", 55, "metro_feed"),
    ("Brinjal", "Local Farm", "Vegetables", "500 g", 25, "thela_direct"),
    ("Drumstick", "Local Farm", "Vegetables", "250 g", 30, "local_vendor"),
    ("Shampoo", "Demo Brand", "Personal Care", "200 ml", 110, "metro_feed"),
    ("Milk", "Demo Brand", "Dairy & Eggs", "1 litre", 55, "thela_direct"),
    ("Milk", "Old Brand", "Dairy & Eggs", "1 litre", 50, "local_vendor"),
    ("Basmati Rice", "Thela Select", "Rice & Dal", "1 kg", 110, "thela_direct"),
    ("Groundnut Oil", "Deccan Gold", "Oils & Ghee", "1 litre", 180, "local_vendor"),
    ("Organic Curd", "Thela Fresh", "Dairy & Eggs", "400 g", 48, "metro_feed"),
    ("Eggs", "Farm Basket", "Dairy & Eggs", "6 pcs", 54, "thela_direct"),
    ("Tomato", "Local Farm", "Vegetables", "500 g", 32, "local_vendor"),
]

PRODUCT_FAMILIES = [
    ("Milk", "Dairy & Eggs", 60, ("500 ml", "1 litre", "2 litre")),
    ("Chocolate Milk", "Dairy & Eggs", 55, ("200 ml", "500 ml", "1 litre")),
    ("Milk Powder", "Dairy & Eggs", 350, ("200 g", "500 g", "1 kg")),
    ("Curd", "Dairy & Eggs", 40, ("200 g", "500 g", "1 kg")),
    ("Paneer", "Dairy & Eggs", 90, ("200 g", "500 g", "1 kg")),
    ("Toor Dal", "Rice & Dal", 150, ("500 g", "1 kg", "2 kg")),
    ("Masoor Dal", "Rice & Dal", 100, ("500 g", "1 kg", "2 kg")),
    ("Rice", "Rice & Dal", 65, ("1 kg", "5 kg", "10 kg")),
    ("Basmati Rice", "Rice & Dal", 110, ("1 kg", "5 kg", "10 kg")),
    ("Atta", "Atta", 55, ("1 kg", "5 kg", "10 kg")),
    ("Sunflower Oil", "Oils & Ghee", 140, ("500 ml", "1 litre", "2 litre")),
    ("Groundnut Oil", "Oils & Ghee", 180, ("500 ml", "1 litre", "2 litre")),
    ("Ghee", "Oils & Ghee", 350, ("200 ml", "500 ml", "1 litre")),
    ("Shampoo", "Personal Care", 110, ("100 ml", "200 ml", "500 ml")),
    ("Brinjal", "Vegetables", 25, ("250 g", "500 g", "1 kg")),
    ("Drumstick", "Vegetables", 30, ("250 g", "500 g", "1 kg")),
    ("Tomato", "Vegetables", 32, ("500 g", "1 kg", "2 kg")),
    ("Onion", "Vegetables", 36, ("500 g", "1 kg", "5 kg")),
    ("Potato", "Vegetables", 30, ("500 g", "1 kg", "5 kg")),
    ("Banana", "Fruits", 45, ("6 pcs", "12 pcs", "1 kg")),
    ("Apple", "Fruits", 140, ("500 g", "1 kg", "2 kg")),
    ("Toothpaste", "Personal Care", 80, ("100 g", "150 g", "200 g")),
    ("Dishwash Liquid", "Household", 95, ("250 ml", "500 ml", "1 litre")),
    ("Tea", "Beverages", 160, ("250 g", "500 g", "1 kg")),
    ("Coffee", "Beverages", 220, ("100 g", "200 g", "500 g")),
    ("Salt", "Staples", 22, ("500 g", "1 kg", "2 kg")),
    ("Sugar", "Staples", 45, ("1 kg", "2 kg", "5 kg")),
    ("Chana Dal", "Rice & Dal", 95, ("500 g", "1 kg", "2 kg")),
]
BRANDS = (
    "Thela Select", "Thela Fresh", "Godavari Dairy", "Deccan Gold",
    "Local Farm", "Farm Basket", "Demo Brand", "Synthetic Foods",
    "Green Valley Demo", "Daily Needs Demo",
)
DESCRIPTORS = ("Classic", "Premium", "Daily", "Family Pack", "Select", "Fresh", "Value")
QUALIFIERS = (
    "Traditional", "Organic", "Farmhouse", "Whole Grain", "Fortified",
    "Low Fat", "Unsweetened", "Long Grain", "Cold Pressed", "Rich Taste",
    "Everyday", "Natural", "Pure", "Family Choice", "Harvest",
)


def _catalog_rows(product_count: int, seed: int) -> list[dict[str, object]]:
    rng = random.Random(seed)
    rows: list[dict[str, object]] = []
    for index, seed_row in enumerate(SEED_PRODUCTS[:product_count]):
        name, brand, category, size, price, supplier = seed_row
        rows.append(
            {
                "sku_id": f"DEMO{index:04d}",
                "name": name,
                "brand": brand,
                "category": category,
                "size": size,
                "price": price / PRICE_FACTORS[supplier],
                "supplier": supplier,
                "description": "",
            }
        )

    generated_index = len(rows)
    seen_combinations: set[tuple[str, str, str]] = set()
    while len(rows) < product_count:
        family_index = (generated_index - len(SEED_PRODUCTS)) % len(PRODUCT_FAMILIES)
        name, category, base_price, sizes = PRODUCT_FAMILIES[family_index]
        brand = BRANDS[(generated_index // 3 + family_index) % len(BRANDS)]
        size = sizes[(generated_index // 7 + family_index) % len(sizes)]
        descriptor = DESCRIPTORS[(generated_index // 11 + family_index) % len(DESCRIPTORS)]
        qualifier = QUALIFIERS[(generated_index // 13 + family_index) % len(QUALIFIERS)]
        product_name = (
            name
            if generated_index % 4 == 0
            else f"{descriptor} {qualifier} {name}"
        )
        combination = (product_name.casefold(), brand.casefold(), size.casefold())
        if combination in seen_combinations:
            generated_index += 1
            continue
        seen_combinations.add(combination)
        supplier = SUPPLIERS[generated_index % len(SUPPLIERS)]
        parsed_count = int("2" in size or "5" in size or "10" in size)
        base = base_price * (1.0 + ((generated_index % 9) - 4) * 0.035)
        if parsed_count:
            base *= 1.3
        rows.append(
            {
                "sku_id": f"DEMO{len(rows):04d}",
                "name": product_name.upper() if generated_index % 97 == 0 else product_name,
                "brand": brand,
                "category": category,
                "size": size,
                "price": round(base / PRICE_FACTORS[supplier], 2),
                "supplier": supplier,
                "description": "" if generated_index % 13 == 0 else f"{descriptor} {qualifier} {name} grocery product",
            }
        )
        generated_index += 1
    return rows


def generate_demo_data(
    output_dir: Optional[Path] = None,
    *,
    product_count: int = 1100,
    inventory_count: int = 1070,
    search_count: int = 6500,
    seed: int = 20261203,
    include_discontinued: bool = True,
) -> Path:
    """Write deterministic synthetic CSV, JSONL, and supplier-unit configuration."""
    if (
        product_count < 1
        or not 0 <= inventory_count <= product_count
        or search_count < 0
        or (search_count > 0 and inventory_count < 1)
    ):
        raise ValueError("Counts must be positive, with inventory_count <= product_count.")
    destination = Path(output_dir) if output_dir else PROJECT_ROOT / "data" / "demo"
    destination.mkdir(parents=True, exist_ok=True)
    products = _catalog_rows(product_count, seed)
    catalog_fields = ("sku_id", "name", "brand", "category", "size", "price", "supplier", "description")
    with (destination / "catalog.csv").open("w", newline="", encoding="utf-8") as target:
        writer = csv.DictWriter(target, fieldnames=catalog_fields)
        writer.writeheader()
        writer.writerows(products)

    rng = random.Random(seed + 1)
    inventory_fields = ("sku_id", "stock_qty", "status", "restock_eta", "updated_at")
    with (destination / "inventory.csv").open("w", newline="", encoding="utf-8") as target:
        writer = csv.DictWriter(target, fieldnames=inventory_fields)
        writer.writeheader()
        for index, product in enumerate(products[:inventory_count]):
            status = (
                "discontinued"
                if include_discontinued and index == 19
                else "active"
            )
            quantity = 0 if index == 18 or (index > 24 and index % 29 == 0) else rng.randint(1, 60)
            eta = "2027-01-15" if quantity == 0 and index == 18 else ""
            updated = "2026-12-01T10:00:00+00:00"
            writer.writerow(
                {
                    "sku_id": product["sku_id"],
                    "stock_qty": quantity,
                    "status": status,
                    "restock_eta": eta,
                    "updated_at": updated,
                }
            )

    notes = {
        **PRICE_FACTORS,
        "_notice": "Synthetic demo conversion factors only; not verified company supplier units.",
        "_rules": {
            "thela_direct": "Raw synthetic prices are INR.",
            "local_vendor": "Raw synthetic prices are INR.",
            "metro_feed": "Raw synthetic prices are paise and multiplied by 0.01 to obtain INR.",
        },
    }
    (destination / "price_units.json").write_text(
        json.dumps(notes, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    now = datetime(2026, 12, 1, tzinfo=timezone.utc)
    query_pool = list(QUERY_EXAMPLES) + [
        "cheap milk", "rice under 150", "paneer", "toor dal", "curd",
        "sunflower oil", "groundnut oil", "tomato", "onion", "potato",
        "milk 1 litre", "atta 5 kg", "chocolate milk", "brinjal",
    ]
    with (destination / "search_log.jsonl").open("w", encoding="utf-8") as target:
        for index in range(search_count):
            query = query_pool[index % len(query_pool)]
            session = f"DEMOSESSION{index // 3:05d}"
            events: list[dict[str, object]] = []
            if index % 5 in (0, 1):
                matched = [product for product in products[:inventory_count] if query.split()[0].casefold() in str(product["name"]).casefold()]
                if matched:
                    chosen = matched[index % len(matched)]
                    events.append(
                        {
                            "sku_id": chosen["sku_id"],
                            "action": "add_to_cart" if index % 5 == 0 else "click",
                            "source": "search",
                            "position": index % 6,
                            "sponsored": False,
                        }
                    )
            elif index % 5 == 2:
                events.append(
                    {
                        "sku_id": products[index % inventory_count]["sku_id"],
                        "action": "click",
                        "source": "search",
                        "position": 0,
                        "sponsored": True,
                    }
                )
            elif index % 5 == 3:
                events.append(
                    {
                        "sku_id": products[index % inventory_count]["sku_id"],
                        "action": "click",
                        "source": "browse",
                        "position": 0,
                        "sponsored": False,
                    }
                )
            zero_results = query in {"fish", "phone recharge", "xyz123random"} or index % 101 == 0
            row = {
                "ts": (now + timedelta(seconds=index * 7)).isoformat(),
                "session_id": session,
                "query": query,
                "results_count": 0 if zero_results else rng.randint(1, 10),
                "events": events,
            }
            target.write(json.dumps(row, ensure_ascii=False) + "\n")
    return destination


if __name__ == "__main__":
    print(f"Generated synthetic demo data in {generate_demo_data()}")
