import httpx
import pytest

from lab.server import Server

pytestmark = pytest.mark.smoke


def test_server_starts_and_serves_queue_metrics():
    # No model loads here, so a fake key is enough.
    server = Server(api_key="smoke-key", env={"MAX_CONCURRENT_INFERENCE_REQUESTS": "2"})
    server.start()
    try:
        assert server.ready()
        metrics = httpx.get(f"{server.base_url}/metrics").text
        assert "inference_concurrency_limit 2.0" in metrics
        assert server.memory_mb() > 0
        assert server.memory_limit_mb() > server.memory_mb()
        assert "smoke-key" not in server.logs()
    finally:
        server.stop()
    assert not server.running()
