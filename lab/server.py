"""Control of the server container through the docker CLI."""

from __future__ import annotations

import json
import os
import re
import subprocess
import time
from pathlib import Path

import httpx

from lab.env import KEY_NAME, LabError, SetupError, redact

DEFAULT_IMAGE = "roboflow/inference-server-experimental:cpu-0.4.4-1.10.1"
CONTAINER = "overload-lab-server"
CACHE_VOLUME = "overload-lab-cache"
CACHE_DIR = "/tmp/cache"  # INFERENCE_HOME default in inference_models

# Settings that every run needs. A scenario can override them.
BASE_ENV = {
    "ENABLE_CONTROL_PLANE_ROUTES": "true",  # GET /v2/server/info lists loaded models
    "ENABLE_PROMETHEUS": "true",
    "LOG_LEVEL": "INFO",  # the eviction and load lines are at INFO
}

_SIZE = re.compile(r"([\d.]+)\s*([KMGT]?i?B)")
_UNITS_MB = {
    "B": 1 / 1e6,
    "KB": 1e-3,
    "MB": 1.0,
    "GB": 1e3,
    "KIB": 1024 / 1e6,
    "MIB": 1.048576,
    "GIB": 1073.741824,
}


def parse_size_mb(text: str) -> float:
    """Convert a docker size such as ``512.3MiB`` or ``1.2GB`` to megabytes.

    Args:
        text: One size as ``docker stats`` prints it.

    Returns:
        The size in megabytes.

    Raises:
        ValueError: The text has no size.
    """
    match = _SIZE.search(text)
    if match is None:
        raise ValueError(f"no size in {text!r}")
    return float(match.group(1)) * _UNITS_MB[match.group(2).upper()]


def _run(args: list[str], env: dict | None = None) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(
            args, capture_output=True, text=True, env=env, check=False
        )
    except FileNotFoundError as error:
        raise SetupError("the docker CLI was not found. Install Docker.") from error


def _docker(*args: str, check: bool = True, env: dict | None = None) -> str:
    result = _run(["docker", *args], env=env)
    if check and result.returncode != 0:
        raise LabError(f"docker {args[0]} failed: {result.stderr.strip()}")
    return result.stdout.strip()


def docker_memory_mb() -> float:
    """Return the memory of the Docker host (the VM on macOS), in megabytes.

    The baseline needs this number: a small Docker VM, not the server, can
    be the cause of a memory failure.

    Raises:
        SetupError: Docker does not answer.
    """
    total = _docker("info", "--format", "{{.MemTotal}}", check=False)
    if not total.isdigit():
        raise SetupError(f"Docker does not answer. Start Docker. ({total})")
    return int(total) / 1024**2


