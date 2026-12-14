"""Churn allocator: RSS under model churn with the default glibc malloc and with
``MALLOC_ARENA_MAX=2``.

Under model churn, the RSS of the server grows for many minutes, and the
growth slows down over time. The hypothesis under test: the growth is heap
fragmentation across glibc malloc arenas. glibc creates up to 8 arenas per
CPU core for the threads of a process, and each ONNX Runtime session that
loads and unloads leaves freed memory in them. If the hypothesis is
correct, a lower arena count removes most of the growth.

This scenario runs the same churn three times, each time in a new container:

1. The image defaults.
2. ``MALLOC_ARENA_MAX=2``, which limits glibc to 2 arenas.
3. ``MALLOC_MMAP_THRESHOLD_=1048576``, which serves blocks of 1 MiB or more
   with ``mmap``, so that a free returns them to the OS.

Check: the RSS growth with the limit is less than half of the growth with
the defaults. The notes give the RSS growth of the third run and the latency
of each run, so the cost of each setting is visible.
"""

from __future__ import annotations

import time

from lab import invariants as inv
from lab.client import constant_rate
from lab.records import Check, RequestRecord, ScenarioResult
from lab.report import latency_summary
from lab.scenario import LIGHT_MODELS, Context, observe, rss_samples, warm

NAME = "churn_allocator"
ENV = {"INFERENCE_MAX_ACTIVE_MODELS": "2"}
ARENA_ENV = {**ENV, "MALLOC_ARENA_MAX": "2"}
# glibc returns freed blocks of 1 MiB or more to the OS at once.
MMAP_ENV = {**ENV, "MALLOC_MMAP_THRESHOLD_": "1048576"}
RPS = 4
DURATION_S = 360


async def _churn(ctx: Context) -> tuple[list[RequestRecord], float, float, float]:
    """Run the churn and return the records, the RSS at start and end, and the slope."""
    for model in LIGHT_MODELS:
        await warm(ctx, model)
    records, obs = await observe(
        ctx,
        constant_rate(
            ctx.client, LIGHT_MODELS, ctx.image, ctx.api_key, RPS, DURATION_S
        ),
        settle_s=2,
    )
    rss = rss_samples(obs.points)
    if not rss:  # the server does not export process_resident_memory_bytes
        return records, None, None, None
    # Mean of the first and last 30 s, so one sample does not decide.
    head = [mb for t, mb in rss if t <= rss[0][0] + 30]
    tail = [mb for t, mb in rss if t >= rss[-1][0] - 30]
    start, end = sum(head) / len(head), sum(tail) / len(tail)
    return records, start, end, inv.memory_slope(rss)


def _latency_note(label: str, records: list[RequestRecord]) -> str:
    ok = [r for r in records if r.status == 200]
    stats = latency_summary([RequestRecord("all", r.started, r.ended, 200) for r in ok])
    s = stats[("all", "200")]
    return (
        f"{label}: {len(ok)} of {len(records)} with 200, "
        f"p50 {s['p50_s'] * 1000:.0f} ms, p95 {s['p95_s'] * 1000:.0f} ms"
    )


async def run(ctx: Context) -> ScenarioResult:
    result = ScenarioResult(NAME, ENV, started=time.monotonic())
    default_records, d_start, d_end, d_slope = await _churn(ctx)

    ctx.server.stop()
    ctx.server = ctx.server.replaced(ARENA_ENV)
    ctx.server.start()
    arena_records, a_start, a_end, a_slope = await _churn(ctx)

    ctx.server.stop()
    ctx.server = ctx.server.replaced(MMAP_ENV)
    ctx.server.start()
    mmap_records, m_start, m_end, m_slope = await _churn(ctx)

    result.env = {
        **ENV,
        "run 2: MALLOC_ARENA_MAX": "2",
        "run 3: MALLOC_MMAP_THRESHOLD_": "1048576",
    }
    result.records = default_records + arena_records + mmap_records
    result.checks = [inv.bounded_outcome(result.records)]
    if d_start is None or a_start is None:
        result.checks.append(
            Check("arena_limit_reduces_growth", "skipped", "no RSS metric")
        )
    else:
        d_growth, a_growth = d_end - d_start, a_end - a_start
        result.checks.append(
            Check(
                "arena_limit_reduces_growth",
                "pass" if a_growth < d_growth / 2 else "fail",
                f"RSS growth in {DURATION_S}s: defaults {d_growth:.0f} MB "
                f"({d_start:.0f} -> {d_end:.0f}, {d_slope:.1f} MB/min); "
                f"MALLOC_ARENA_MAX=2 {a_growth:.0f} MB "
                f"({a_start:.0f} -> {a_end:.0f}, {a_slope:.1f} MB/min)",
            )
        )
    result.notes.append(_latency_note("defaults", default_records))
    result.notes.append(_latency_note("MALLOC_ARENA_MAX=2", arena_records))
    result.notes.append(_latency_note("MALLOC_MMAP_THRESHOLD_=1048576", mmap_records))
    if m_start is not None:
        result.notes.append(
            f"MALLOC_MMAP_THRESHOLD_=1048576: RSS growth {m_end - m_start:.0f} MB "
            f"({m_start:.0f} -> {m_end:.0f}, {m_slope:.1f} MB/min)"
        )
    return result
