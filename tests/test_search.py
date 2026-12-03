import pytest

from thelawala_search.aliases import normalize_text
from thelawala_search.engine import search
from thelawala_search.query_parser import parse_pack_size, parse_query


def test_empty_and_whitespace_queries(engine):
    assert engine.search("") == []
    assert engine.search(" \t ") == []
    assert engine.search(None) == []


def test_limit_uniqueness_validity_and_determinism(engine):
    results = engine.search("milk", limit=50)
    assert 1 <= len(results) <= 10
    assert len(results) == len(set(results))
    assert set(results) <= set(engine.products)
    assert results == engine.search("milk", limit=50)


@pytest.mark.parametrize(
    ("query", "sku"),
    [
        ("paalu", "DEMO0000"),
        ("పాలు", "DEMO0000"),
        ("दूध", "DEMO0000"),
        ("kandi pappu", "DEMO0006"),
        ("కంది పప్పు", "DEMO0006"),
        ("arhar dal", "DEMO0006"),
        ("పెరుగు", "DEMO0005"),
        ("dahi", "DEMO0005"),
        ("munagakaya", "DEMO0016"),
        ("మునగకాయ", "DEMO0016"),
        ("eggplant", "DEMO0015"),
        ("aubergine", "DEMO0015"),
        ("red lentils", "DEMO0007"),
        ("panner", "DEMO0004"),
    ],
)
def test_aliases_return_expected_real_catalogue_items(engine, query, sku):
    assert sku in engine.search(query)


def test_aliases_are_whole_word_and_case_insensitive():
    assert normalize_text("PAALU") == "milk"
    assert normalize_text("expaalu") != "exmilk"
    assert normalize_text("MILK") == "milk"
    assert normalize_text("red-lentils") == "masoor dal"


def test_partial_chocolate_typo_retrieves_chocolate_milk(engine):
    results = engine.search("MILK CHOCOLAATE")
    assert results
    assert results[0] == "DEMO0002"


def test_generic_milk_prefers_regular_liquid(engine):
    results = engine.search("milk")
    names = [engine.products[sku]["name"].casefold() for sku in results]
    regular_positions = [index for index, name in enumerate(names) if name == "milk"]
    variant_positions = [
        index for index, name in enumerate(names)
        if "chocolate" in name or "powder" in name
    ]
    assert regular_positions
    if variant_positions:
        assert min(regular_positions) < min(variant_positions)


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("milk 1 litre", ("milk", 1000.0, "volume")),
        ("oil 500ml", ("oil", 500.0, "volume")),
        ("atta 5kg", ("atta", 5000.0, "mass")),
        ("eggs 4 pcs", ("eggs", 4.0, "count")),
    ],
)
def test_query_parser_extracts_size(query, expected):
    intent = parse_query(query)
    assert intent.terms[0] == expected[0]
    assert intent.pack_size is not None
    assert intent.pack_size.amount == expected[1]
    assert intent.pack_size.dimension == expected[2]


def test_pack_size_parser_normalizes_units():
    assert parse_pack_size("5 kg") == parse_pack_size("5000 g")
    assert parse_pack_size("1L") == parse_pack_size("1000 ml")
    assert parse_pack_size("4 pcs") == parse_pack_size("4 pieces")


def test_compatible_pack_preference_and_incompatible_dimensions(engine):
    results = engine.search("atta 5kg")
    assert results[0] == "DEMO0013"
    assert parse_pack_size("500 ml").dimension != parse_pack_size("500 g").dimension


def test_budget_is_a_hard_inclusive_filter(engine):
    results = engine.search("oil under 200")
    assert results
    assert all(engine.products[sku]["price"] <= 200 for sku in results)
    assert parse_query("milk less than 80").maximum_price == 80
    assert parse_query("oil within 200").maximum_price == 200
    between = parse_query("products between 100 and 200")
    assert (between.minimum_price, between.maximum_price) == (100, 200)
    assert between.terms == ()
    broad_budget = engine.search("products between 100 and 200")
    assert broad_budget
    assert all(100 <= engine.products[sku]["price"] <= 200 for sku in broad_budget)


def test_supplier_price_conversion_is_applied(engine):
    product = engine.products["DEMO0002"]
    assert product["raw_price"] == 5500
    assert product["price"] == pytest.approx(55)


def test_explicit_brand_intent_and_partial_catalogue_brand(engine):
    results = engine.search("godavari milk")
    assert results[0] == "DEMO0000"
    assert engine.products[results[0]]["brand"] == "Godavari Dairy"
    assert engine.search("deccan gold oil")[0] in {"DEMO0010", "DEMO0011"}


def test_cheapest_products_sort_by_normalized_price_in_stock_tier(engine):
    results = engine.search("cheapest milk")
    available = [sku for sku in results if engine.products[sku]["stock_qty"] > 0]
    prices = [engine.products[sku]["price"] for sku in available]
    assert prices == sorted(prices)


def test_out_of_stock_follows_available_and_includes_eta(engine):
    results = engine.search("milk")
    out_of_stock = [
        index for index, sku in enumerate(results) if engine.products[sku]["stock_qty"] == 0
    ]
    if out_of_stock:
        assert all(
            engine.products[sku]["stock_qty"] > 0
            for sku in results[: min(out_of_stock)]
        )
    product = engine.products["DEMO0018"]
    assert product["restock_eta"] == "2027-01-15"


def test_discontinued_sku_is_never_searchable(engine):
    assert "DEMO0019" not in engine.products
    assert "DEMO0019" not in engine.search("milk")


@pytest.mark.parametrize("query", ["fish", "phone recharge", "xyz123random", "zzzxqv"])
def test_unsupported_queries_return_no_results(engine, query):
    assert engine.search(query) == []


def test_public_module_search_uses_local_demo_data():
    assert search("rice")
