"""Inverted-index BM25 grocery search with explicit business-rule ranking."""

import math
from collections import Counter, defaultdict
from pathlib import Path
from typing import Optional, Sequence

from rapidfuzz import fuzz, process

from .aliases import normalize_text, tokenize
from .config import DEMO_DATA_DIR
from .data_loader import Dataset, load_dataset
from .log_signals import build_query_signals
from .query_parser import PackSize, SearchIntent, parse_query, parse_pack_size

FIELD_WEIGHTS = {"name": 3.0, "brand": 2.0, "category": 1.0, "description": 1.0}
STOPWORDS = {"a", "an", "the", "for", "of", "with", "please", "best"}
OWN_BRANDS = {"thela select", "thela fresh"}


def _size_preference(
    actual: Optional[PackSize], requested: Optional[PackSize]
) -> tuple[int, float]:
    if requested is None:
        return 0, 0.0
    if actual is None or actual.dimension != requested.dimension or requested.amount <= 0:
        return 3, float("inf")
    difference = abs(actual.amount - requested.amount) / requested.amount
    if difference <= 0.05:
        return 0, difference
    if difference <= 0.25:
        return 1, difference
    return 2, difference


class SearchEngine:
    """Load once, then serve deterministic search requests over an inverted index."""

    def __init__(
        self,
        data_dir: Optional[Path] = None,
        *,
        dataset: Optional[Dataset] = None,
        fuzzy_threshold: int = 82,
    ) -> None:
        self.dataset = dataset if dataset is not None else load_dataset(data_dir or DEMO_DATA_DIR)
        self.products = self.dataset.products
        self.fuzzy_threshold = fuzzy_threshold
        self._normalized_names = {
            sku: normalize_text(product["name"])
            for sku, product in self.products.items()
        }
        self._normalized_brands = {
            sku: normalize_text(product["brand"])
            for sku, product in self.products.items()
        }
        self._pack_sizes = {
            sku: parse_pack_size(product["size"])
            for sku, product in self.products.items()
        }
        self._postings: dict[str, dict[str, float]] = defaultdict(dict)
        self._lengths: dict[str, float] = {}
        self._build_index()
        self._vocabulary = tuple(self._postings)
        self._brands = sorted(
            {normalize_text(product["brand"]) for product in self.products.values() if product["brand"]},
            key=lambda brand: (-len(brand), brand),
        )
        self._query_signals = build_query_signals(
            self.dataset.search_logs, set(self.products)
        )

    def _build_index(self) -> None:
        total_length = 0.0
        for sku, product in self.products.items():
            weighted_terms: Counter[str] = Counter()
            for field, weight in FIELD_WEIGHTS.items():
                tokens = tokenize(product.get(field, ""))
                for token, count in Counter(tokens).items():
                    weighted_terms[token] += count * weight
            length = sum(weighted_terms.values())
            self._lengths[sku] = length
            total_length += length
            for token, frequency in weighted_terms.items():
                self._postings[token][sku] = frequency
        self._average_length = total_length / max(1, len(self.products))
        document_count = len(self.products)
        self._inverse_document_frequency = {
            term: math.log(
                1.0 + (document_count - len(postings) + 0.5) / (len(postings) + 0.5)
            )
            for term, postings in self._postings.items()
        }

    def _correct_terms(self, terms: Sequence[str]) -> Optional[list[str]]:
        corrected: list[str] = []
        for term in terms:
            if term in self._postings:
                corrected.append(term)
                continue
            if len(term) < 4:
                return None
            match = process.extractOne(
                term,
                self._vocabulary,
                scorer=fuzz.ratio,
                score_cutoff=self.fuzzy_threshold,
            )
            if match is None:
                return None
            corrected.append(match[0])
        return corrected

    def _bm25(self, term: str, sku: str) -> float:
        postings = self._postings[term]
        frequency = postings[sku]
        denominator = frequency + 1.5 * (
            0.25 + 0.75 * self._lengths[sku] / max(1.0, self._average_length)
        )
        return self._inverse_document_frequency[term] * frequency * 2.5 / denominator

    def _score_candidate(
        self, sku: str, query_key: str, bm25: float
    ) -> float:
        score = bm25
        signal = self._query_signals.get((query_key, sku), 0.0)
        score += min(0.35, math.log1p(signal) * 0.12)
        return score

    @staticmethod
    def _product_type_priority(name: str, terms: Sequence[str]) -> int:
        """Prefer the ordinary form of common products for generic queries."""
        if len(terms) != 1:
            return 0
        term = terms[0]
        if term == "milk":
            if "powder" in name:
                return 2
            if any(word in name for word in ("chocolate", "flavoured", "flavored")):
                return 1
        if term == "rice" and "basmati" in name:
            return 1
        return 0

    def search(self, query: str, limit: int = 10) -> list[str]:
        """Return at most ten valid catalogue SKU IDs in deterministic rank order."""
        if not isinstance(query, str) or not query.strip() or limit <= 0:
            return []
        intent = parse_query(query, self._brands)
        has_budget = intent.minimum_price is not None or intent.maximum_price is not None
        if not intent.terms and not intent.brand and not has_budget:
            return []
        terms = [term for term in intent.terms if term not in STOPWORDS]
        corrected = self._correct_terms(terms) if terms else []
        if corrected is None:
            return []

        candidates: set[str] = set()
        for term in corrected:
            candidates.update(self._postings.get(term, {}))
        if not corrected and intent.brand:
            candidates.update(
                sku
                for sku, product in self.products.items()
                if normalize_text(product["brand"]) == intent.brand
            )
        elif not corrected and has_budget:
            candidates.update(self.products)
        if not candidates:
            return []

        query_key = intent.normalized_query
        ranked: list[tuple[tuple[object, ...], str]] = []
        for sku in candidates:
            product = self.products[sku]
            price = float(product["price"])
            if intent.minimum_price is not None and price < intent.minimum_price:
                continue
            if intent.maximum_price is not None and price > intent.maximum_price:
                continue

            matched = sum(term in self._postings and sku in self._postings[term] for term in corrected)
            coverage = matched / max(1, len(corrected))
            if corrected and (matched == 0 or (len(corrected) > 1 and coverage < 0.5)):
                continue
            bm25 = sum(self._bm25(term, sku) for term in set(corrected) if sku in self._postings[term])
            relevance_threshold = 0.35 * min(1.0, len(self.products) / 50)
            if corrected and bm25 < relevance_threshold:
                continue

            brand = self._normalized_brands[sku]
            brand_mismatch = int(intent.brand is not None and intent.brand != brand)
            stock_tier = int(product["stock_qty"] <= 0)
            type_priority = self._product_type_priority(
                self._normalized_names[sku], corrected
            )
            pack_tier, size_distance = _size_preference(
                self._pack_sizes[sku], intent.pack_size
            )
            score = self._score_candidate(sku, query_key, bm25)
            own_brand_bonus = 0.015 if intent.brand is None and brand in OWN_BRANDS else 0.0
            cheap_key: object = price if intent.cheapest else 0.0

            # Availability is intentionally ahead of brand and cheapness; a requested
            # brand still wins over other brands within the same availability tier.
            rank = (
                stock_tier,
                brand_mismatch,
                type_priority,
                pack_tier,
                size_distance,
                cheap_key,
                -score,
                -own_brand_bonus,
                price,
                sku,
            )
            ranked.append((rank, sku))

        results: list[str] = []
        seen: set[tuple[str, str, object]] = set()
        for _, sku in sorted(ranked):
            product = self.products[sku]
            signature = (
                self._normalized_names[sku],
                self._normalized_brands[sku],
                (
                    (self._pack_sizes[sku].amount, self._pack_sizes[sku].dimension)
                    if self._pack_sizes[sku] is not None
                    else normalize_text(product["size"])
                ),
            )
            if signature in seen:
                continue
            seen.add(signature)
            results.append(sku)
            if len(results) >= min(limit, 10):
                break
        return results


_default_engine: Optional[SearchEngine] = None


def search(query: str) -> list[str]:
    """Convenient module-level search entry point using the demo dataset."""
    global _default_engine
    if _default_engine is None:
        _default_engine = SearchEngine()
    return _default_engine.search(query)
