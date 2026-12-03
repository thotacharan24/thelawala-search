"""Streamlit UI for the local Thelawala grocery search."""

import time
from pathlib import Path

import streamlit as st

from thelawala_search.config import DEMO_DATA_DIR
from thelawala_search.data_loader import resolve_data_directory
from thelawala_search.engine import SearchEngine

st.set_page_config(
    page_title="Thelawala Grocery Search",
    page_icon="🛒",
    layout="centered",
)

st.markdown(
    """
    <style>
    .stApp { background: #f7faf7; }
    h1 { color: #14532d; letter-spacing: -0.035em; }
    [data-testid="stHeader"] { background: rgba(247,250,247,0.9); }
    div[data-testid="stVerticalBlock"] div[data-testid="stVerticalBlockBorderWrapper"] {
      border-color: #dce9dd;
      border-radius: 14px;
    }
    .eyebrow { color: #43835a; font-weight: 700; text-transform: uppercase;
      font-size: .78rem; letter-spacing: .08em; }
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown('<div class="eyebrow">Fresh finds, faster</div>', unsafe_allow_html=True)
st.title("Thelawala Grocery Search")
st.write("Search everyday groceries in English, Hindi, or Telugu.")

mode = st.radio("Data source", ("Demo", "Original"), horizontal=True)
mode_key = mode.casefold()
data_dir = resolve_data_directory(mode_key)


def _signature(directory: Path) -> tuple[tuple[str, int, int], ...]:
    names = ("catalog.csv", "inventory.csv", "search_log.jsonl", "price_units.json")
    values = []
    for name in names:
        path = directory / name
        try:
            stat = path.stat()
            values.append((name, stat.st_mtime_ns, stat.st_size))
        except OSError:
            values.append((name, -1, -1))
    return tuple(values)


@st.cache_resource
def _load_engine(mode_name: str, directory: str, signature: tuple[tuple[str, int, int], ...]) -> SearchEngine:
    del mode_name, signature
    return SearchEngine(Path(directory))


if mode_key == "demo":
    st.info("Demo mode uses reproducible synthetic data, not company-provided records.")

if st.button("Clear search"):
    st.session_state["query_input"] = ""

examples = ("milk", "paalu", "పాలు", "rice under 100", "atta 5kg", "chocolate milk")
example_columns = st.columns(3)
for index, example in enumerate(examples):
    if example_columns[index % len(example_columns)].button(example, key=f"example_{index}"):
        st.session_state["query_input"] = example

query = st.text_input(
    "What are you looking for?",
    placeholder="Try “milk under 80” or “kandi pappu”",
    key="query_input",
)

try:
    engine = _load_engine(mode_key, str(data_dir), _signature(data_dir))
except (OSError, ValueError) as error:
    st.error(f"Could not load {mode_key} data: {error}")
    st.stop()

if query.strip():
    started = time.perf_counter()
    result_ids = engine.search(query)
    elapsed_ms = (time.perf_counter() - started) * 1000
    st.caption(f"{len(result_ids)} results · {elapsed_ms:.2f} ms")
    if not result_ids:
        st.warning("No matching products found. Try a broader product name or another spelling.")
    for sku in result_ids:
        product = engine.products[sku]
        with st.container(border=True):
            st.subheader(product["name"])
            st.caption(
                f"{sku} · {product['brand']} · {product['category']} · {product['size']}"
            )
            left, right = st.columns([1, 2])
            left.markdown(f"**₹{product['price']:.2f}**")
            if product["stock_qty"] > 0:
                right.success("In stock")
            else:
                right.warning("Out of stock")
                if product["restock_eta"]:
                    right.caption(f"Expected restock: {product['restock_eta']}")
