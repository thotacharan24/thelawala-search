# Thelawala Grocery Search

A local, multilingual grocery catalogue search prototype built for the TwoTheta take-home assignment. It parses product terms, aliases, brands, budgets, and pack sizes, then returns up to 10 inventory-aware SKU IDs.

> **Dataset notice:** No original TwoTheta catalogue, inventory, or search-log files were available during development. All files in `data/demo/` and all demo results are reproducible synthetic data. They are not company records and do not establish production search quality.

## Data modes and availability

- **Demo mode** uses `data/demo/` and works immediately. Run `python -m thelawala_search.demo_data` to recreate it; the generator overwrites only files in that demo directory.
- **Original mode** reads `data/original/`. It requires `catalog.csv`, `inventory.csv`, `search_log.jsonl`, and a configured `price_units.json`. Missing files, columns, or supplier factors produce explicit errors. Original mode never falls back to demo data.
- `data/original/` is excluded from Git by `.gitignore`. Confirm that company data may be stored and processed locally before adding it.

The generated demo contains 1,100 catalogue rows, 1,070 inventory rows, and 6,500 search-log records. There are 1,069 searchable SKUs: 30 lack inventory and one is discontinued. These counts describe only generated demo data.

## Features and architecture

```mermaid
flowchart LR
  UI[Streamlit UI] --> E[SearchEngine]
  CLI[Batch CLI] --> E
  E --> P[Query parser and aliases]
  E --> I[Inverted index and BM25]
  E --> L[Data loader and INR normalization]
  I --> R[Eligibility and business-rule ranking]
  L --> C[Catalogue plus inventory]
  L --> H[Organic query signals]
```

- **Data loading:** Pandas reads UTF-8 CSV files and checks required schemas. SKU identifiers are preserved exactly. Invalid prices, invalid stock, discontinued listings, missing inventory, and unconfigured supplier factors cannot become customer results.
- **Index and relevance:** Search indexes are built once per engine. An inverted index retrieves candidates; BM25 scores weighted fields (name 3, brand 2, category 1, description 1). RapidFuzz corrects individual misspelled tokens at a conservative threshold. Fuzzy matching never retrieves a product on popularity alone.
- **Query understanding:** Unicode/case normalization, punctuation-aware whole-phrase aliases, actual-catalogue brand detection, maximum/between price constraints, cheapest intent, and mass/volume/count pack sizes. Comparable units are normalized (kg/g, litre/ml, pieces); different dimensions are not treated as equivalent.
- **Public API:**
  ```python
  from thelawala_search import SearchEngine, search

  engine = SearchEngine()        # demo mode
  sku_ids = engine.search("milk under 80")
  sku_ids = search("kandi pappu")  # convenient cached demo entry point
  ```

### Supported aliases

`paalu`, `పాలు`, `दूध` → milk; `kandi pappu`, `కంది పప్పు`, `arhar dal` → toor dal; `పెరుగు`, `dahi` → curd; `munagakaya`, `మునగకాయ` → drumstick; `eggplant`, `aubergine` → brinjal; `red lentils` → masoor dal; `panner` → paneer; `choclate`, `chocolaate` → chocolate.

### Ranking and business decisions (B1–B7)

Hard eligibility and budget checks are applied first. Remaining results are sorted deterministically by **availability tier → requested brand → product-type intent → pack-size preference → cheapest intent (if requested) → BM25 plus bounded history → small own-brand boost → price → SKU**.

1. **B1 — Customer brand before promotion:** An explicitly requested brand outranks other brands within the same availability tier. In-stock products still precede out-of-stock requested-brand products. Thela Select and Thela Fresh receive only a small tie-breaking boost on unbranded relevant searches.
2. **B2 — Availability:** In-stock products first. Relevant active out-of-stock products can follow and carry their restock ETA; the UI labels them unavailable.
3. **B3 — Budget:** Explicit price limits are hard, inclusive INR filters applied after configured price conversion. “Between” bounds are inclusive.
4. **B4 — Pack size:** Exact/within 5% first, then within 25%, then farther compatible sizes. Different dimensions rank as distant fallbacks. Distant alternatives remain eligible when otherwise relevant.
5. **B5 — Product type:** Generic milk prefers regular milk before chocolate milk or milk powder. Generic rice prefers non-basmati rice. Product-name BM25 weighting helps product-type intent for other searches.
6. **B6 — Safe inventory and duplicates:** Discontinued, missing-inventory, invalid-stock, and unresolved-status listings are excluded. For duplicate inventory rows the latest valid ISO timestamp wins; when timestamps cannot be compared, the first valid row is retained. Exact normalized name/brand/size listings collapse at result time; distinct brands and pack sizes remain.
7. **B7 — Search history:** Organic search clicks weigh 1 and organic add-to-cart events 3, with position discounting and a per-session cap. Sponsored and browse events do not contribute. The bounded boost only ranks lexical candidates and cannot override eligibility, budget, or availability.

