"""JSON and Markdown reports of scenario results."""

from __future__ import annotations

import dataclasses
import json
from collections import defaultdict
from collections.abc import Sequence

from lab.env import redact
from lab.records import RequestRecord, ScenarioResult


def _percentile(sorted_values: Sequence[float], q: float) -> float:
    """Return the nearest-rank percentile of values that are already sorted."""
    index = max(0, min(len(sorted_values) - 1, round(q * len(sorted_values)) - 1))
    return sorted_values[index]


def _outcome_label(record: RequestRecord) -> str:
    if record.status is None:
        return str(record.error)
    if record.error_code:
        return f"{record.status} {record.error_code}"
    return str(record.status)


def latency_summary(
    records: Sequence[RequestRecord],
) -> dict[tuple[str, str], dict[str, float]]:
    """Group the request latencies by model and outcome.

    Returns:
        For each ``(model, outcome)`` pair: count, p50_s, p95_s, and max_s.
    """
    groups: dict[tuple[str, str], list[float]] = defaultdict(list)
    for record in records:
        groups[(record.model, _outcome_label(record))].append(record.latency_s)
    summary = {}
    for key, values in sorted(groups.items()):
        values.sort()
        summary[key] = {
            "count": len(values),
            "p50_s": _percentile(values, 0.50),
            "p95_s": _percentile(values, 0.95),
            "max_s": values[-1],
        }
    return summary


def result_to_json(result: ScenarioResult, secret: str) -> dict:
    """Convert a result to plain data, with the secret redacted.

    Times are seconds from the start of the scenario.
    """
    t0 = result.started

    def shift(item: dict, *keys: str) -> dict:
        return {**item, **{k: round(item[k] - t0, 3) for k in keys}}

    data = {
        "name": result.name,
        "passed": result.passed,
        "env": result.env,
        "checks": [dataclasses.asdict(c) for c in result.checks],
        "notes": result.notes,
        "latency": {
            f"{model} | {outcome}": stats
            for (model, outcome), stats in latency_summary(result.records).items()
        },
        "records": [
            shift(dataclasses.asdict(r), "started", "ended") for r in result.records
        ],
        "points": [shift(dataclasses.asdict(p), "t") for p in result.points],
        "memory": [[round(t - t0, 3), mb] for t, mb in result.memory],
    }
    return json.loads(redact(json.dumps(data), secret))


def render_summary(
    results: Sequence[ScenarioResult], meta: dict[str, str], secret: str
) -> str:
    """Render one Markdown summary for a run, with the secret redacted.

    Args:
        results: The results of all scenarios in the run.
        meta: Facts about the run, such as the image and the host.
        secret: The API key, to redact from the output.
    """
    lines = ["# Overload lab run", ""]
    lines += [f"- **{k}**: `{v}`" for k, v in meta.items()]
    lines += ["", "| Scenario | Check | Outcome | Evidence |", "|---|---|---|---|"]
    for result in results:
        for check in result.checks:
            outcome = "FAIL" if check.outcome == "fail" else check.outcome
            evidence = check.evidence.replace("|", "\\|")
            lines.append(f"| {result.name} | {check.name} | {outcome} | {evidence} |")
    for result in results:
        lines += ["", f"## {result.name}", "", "Server settings:", ""]
        lines += [f"- `{k}={v}`" for k, v in sorted(result.env.items())]
        lines += ["", "| Model | Outcome | Count | p50 s | p95 s | max s |"]
        lines += ["|---|---|---|---|---|---|"]
        for (model, outcome), s in latency_summary(result.records).items():
            lines.append(
                f"| {model} | {outcome} | {s['count']} | {s['p50_s']:.3f} "
                f"| {s['p95_s']:.3f} | {s['max_s']:.3f} |"
            )
        failures = [c for c in result.checks if c.outcome == "fail"]
        if failures:
            lines += ["", "Failures:", ""]
            lines += [f"- **{c.name}**: {c.evidence}" for c in failures]
        if result.notes:
            lines += ["", "Notes:", ""]
            lines += [f"- {note}" for note in result.notes]
    return redact("\n".join(lines) + "\n", secret)
