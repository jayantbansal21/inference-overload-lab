from lab import invariants as inv
from lab.records import CONCURRENCY_LIMIT, MetricsPoint, RequestRecord


def rec(status, *, t=0.0, error=None, code=None, model="m"):
    return RequestRecord(
        model=model,
        started=t,
        ended=t + 0.1,
        status=status,
        error=error,
        error_code=code,
    )


def pt(t, *, in_flight=0.0, queued=0.0, rejected=0.0, models=None, ready=True):
    values = {
        "inference_requests_in_flight": in_flight,
        "inference_requests_queued": queued,
        "inference_requests_rejected_total": rejected,
    }
    return MetricsPoint(t=t, values=values, loaded_models=models, ready=ready)


# bounded_outcome


def test_bounded_outcome_passes_on_documented_codes():
    assert inv.bounded_outcome([rec(200), rec(503), rec(429)]).outcome == "pass"


def test_bounded_outcome_fails_on_500_and_names_model():
    check = inv.bounded_outcome([rec(200), rec(500, t=3.0, model="yolov8n-640")])
    assert check.outcome == "fail"
    assert "yolov8n-640" in check.evidence and "500" in check.evidence


def test_bounded_outcome_fails_on_client_timeout():
    check = inv.bounded_outcome([rec(None, error="timeout")])
    assert check.outcome == "fail"
    assert "timeout" in check.evidence


def test_bounded_outcome_skips_without_records():
    assert inv.bounded_outcome([]).outcome == "skipped"


# model_cap


def test_model_cap_allows_short_overshoot():
    points = [
        pt(0, models=["a", "b"]),
        pt(1, models=["a", "b", "c"]),
        pt(1.5, models=["b", "c"]),
    ]
    assert inv.model_cap(points, cap=2, settle_s=2.0).outcome == "pass"


def test_model_cap_fails_on_long_overshoot():
    points = [pt(t, models=["a", "b", "c"]) for t in range(6)]
    check = inv.model_cap(points, cap=2, settle_s=2.0)
    assert check.outcome == "fail"
    assert "3 models" in check.evidence


def test_model_cap_skips_without_model_lists():
    assert inv.model_cap([pt(0), pt(1)], cap=2, settle_s=2.0).outcome == "skipped"


# gauges_return_to_zero


def test_gauges_return_to_zero_passes():
    points = [pt(0, in_flight=2, queued=5), pt(10, in_flight=0, queued=0), pt(12)]
    assert inv.gauges_return_to_zero(points, after=8.0, within_s=1.0).outcome == "pass"


def test_gauges_return_to_zero_fails_on_stuck_queue():
    points = [pt(0, queued=5), pt(10, queued=1), pt(12, queued=1)]
    check = inv.gauges_return_to_zero(points, after=8.0, within_s=1.0)
    assert check.outcome == "fail"
    assert "inference_requests_queued=1" in check.evidence


def test_gauges_return_to_zero_skips_when_metric_absent():
    points = [
        MetricsPoint(
            t=10,
            values={
                "inference_requests_in_flight": None,
                "inference_requests_queued": None,
            },
        )
    ]
    assert (
        inv.gauges_return_to_zero(points, after=0.0, within_s=1.0).outcome == "skipped"
    )


def test_gauges_return_to_zero_skips_without_late_points():
    assert (
        inv.gauges_return_to_zero([pt(0)], after=8.0, within_s=1.0).outcome == "skipped"
    )


# rejections_match


def test_rejections_match_counts_only_queue_rejections():
    records = [rec(503, code=CONCURRENCY_LIMIT)] * 3 + [rec(503, code="SERVER_BUSY")]
    assert inv.rejections_match(records, before=1.0, after=4.0).outcome == "pass"


def test_rejections_match_fails_on_difference():
    records = [rec(503, code=CONCURRENCY_LIMIT)] * 3
    check = inv.rejections_match(records, before=0.0, after=5.0)
    assert check.outcome == "fail"
    assert "client saw 3" in check.evidence and "counter grew by 5" in check.evidence


def test_rejections_match_skips_when_counter_absent():
    assert (
        inv.rejections_match([rec(200)], before=None, after=None).outcome == "skipped"
    )


# readiness_held


def test_readiness_held_ignores_allowed_gap():
    points = [pt(0), pt(5, ready=False), pt(9)]
    assert inv.readiness_held(points, allowed_gaps=[(4.0, 8.0)]).outcome == "pass"


def test_readiness_held_fails_outside_gap():
    check = inv.readiness_held([pt(0), pt(5, ready=False)], allowed_gaps=[])
    assert check.outcome == "fail"
    assert "5.0" in check.evidence


def test_readiness_held_skips_without_readiness():
    assert inv.readiness_held([pt(0, ready=None)], allowed_gaps=[]).outcome == "skipped"


# memory_returns


def test_memory_returns():
    assert inv.memory_returns(baseline_mb=900, final_mb=1100).outcome == "pass"
    check = inv.memory_returns(baseline_mb=900, final_mb=2000)
    assert check.outcome == "fail"
    assert "1100" in check.evidence


# memory_trend


def test_memory_trend_passes_on_flat_memory():
    samples = [(t * 10.0, 1500.0 + (t % 2) * 20) for t in range(13)]
    assert inv.memory_trend(samples, max_mb_per_min=30).outcome == "pass"


def test_memory_trend_fails_on_steady_growth():
    samples = [(t * 10.0, 1500.0 + t * 10) for t in range(13)]  # 60 MB per minute
    check = inv.memory_trend(samples, max_mb_per_min=30)
    assert check.outcome == "fail"
    assert "60.0 MB/min" in check.evidence


def test_memory_trend_skips_short_series():
    assert (
        inv.memory_trend([(0.0, 1.0), (1.0, 2.0)], max_mb_per_min=30).outcome
        == "skipped"
    )


def test_memory_slope_is_none_without_two_distinct_times():
    assert inv.memory_slope([]) is None
    assert inv.memory_slope([(1.0, 100.0)]) is None
    assert inv.memory_slope([(1.0, 100.0), (1.0, 200.0)]) is None


def test_gauges_skip_when_one_gauge_is_absent():
    points = [MetricsPoint(t, {inv.IN_FLIGHT: 0.0}) for t in (10.0, 11.0)]
    check = inv.gauges_return_to_zero(points, after=0.0, within_s=5.0)
    assert check.outcome == "skipped"
    assert inv.QUEUED in check.evidence
