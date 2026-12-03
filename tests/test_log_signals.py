from thelawala_search.log_signals import build_query_signals


def event(sku, action="click", source="search", sponsored=False, position=0):
    return {
        "sku_id": sku,
        "action": action,
        "source": source,
        "sponsored": sponsored,
        "position": position,
    }


def test_sponsored_and_browse_events_do_not_contribute():
    logs = [
        {"query": "milk", "session_id": "1", "events": [event("A", sponsored=True)]},
        {"query": "milk", "session_id": "2", "events": [event("A", source="browse")]},
    ]
    assert build_query_signals(logs, {"A"}) == {}


def test_add_to_cart_has_stronger_signal_than_click():
    logs = [
        {"query": "milk", "session_id": "1", "events": [event("A", "click")]},
        {"query": "milk", "session_id": "2", "events": [event("B", "add_to_cart")]},
    ]
    scores = build_query_signals(logs, {"A", "B"})
    assert scores[("milk", "B")] > scores[("milk", "A")]


def test_unknown_skus_and_position_bias_are_handled():
    logs = [
        {"query": "milk", "session_id": "1", "events": [event("A", position=0)]},
        {"query": "milk", "session_id": "2", "events": [event("B", position=8)]},
        {"query": "milk", "session_id": "3", "events": [event("UNKNOWN")]},
    ]
    scores = build_query_signals(logs, {"A", "B"})
    assert scores[("milk", "A")] > scores[("milk", "B")]
    assert all(sku != "UNKNOWN" for _, sku in scores)


def test_repeated_actions_are_capped_per_session():
    log = {
        "query": "milk",
        "session_id": "1",
        "events": [event("A", "add_to_cart") for _ in range(10)],
    }
    assert build_query_signals([log], {"A"})[("milk", "A")] == 3.0
