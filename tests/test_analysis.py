from thelawala_search.analysis import build_report


def test_demo_report_uses_a_portable_data_path() -> None:
    report = build_report()

    assert "Data directory: data/demo" in report
    assert "C:\\" not in report