For `cheap rice` and `cheapest milk`, price sorts relevant results within availability, brand, product-type, and requested-size priorities; a cheaper unavailable product does not outrank an available one. Ranking weights are initial choices, not empirically tuned company settings.

## Data schemas and price units

- `catalog.csv`: `sku_id,name,brand,category,size,price,supplier,description`
- `inventory.csv`: `sku_id,stock_qty,status,restock_eta,updated_at`
- `search_log.jsonl`: one JSON object per line with `ts,session_id,query,results_count,events`; each event has `sku_id,action,source,position,sponsored`.

The demo `price_units.json` documents its own factors: `thela_direct` and `local_vendor` raw prices are synthetic INR (factor 1); `metro_feed` raw prices are synthetic paise (factor 0.01). **These are invented demo rules, not verified company supplier units.** For original data, verify each supplier's unit from authoritative documentation and configure its numeric INR factor. The engine refuses unresolved/missing factors rather than guessing.

## Demo data analysis

The current report is in `outputs/data_analysis.txt`. It reports 1,100 catalogue rows, 1,070 inventory records, 6,500 logs, 30 missing-inventory listings, one discontinued listing, 37 active out-of-stock rows, 1,032 active available rows, 108 missing descriptions, 3 duplicate normalized name/brand/size rows, and 601 zero-result log records (9.25%). It found no malformed logs, unknown log SKU references, invalid prices, or invalid stock quantities in the generated demo. All figures are synthetic.

Recreate the report with:

```powershell
python -m thelawala_search.analysis
```

For original data, first configure all supplier factors; otherwise analysis stops with the missing-factor message rather than presenting unnormalized prices.

## Install and run (Windows PowerShell)

Python 3.10 or newer is the target. The executed verification environment was Python 3.13.9.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e ".[test]"
```

The deployment dependency ranges are declared in `pyproject.toml`; `requirements.txt` installs this project in editable mode so the `src/` package imports correctly on Streamlit Community Cloud. The local test extra adds pytest. This deployment check used Streamlit 1.68.0, Pandas 2.3.3, NumPy 2.3.5, RapidFuzz 3.14.7, and pytest 8.4.2. Python 3.13.9 was tested; Python 3.10 is supported by the metadata but was not tested here.

Start the application:

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

### Deploy on Streamlit Community Cloud

Create a new app using these settings:

- **Repository:** `https://github.com/thotacharan24/thelawala-search`
- **Branch:** `main`
- **Main file path:** `app.py`
- **Python version:** `3.13` (the version tested for this project)
- **Dependencies:** root `requirements.txt`; it installs the local project with `-e .` and gets runtime dependencies from `pyproject.toml`.
- **Secrets:** none required; leave the Secrets field empty.

The app starts in Demo mode. Its committed catalogue, inventory, price factors, and search log under `data/demo/` are deterministic synthetic data, not company data. Original datasets are neither required nor included; selecting Original mode reports missing files rather than substituting demo data.

The interface offers a locked light-green theme, Demo and Original modes, quick-search examples, an explicitly submitted search, readable product and stock cards, result count and latency, and a clear no-results state. The initialized engine is cached by mode and source-file signatures, so edits to data/configuration invalidate the cache.

## Batch search

One UTF-8 query per input line; whitespace and blank lines are preserved. The CLI initializes the engine once, writes exactly one JSON object with `query` and `results` per input line, and creates output directories as needed.

```powershell
.\.venv\Scripts\python.exe -m thelawala_search.batch --input queries.txt --output outputs\batch_results.jsonl --mode demo
```

Use `--mode original --data-dir data\original --output outputs\original_batch_results.jsonl` to explicitly select original files and keep generated results ignored by Git. The demo input includes supported and unsupported examples, Telugu/Hindi terms, a blank line, and a whitespace-only line. The generated output is synthetic.

## Evaluation, benchmark, and tests

