import math

from lab.metrics import metric_sum, parse_prometheus

TEXT = """\
# HELP inference_requests_queued Number of requests waiting.
# TYPE inference_requests_queued gauge
inference_requests_queued 3.0
inference_requests_rejected_total{reason="queue_timeout"} 4.0
inference_requests_rejected_total{reason="queue_disabled"} 1.0
inference_request_queue_wait_seconds_bucket{le="+Inf",outcome="acquired"} 7.0
http_requests_total{handler="/v2/models/infer",method="POST",status="5xx"} 2.0
weird_metric{path="/a,b",note="say \\"hi\\""} NaN
"""


def test_parses_plain_gauge():
    samples = parse_prometheus(TEXT)
    assert samples["inference_requests_queued"][0].value == 3.0
    assert samples["inference_requests_queued"][0].labels == {}


def test_parses_labels_with_commas_and_escaped_quotes():
    sample = parse_prometheus(TEXT)["weird_metric"][0]
    assert sample.labels == {"path": "/a,b", "note": 'say "hi"'}
    assert math.isnan(sample.value)


def test_parses_inf_label_and_histogram_bucket():
    sample = parse_prometheus(TEXT)["inference_request_queue_wait_seconds_bucket"][0]
    assert sample.labels == {"le": "+Inf", "outcome": "acquired"}
    assert sample.value == 7.0


def test_metric_sum_filters_labels():
    samples = parse_prometheus(TEXT)
    assert metric_sum(samples, "inference_requests_rejected_total") == 5.0
    assert (
        metric_sum(samples, "inference_requests_rejected_total", reason="queue_timeout")
        == 4.0
    )


def test_metric_sum_returns_none_for_absent_metric():
    assert metric_sum(parse_prometheus(TEXT), "no_such_metric") is None


def test_metric_sum_returns_zero_when_filter_matches_nothing():
    samples = parse_prometheus(TEXT)
    assert (
        metric_sum(samples, "inference_requests_rejected_total", reason="other") == 0.0
    )
