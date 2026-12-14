"""Parser for the Prometheus text format that the server serves at /metrics."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_SAMPLE = re.compile(r"^([a-zA-Z_:][a-zA-Z0-9_:]*)(\{(.*)\})?\s+(\S+)")
_LABEL = re.compile(r'([a-zA-Z_][a-zA-Z0-9_]*)="((?:[^"\\]|\\.)*)"')
_ESCAPES = {"\\\\": "\\", '\\"': '"', "\\n": "\n"}


@dataclass(frozen=True)
class Sample:
    name: str
    labels: dict[str, str] = field(default_factory=dict)
    value: float = 0.0


def _unescape(raw: str) -> str:
    return re.sub(r'\\[\\"n]', lambda m: _ESCAPES[m.group(0)], raw)


def parse_prometheus(text: str) -> dict[str, list[Sample]]:
    """Return the samples of each metric name. The parser skips comment lines."""
    samples: dict[str, list[Sample]] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        match = _SAMPLE.match(line)
        if match is None:
            continue
        name, _, raw_labels, raw_value = match.groups()
        labels = {k: _unescape(v) for k, v in _LABEL.findall(raw_labels or "")}
        samples.setdefault(name, []).append(Sample(name, labels, float(raw_value)))
    return samples


def metric_sum(
    samples: dict[str, list[Sample]], name: str, **label_filter: str
) -> float | None:
    """Add the values of the samples that match all labels in the filter.

    Returns None when the server does not serve the metric at all. The caller
    must treat None as "unknown", not as zero.
    """
    if name not in samples:
        return None
    return sum(
        s.value
        for s in samples[name]
        if all(s.labels.get(k) == v for k, v in label_filter.items())
    )