class Server:
    """One server container with a fixed set of environment variables.

    Args:
        api_key: The Roboflow API key. It goes to docker through the process
            environment, so it never shows in a command line.
        env: Server settings for the scenario. They override ``BASE_ENV``.
        image: The image to run.
        port: Host port for the server.
        mounts: Read-only ``(host_path, container_path)`` file mounts, for
            example a patched module to test a fix in the released image.
        log_path: When set, ``stop()`` adds the full server log (redacted,
            with timestamps) of each container to this file.
    """

    def __init__(
        self,
        api_key: str,
        env: dict[str, str] | None = None,
        image: str = DEFAULT_IMAGE,
        port: int = 9001,
        mounts: list[tuple[str, str]] | None = None,
        log_path: Path | None = None,
    ) -> None:
        self.api_key = api_key
        self.env = {**BASE_ENV, **(env or {})}
        self.image = image
        self.port = port
        self.base_url = f"http://localhost:{port}"
        self.mounts = list(mounts or [])
        self.log_path = log_path

    @property
    def auth_headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.api_key}"}

    def start(self, timeout_s: float = 180.0) -> None:
        """Start a new container and wait until /readiness answers 200.

        Raises:
            SetupError: The container exits, or it is not ready in time. The
                message contains the last log lines, with the key redacted.
        """
        self.stop()
        args = ["run", "-d", "--name", CONTAINER, "-p", f"{self.port}:9001"]
        args += ["-v", f"{CACHE_VOLUME}:{CACHE_DIR}", "-e", KEY_NAME]
        for host_path, container_path in self.mounts:
            args += ["-v", f"{os.path.abspath(host_path)}:{container_path}:ro"]
        for name, value in sorted(self.env.items()):
            args += ["-e", f"{name}={value}"]
        _docker(*args, self.image, env={**os.environ, KEY_NAME: self.api_key})
        try:
            self.wait_ready(timeout_s)
        except LabError as error:
            raise SetupError(str(error)) from error

    def wait_ready(self, timeout_s: float) -> float:
        """Wait until /readiness answers 200.

        Returns:
            The seconds that the wait took.

        Raises:
            LabError: The container stops, or the time runs out.
        """
        started = time.monotonic()
        while time.monotonic() - started < timeout_s:
            if self.ready():
                return time.monotonic() - started
            if not self.running():
                raise LabError(f"the server exited during start:\n{self.logs()}")
            time.sleep(0.5)
        raise LabError(f"the server was not ready in {timeout_s:.0f}s:\n{self.logs()}")

    def stop(self) -> None:
        """Save the log when ``log_path`` is set, then remove the container.

        The model cache volume stays. The log is saved also when the
        container exited, because then it is the only evidence.
        """
        if self.log_path is not None and self.state() is not None:
            with self.log_path.open("a") as out:
                out.write(f"=== container with {self.env} ===\n")
                out.write(self.logs(tail=None, timestamps=True))
        _docker("rm", "-f", CONTAINER, check=False)

    def restart(self) -> None:
        """Restart the container in place, like a crash with a restart policy."""
        _docker("restart", "--time", "0", CONTAINER)

    def state(self) -> dict | None:
        """Return the Docker ``State`` of the container, or None if it is gone."""
        out = _docker("inspect", "-f", "{{json .State}}", CONTAINER, check=False)
        try:
            return json.loads(out)
        except ValueError:
            return None

    def running(self) -> bool:
        state = _docker("inspect", "-f", "{{.State.Running}}", CONTAINER, check=False)
        return state == "true"

    def ready(self) -> bool:
        try:
            return httpx.get(f"{self.base_url}/readiness", timeout=2).status_code == 200
        except httpx.HTTPError:
            return False

    def memory_mb(self) -> float:
        """Return the memory that the container uses now, in megabytes."""
        usage = _docker("stats", "--no-stream", "--format", "{{.MemUsage}}", CONTAINER)
        return parse_size_mb(usage.split("/")[0])

    def memory_limit_mb(self) -> float:
        """Return the memory limit of the container (the Docker VM size by default)."""
        usage = _docker("stats", "--no-stream", "--format", "{{.MemUsage}}", CONTAINER)
        return parse_size_mb(usage.split("/")[1])

    def logs(self, tail: int | None = 50, timestamps: bool = False) -> str:
        """Return the log lines, with the API key redacted.

        Args:
            tail: Number of last lines. None returns all lines.
            timestamps: Prefix each line with the Docker timestamp.
        """
        args = ["docker", "logs", "--tail", "all" if tail is None else str(tail)]
        if timestamps:
            args.append("--timestamps")
        result = _run([*args, CONTAINER])
        return redact(result.stdout + result.stderr, self.api_key)

    def models(self) -> list[str] | None:
        """Return the IDs of the loaded models, or None when the list fails."""
        try:
            response = httpx.get(
                f"{self.base_url}/v2/server/info", headers=self.auth_headers, timeout=5
            )
            response.raise_for_status()
            return sorted(response.json()["models"])
        except (httpx.HTTPError, KeyError, ValueError):
            return None

    def replaced(self, env: dict[str, str]) -> "Server":
        """Return a server with other settings and the same image and mounts."""
        return Server(
            self.api_key, env, self.image, self.port, self.mounts, self.log_path
        )
