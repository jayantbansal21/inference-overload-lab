# inference-overload-lab

Load and failure tests for the overload controls of the new
[Roboflow inference server](https://github.com/roboflow/inference/tree/main/inference_server).

The server has several controls that protect it under load: a cap on loaded
models with LRU eviction, a grace period for new models, a per-model limit
on requests in flight, and a global request queue with a timeout. The
repository tests each control with unit tests. This lab runs the public
server image on one machine under mixed load and failures, and checks that
the controls work together.

Each scenario checks **invariants**: rules that must stay true while the
server is under pressure. A broken invariant is a finding with a repro.

## Results at a glance

Against `cpu-0.4.4-1.10.1` on a Mac M4 Pro (details in
[docs/findings.md](docs/findings.md)):

1. **After racing loads, the model cap stays exceeded while the server is
   idle.** With a cap of 2, 3 models stayed loaded after the traffic ended,
   in 7 of 7 runs. Exceeding the cap while models are busy is intended. Staying
   above it when they are idle is not described. The findings give two
   options: document it, or trim when idle. A fix for the second, with
   four unit tests, is in `patches/` and open upstream as a pull request. It
   held the cap in 3 of 3 runs, at the cost of more 503s and reloads.
2. **RSS grows under model churn.** In 6 minutes of churn, RSS grew by
   402–430 MB with the defaults and by 142–148 MB with `MALLOC_ARENA_MAX=2`
   (two runs). With the same load and no churn, RSS is flat.

The other checks confirm the documented behavior of the queue, the
per-model in-flight cap, readiness with pinned models, and the metrics.

## Run it

You need Docker and Python 3.11 or later. The server needs a Roboflow API key
to download model weights. A free account is enough.

```bash
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
```

```bash
echo "ROBOFLOW_API_KEY=<your key>" > .env
```

```bash
.venv/bin/python -m lab.run            # all scenarios
```

```bash
.venv/bin/python -m lab.run model_churn --repeat 3
```

Each run writes `results/<time>/summary.md`, one JSON file for each
scenario, and the full server log. The summary also shows the memory of the
Docker host, so a reader can rule out a small Docker VM. The runner stops at
once when Docker does not answer, the server does not start, or the server
refuses the API key. To watch a run live in Grafana at http://localhost:3000:

```bash
docker compose -f docker-compose.observability.yml up -d
```

![The Grafana dashboard during queue_burst and slow_neighbor](docs/grafana-dashboard.jpg)

The image under test is
`roboflow/inference-server-experimental:cpu-0.4.4-1.10.1` (arm64 and amd64).
Use `--image` to test another tag.

To test a fix in the released image, mount the patched module read-only:

```bash
.venv/bin/python -m lab.run load_during_traffic --repeat 3 --mount patches/model_manager.py:/app/inference_model_manager/inference_model_manager/model_manager.py
```

Each run also saves the full server log (redacted, with timestamps) next to
the JSON file.

## Invariants

| Invariant | Rule |
|---|---|
| `bounded_outcome` | Each request ends with 200 or a documented error (400, 404, 429, 503). A 500, a reset connection, or a client timeout is a failure. |
| `model_cap` | The loaded-model count stays above `INFERENCE_MAX_ACTIVE_MODELS` only for a short time while concurrent loads run (documented). |
| `gauges_return_to_zero` | After the load stops, `inference_requests_in_flight` and `inference_requests_queued` read 0. |
| `rejections_match` | The concurrency-limit 503 answers that the client sees match the increase of `inference_requests_rejected_total`. |
| `readiness_held` | `/readiness` stays ready, except in a restart window that the scenario causes. |
| `memory_trend` | The RSS of the server process does not grow faster under model churn than under the same load without churn. |

A check gives **skipped** when the server does not serve the data that it
needs. A skipped check is never counted as a pass. Each scenario also checks
`container_alive`: a container that exits during a scenario fails it, and
the report shows the exit code, `OOMKilled`, and the last log lines.

Not done yet: the design also lists "no eviction of a busy model" and
"memory returns to the baseline after the load". The code has
`memory_returns`, but no scenario uses it yet.

## Scenarios

| Scenario | What it does |
|---|---|
| `baseline` | One model, 5 requests/s for 30 s. It checks the harness itself. |
| `model_churn` | Cap of 2 models, requests in turn across 4 models. A control phase with 2 models comes first. |
| `churn_allocator` | 6 minutes of churn with the default allocator, then 6 minutes with `MALLOC_ARENA_MAX=2`. It compares RSS growth and latency. |
| `queue_burst` | 2 slots, 2 s queue timeout, 40 requests at the same moment. |
| `cancel_queued` | 20 clients drop their requests while the requests wait in the queue. |
| `load_during_traffic` | Two models serve traffic, then a third model arrives. |
| `slow_neighbor` | A slow and a fast model share a 2-thread pool, with the per-model in-flight cap off and on. |
| `crash_recover` | The server restarts under load, with one pinned model. |

## Results

See [docs/findings.md](docs/findings.md). The `repro/` folder has a short
script for the model cap finding. `patches/` has the fix for option A:
the patch with its four unit tests, and the patched `model_manager.py` that
the A/B runs mount.

## Design

- [docs/design.md](docs/design.md): intent, invariants, and the approaches.
- The code follows the conventions of `roboflow/inference`: black, isort,
  flake8, and Google-style docstrings. Run `make check_code_quality` and
  `make test`.
- The API key stays in `.env`. The harness gives it to Docker through the
  process environment and redacts it from logs and reports.
- The load generator refuses rates above 20 requests per second, to stay
  inside the limits of a free plan.
