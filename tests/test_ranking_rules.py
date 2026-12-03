from thelawala_search.engine import SearchEngine


def catalog_item(sku, name, brand, size="1 litre", price=100):
    return {
        "sku_id": sku,
        "name": name,
        "brand": brand,
        "category": "Dairy & Eggs",
        "size": size,
        "price": price,
        "supplier": "test",
        "description": "",
    }


def inventory_item(sku, quantity=10, status="active"):
    return {
        "sku_id": sku,
        "stock_qty": quantity,
        "status": status,
        "restock_eta": "2027-01-01" if quantity == 0 else "",
        "updated_at": "2026-01-01T00:00:00Z",
    }


def test_requested_brand_yields_to_availability_then_wins_within_tier(tmp_path, dataset_writer):
    catalog = [
        catalog_item("A_AVAILABLE", "Oil", "Acme"),
        catalog_item("B_REQUESTED", "Oil", "Requested Brand", "500 ml"),
        catalog_item("C_REQUESTED", "Oil", "Requested Brand"),
    ]
    inventory = [
        inventory_item("A_AVAILABLE", 5),
        inventory_item("B_REQUESTED", 0),
        inventory_item("C_REQUESTED", 4),
    ]
    directory = dataset_writer(tmp_path / "data", catalog, inventory)
    engine = SearchEngine(directory)
    results = engine.search("requested brand oil")
    assert results[0] == "C_REQUESTED"
    assert results.index("A_AVAILABLE") < results.index("B_REQUESTED")


def test_nearest_compatible_pack_is_preferred_and_far_packs_remain(tmp_path, dataset_writer):
    catalog = [
        catalog_item("NEAR", "Milk", "Acme", "700 ml"),
        catalog_item("FAR", "Milk", "Acme", "1 litre"),
        catalog_item("INCOMPATIBLE", "Milk", "Acme", "700 g"),
    ]
    inventory = [inventory_item(item["sku_id"]) for item in catalog]
    directory = dataset_writer(tmp_path / "data", catalog, inventory)
    engine = SearchEngine(directory)
    results = engine.search("milk 750ml")
    assert results[0] == "NEAR"
    assert "FAR" in results
    assert "INCOMPATIBLE" in results
    assert results.index("FAR") < results.index("INCOMPATIBLE")


def test_identical_name_brand_and_size_duplicates_collapse(tmp_path, dataset_writer):
    catalog = [
        catalog_item("SKU_A", "Milk", "Acme"),
        catalog_item("SKU_B", " milk ", " acme ", "1000 ml"),
    ]
    inventory = [inventory_item("SKU_A"), inventory_item("SKU_B")]
    directory = dataset_writer(tmp_path / "data", catalog, inventory)
    engine = SearchEngine(directory)
    assert len(engine.search("milk")) == 1


def test_small_private_label_preference_only_breaks_relevant_tie(tmp_path, dataset_writer):
    catalog = [
        catalog_item("SKU_Z", "Milk", "Other Brand"),
        catalog_item("SKU_A", "Milk", "Thela Fresh"),
    ]
    inventory = [inventory_item("SKU_Z"), inventory_item("SKU_A")]
    directory = dataset_writer(tmp_path / "data", catalog, inventory)
    engine = SearchEngine(directory)
    assert engine.search("milk")[0] == "SKU_A"


def test_historical_organic_cart_signal_breaks_a_relevance_tie(tmp_path, dataset_writer):
    catalog = [
        catalog_item("SKU_A", "Milk", "Acme"),
        catalog_item("SKU_B", "Milk", "Other"),
    ]
    inventory = [inventory_item("SKU_A"), inventory_item("SKU_B")]
    logs = [
        {
            "ts": "2026-01-01T00:00:00Z",
            "session_id": "session-1",
            "query": "milk",
            "results_count": 2,
            "events": [
                {
                    "sku_id": "SKU_B",
                    "action": "add_to_cart",
                    "source": "search",
                    "position": 0,
                    "sponsored": False,
                }
            ],
        }
    ]
    directory = dataset_writer(tmp_path / "data", catalog, inventory, logs=logs)
    engine = SearchEngine(directory)
    assert engine.search("milk")[0] == "SKU_B"
