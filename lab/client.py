"""Async load generation against POST /v2/models/infer."""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Sequence

import httpx

from lab.records import CONCURRENCY_LIMIT, RequestRecord

MAX_RPS = 20.0  # stays inside the free plan; see the design constraints


def extract_error_code(body: bytes) -> str | None:
    """Find the error code in a response body.

    Args:
        body: The raw response body.

    Returns:
        ``error_code`` of a v2 error body, ``CONCURRENCY_LIMIT`` for the body of
        the concurrency-limit middleware, or None for any other body.
    """
    try:
        data = json.loads(body)
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    if isinstance(data.get("error_code"), str):
        return data["error_code"]
    if "concurrent request limit" in str(data.get("message", "")):
        return CONCURRENCY_LIMIT
    return None


async def infer(
    client: httpx.AsyncClient,
    model: str,
    image: bytes,
    api_key: str,
    timeout_s: float = 60.0,
) -> RequestRecord:
    """Send one inference request and record what happened.

    Args:
        client: A client with ``base_url`` set to the server.
        model: The model ID.
        image: JPEG bytes.
        api_key: The Roboflow API key.
        timeout_s: The client-side limit for the whole request.

    Returns:
        The record. A client timeout gives ``status=None, error="timeout"``. A
        cancel of the calling task gives ``error="cancelled"`` and re-raises.
    """
    started = time.monotonic()
    try:
        response = await client.post(
            "/v2/models/infer",
            params={"model_id": model},
            content=image,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "image/jpeg",
            },
            timeout=timeout_s,
        )
    except httpx.TimeoutException:
        return RequestRecord(model, started, time.monotonic(), None, "timeout")
    except httpx.TransportError:
        return RequestRecord(model, started, time.monotonic(), None, "connection")
    code = None if response.status_code == 200 else extract_error_code(response.content)
    cold = response.headers.get("x-model-cold-start")
    return RequestRecord(
        model,
        started,
        time.monotonic(),
        response.status_code,
        None,
        code,
        cold_start=None if cold is None else cold.lower() == "true",
    )


async def infer_until_cancelled(
    client: httpx.AsyncClient, model: str, image: bytes, api_key: str, after_s: float
) -> RequestRecord:
    """Send one request and drop the connection after ``after_s`` seconds.

    Returns:
        The record of the request. ``error="cancelled"`` when the client
        dropped the request before an answer came.
    """
    started = time.monotonic()
    task = asyncio.ensure_future(infer(client, model, image, api_key))
    try:
        return await asyncio.wait_for(asyncio.shield(task), timeout=after_s)
    except asyncio.TimeoutError:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
        return RequestRecord(model, started, time.monotonic(), None, "cancelled")


async def constant_rate(
    client: httpx.AsyncClient,
    models: Sequence[str],
    image: bytes,
    api_key: str,
    rps: float,
    duration_s: float,
    timeout_s: float = 60.0,
) -> list[RequestRecord]:
    """Start requests at a fixed rate, in turn across the models (open loop).

    An open loop starts each request on time, also when earlier requests are
    slow. This is how real clients put pressure on a queue.

    Raises:
        ValueError: ``rps`` is above ``MAX_RPS``, or no model is given.
    """
    if rps > MAX_RPS:
        raise ValueError(f"rps {rps} is above the limit of {MAX_RPS}")
    if not models:
        raise ValueError("no models")
    interval = 1.0 / rps
    started = time.monotonic()
    tasks = []
    for i in range(int(rps * duration_s)):
        delay = started + i * interval - time.monotonic()
        if delay > 0:
            await asyncio.sleep(delay)
        model = models[i % len(models)]
        tasks.append(
            asyncio.create_task(infer(client, model, image, api_key, timeout_s))
        )
    return list(await asyncio.gather(*tasks))


async def closed_loop(
    client: httpx.AsyncClient,
    model: str,
    image: bytes,
    api_key: str,
    workers: int,
    duration_s: float,
    timeout_s: float = 60.0,
) -> list[RequestRecord]:
    """Keep ``workers`` requests in flight for ``duration_s`` seconds.

    Each worker sends its next request when the last one ends. The rate
    follows the server speed, so a slow model cannot push the rate above
    ``workers / latency``.
    """
    deadline = time.monotonic() + duration_s
    records: list[RequestRecord] = []

    async def worker() -> None:
        while time.monotonic() < deadline:
            records.append(await infer(client, model, image, api_key, timeout_s))

    await asyncio.gather(*(worker() for _ in range(workers)))
    return records


async def burst(
    client: httpx.AsyncClient,
    model: str,
    image: bytes,
    api_key: str,
    count: int,
    timeout_s: float = 60.0,
) -> list[RequestRecord]:
    """Start ``count`` requests at the same moment and wait for all of them."""
    tasks = [infer(client, model, image, api_key, timeout_s) for _ in range(count)]
    return list(await asyncio.gather(*tasks))
