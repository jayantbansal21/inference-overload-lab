"""Periodic reads of /metrics, /readiness, and the loaded-model list."""

from __future__ import annotations

import asyncio
import time

import httpx

from lab.invariants import IN_FLIGHT, QUEUED
from lab.metrics import metric_sum, parse_prometheus
from lab.records import MetricsPoint

REJECTED = "inference_requests_rejected_total"
RSS = "process_resident_memory_bytes"
# This route is exempt from the concurrency limit, so the reads of the poller
# never take a slot, wait in the queue, or change the queue counters.
MODELS_ROUTE = "/v2/server/info"
WATCHED = (IN_FLIGHT, QUEUED, REJECTED, RSS)


async def fetch_point(
    client: httpx.AsyncClient, auth_headers: dict[str, str]
) -> MetricsPoint:
    """Read the server state one time. A failed read gives None for that part.

    Args:
        client: A client with ``base_url`` set to the server.
        auth_headers: Headers for ``GET /v2/server/info``.
    """
    t = time.monotonic()
    values: dict[str, float | None] = {name: None for name in WATCHED}
    models: list[str] | None = None
    ready: bool | None = None
    try:
        samples = parse_prometheus((await client.get("/metrics", timeout=2)).text)
        values = {name: metric_sum(samples, name) for name in WATCHED}
    except httpx.HTTPError:
        pass
    try:
        response = await client.get(MODELS_ROUTE, headers=auth_headers, timeout=2)
        if response.status_code == 200:
            models = sorted(response.json()["models"])
    except (httpx.HTTPError, KeyError, ValueError):
        pass
    try:
        ready = (await client.get("/readiness", timeout=2)).status_code == 200
    except httpx.HTTPError:
        ready = False
    return MetricsPoint(t=t, values=values, loaded_models=models, ready=ready)


class Poller:
    """Read the server state at a fixed interval until ``stop()``.

    Args:
        base_url: The server URL.
        auth_headers: Headers for ``GET /v2/server/info``.
        interval_s: Seconds between two reads.
    """

    def __init__(
        self, base_url: str, auth_headers: dict[str, str], interval_s: float = 0.25
    ) -> None:
        self.base_url = base_url
        self.auth_headers = auth_headers
        self.interval_s = interval_s
        self.points: list[MetricsPoint] = []
        self._stop = asyncio.Event()
        self._task: asyncio.Task | None = None

    def start(self) -> None:
        self._task = asyncio.create_task(self._run())

    async def stop(self) -> list[MetricsPoint]:
        """Stop the reads and return all points."""
        self._stop.set()
        if self._task is not None:
            await self._task
        return self.points

    async def _run(self) -> None:
        # A separate client, so the load does not delay the reads.
        async with httpx.AsyncClient(base_url=self.base_url) as client:
            while not self._stop.is_set():
                self.points.append(await fetch_point(client, self.auth_headers))
                try:
                    await asyncio.wait_for(self._stop.wait(), self.interval_s)
                except asyncio.TimeoutError:
                    pass
