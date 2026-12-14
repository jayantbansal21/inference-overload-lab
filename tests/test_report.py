import json

from lab.records import Check, MetricsPoint, RequestRecord, ScenarioResult
from lab.report import latency_summary, render_summary, result_to_json


def _result():
    records = [
        RequestRecord("a", 0.0, 0.1, 200),
        RequestRecord("a", 0.0, 0.3, 200),
        RequestRecord("b", 0.0, 2.0, 503, error_code="SERVER_BUSY"),
    ]
    return ScenarioResult(
        name="demo",
        env={"INFERENCE_MAX_ACTIVE_MODELS": "2"},
        checks=[
            Check("bounded_outcome", "pass", "3 requests"),
            Check("model_cap", "fail", "3 models stayed loaded for 4.0s"),
            Check("rejections_match", "skipped", "counter absent"),
        ],
        records=records,
        points=[MetricsPoint(t=0.0, values={}, loaded_models=["a"], ready=True)],
        notes=["secret-key in a note"],
    )


def test_render_summary_has_one_row_per_check_and_the_failure_evidence():
    text = render_summary([_result()], meta={"image": "img:1"}, secret="secret-key")
    assert "| demo | model_cap | FAIL |" in text
    assert "| demo | bounded_outcome | pass |" in text
    assert "| demo | rejections_match | skipped |" in text
    assert "3 models stayed loaded for 4.0s" in text
    assert "img:1" in text


def test_render_summary_redacts_the_key():
    text = render_summary([_result()], meta={}, secret="secret-key")
    assert "secret-key" not in text


def test_latency_summary_groups_by_model_and_status():
    rows = latency_summary(_result().records)
    assert rows[("a", "200")]["count"] == 2
    assert rows[("a", "200")]["p50_s"] == 0.1
    assert rows[("b", "503 SERVER_BUSY")]["max_s"] == 2.0


def test_result_to_json_is_serializable_and_redacted():
    data = result_to_json(_result(), secret="secret-key")
    text = json.dumps(data)
    assert "secret-key" not in text
    assert data["passed"] is False
    assert len(data["records"]) == 3
