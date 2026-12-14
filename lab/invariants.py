"""Invariant checks. Each check returns pass, fail, or skipped with evidence.

A check returns "skipped" when the data it needs is absent. A skipped check
is never a pass: the report shows it so that a reader sees the gap.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Sequence

from lab.records import CONCURRENCY_LIMIT, Check, MetricsPoint, RequestRecord

DOCUMENTED_STATUSES = frozenset({200, 400, 404, 429, 503})
IN_FLIGHT = "inference_requests_in_flight"
QUEUED = "inference_requests_queued"


def _describe(r: RequestRecord) -> str:
    what = r.status if r.status is not None else r.error
    code = f" {r.error_code}" if r.error_code else ""
    return (
        f"t={r.started:.2f}s model={r.model} -> {what}{code} after {r.latency_s:.2f}s"
    )


def bounded_outcome(
    records: Sequence[RequestRecord], allowed: frozenset[int] = DOCUMENTED_STATUSES
) -> Check:
    name = "bounded_outcome"
    if not records:
        return Check(name, "skipped", "no requests ran")
    bad = [r for r in records if r.status not in allowed]
    if not bad:
        kinds = Counter(r.status for r in records)
        return Check(name, "pass", f"{len(records)} requests, statuses {dict(kinds)}")
    kinds = Counter(r.status if r.status is not None else r.error for r in bad)
    examples = "; ".join(_describe(r) for r in bad[:5])
    return Check(
        name,
        "fail",
        f"{len(bad)} of {len(records)} requests had no documented outcome {dict(kinds)}. "
        f"Examples: {examples}",
    )


def model_cap(points: Sequence[MetricsPoint], cap: int, settle_s: float) -> Check:
    """Fail when the loaded-model count stays above the cap for more than settle_s.

    The model manager documents a short overshoot while concurrent loads run.
    """
    name = "model_cap"
    known = [p for p in points if p.loaded_models is not None]
    if not known:
        return Check(name, "skipped", "no loaded-model lists were collected")
    over_since: float | None = None
    worst = (0.0, 0, [])
    for p in known:
        count = len(p.loaded_models)
        if count > cap:
            over_since = p.t if over_since is None else over_since
            duration = p.t - over_since
            if duration > worst[0]:
                worst = (duration, count, p.loaded_models)
        else:
            over_since = None
    duration, count, models = worst
    if duration > settle_s:
        return Check(
            name,
            "fail",
            f"{count} models stayed loaded for {duration:.1f}s with a cap of {cap}: {models}",
        )
    peak = max(len(p.loaded_models) for p in known)
    return Check(name, "pass", f"peak {peak} models with a cap of {cap}")


def gauges_return_to_zero(
    points: Sequence[MetricsPoint], after: float, within_s: float = 5.0
) -> Check:
    """After the load stops at `after`, both gauges must read 0 from after+within_s on."""
    name = "gauges_return_to_zero"
    late = [p for p in points if p.t >= after + within_s]
    if not late:
        return Check(name, "skipped", "no metrics points after the settle time")
    absent = [
        g for g in (IN_FLIGHT, QUEUED) if all(p.values.get(g) is None for p in late)
    ]
    if absent:
        return Check(name, "skipped", f"the server did not serve {', '.join(absent)}")
    for p in late:
        stuck = [f"{g}={p.values[g]:g}" for g in (IN_FLIGHT, QUEUED) if p.values.get(g)]
        if stuck:
            return Check(
                name,
                "fail",
                f"{', '.join(stuck)} at t={p.t:.1f}s, {p.t - after:.1f}s after the load stopped",
            )
    return Check(name, "pass", f"both gauges read 0 on {len(late)} points")


def rejections_match(
    records: Iterable[RequestRecord], before: float | None, after: float | None
) -> Check:
    name = "rejections_match"
    if before is None or after is None:
        return Check(
            name,
            "skipped",
            "the server did not serve inference_requests_rejected_total",
        )
    client = sum(
        1 for r in records if r.status == 503 and r.error_code == CONCURRENCY_LIMIT
    )
    delta = after - before
    evidence = f"client saw {client} concurrency-limit 503s, counter grew by {delta:g}"
    return Check(name, "pass" if client == delta else "fail", evidence)


def readiness_held(
    points: Sequence[MetricsPoint], allowed_gaps: Sequence[tuple[float, float]]
) -> Check:
    name = "readiness_held"
    known = [p for p in points if p.ready is not None]
    if not known:
        return Check(name, "skipped", "/readiness was never read")

    def allowed(t: float) -> bool:
        return any(start <= t <= end for start, end in allowed_gaps)

    bad = [p for p in known if not p.ready and not allowed(p.t)]
    if bad:
        times = ", ".join(f"{p.t:.1f}" for p in bad[:5])
        return Check(
            name, "fail", f"not ready at t={times}s (outside the allowed gaps)"
        )
    return Check(
        name, "pass", f"ready on all {len(known)} reads outside the allowed gaps"
    )


def memory_returns(
    baseline_mb: float, final_mb: float, tolerance_mb: float = 300
) -> Check:
    name = "memory_returns"
    growth = final_mb - baseline_mb
    evidence = f"baseline {baseline_mb:.0f} MB, final {final_mb:.0f} MB, growth {growth:.0f} MB"
    return Check(name, "pass" if growth <= tolerance_mb else "fail", evidence)


def memory_slope(samples: Sequence[tuple[float, float]]) -> float | None:
    """Return the least-squares growth of memory in MB per minute.

    Args:
        samples: ``(time_s, memory_mb)`` pairs.

    Returns:
        The slope, or None when the samples have fewer than two distinct
        times (for example, the server does not export the RSS metric).
    """
    n = len(samples)
    if len({t for t, _ in samples}) < 2:
        return None
    mean_t = sum(t for t, _ in samples) / n
    mean_m = sum(m for _, m in samples) / n
    var_t = sum((t - mean_t) ** 2 for t, _ in samples)
    slope = sum((t - mean_t) * (m - mean_m) for t, m in samples) / var_t
    return slope * 60


def memory_trend(
    samples: Sequence[tuple[float, float]], max_mb_per_min: float, min_samples: int = 6
) -> Check:
    """Fail when memory grows faster than ``max_mb_per_min`` during the load.

    The slope comes from a least-squares line through all samples, so one
    spike does not decide the outcome.

    Args:
        samples: ``(time_s, memory_mb)`` pairs, in time order.
        max_mb_per_min: The largest growth rate that passes.
        min_samples: Fewer samples than this give "skipped".
    """
    name = "memory_trend"
    if len(samples) < min_samples:
        return Check(name, "skipped", f"only {len(samples)} memory samples")
    per_min = memory_slope(samples)
    first, last = samples[0][1], samples[-1][1]
    evidence = (
        f"{per_min:.1f} MB/min over {samples[-1][0] - samples[0][0]:.0f}s "
        f"({first:.0f} -> {last:.0f} MB, {len(samples)} samples, "
        f"limit {max_mb_per_min:.1f} MB/min)"
    )
    return Check(name, "pass" if per_min <= max_mb_per_min else "fail", evidence)


def format_slope(per_min: float | None) -> str:
    """Format a memory slope for a note, or say that the data is absent."""
    return "no data" if per_min is None else f"{per_min:.1f} MB/min"
