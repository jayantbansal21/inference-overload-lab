"""Command line entry point: ``python -m lab.run [scenario ...] [--repeat N]``."""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import importlib
import json
import platform
import sys
import time
from pathlib import Path

import httpx

from lab.env import LabError, SetupError, load_api_key, redact
from lab.records import Check, ScenarioResult
from lab.report import render_summary, result_to_json
from lab.scenario import Context
from lab.server import DEFAULT_IMAGE, Server, docker_memory_mb

SCENARIOS = (
    "baseline",
    "model_churn",
    "churn_allocator",
    "queue_burst",
    "cancel_queued",
    "load_during_traffic",
    "slow_neighbor",
    "crash_recover",
)
ASSET = Path(__file__).parent / "assets" / "dog.jpg"


async def _run_one(module, holder: Context) -> ScenarioResult:
    async with httpx.AsyncClient(base_url=holder.server.base_url) as client:
        holder.image, holder.client = ASSET.read_bytes(), client
        return await module.run(holder)


def parse_mounts(values: list[str]) -> list[tuple[str, str]]:
    """Parse ``--mount`` values into ``(host_path, container_path)`` pairs.

    Raises:
        SetupError: A value has no colon, or the host file does not exist.
            Docker would create a directory for a missing host path.
    """
    mounts = []
    for value in values:
        host, sep, container = value.partition(":")
        if not sep or not host or not container:
            raise SetupError(f"--mount {value!r}: use HOST_PATH:CONTAINER_PATH")
        if not Path(host).is_file():
            raise SetupError(f"--mount {value!r}: {host} does not exist")
        mounts.append((host, container))
    return mounts


def container_alive(state: dict | None, logs: str) -> Check:
    """Check that the container still runs at the end of the scenario.

    A planned ``docker restart`` leaves the container running, so only an
    unplanned exit fails this check.

    Args:
        state: The Docker ``State`` of the container, or None if it is gone.
        logs: The last server log lines, already redacted.
    """
    name = "container_alive"
    if state is None:
        return Check(name, "fail", "the container is gone")
    if state.get("Running"):
        return Check(name, "pass", "the container runs at the end")
    return Check(
        name,
        "fail",
        f"the container exited: ExitCode={state.get('ExitCode')}, "
        f"OOMKilled={state.get('OOMKilled')}\nlast server log lines:\n{logs}",
    )


def run_scenario(
    name: str,
    api_key: str,
    image: str,
    log_path: Path | None = None,
    mounts: list[tuple[str, str]] | None = None,
) -> ScenarioResult:
    """Run one scenario in a new container, and always remove the container.

    A crash of the harness becomes a failed check with the server logs, so
    the run goes on with the next scenario. When ``log_path`` is set, the
    full server log of each container (redacted, with timestamps) goes to
    that file, also when the container exited.

    Raises:
        SetupError: The server did not start or refused the key. Later
            scenarios cannot work either, so the run must stop.
    """
    module = importlib.import_module(f"lab.scenarios.{name}")
    server = Server(api_key, module.ENV, image, mounts=mounts, log_path=log_path)
    started = time.monotonic()
    holder = Context(server, api_key, b"", None)  # scenarios may replace the server
    try:
        server.start()
        result = asyncio.run(_run_one(module, holder))
        server = holder.server
        state = server.state()
        result.checks.append(container_alive(state, server.logs()))
        if state is not None and state.get("Running"):
            memory = server.memory_mb()
            result.notes.append(f"container memory at end: {memory:.0f} MB")
        return result
    except SetupError:
        raise
    except Exception as error:  # noqa: BLE001 - the report must show any failure
        server = holder.server
        check = Check("scenario_completed", "fail", f"{type(error).__name__}: {error}")
        result = ScenarioResult(name, module.ENV, [check], started=started)
        result.notes.append(f"last server log lines:\n```\n{server.logs()}\n```")
        return result
    finally:
        holder.server.stop()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenarios", nargs="*", default=list(SCENARIOS))
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--image", default=DEFAULT_IMAGE)
    parser.add_argument("--out", default="results")
    parser.add_argument(
        "--mount",
        action="append",
        default=[],
        metavar="HOST_PATH:CONTAINER_PATH",
        help="mount a file read-only into the server, e.g. a patched module",
    )
    args = parser.parse_args(argv)

    unknown = set(args.scenarios) - set(SCENARIOS)
    if unknown:
        parser.error(f"unknown scenarios: {sorted(unknown)}")
    try:
        api_key = load_api_key()
        mounts = parse_mounts(args.mount)
        host_memory = docker_memory_mb()
    except LabError as error:
        print(error, file=sys.stderr)
        return 2

    out = Path(args.out) / dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True)
    results = []
    for name in args.scenarios:
        for attempt in range(1, args.repeat + 1):
            print(f"== {name} (run {attempt}/{args.repeat})", flush=True)
            log_path = out / f"{name}-{attempt}.log"
            try:
                result = run_scenario(name, api_key, args.image, log_path, mounts)
            except SetupError as error:
                print(redact(str(error), api_key), file=sys.stderr)
                return 2
            results.append(result)
            data = result_to_json(result, api_key)
            (out / f"{name}-{attempt}.json").write_text(json.dumps(data, indent=2))
            for check in result.checks:
                evidence = redact(check.evidence, api_key)
                print(f"   {check.outcome:7} {check.name}: {evidence}")
    meta = {
        "image": args.image,
        "host": f"{platform.system()} {platform.machine()}",
        "docker memory": f"{host_memory:.0f} MB",
    }
    for host_path, container_path in mounts:
        meta[f"mount {container_path}"] = host_path
    (out / "summary.md").write_text(render_summary(results, meta, api_key))
    print(f"report: {out / 'summary.md'}")
    return 0 if all(r.passed for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
