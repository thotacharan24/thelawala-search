"""Reproducible local 20,000-product loading, indexing, and query benchmark."""

import json
import platform
import statistics
import tempfile
import time
import tracemalloc
from pathlib import Path

import numpy as np

from .config import OUTPUT_DIR
from .data_loader import load_dataset
from .demo_data import generate_demo_data
from .engine import SearchEngine

WORKLOAD = (
    "milk", "rice", "shampoo", "oil under 200", "toor dal",
    "chocolate milk", "atta 5kg", "cheap rice", "paneer", "brinjal",
    "groundnut oil", "curd", "tea", "potato", "ghee under 500",
)


def run_benchmark(output: Path | None = None, product_count: int = 20000) -> dict[str, object]:
    """Generate an isolated synthetic workload and measure load/index/search phases."""
    with tempfile.TemporaryDirectory(prefix="thelawala-benchmark-") as directory:
        data_dir = generate_demo_data(
            Path(directory),
            product_count=product_count,
            inventory_count=product_count,
            search_count=0,
            seed=20261203,
            include_discontinued=False,
        )
        load_start = time.perf_counter()
        dataset = load_dataset(data_dir)
        loading_seconds = time.perf_counter() - load_start
        index_start = time.perf_counter()
        engine = SearchEngine(dataset=dataset)
        indexing_seconds = time.perf_counter() - index_start

        for query in WORKLOAD[:5]:
            engine.search(query)
        latencies: list[float] = []
        measured_queries = WORKLOAD * 4
        for query in measured_queries:
            started = time.perf_counter()
            engine.search(query)
            latencies.append((time.perf_counter() - started) * 1000)

        tracemalloc.start()
        memory_dataset = load_dataset(data_dir)
        memory_engine = SearchEngine(dataset=memory_dataset)
        current_bytes, peak_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        del memory_engine, memory_dataset
        report: dict[str, object] = {
            "dataset_type": "synthetic benchmark data",
            "products_generated": product_count,
            "products_searchable": len(engine.products),
            "loading_seconds": loading_seconds,
            "index_construction_seconds": indexing_seconds,
            "warmup_query_count": min(5, len(WORKLOAD)),
            "measured_query_count": len(latencies),
            "latency_ms": {
                "median": float(statistics.median(latencies)),
                "p95": float(np.percentile(latencies, 95)),
                "maximum": max(latencies, default=0.0),
            },
            "python_version": platform.python_version(),
            "platform": platform.platform(),
            "memory_method": "Python tracemalloc peak during an independent second load and index build; excludes native allocations.",
            "python_memory_mib": {
                "current": current_bytes / (1024 * 1024),
                "peak": peak_bytes / (1024 * 1024),
            },
            "limitations": [
                "Synthetic product text and in-memory dataset; not a production workload.",
                "Memory values exclude native allocations made by dependencies.",
                "Single-machine timing is indicative, not a service-level guarantee.",
            ],
        }
    if output is not None:
        destination = Path(output)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    print(json.dumps(run_benchmark(OUTPUT_DIR / "benchmark_results.json"), indent=2))
