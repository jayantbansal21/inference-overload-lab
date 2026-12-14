"""Data that a scenario collects. All times come from time.monotonic()."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

# The concurrency-limit middleware answers 503 with a "message" body and no
# error_code. The client gives such answers this synthetic code.
CONCURRENCY_LIMIT = "CONCURRENCY_LIMIT"


@dataclass(frozen=True)
class RequestRecord:
    model: str
    started: float
    ended: float
    status: int | None  # None when no HTTP answer came back
    error: str | None = None  # "timeout", "connection", or "cancelled"
    error_code: str | None = None
    cold_start: bool | None = None  # the x-model-cold-start header, when present

    @property
    def latency_s(self) -> float:
        return self.ended - self.started


@dataclass(frozen=True)
class MetricsPoint:
    t: float
    values: dict[str, float | None]
    loaded_models: list[str] | None = None  # None when the list was not available
    ready: bool | None = None  # None when /readiness did not answer
    memory_mb: float | None = None


@dataclass(frozen=True)
class Check:
    name: str
    outcome: Literal["pass", "fail", "skipped"]
    evidence: str


@dataclass
class ScenarioResult:
    name: str
    env: dict[str, str]
    checks: list[Check] = field(default_factory=list)
    records: list[RequestRecord] = field(default_factory=list)
    points: list[MetricsPoint] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    started: float = 0.0
    memory: list[tuple[float, float]] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return all(c.outcome != "fail" for c in self.checks)
