"""Repro: the server stays above INFERENCE_MAX_ACTIVE_MODELS after two loads race.

Steps:
1. Start the server with INFERENCE_MAX_ACTIVE_MODELS=2.
2. Load models A and B, then send steady traffic to both.
3. Start traffic to a third model C. C evicts A, and A loads again at the
   same time as C.
4. Stop all traffic. Read GET /v2/server/info for IDLE_S seconds.

Expected: at most 2 models loaded after the loads end.
Observed: 3 models stay loaded until the end of the idle time.

The bug is a race: this script showed it in 1 of 3 runs. The
``load_during_traffic`` scenario shows it on each run.

Run from the repository root: ``.venv/bin/python repro/over_cap_after_concurrent_loads.py``
"""

from __future__ import annotations

import asyncio
import time

import httpx

from lab.client import constant_rate
from lab.env import load_api_key
from lab.run import ASSET
from lab.scenario import Context, warm
from lab.server import Server

A, B, C = "yolov8n-640", "yolov8s-640", "yolov11n-640"
IDLE_S = 180


async def main() -> int:
    key = load_api_key()
    server = Server(key, env={"INFERENCE_MAX_ACTIVE_MODELS": "2"})
    server.start()
    try:
        async with httpx.AsyncClient(base_url=server.base_url) as client:
            ctx = Context(server, key, ASSET.read_bytes(), client)
            for model in (C, A, B):
                await warm(ctx, model)
            print("before traffic:", server.models())
            steady = asyncio.create_task(
                constant_rate(client, [A, B], ctx.image, key, 4, 20)
            )
            await asyncio.sleep(5)
            await constant_rate(client, [C], ctx.image, key, 1, 15)
            await steady
            print("traffic stopped:", server.models())
            started = time.monotonic()
            while time.monotonic() - started < IDLE_S:
                await asyncio.sleep(30)
                models = server.models() or []
                print(
                    f"idle {time.monotonic() - started:5.0f}s: {len(models)} {models}"
                )
            return 1 if len(server.models() or []) > 2 else 0
    finally:
        server.stop()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
