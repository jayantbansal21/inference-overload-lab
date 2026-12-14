"""Cancel while queued: clients drop their requests while they wait in the queue.

The server README says that a client disconnect while a request waits is not
detected, and that such a request ends as ``acquired``. So the server still
runs the work for a client that left. This scenario measures that cost, and
checks that the dropped requests do not keep a slot or a queue entry.

Checks: the gauges return to zero, and a request after the cancels gets a
slot at once (no slot leaked).
"""

from __future__ import annotations

import asyncio
import time

from lab import invariants as inv
from lab.client import infer, infer_until_cancelled
from lab.metrics import metric_sum, parse_prometheus
from lab.records import Check, ScenarioResult
from lab.scenario import Context, observe, warm

NAME = "cancel_queued"
MODEL = "yolov8x-640"  # about 400 ms per request, so the queue fills
CLIENTS = 20
CANCEL_AFTER_S = 0.5
ENV = {
    "MAX_CONCURRENT_INFERENCE_REQUESTS": "2",
    "CONCURRENT_INFERENCE_REQUESTS_QUEUE_TIMEOUT": "30",
}
WAIT_COUNT = "inference_request_queue_wait_seconds_count"
# The dropped requests still run, 2 at a time. A run on the M4 Pro needed
# about 7.5 s to drain 19 of them, so the check allows twice that.
SETTLE_S = 20.0
DRAIN_S = 15.0


async def _wait_outcomes(ctx: Context) -> dict[str, float | None]:
    samples = parse_prometheus((await ctx.client.get("/metrics")).text)
    return {
        o: metric_sum(samples, WAIT_COUNT, outcome=o)
        for o in ("acquired", "rejected", "cancelled")
    }


def dropped_cost(dropped: int, grew: dict[str, float | None]) -> str:
    """Describe how many requests ran for clients that left the queue.

    The server README documents that a disconnect while queued is not
    detected, so this is a measured cost, not a check.

    Args:
        dropped: Number of clients that closed the connection while queued.
        grew: Increase of the queue-wait count for each outcome, or None when
            the server does not export it.
    """
    if grew.get("acquired") is None or grew.get("cancelled") is None:
        return f"{dropped} clients left the queue; no queue wait metrics"
    acquired, cancelled = int(grew["acquired"]), int(grew["cancelled"])
    ran_for_gone = max(acquired - (CLIENTS - dropped), 0)
    return (
        f"{dropped} of {CLIENTS} clients left the queue; {acquired} requests "
        f"acquired a slot and {cancelled} counted as cancelled, so "
        f"{ran_for_gone} ran the model for a gone client (documented: a "
        "disconnect while queued is not detected)"
    )


async def run(ctx: Context) -> ScenarioResult:
    result = ScenarioResult(NAME, ENV, started=time.monotonic())
    await warm(ctx, MODEL)
    before = await _wait_outcomes(ctx)

    async def cancels():
        return await asyncio.gather(
            *(
                infer_until_cancelled(
                    ctx.client, MODEL, ctx.image, ctx.api_key, CANCEL_AFTER_S
                )
                for _ in range(CLIENTS)
            )
        )

    records, obs = await observe(ctx, cancels(), settle_s=SETTLE_S)
    after = await _wait_outcomes(ctx)
    probe = await infer(ctx.client, MODEL, ctx.image, ctx.api_key, timeout_s=10)

    result.records, result.points = list(records) + [probe], obs.points
    dropped = sum(1 for r in records if r.error == "cancelled")
    grew = {o: None if after[o] is None else after[o] - (before[o] or 0) for o in after}
    result.checks = [
        inv.gauges_return_to_zero(obs.points, after=obs.ended, within_s=DRAIN_S),
        Check(
            "slot_released",
            "pass" if probe.status == 200 and probe.latency_s < 2 else "fail",
            f"probe after the cancels: {probe.status} in {probe.latency_s:.2f}s",
        ),
    ]
    result.notes.append(dropped_cost(dropped, grew))
    return result
