from pathlib import Path

from streamlit.testing.v1 import AppTest


def test_demo_disclosure_and_product_search_render() -> None:
    app_path = Path(__file__).resolve().parents[1] / "app.py"
    app = AppTest.from_file(app_path).run(timeout=60)

    assert not app.exception
    assert app.title[0].value == "Thelawala Grocery Search"
    assert any("synthetic data" in item.value.lower() for item in app.info)
    assert app.button(key="example_2").label == "పాలు"

    app.text_input(key="query_input").set_value("milk")
    app.form_submit_button[0].click().run(timeout=60)

    assert not app.exception
    assert any("results" in item.value for item in app.caption)
    assert any(item.value != "Search products" for item in app.subheader)
    assert len(app.metric) > 0
