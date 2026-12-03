"""Relevance evaluation using clearly labelled provisional rule-generated judgments."""

import json
import math
import argparse
from pathlib import Path
from typing import Any, Optional

from .aliases import normalize_text, tokenize
from .config import OUTPUT_DIR, PROJECT_ROOT, DataValidationError
from .data_loader import resolve_data_directory
from .engine import SearchEngine
from .query_parser import parse_pack_size, parse_query

EVALUATION_QUERIES = (
    "milk", "rice", "shampoo", "paalu", "పాలు", "दूध", "పెరుగు",
    "kandi pappu", "munagakaya", "panner", "MILK CHOCOLAATE",
    "godavari milk", "deccan gold oil", "oil under 200", "ghee under 500",
    "atta 5kg", "cheap rice", "eggplant", "red lentils", "fish",
    "phone recharge", "xyz123random",
)


def build_judgements(engine: SearchEngine) -> dict[str, Any]:
    """Create reviewable provisional labels against actual loaded product rows."""
    labels: list[dict[str, Any]] = []
    brands = {normalize_text(product["brand"]) for product in engine.products.values()}
    for query in EVALUATION_QUERIES:
        intent = parse_query(query, list(brands))
        relevant: dict[str, int] = {}
        for sku, product in engine.products.items():
            name_tokens = set(tokenize(product["name"]))
            all_tokens = set(
                tokenize(
                    " ".join(
                        product.get(field, "")
                        for field in ("name", "brand", "category", "description")
                    )
                )
            )
            if intent.brand and normalize_text(product["brand"]) != intent.brand:
                continue
            if intent.minimum_price is not None and product["price"] < intent.minimum_price:
                continue
            if intent.maximum_price is not None and product["price"] > intent.maximum_price:
                continue
            if not intent.terms or not set(intent.terms).issubset(all_tokens):
                continue
            relevance = 3 if set(intent.terms).issubset(name_tokens) else 2
            if intent.terms == ("milk",) and any(
                token in name_tokens
                for token in ("chocolate", "powder", "flavoured", "flavored")
            ):
                relevance = 1
            elif intent.terms == ("rice",) and "basmati" in name_tokens:
                relevance = 2
            if intent.pack_size is not None:
                actual_size = parse_pack_size(product["size"])
                if actual_size is None or actual_size.dimension != intent.pack_size.dimension:
                    relevance = min(relevance, 1)
                else:
                    difference = abs(actual_size.amount - intent.pack_size.amount) / intent.pack_size.amount
                    if difference > 0.25:
                        relevance = min(relevance, 1)
                    elif difference > 0.05:
                        relevance = min(relevance, 2)
            relevant[sku] = relevance
        labels.append(
            {
                "query": query,
                "supported": bool(relevant),
                "relevance": relevant,
            }
        )
    try:
        dataset_directory = engine.dataset.directory.resolve().relative_to(
            PROJECT_ROOT.resolve()
        ).as_posix()
    except ValueError:
        dataset_directory = "configured external data directory"
    return {
        "label_source": "AI/rule-generated provisional labels; requires manual relevance review.",
        "dataset_directory": dataset_directory,
        "dataset_type": "configured dataset",
        "rubric": {"0": "irrelevant", "1": "partially relevant", "2": "relevant", "3": "highly relevant"},
        "precision_at_10_denominator": 10,
        "queries": labels,
    }


def _dcg(values: list[int]) -> float:
    return sum((2**value - 1) / math.log2(index + 2) for index, value in enumerate(values))


