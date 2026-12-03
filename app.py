"""Streamlit UI for the local Thelawala grocery search."""

import time
from pathlib import Path

import streamlit as st

from thelawala_search.data_loader import resolve_data_directory
from thelawala_search.engine import SearchEngine

st.set_page_config(
    page_title="Thelawala Grocery Search",
    page_icon="🛒",
    layout="centered",
)

st.title("Thelawala Grocery Search", icon=":material/shopping_basket:")
st.write("Find everyday groceries in English, Hindi, or Telugu.")

mode = st.segmented_control(
    "Data source",
    ("Demo", "Original"),
    default="Demo",
    key="data_mode",
)
if mode is None:
    st.stop()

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
def _load_engine(
    mode_name: str,
    directory: str,
    signature: tuple[tuple[str, int, int], ...],
) -> SearchEngine:
    del mode_name, signature
    return SearchEngine(Path(directory))


if mode_key == "demo":
    st.info(
        "Demo mode uses reproducible synthetic data, not company-provided records.",
        icon=":material/science:",
        title="Synthetic demo data",
    )

st.session_state.setdefault("query_input", "")
st.session_state.setdefault("submitted_query", "")

with st.container(border=True):
    st.subheader("Search products")
    st.caption("Choose an example or enter a product, brand, size, or budget.")

    if st.button("Clear search", icon=":material/close:"):
        st.session_state["query_input"] = ""
        st.session_state["submitted_query"] = ""

    st.caption("Popular searches")
    examples = ("milk", "paalu", "పాలు", "rice under 100", "atta 5kg", "chocolate milk")
    example_columns = st.columns(3)
    for index, example in enumerate(examples):
        if example_columns[index % len(example_columns)].button(
            example,
            key=f"example_{index}",
        ):
            st.session_state["query_input"] = example
            st.session_state["submitted_query"] = example

    with st.form("product_search", border=False):
        query = st.text_input(
            "Search products",
            placeholder="Try “milk under 80” or “kandi pappu”",
            key="query_input",
            type="search",
        )
        search_submitted = st.form_submit_button(
            "Search",
            type="primary",
            icon=":material/search:",
        )

if search_submitted:
    st.session_state["submitted_query"] = query

try:
    engine = _load_engine(mode_key, str(data_dir), _signature(data_dir))
except (OSError, ValueError) as error:
    st.error(f"Could not load {mode_key} data: {error}")
    st.stop()

submitted_query = st.session_state["submitted_query"]
if submitted_query.strip():
    started = time.perf_counter()
    result_ids = engine.search(submitted_query)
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
            price_column, stock_column = st.columns([2, 1])
            price_column.metric("Price", f"₹{product['price']:,.2f}")
            if product["stock_qty"] > 0:
                stock_column.success("In stock", icon=":material/check_circle:")
            else:
                stock_column.warning("Out of stock", icon=":material/schedule:")
                if product["restock_eta"]:
                    stock_column.caption(f"Expected restock: {product['restock_eta']}")