```powershell
.\.venv\Scripts\python.exe -m thelawala_search.evaluation
.\.venv\Scripts\python.exe -m thelawala_search.benchmark
.\.venv\Scripts\python.exe -m pytest -q
```

- `evaluation/relevance_judgements.json` is a reviewable, **AI/rule-generated provisional** label set based on actual demo SKUs. `outputs/evaluation_results.json` reports Precision@10 (relevant results divided by 10 even for shorter lists), NDCG@10, supported-query zero-result rate, unsupported-query rejection, budget compliance, and SKU validity. Unsupported queries are excluded from supported-query ranking averages. Recall@10 is omitted because label completeness has not been independently reviewed.
- Latest demo execution: Precision@10 **0.9947**, NDCG@10 **0.9967**, supported-query zero-result rate **0%**, unsupported-query rejection **100%**, budget compliance **true**, SKU validity **true**. These metrics use synthetic data and provisional labels; they are not manually judged quality results or evidence of improvement on company searches.
- `outputs/benchmark_results.json` is from an executed 20,000-searchable-product synthetic benchmark: load **0.50 s**, index construction **10.45 s**, median search **9.67 ms**, p95 **29.44 ms**, maximum **32.06 ms**, Python-tracked peak **42.99 MiB**. It used 5 warm-up and 60 measured queries on Python 3.13.9 / Windows 11. Memory uses `tracemalloc` and excludes native allocations. Treat all timings as local indicative measurements, not service guarantees.
- Latest automated suite: **64 passed, 0 failed, 0 skipped**. Python compilation checks also passed. Streamlit AppTest verified the synthetic-data notice and submitted search results; the browser check confirmed readable English and Telugu labels and a responsive 390px mobile layout. A local server returned HTTP 200 on its health and home endpoints.

## Project layout

```text
.streamlit/
  config.toml              # locked light-green theme and readable text palette
data/
  demo/                   # reproducible synthetic catalogue, inventory, logs, factors
  original/
    .gitkeep              # private company inputs are ignored by Git
src/thelawala_search/
  __init__.py             # public SearchEngine/search API
  aliases.py              # Unicode and phrase aliases
  analysis.py             # data-quality report CLI
  batch.py                # batch JSONL CLI
  benchmark.py            # isolated 20k-product benchmark
  config.py               # project paths and schemas
  data_loader.py          # validation, joins, and INR normalization
  demo_data.py            # fixed-seed synthetic generator
  engine.py               # inverted index, BM25, ranking, public API
  evaluation.py           # provisional relevance evaluation
  log_signals.py          # bounded organic interaction signals
  query_parser.py         # query intent dataclasses and constraints
tests/                    # loader, search, ranking, batch, log, and evaluation tests
evaluation/
  relevance_judgements.json
outputs/
  batch_results.jsonl
  benchmark_results.json
  data_analysis.txt
  evaluation_results.json
app.py                    # Streamlit application
```

Root `engine.py`, `batch.py`, `analyze_data.py`, and `generate_demo.py` remain small compatibility entry points.

## Integrating original datasets

1. Place authorized `catalog.csv`, `inventory.csv`, and `search_log.jsonl` files in `data/original/`.
2. Validate their headers against the schemas above and review malformed rows, duplicate SKUs, inventory coverage, statuses, and log event shapes.
3. Verify supplier price units from source documentation; create `data/original/price_units.json` as a JSON object mapping every supplier name to a positive numeric INR conversion factor. Do not copy the synthetic demo assumptions without verification.
4. Run `python -m thelawala_search.analysis --mode original --output outputs\original_data_analysis.txt`, then use `--mode original` in the UI or batch CLI. A missing file/factor is an error, not a demo fallback.
5. Review judgements manually and evaluate relevance and latency on the original data before claiming real-world quality.

## Limitations and next steps

- Company data and verified supplier conversion factors were unavailable. Demo categories and prices are synthetic; historical signals are generated.
- Relevance labels are rule-generated and require human review. The observed evaluation results do not generalize to TwoTheta's catalogue or historical queries.
- Aliases are intentionally limited; fuzzy matches and product-type rules should be evaluated on reviewed query/product pairs.
- The benchmark is synthetic and single-machine. Measure cold-start, p50/p95 latency, memory, and ranking quality with authorized real data before production use.
- Python 3.10 compatibility is configured but only Python 3.13.9 was executed. No external API or network call is used during search.
