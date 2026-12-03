"""Parse product intent and explicit price and pack-size constraints."""

import re
from dataclasses import dataclass
from typing import Optional, Sequence

from .aliases import normalize_text, tokenize

SIZE_PATTERN = re.compile(
    r"(?<!\w)(\d+(?:\.\d+)?)\s*(kilograms?|kgs?|kg|grams?|grms?|g|"
    r"litres?|liters?|ltr|ltrs?|l|ml|millilitres?|milliliters?|"
    r"pieces?|pcs?|counts?)(?!\w)",
    re.IGNORECASE,
)
STOPWORDS = {"cheap", "cheapest", "under", "below", "less", "than", "within",
             "upto", "up", "to", "between", "and", "price", "rupees", "rs",
             "product", "products", "item", "items"}


@dataclass(frozen=True)
class PackSize:
    """A normalized pack quantity and its comparable dimension."""

    amount: float
    dimension: str


@dataclass(frozen=True)
class SearchIntent:
    """Structured interpretation of a customer query."""

    original: str
    normalized_query: str
    terms: tuple[str, ...]
    brand: Optional[str]
    minimum_price: Optional[float]
    maximum_price: Optional[float]
    pack_size: Optional[PackSize]
    cheapest: bool


def parse_pack_size(value: str) -> Optional[PackSize]:
    """Parse a single mass, volume, or item-count size into a base unit."""
    match = SIZE_PATTERN.search(normalize_text(value))
    if not match:
        return None
    amount = float(match.group(1))
    unit = match.group(2).casefold()
    if unit in {"kg", "kgs", "kilogram", "kilograms"}:
        return PackSize(amount * 1000, "mass")
    if unit in {"g", "gram", "grams", "grm", "grms"}:
        return PackSize(amount, "mass")
    if unit in {"l", "ltr", "ltrs", "litre", "litres", "liter", "liters"}:
        return PackSize(amount * 1000, "volume")
    if unit in {"ml", "millilitre", "millilitres", "milliliter", "milliliters"}:
        return PackSize(amount, "volume")
    return PackSize(amount, "count")


def _extract_budget(query: str) -> tuple[Optional[float], Optional[float], str]:
    text = query
    between = re.search(
        r"\bbetween\s*₹?\s*(\d+(?:\.\d+)?)\s*(?:and|to|-)\s*₹?\s*(\d+(?:\.\d+)?)",
        text,
    )
    if between:
        low, high = sorted((float(between.group(1)), float(between.group(2))))
        return low, high, text[: between.start()] + " " + text[between.end() :]

    maximum = re.search(
        r"\b(?:under|below|less\s+than|within|upto|up\s+to)\s*₹?\s*(\d+(?:\.\d+)?)",
        text,
    )
    if maximum:
        return None, float(maximum.group(1)), text[: maximum.start()] + " " + text[maximum.end() :]
    return None, None, text


def _extract_brand(text: str, known_brands: Sequence[str]) -> tuple[Optional[str], str]:
    normalized_brands = sorted(
        ((normalize_text(brand), brand) for brand in known_brands if brand),
        key=lambda item: len(item[0]),
        reverse=True,
    )
    for normalized, original in normalized_brands:
        match = re.search(r"(?<!\w)" + re.escape(normalized) + r"(?!\w)", text)
        if match:
            return normalize_text(original), text[: match.start()] + " " + text[match.end() :]
    token_owners: dict[str, set[str]] = {}
    for normalized, _original in normalized_brands:
        for token in normalized.split():
            if len(token) >= 4:
                token_owners.setdefault(token, set()).add(normalized)
    partials = sorted(
        (
            (token, next(iter(owners)))
            for token, owners in token_owners.items()
            if len(owners) == 1
        ),
        key=lambda item: (-len(item[0]), item[0]),
    )
    for token, normalized in partials:
        match = re.search(r"(?<!\w)" + re.escape(token) + r"(?!\w)", text)
        if match:
            return normalized, text[: match.start()] + " " + text[match.end() :]
    return None, text


def parse_query(query: str, known_brands: Sequence[str] = ()) -> SearchIntent:
    """Parse supported constraints while preserving the original query text."""
    normalized = normalize_text(query)
    minimum, maximum, remaining = _extract_budget(normalized)
    size_match = SIZE_PATTERN.search(remaining)
    pack_size = parse_pack_size(size_match.group(0)) if size_match else None
    if size_match:
        remaining = remaining[: size_match.start()] + " " + remaining[size_match.end() :]

    cheapest = bool(re.search(r"\b(?:cheap|cheapest)\b", remaining))
    remaining = re.sub(r"\b(?:cheap|cheapest)\b", " ", remaining)
    brand, remaining = _extract_brand(remaining, known_brands)
    terms = tuple(token for token in tokenize(remaining) if token not in STOPWORDS)
    return SearchIntent(
        original=query,
        normalized_query=normalized,
        terms=terms,
        brand=brand,
        minimum_price=minimum,
        maximum_price=maximum,
        pack_size=pack_size,
        cheapest=cheapest,
    )
