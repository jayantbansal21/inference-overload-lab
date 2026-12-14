# Findings

The harness ran against `roboflow/inference-server-experimental:cpu-0.4.4-1.10.1`
(linux/arm64) on a Mac M4 Pro with Docker Desktop. The code references point
to `roboflow/inference` at commit `e81e9ea`. The `model_manager.py` file in
the image is byte-for-byte the same as the file at that commit.

The run outputs that this page cites are in [`evidence/`](../evidence). Each
folder has a `summary.md`, one JSON file for each run, and the full server
log. The API key is redacted from all of them.

| # | Finding | Kind | Evidence |
|---|---------|------|----------|
| 1 | After racing loads, the model cap stays exceeded while the server is idle | Behavior that the docstring does not describe. Two options: document it, or trim when idle (a fix with unit tests, open as a pull request). | 7 runs on the released image, A/B with the prototype |
| 2 | Process RSS grows under model churn | Operational risk, with a measured mitigation | `model_churn`, `churn_allocator` |

The other checks pass and confirm documented behavior. See
[What works as documented](#what-works-as-documented).

## 1. After racing loads, the model cap stays exceeded while the server is idle

**Summary.** With `INFERENCE_MAX_ACTIVE_MODELS=2`, two loads that race can
leave 3 models loaded. While the models are busy, that is intended (see
below). But the third model also stays after every request ends and the
server is idle. It goes away only at the next model load or an explicit
unload. The docstring describes the overshoot as temporary. This finding
asks which behavior is intended, and gives the data for both answers.

**Scenario.** `load_during_traffic`: cap of 2. Models A (`yolov8n-640`) and B
(`yolov8s-640`) get 4 requests/s together. After 10 s, model C
(`yolov11n-640`) gets 1 request/s. The last request ends at about 43 s. The
harness then reads the loaded models for 25 s more, with no traffic.

| Image | Runs | Result | Served (of 190) | `SERVER_BUSY` 503 | Evictions |
|---|---|---|---|---|---|
| Released `cpu-0.4.4-1.10.1` | 7 | 3 models in 7 of 7 runs, for 47–54 s up to the end of the run, so also for all of the last 25 s with no traffic | 183–190 | 0–7 | 5–17 (in the 3 A/B runs) |
| Released image with option A mounted | 3 | 2 models at the end in 3 of 3 runs; never above the cap after the traffic ended | 161–168 | 22–29 | 61–71 |

Evidence: [`evidence/ab-released/`](../evidence/ab-released) (3 runs),
[`evidence/clean/`](../evidence/clean) (1 run),
[`evidence/released-earlier/`](../evidence/released-earlier) (3 runs), and
[`evidence/ab-patched/`](../evidence/ab-patched) (3 runs with option A). The
`model_manager.py` in the image has the same SHA-256 as the file at
`e81e9ea` ([`evidence/upstream-checks/image-identity.txt`](../evidence/upstream-checks/image-identity.txt)).

**What is intended.** `_select_and_pop_victims` does not count loads that
are still in progress. The post-load pass (`load_finished=True`) does not
evict a model that has a request in flight. The unit test
`test_finished_load_reserves_no_slot_and_is_never_refused` asserts that both
models stay when the cap is 1 and both are busy. So the cap can be exceeded
while the models are busy. This finding does not question that design.

**What the docstring says.** The docstring of `_select_and_pop_victims`
says: "the cap may be exceeded by the number of concurrent loads until each
load's post-registration pass trims back to it". In this case, that pass
returns `None` because every candidate is busy, so it does not trim back.

**The sequence in the logs.** The pairs of models change from run to run.
The pattern is the same:

1. A load evicts a model X to make room.
2. A request for X arrives while the first load runs, so X loads again. A
   load in progress holds no slot, so the load of X evicts nothing.
3. When a load finishes, every other model has a request in flight, so the
   post-load pass skips the trim (intended).
4. The requests end. No code path trims at that point.

**What happens after.** These are the only code paths that unload a model
(`model_manager.py`, `gateway.py`, `routers/v2_models.py`, and
`legacy/bridge.py` at `e81e9ea`):

- the pre-load and post-load passes of a load,
- an explicit unload (`DELETE /v2/models`, `POST /v2/models/unload`, or the
  unload routes of the legacy bridge),
- the reload of a dead backend,
- `shutdown()`.

So when the requests end, the server stays above the cap until the next
load. The memory-pressure check also runs only inside these passes. A
separate script ([`repro/over_cap_after_concurrent_loads.py`](../repro/over_cap_after_concurrent_loads.py))
shows the race in 1 of 3 runs. In that run, 3 models stayed for all 180 s of
idle time ([`evidence/upstream-checks/repro-3-runs.txt`](../evidence/upstream-checks/repro-3-runs.txt)).

**Option B: document it.** Keep the code. Say in the docstring and the README
that the cap can stay exceeded by one model for each racing load, until the
next load. This option has no runtime cost.

**Option A: trim when the models become idle.**
[`patches/trim-model-cap-after-busy-requests.patch`](../patches/trim-model-cap-after-busy-requests.patch)
adds 47 lines and removes 3 in `model_manager.py`, and adds four unit tests.
The same change is open upstream as a pull request.

- When the post-load pass skips the trim, it records the newest model that
  it loaded. One retry pass trims down to the cap, so one record is enough.
- When the last request of a model ends, the server retries the trim in a
  background thread, with the same `_evict_for_capacity` path. That moment
  is the first moment the model can become idle, so the retry does not run
  at each request end.
- Without memory pressure, the retry evicts only models that are not busy,
  by the same rule as upstream: a model is busy when it has a request that
  started less than `INFERENCE_UNSERVED_MODEL_GRACE_S` ago. Under memory
  pressure, the retry can evict a busy model, as the existing pressure path
  does.
- A post-load pass does nothing after `shutdown()` starts. `shutdown()` sets
  `_closed` before it reads the model list, and the pass reads `_closed`
  under the same lock, so a trim cannot race with the unload loop of
  `shutdown()`.
- The retry runs where a request ends, in `_pending_request`. Its only
  caller is `_process_async`, which the server gateway uses. It is also the
  only code that makes a model busy.
- The existing test `test_finished_load_reserves_no_slot_and_is_never_refused`
  checks that a finished load is not refused and evicts nothing. It still
  passes. It leaves `"b"` in `_loading_ids`, and the retry waits while a load
  is in progress.

Tests (logs in [`evidence/upstream-checks/`](../evidence/upstream-checks)):

- The four new tests fail on the code of `e81e9ea`, and pass with the patch
  in 10 of 10 runs. `test_cap_is_restored_when_busy_requests_end_after_a_skipped_trim`
  fails there with `assert 3 == 2`. The other three need the new
  `_deferred_trim_for` field or check the new rules.
- With the patch, all 170 tests in `test_model_manager.py` pass.
- The unit test suites of `inference_model_manager` and `inference_server`
  give the same failures with and without the patch, apart from the four
  new tests, on macOS in a local environment: 3 WEBP decode tests in
  `inference_model_manager`, and 108 failures and 96 collection errors in
  `inference_server`.

**Cost of option A.** When 3 models are active and the cap is 2, the cap now
holds, so the third model must reload:

- 22–29 of 190 requests get the `SERVER_BUSY` 503 that `load()` raises (as
  `ModelCapacityExhaustedError`) when the cap is full and every other model
  is busy. On the released image: 0–7. Most are `yolov8s` requests: 14–20
  of 80, against 1–5 of 80 in the A/B runs on the released image.
- The evictions increase from 5–17 to 61–71 for each run. On a GPU, each
  reload costs more than on this CPU test.
- The p50 latency of `yolov11n` increases from about 0.1 s to about 0.42 s.

In this scenario, the released server serves more requests because it keeps
a model above the cap. In one of the 3 runs with the patch, 3 models stayed
loaded for 20 s while all of them were busy, which is intended. In no run
did the server stay above the cap after the traffic ended.

## 2. Process RSS grows under model churn

**Summary.** When the cap is lower than the working set, the server loads
and unloads models all the time. Under this churn, the RSS of the server
process grows by hundreds of megabytes in minutes. With the same request
rate on 2 models and no eviction, RSS is flat. A glibc malloc setting
removes most of the growth, so the likely cause is memory that glibc keeps
after a free, not Python objects.

**`model_churn`** (cap 2, 4 requests/s across 4 light models; first a
3-minute control phase on 2 models, then 3 minutes of churn):

| Run | Control phase (no eviction) | Churn phase |
|---|---|---|
| [`evidence/clean/`](../evidence/clean) | 0.7 MB/min | 66.5 MB/min (1065 → 1175 MB) |
| [`evidence/model_churn-earlier/run-a.json`](../evidence/model_churn-earlier) | 0.6 MB/min | 163.6 MB/min (945 → 1302 MB) |
| [`evidence/model_churn-earlier/run-b.json`](../evidence/model_churn-earlier) | 0.5 MB/min | 194.6 MB/min (943 → 1362 MB) |

The rate changes from run to run, but each churn phase grows and no control
phase does.

**`churn_allocator`**: the same churn for 6 minutes in a new container for
each setting. Two runs:

| Setting | RSS growth in 6 min, run 1 ([`evidence/allocator/`](../evidence/allocator)) | Run 2 ([`evidence/clean/`](../evidence/clean)) | p95 latency, run 1 → run 2 |
|---|---|---|---|
| Image defaults | +430 MB | +402 MB | 412 → 256 ms |
| `MALLOC_ARENA_MAX=2` | +148 MB | +142 MB | 436 → 252 ms |
| `MALLOC_MMAP_THRESHOLD_=1048576` | not run | +184 MB | 426 ms (run 2) |

In each run, all settings served 1,431–1,439 of 1,440 requests. The p95
latency changes more between the two runs than between the settings, so
these runs show no consistent latency cost for `MALLOC_ARENA_MAX=2`.
`MALLOC_MMAP_THRESHOLD_=1048576` had a higher p95 than the defaults in run 2
(426 ms against 256 ms).

**A longer run** ([`evidence/exploration/`](../evidence/exploration), 12
minutes, made with an early version of the harness): with the defaults, RSS
grew by about 440 MB in the first 6 minutes and about 70 MB in the last 6
minutes, and ended at 1,433 MB. With `MALLOC_ARENA_MAX=2`, RSS stayed between
920 and 1,130 MB and ended at 1,056 MB.

**What this shows and what it does not show.**

- The growth comes from load and unload churn. The control phase has the
  same request rate and no growth.
- The growth slows down over time, so it can be a high plateau and not an
  unbounded leak. A 12-minute run does not prove either.
- Fewer malloc arenas remove about two thirds of the growth. That points
  at memory that glibc keeps in the arenas of the worker threads. The image
  uses glibc 2.36 and sets no allocator option, and the container sees 8
  CPUs ([`evidence/upstream-checks/image-identity.txt`](../evidence/upstream-checks/image-identity.txt)),
  so glibc can create up to 64 arenas (8 for each CPU on a 64-bit system).
- By code reading, the maps in the model manager are keyed by model ID and
  are cleaned on unload. I did not measure the Python heap, so a small
  Python leak under the arena growth is not ruled out.

**Related work.** An open pull request for SAM3 video tracking measures the
same glibc effect for decoded video frames, and recommends
`MALLOC_MMAP_THRESHOLD_=1048576`. Under model churn, that setting removed
less of the growth than `MALLOC_ARENA_MAX=2` (+184 MB against +142 MB in the
same run). I did not test the two settings together.

**Why it matters.** A node is sized for its cap of models. Churn adds
several hundred megabytes above that, with no model more in memory. With a
small container memory limit, this can end in an out-of-memory kill.

**Suggestion.** Test `MALLOC_ARENA_MAX=2` (alone and with
`MALLOC_MMAP_THRESHOLD_`) with `churn_allocator` on a GPU node, and then
set it in the server images if the result is the same.

## What works as documented

Evidence: [`evidence/clean/`](../evidence/clean), one run of each scenario
on the final harness. The Docker VM had 3,916 MB of memory, and no container
exited.

| Scenario | Result |
|---|---|
| `baseline` | 150 of 150 requests served on `yolov8n-640`. The gauges and the rejection counter agree with the client. |
| `queue_burst` | 40 requests on 2 slots with a 2 s queue timeout: 15 served, 25 rejected with the concurrency-limit 503. The client count and `inference_requests_rejected_total` agree (25 = 25). The gauges return to 0. |
| `slow_neighbor` | A slow model (`yolov8x-640`, 8 closed-loop clients) and a fast model share a pool of 2 threads. The p95 of the fast model is 3.87 s without `INFERENCE_MAX_INFLIGHT_PER_MODEL` and 0.16 s with a value of 1, as the README describes for this setting. |
| `crash_recover` | `docker restart` under 3 requests/s with a pinned model. The server is ready again 3.5 s after the restart. Outside the restart window, each request gets a 200. After `/readiness` returns, the first request has `x-model-cold-start: false`, so readiness waits for the pinned model, as the README says. |
| `model_churn` | 1,440 requests across 4 models with a cap of 2: 1,438 served, 2 got the `SERVER_BUSY` 503 that `load()` raises when the cap is full and every other model is busy. Readiness held, the gauges returned to 0, and the model count stayed at the cap. The `memory_trend` check fails: see finding 2. |
| `cancel_queued` | 20 clients send a request at the same moment on 2 slots, and each client closes its connection after 0.5 s. 19 of them were still in the queue. The gauges return to 0, and no slot leaks: a request after the drain gets a slot in 0.39 s. |
