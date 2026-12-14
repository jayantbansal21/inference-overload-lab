"""Slow neighbor: a slow model and a fast model share a small thread pool.

The server README says that with the in-flight cap off, slow models can hold
every thread of the shared pool, and that ``INFERENCE_MAX_INFLIGHT_PER_MODEL``
fixes this. This scenario measures both settings with the same load:

1. Cap off: the slow model gets 8 concurrent clients, and the fast model
   gets 4 requests per second. The pool has 2 threads.
2. Cap 1: the same load, with at most 1 in-flight request per model.

Check: with the cap on, the p95 latency of the fast model is below 1 s.
"""

from __future__ import annotations

import asyncio
import time

from lab import invariants as inv
from lab.client import closed_loop, constant_rate
from lab.records import Check, RequestRecord, ScenarioResult
from lab.report import latency_summary
from lab.scenario import Context, observe, warm

NAME = "slow_neighbor"
SLOW, FAST = "yolov8x-640", "yolov11n-640"
ENV = {
    "INFERENCE_DIRECT_MAX_WORKERS": "2",
    "MAX_CONCURRENT_INFERENCE_REQUESTS": "32",
    "INFERENCE_MAX_INFLIGHT_PER_MODEL": "0",
}
CAPPED_ENV = {**ENV, "INFERENCE_MAX_INFLIGHT_PER_MODEL": "1"}
DURATION_S = 30
FAST_P95_LIMIT_S = 1.0


async def _phase(ctx: Context) -> tuple[list[RequestRecord], float]:
    for model in (SLOW, FAST):
        await warm(ctx, model)

    async def load():
        slow, fast = await asyncio.gather(
            closed_loop(ctx.client, SLOW, ctx.image, ctx.api_key, 8, DURATION_S),
            constant_rate(ctx.client, [FAST], ctx.image, ctx.api_key, 4, DURATION_S),
        )
        return slow + fast

    records, _ = await observe(ctx, load(), settle_s=2)
    fast = latency_summary([r for r in records if r.model == FAST])
    p95 = max((s["p95_s"] for s in fast.values()), default=float("nan"))
    return records, p95


async def run(ctx: Context) -> ScenarioResult:
    result = ScenarioResult(NAME, ENV, started=time.monotonic())
    open_records, open_p95 = await _phase(ctx)

    # Phase 2 needs a server with other settings: replace the container.
    ctx.server.stop()
    ctx.server = ctx.server.replaced(CAPPED_ENV)
    ctx.server.start()
    capped_records, capped_p95 = await _phase(ctx)

    result.records = open_records + capped_records
    result.env = {**ENV, "phase 2: INFERENCE_MAX_INFLIGHT_PER_MODEL": "1"}
    result.checks = [
        inv.bounded_outcome(result.records),
        Check(
            "fast_model_protected",
            "pass" if capped_p95 < FAST_P95_LIMIT_S else "fail",
            f"{FAST} p95 {open_p95:.2f}s with the cap off, "
            f"{capped_p95:.2f}s with the cap on (limit {FAST_P95_LIMIT_S}s)",
        ),
    ]
    for label, records in (("cap off", open_records), ("cap 1", capped_records)):
        slow_ok = sum(1 for r in records if r.model == SLOW and r.status == 200)
        result.notes.append(f"{label}: {slow_ok} slow requests served")
    return result