def evaluate(
    engine: SearchEngine,
    judgements: dict[str, Any],
    output: Optional[Path] = None,
) -> dict[str, Any]:
    """Calculate actual ranking and constraint metrics against the supplied labels."""
    per_query: list[dict[str, Any]] = []
    supported_count = unsupported_count = supported_zero = unsupported_rejected = 0
    valid_skus = set(engine.products)
    budget_checks: list[bool] = []
    precisions: list[float] = []
    ndcgs: list[float] = []
    for label in judgements["queries"]:
        query = label["query"]
        relevant = {str(sku): int(value) for sku, value in label["relevance"].items()}
        results = engine.search(query)
        if label["supported"]:
            supported_count += 1
            supported_zero += not bool(results)
        else:
            unsupported_count += 1
            unsupported_rejected += not bool(results)
        retrieved_relevance = [relevant.get(sku, 0) for sku in results[:10]]
        precision = sum(value > 0 for value in retrieved_relevance) / 10.0
        ideal = sorted(relevant.values(), reverse=True)[:10]
        ideal_dcg = _dcg(ideal)
        ndcg = _dcg(retrieved_relevance) / ideal_dcg if ideal_dcg else None
        if label["supported"]:
            precisions.append(precision)
            if ndcg is not None:
                ndcgs.append(ndcg)
        intent = parse_query(query)
        if intent.maximum_price is not None:
            budget_checks.extend(
                engine.products[sku]["price"] <= intent.maximum_price
                for sku in results
            )
        per_query.append(
            {
                "query": query,
                "supported": bool(label["supported"]),
                "result_count": len(results),
                "relevant_retrieved": sum(value > 0 for value in retrieved_relevance),
                "precision_at_10": precision if label["supported"] else None,
                "ndcg_at_10": ndcg if label["supported"] else None,
                "budget_compliant": all(
                    engine.products[sku]["price"] <= intent.maximum_price for sku in results
                ) if intent.maximum_price is not None else None,
                "valid_skus": all(sku in valid_skus for sku in results),
            }
        )
    report = {
        "dataset_type": judgements.get("dataset_type", "configured dataset"),
        "judgement_status": judgements["label_source"],
        "query_count": len(per_query),
        "precision_at_10": sum(precisions) / len(precisions) if precisions else 0.0,
        "precision_definition": "Relevant retrieved count divided by 10 even when fewer than 10 results are returned.",
        "ndcg_at_10": sum(ndcgs) / len(ndcgs) if ndcgs else 0.0,
        "recall_at_10": None,
        "recall_note": "Not reported: completeness of relevant product sets has not been independently reviewed.",
        "supported_query_zero_result_rate": supported_zero / supported_count if supported_count else None,
        "unsupported_query_rejection_rate": unsupported_rejected / unsupported_count if unsupported_count else None,
        "budget_compliance": all(budget_checks) if budget_checks else None,
        "sku_validity": all(
            item["valid_skus"] for item in per_query
        ),
        "per_query": per_query,
    }
    if output is not None:
        destination = Path(output)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate grocery search against provisional judgments.")
    parser.add_argument("--mode", choices=("demo", "original"), default="demo")
    parser.add_argument("--data-dir", type=Path, default=None)
    parser.add_argument("--judgements", type=Path, default=None)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()
    data_dir = resolve_data_directory(args.mode, args.data_dir)
    try:
        engine = SearchEngine(data_dir)
    except (OSError, DataValidationError) as error:
        parser.exit(2, f"Evaluation failed: {error}\n")
    judgements = build_judgements(engine)
    judgements["dataset_type"] = (
        "synthetic demo data" if args.mode == "demo" else "original data"
    )
    if args.judgements:
        judgement_path = args.judgements
    elif args.mode == "demo":
        judgement_path = PROJECT_ROOT / "evaluation" / "relevance_judgements.json"
    else:
        judgement_path = OUTPUT_DIR / "original_relevance_judgements.json"
    judgement_path.parent.mkdir(parents=True, exist_ok=True)
    judgement_path.write_text(
        json.dumps(judgements, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    output_path = args.output or (
        OUTPUT_DIR / "evaluation_results.json"
        if args.mode == "demo"
        else OUTPUT_DIR / "original_evaluation_results.json"
    )
    report = evaluate(engine, judgements, output_path)
    print(json.dumps({key: value for key, value in report.items() if key != "per_query"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
