import asyncio

import httpx
import pytest

from lab.client import (
    burst,
    closed_loop,
    constant_rate,
    extract_error_code,
    infer,
)
from lab.records import CONCURRENCY_LIMIT


def test_extract_error_code_reads_v2_error_body():
    body = b'{"error_code": "SERVER_BUSY", "description": "x"}'
    assert extract_error_code(body) == "SERVER_BUSY"


def test_extract_error_code_tags_concurrency_limit_body():
    body = b'{"message": "Server is at its concurrent request limit - retry request."}'
    assert extract_error_code(body) == CONCURRENCY_LIMIT


def test_extract_error_code_returns_none_for_other_bodies():
    assert extract_error_code(b"<html>oops</html>") is None
    assert extract_error_code(b"") is None
    assert extract_error_code(b'{"message": "other"}') is None
    assert extract_error_code(b"[1, 2]") is None


def _client(handler):
    return httpx.AsyncClient(
        base_url="http://test", transport=httpx.MockTransport(handler)
    )


async def test_infer_records_status_and_error_code():
    def handler(request):
        assert request.url.params["model_id"] == "m1"
        assert request.headers["Authorization"] == "Bearer k"
        return httpx.Response(503, json={"error_code": "SERVER_BUSY"})

    async with _client(handler) as client:
        record = await infer(client, "m1", b"img", "k")
    assert (record.status, record.error_code) == (503, "SERVER_BUSY")


async def test_infer_records_client_timeout():
    def handler(request):
        raise httpx.ReadTimeout("slow", request=request)

    async with _client(handler) as client:
        record = await infer(client, "m1", b"img", "k")
    assert (record.status, record.error) == (None, "timeout")


async def test_constant_rate_turns_through_models():
    async with _client(lambda r: httpx.Response(200, json={})) as client:
        records = await constant_rate(client, ["a", "b"], b"img", "k", 20, 0.2)
    assert [r.model for r in records] == ["a", "b", "a", "b"]


async def test_constant_rate_refuses_rate_above_limit():
    async with _client(lambda r: httpx.Response(200)) as client:
        with pytest.raises(ValueError, match="above the limit"):
            await constant_rate(client, ["a"], b"img", "k", 50, 1)


async def test_burst_sends_all_requests():
    async with _client(lambda r: httpx.Response(200, json={})) as client:
        assert len(await burst(client, "a", b"img", "k", 7)) == 7


async def test_closed_loop_keeps_one_request_per_worker():
    in_flight = 0
    peak = 0

    async def handler(request):
        nonlocal in_flight, peak
        in_flight += 1
        peak = max(peak, in_flight)
        await asyncio.sleep(0.01)
        in_flight -= 1
        return httpx.Response(200, json={})

    async with _client(handler) as client:
        records = await closed_loop(client, "a", b"img", "k", workers=3, duration_s=0.2)
    assert peak == 3
    assert len(records) >= 6


async def test_infer_records_cold_start_header():
    def handler(request):
        return httpx.Response(200, json={}, headers={"x-model-cold-start": "false"})

    async with _client(handler) as client:
        record = await infer(client, "m1", b"img", "k")
    assert record.cold_start is False
