from app.services.benchmark_service import score_record, aggregate


def test_field_level_precision_recall_f1_counts_wrong_and_missing_values():
    row = {"fields": {"name": "Mira Anand", "dob": "12-08-1998", "id": "TEST-12345"}}
    score = score_record(row, "", {"full_name": "Mira Anand", "date_of_birth": "01-01-2000", "id_number": None})
    metric = score["field_precision_recall_f1"]
    assert metric["tp"] == 1
    assert metric["fp"] == 1
    assert metric["fn"] == 2
    assert metric["precision"] == 0.5
    assert abs(metric["recall"] - 1 / 3) < 0.0001
    assert score["per_field_metrics"]["full_name"]["f1"] == 1.0


def test_extra_nonempty_prediction_is_false_positive():
    score = score_record({"fields": {"name": "Mira"}}, "", {"full_name": "Mira", "id_number": "EXTRA"})
    assert score["field_precision_recall_f1"]["tp"] == 1
    assert score["field_precision_recall_f1"]["fp"] == 1


def test_aggregate_micro_metrics_pool_counts():
    rows = [
        score_record({"fields": {"name": "Mira"}}, "", {"full_name": "Mira"}),
        score_record({"fields": {"name": "Anand"}}, "", {"full_name": "Wrong"}),
    ]
    result = aggregate(rows)
    assert result["field_precision_recall_f1"]["tp"] == 1
    assert result["field_precision_recall_f1"]["fp"] == 1
    assert result["field_precision_recall_f1"]["fn"] == 1


def test_dataset_filter_normalizes_display_labels_and_manifest_ids():
    from app.routers.benchmark_router import _dataset_key
    assert _dataset_key("Synthetic IDs") == _dataset_key("synthetic_ids")
    assert _dataset_key("Synthetic ID Cards") == _dataset_key("synthetic_ids")
    assert _dataset_key("FUNSD") == "funsd"
    assert _dataset_key("SROIE") == "sroie"


def test_benchmark_stp_proxy_requires_all_fields_to_match():
    from app.routers.benchmark_router import _benchmark_stp_count
    rows = [
        {"field_checks": [{"exact_match": True}, {"exact_match": True}]},
        {"field_checks": [{"exact_match": True}, {"exact_match": False}]},
        {"field_checks": []},
        {"error": "failed"},
    ]
    assert _benchmark_stp_count(rows) == 1
