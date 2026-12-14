"""Load during traffic: a third model arrives while two models serve traffic.

Models A and B fill the cap of 2 and get steady traffic. Then a client starts
to use model C. The load of C must evict A or B. The evicted model gets a
request soon after, so it loads again and evicts the other one.

Checks: each request ends with a documented answer, and the loaded-model
count returns to the cap. The notes give the cost: the answers that were
not 200, and the slowest request of each model.
"""

from __future__ import annotations

import asyncio
import time

from lab import invariants as inv
from lab.client import constant_rate
from lab.records import ScenarioResult
from lab.report import latency_summary
from lab.scenario import Context, observe, warm

NAME = "load_during_traffic"
A, B, C = "yolov8n-640", "yolov8s-640", "yolov11n-640"
CAP = 2
ENV = {
    "INFERENCE_MAX_ACTIVE_MODELS": str(CAP),
    "MAX_CONCURRENT_INFERENCE_REQUESTS": "8",
}
DURATION_S = 40
C_STARTS_AT_S = 10


async def run(ctx: Context) -> ScenarioResult:
    result = ScenarioResult(NAME, ENV, started=time.monotonic())
    for model in (C, A, B):  # cache C weights, then leave A and B loaded
        await warm(ctx, model)

    async def traffic():
        steady = asyncio.create_task(
            constant_rate(ctx.client, [A, B], ctx.image, ctx.api_key, 4, DURATION_S)
        )
        await asyncio.sleep(C_STARTS_AT_S)
        newcomer = await constant_rate(
            ctx.client, [C], ctx.image, ctx.api_key, 1, DURATION_S - C_STARTS_AT_S
        )
        return await steady + newcomer

    records, obs = await observe(ctx, traffic(), settle_s=25)
    result.records, result.points = records, obs.points
    result.checks = [
        inv.bounded_outcome(records),
        inv.model_cap(obs.points, cap=CAP, settle_s=20),
        inv.gauges_return_to_zero(obs.points, after=obs.ended),
    ]
    for (model, outcome), stats in latency_summary(records).items():
        result.notes.append(
            f"{model} {outcome}: {stats['count']} requests, max {stats['max_s']:.2f}s"
        )
    return result
