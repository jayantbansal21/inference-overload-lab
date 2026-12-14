"""Model churn: requests across 4 models with room for only 2.

Each request to a model that is not loaded starts a load, and the load
evicts the least recently used model. This is the worst case for the LRU
cache, and it is common on shared servers with many small models.

The scenario has two phases in one container:

1. Control: the same request rate on 2 models. Nothing is evicted.
2. Churn: the same rate in turn across 4 models. Almost each request loads
   a model and evicts another.

The memory growth of the churn phase is compared with the control phase, so
normal growth (caches, allocator warm-up) does not count as a leak. The check
uses the RSS of the server process from /metrics. The container total from
``docker stats`` also counts the page cache of the model files that each
reload reads, so the report shows it only as a note.

Checks: each request ends with a documented answer, the loaded-model count
returns to the cap, the gauges return to zero, and memory does not grow from
load and unload cycles.
"""

from __future__ import annotations

import time

from lab import invariants as inv
from lab.client import constant_rate
from lab.records import ScenarioResult
from lab.scenario import LIGHT_MODELS, Context, observe, rss_samples, warm

NAME = "model_churn"
CAP = 2
ENV = {
    "INFERENCE_MAX_ACTIVE_MODELS": str(CAP),
    "MAX_CONCURRENT_INFERENCE_REQUESTS": "8",  # turns on the queue gauges
}
RPS = 4
PHASE_S = 180
# A model load takes 7-9 s on the test machine, so a few concurrent loads can
# keep the count above the cap for about one load time. 20 s is double that.
SETTLE_S = 20.0
# Churn may grow memory faster than the control by this factor, with a floor
# for the noise of the RSS samples.
TREND_FACTOR = 3.0
TREND_FLOOR_MB_PER_MIN = 10.0
WARMUP_S = 30.0


async def run(ctx: Context) -> ScenarioResult:
    result = ScenarioResult(NAME, ENV, started=time.monotonic())
    for model in LIGHT_MODELS:  # fill the weight cache, so loads do not download
        await warm(ctx, model)
    control_models = list(LIGHT_MODELS[-CAP:])  # the 2 models loaded now

    control, control_obs = await observe(
        ctx,
        constant_rate(ctx.client, control_models, ctx.image, ctx.api_key, RPS, PHASE_S),
        memory_interval_s=5,
    )
    control_slope = inv.memory_slope(rss_samples(control_obs.points))
    result.notes.append(
        f"control phase ({CAP} models, no eviction): "
        f"RSS {inv.format_slope(control_slope)}, "
        f"container {inv.format_slope(inv.memory_slope(control_obs.memory))}"
    )

    records, obs = await observe(
        ctx,
        constant_rate(ctx.client, LIGHT_MODELS, ctx.image, ctx.api_key, RPS, PHASE_S),
        settle_s=SETTLE_S + 5,
        memory_interval_s=5,
    )
    result.records, result.points, result.memory = records, obs.points, obs.memory
    limit = max(TREND_FLOOR_MB_PER_MIN, TREND_FACTOR * (control_slope or 0.0))
    rss = rss_samples(obs.points)
    # The first loads of the churn phase allocate once (more models than in the
    # control phase). Skip them, so the trend shows only repeated growth.
    churn_rss = [s for s in rss if s[0] >= rss[0][0] + WARMUP_S] if rss else []
    result.checks = [
        inv.bounded_outcome(control + records),
        inv.model_cap(obs.points, cap=CAP, settle_s=SETTLE_S),
        inv.gauges_return_to_zero(obs.points, after=obs.ended),
        inv.readiness_held(control_obs.points + obs.points, allowed_gaps=[]),
        inv.memory_trend(churn_rss, max_mb_per_min=limit),
    ]
    result.notes.append(
        "churn phase: container memory "
        f"{inv.format_slope(inv.memory_slope(obs.memory))} "
        "(includes the page cache of model files)"
    )
    served = sum(1 for r in records if r.status == 200)
    result.notes.append(f"churn phase: {served} of {len(records)} requests with 200")
    return result
