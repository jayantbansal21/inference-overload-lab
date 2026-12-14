"""Queue burst: many requests at the same moment against a small queue.

With 2 slots and a 2 s queue timeout, a burst of 40 requests to a 140 ms
model cannot finish in time. The server must serve some of them, answer the
rest with 503 and ``Retry-After``, and return to rest.

Checks: each request ends with a documented answer, the gauges return to
zero, and the 503 answers match ``inference_requests_rejected_total``.
"""

from __future__ import annotations

import time

from lab import invariants as inv
from lab.client import burst
from lab.records import CONCURRENCY_LIMIT, ScenarioResult
from lab.scenario import Context, observe, rejected_total, warm

NAME = "queue_burst"
MODEL = "yolov8m-640"
BURST = 40
ENV = {
    "MAX_CONCURRENT_INFERENCE_REQUESTS": "2",
    "CONCURRENT_INFERENCE_REQUESTS_QUEUE_TIMEOUT": "2",
}


async def run(ctx: Context) -> ScenarioResult:
    result = ScenarioResult(NAME, ENV, started=time.monotonic())
    await warm(ctx, MODEL)
    before = await rejected_total(ctx)
    records, obs = await observe(
        ctx, burst(ctx.client, MODEL, ctx.image, ctx.api_key, BURST)
    )
    after = await rejected_total(ctx)
    result.records, result.points = records, obs.points
    result.checks = [
        inv.bounded_outcome(records),
        inv.gauges_return_to_zero(obs.points, after=obs.ended),
        inv.rejections_match(records, before, after),
        inv.readiness_held(obs.points, allowed_gaps=[]),
    ]
    served = sum(1 for r in records if r.status == 200)
    limited = sum(1 for r in records if r.error_code == CONCURRENCY_LIMIT)
    peak = max((p.values.get("inference_requests_queued") or 0) for p in obs.points)
    result.notes.append(
        f"{served} served, {limited} rejected by the queue, peak queue {peak:g}"
    )
    return result
