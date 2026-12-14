"""Crash and recover: the server restarts under load.

In the image, uvicorn is process 1 with one worker, so a crash of the worker
stops the container. A restart policy (Docker or Kubernetes) starts it again.
This scenario restarts the container during steady traffic, with one pinned
model.

The README says that readiness stays false until the pinned models are
loaded. So a load balancer that follows readiness never sends a request to a
server that must load the model first.

Checks: outside the restart window, each request ends with a documented
answer. After readiness returns, the first request to the pinned model is
served without a cold start (the server header ``x-model-cold-start`` is
``false``).
"""

from __future__ import annotations

import asyncio
import time

from lab import invariants as inv
from lab.client import constant_rate, infer
from lab.records import Check, ScenarioResult
from lab.scenario import Context, observe, warm

NAME = "crash_recover"
PINNED = "yolov8n-640"
ENV = {"PINNED_MODELS": PINNED, "MAX_CONCURRENT_INFERENCE_REQUESTS": "8"}
DURATION_S = 40
RESTART_AT_S = 10
READY_TIMEOUT_S = 120


async def run(ctx: Context) -> ScenarioResult:
    result = ScenarioResult(NAME, ENV, started=time.monotonic())
    await warm(ctx, PINNED)
    window: list[float] = []
    first_after: list = []

    async def traffic_with_restart():
        load = asyncio.create_task(
            constant_rate(ctx.client, [PINNED], ctx.image, ctx.api_key, 3, DURATION_S)
        )
        await asyncio.sleep(RESTART_AT_S)
        window.append(time.monotonic())
        await asyncio.to_thread(ctx.server.restart)
        await asyncio.to_thread(ctx.server.wait_ready, READY_TIMEOUT_S)
        window.append(time.monotonic())
        first_after.append(await infer(ctx.client, PINNED, ctx.image, ctx.api_key))
        return await load

    records, obs = await observe(ctx, traffic_with_restart())
    start, end = window
    outside = [r for r in records if r.ended < start or r.started > end]
    inside = [r for r in records if r not in outside]
    probe = first_after[0]
    result.records, result.points = records + [probe], obs.points
    result.checks = [
        inv.bounded_outcome(outside),
        inv.readiness_held(obs.points, allowed_gaps=[(start, end + 1)]),
        Check(
            "pinned_model_ready",
            "pass" if probe.status == 200 and probe.cold_start is False else "fail",
            f"first request after readiness: {probe.status} in "
            f"{probe.latency_s:.2f}s, x-model-cold-start={probe.cold_start}",
        ),
    ]
    kinds = sorted({str(r.status or r.error) for r in inside})
    result.notes.append(
        f"restart to ready: {end - start:.1f}s; {len(inside)} requests in the "
        f"window ended with {kinds}"
    )
    return result
