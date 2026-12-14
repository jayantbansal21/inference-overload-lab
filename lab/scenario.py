"""Shared parts of the scenarios.

A scenario module has three names:

- ``NAME``: a short ID.
- ``ENV``: the server settings for the scenario.
- ``async def run(ctx: Context) -> ScenarioResult``.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable
from dataclasses import dataclass, field
from typing import TypeVar

import httpx

from lab.client import infer
from lab.env import LabError, SetupError
from lab.poller import Poller
from lab.records import MetricsPoint
from lab.server import Server

T = TypeVar("T")

# The smallest public detection models. Each loads on CPU in a few seconds.
LIGHT_MODELS = ("yolov8n-640", "yolov8s-640", "yolov11n-640", "yolov11s-640")


@dataclass
class Context:
    server: Server
    api_key: str
    image: bytes
    client: httpx.AsyncClient
    notes: list[str] = field(default_factory=list)


async def warm(ctx: Context, model: str, timeout_s: float = 300.0) -> float:
    """Send requests to a model until one answers 200.

    The first request starts the load. While the load runs, the server can
    answer 503 (load timeout), so this function sends the request again.

    Returns:
        The seconds until the first 200.

    Raises:
        LabError: No 200 came in time.
        SetupError: The server refused the API key.
    """
    started = time.monotonic()
    last = None
    while time.monotonic() - started < timeout_s:
        last = await infer(ctx.client, model, ctx.image, ctx.api_key, timeout_s=120)
        if last.status == 200:
            return time.monotonic() - started
        if last.status in (401, 403):
            raise SetupError(f"the server refused the API key for {model}: {last}")
        await asyncio.sleep(1)
    raise LabError(f"{model} gave no 200 in {timeout_s:.0f}s; last answer: {last}")


@dataclass
class Observation:
    """What ``observe`` collected while the work ran."""

    points: list[MetricsPoint]
    ended: float
    memory: list[tuple[float, float]]


async def _sample_memory(
    server: Server, interval_s: float, out: list, stop: asyncio.Event
) -> None:
    while not stop.is_set():
        mb = await asyncio.to_thread(server.memory_mb)
        out.append((time.monotonic(), mb))
        try:
            await asyncio.wait_for(stop.wait(), interval_s)
        except asyncio.TimeoutError:
            pass


async def observe(
    ctx: Context,
    work: Awaitable[T],
    settle_s: float = 8.0,
    memory_interval_s: float | None = None,
) -> tuple[T, Observation]:
    """Run the work while a poller reads the server state.

    Args:
        ctx: The scenario context.
        work: The load to run.
        settle_s: Seconds to keep reading after the work ends, so the
            invariants can see the server return to rest.
        memory_interval_s: When set, read the container memory at this
            interval while the work runs. One read takes about 1 s.

    Returns:
        The result of the work, and the observation.
    """
    poller = Poller(ctx.server.base_url, ctx.server.auth_headers)
    poller.start()
    memory: list[tuple[float, float]] = []
    stop_memory = asyncio.Event()
    sampler = None
    if memory_interval_s is not None:
        sampler = asyncio.create_task(
            _sample_memory(ctx.server, memory_interval_s, memory, stop_memory)
        )
    try:
        result = await work
        ended = time.monotonic()
        stop_memory.set()
        await asyncio.sleep(settle_s)
    finally:
        stop_memory.set()
        if sampler is not None:
            await sampler
        points = await poller.stop()
    return result, Observation(points, ended, memory)


async def rejected_total(ctx: Context) -> float | None:
    """Read ``inference_requests_rejected_total`` one time."""
    from lab.poller import REJECTED, fetch_point

    point = await fetch_point(ctx.client, ctx.server.auth_headers)
    return point.values.get(REJECTED)


def rss_samples(points: list[MetricsPoint]) -> list[tuple[float, float]]:
    """Return ``(time_s, rss_mb)`` pairs from the metrics points.

    RSS is the memory of the server process. Unlike the container total, it
    does not include the page cache of model files, which the kernel can free.
    """
    from lab.poller import RSS

    return [(p.t, p.values[RSS] / 1e6) for p in points if p.values.get(RSS)]
