# inference-overload-lab: design

Date: 2026-12-14. Status: approved.

## Intent

Roboflow is building a new inference server (`inference_server` and
`inference_model_manager` in `roboflow/inference`). In the last month the
team merged many changes to its overload controls: the model cap with LRU
eviction, the grace period for new models, the per-model in-flight cap, the
global request queue, and the queue metrics on `/metrics`.

The repo has unit tests for each control, and a load-test workflow for the
hosted service. This project adds a local harness: it runs the public server
image on one machine, mixes load with model churn and failures, and checks
invariants of each control from the outside.

The output must be useful to the Roboflow team: real findings with
evidence, repro steps, and options for a fix.

## Goals

- Run the public server image on one machine (a Mac M4, arm64, CPU only).
- Drive the server with scripted scenarios that mix load, model churn,
  client cancels, and process failures.
- Check invariants after and during each scenario. A broken invariant is a
  finding with a repro script.
- Collect `/metrics` during each run and show it in Grafana.
- Report each real bug upstream as an issue with a minimal repro, and send a
  fix with a test when the fix is clear.

## Non-goals

- GPU paths (TensorRT, NVDEC, CUDA memory). The machine has no NVIDIA GPU.
- Throughput numbers for marketing. CPU numbers on a Mac do not transfer to
  production hardware.
- The legacy server, Workflows, and the stream API.

## Anti-goals

- A false bug report. Each finding must have a repro that runs again, and a
  read of the code that explains the cause. A wrong report hurts the author.
- A finding that is documented behavior. The README of `inference_server`
  documents many limits. The harness must check a finding against the docs
  first.
- Noise from the test machine. A finding must not come from a too-small
  Docker memory limit or from host CPU contention alone.

## Constraints

- The server needs a Roboflow API key to download weights. The key stays in
  `.env`. The harness never prints or logs it.
- Each request to a model goes through the Roboflow API for auth. Scenarios
  must keep the request rate low enough to stay inside the free plan limits.
  Model weights stay in a Docker volume as a cache, so the harness downloads
  each model one time.
- Image under test: `roboflow/inference-server-experimental:cpu-0.4.4-1.10.1`
  (arm64). The image tag is a parameter.

## Approaches

1. **Python asyncio driver with `httpx` (chosen).** Each scenario is a Python
   function. It can start, cancel, and time requests to the millisecond, and
   it can kill or pause the container at an exact moment. It reads
   `/metrics` in the same process, so it can check invariants while the load
   runs.
2. **k6 or Locust.** These tools are good for a steady request rate. They
   cannot easily time a cancel, a container kill, or a model load to an exact
   moment, and their checks run after the run. Rejected for the main driver.
3. **In-process tests against `ModelManager`.** Fast and exact, but the repo
   already has 3,600 lines of such unit tests. A black-box test over HTTP
   finds the bugs that appear only when all layers run together. Rejected.

## Design

### Parts

- `docker-compose.yml`: the server, Prometheus, and Grafana. The server
  settings come from a scenario profile, so each scenario can use strict
  limits (for example `INFERENCE_MAX_ACTIVE_MODELS=2`).
- `lab/client.py`: an async client for `POST /v2/models/infer`, with a
  record per request: start time, end time, status, error code, model.
- `lab/metrics.py`: reads `/metrics` and parses the Prometheus text format.
- `lab/server.py`: starts, stops, pauses, and kills the server container
  with a given set of environment variables, and waits for readiness.
- `lab/invariants.py`: the checks below. Each check returns a pass or a
  failure with evidence.
- `lab/scenarios/`: one file per scenario.
- `lab/run.py`: the command line entry point. It runs one or all scenarios
  and writes a JSON report and a Markdown summary to `results/`.

### Invariants

1. **Bounded outcome.** Each request ends with 200 or a documented error
   (400, 404, 429, 503) inside its timeout. A 500, a reset connection, or a
   request with no answer is a failure.
2. **Model cap.** The number of loaded models goes above
   `INFERENCE_MAX_ACTIVE_MODELS` only for the documented time: while
   concurrent loads run. After the loads end, the number is at the cap or
   below.
3. **No eviction of busy models.** A model with a request in its queue or in
   flight is not evicted while an idle model is available.
4. **Gauges return to zero.** After the load stops, `inference_requests_in_flight`
   and `inference_requests_queued` return to 0 within a short time.
5. **Counters match the client.** The 503 answers that the client sees match
   the increase of `inference_requests_rejected_total`.
6. **Liveness.** `/readiness` stays ready, except during a restart that the
   scenario causes.
7. **Memory returns.** After the scenario unloads its models, the container
   memory returns near the baseline.

### Scenarios

1. **Baseline.** One model, steady load. This checks that the harness and
   the invariants work. It must pass.
2. **Model churn.** Cap of 2, requests across 4 models in turn. Checks
   invariants 1, 2, 3, and 7.
3. **Burst over the queue.** A small global queue and a short queue timeout,
   then a burst. Checks invariants 1, 4, and 5.
4. **Cancel while queued.** Clients disconnect while their requests wait.
   Checks invariant 4. The README says that a disconnect while queued is not
   detected, so this scenario checks only the documented outcome.
5. **Load during traffic.** A new model loads while another model has
   requests in flight. Checks invariants 1 and 3.
6. **Slow model with fast models.** One slow model and some fast models share
   the thread pool, with and without `INFERENCE_MAX_INFLIGHT_PER_MODEL`.
   Checks that the fast models keep their latency.
7. **Crash and recover.** Kill the server process during load. Checks that
   the server comes back and invariant 6 holds after the restart.

### Process for a finding

1. The harness shows a broken invariant.
2. Run it again to confirm that it repeats.
3. Read the code to find the cause, and check the docs.
4. Write a minimal repro script.
5. Write the issue text. The author reviews it and posts it.
6. If the fix is clear, write the fix with a unit test in a fork.

## Left to the builder

- The exact public model IDs. Use small detection models first
  (`yolov8n-640`, `yolov8s-640`, `rfdetr-nano`, and others that load on CPU).
- The exact request rates. Start low and stay inside the plan limits.
- The Grafana dashboard layout.
