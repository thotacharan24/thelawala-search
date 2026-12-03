"""Bounded organic query-to-product search-history signals."""

import math
from collections import defaultdict
from typing import Any

from .aliases import normalize_text


def build_query_signals(
    logs: list[dict[str, Any]], valid_skus: set[str]
) -> dict[tuple[str, str], float]:
    """Aggregate position-discounted organic actions, capped per session."""
    per_session: dict[tuple[str, str, str], float] = defaultdict(float)
    for row in logs:
        query = normalize_text(row.get("query", ""))
        session_id = str(row.get("session_id", ""))
        if not query:
            continue
        for event in row.get("events", []):
            sku = event.get("sku_id")
            action = event.get("action")
            if (
                sku not in valid_skus
                or event.get("source") != "search"
                or event.get("sponsored") is not False
                or action not in {"click", "add_to_cart"}
            ):
                continue
            try:
                position = max(0, int(event.get("position", 0)))
            except (TypeError, ValueError):
                position = 0
            weight = 3.0 if action == "add_to_cart" else 1.0
            discounted = weight / math.log2(position + 2)
            per_session[(query, sku, session_id)] += discounted

    scores: dict[tuple[str, str], float] = defaultdict(float)
    for (query, sku, _session), value in per_session.items():
        scores[(query, sku)] += min(value, 3.0)
    return dict(scores)
