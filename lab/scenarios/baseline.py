"""Baseline: one model under a steady, low load.

This scenario checks the harness itself. With no limits under pressure, all
invariants must pass. If the baseline fails, no other result is valid.
"""

from __future__ import annotations

import time

from lab import invariants as inv
from lab.client import constant_rate
from lab.records import ScenarioResult
from lab.scenario import Context, observe, rejected_total, warm

NAME = "baseline"
MODEL = "yolov8n-640"
ENV = {"MAX_CONCURRENT_INFERENCE_REQUESTS": "8"}


async def run(ctx: Context) -> ScenarioResult:
    result = ScenarioResult(NAME, ENV, started=time.monotonic())
    cold = await warm(ctx, MODEL)
    result.notes.append(f"cold start of {MODEL}: {cold:.1f}s")
    before = await rejected_total(ctx)
    records, obs = await observe(
        ctx, constant_rate(ctx.client, [MODEL], ctx.image, ctx.api_key, 5, 30)
    )
    after = await rejected_total(ctx)
    result.records, result.points = records, obs.points
    result.checks = [
        inv.bounded_outcome(records),
        inv.gauges_return_to_zero(obs.points, after=obs.ended),
        inv.rejections_match(records, before, after),
        inv.readiness_held(obs.points, allowed_gaps=[]),
    ]
    return result
