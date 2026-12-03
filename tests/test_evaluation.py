from thelawala_search.evaluation import build_judgements, evaluate


def test_generated_labels_distinguish_milk_variants_and_flag_provisional(engine):
    judgements = build_judgements(engine)
    milk = next(item for item in judgements["queries"] if item["query"] == "milk")
    assert judgements["label_source"].startswith("AI/rule-generated provisional")
    assert milk["relevance"]["DEMO0000"] == 3
    assert milk["relevance"]["DEMO0002"] == 1
    assert milk["relevance"]["DEMO0003"] == 1


def test_unsupported_queries_are_separate_from_supported_quality_metrics(engine):
    judgements = build_judgements(engine)
    judgements["dataset_type"] = "synthetic demo data"
    report = evaluate(engine, judgements)
    unsupported = [item for item in report["per_query"] if not item["supported"]]
    assert unsupported
    assert all(item["precision_at_10"] is None for item in unsupported)
    assert all(item["ndcg_at_10"] is None for item in unsupported)
    assert report["unsupported_query_rejection_rate"] == 1.0
    assert report["recall_at_10"] is None
