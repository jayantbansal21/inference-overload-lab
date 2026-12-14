<!-- The text of the issue as posted to roboflow/inference. After that, the
fix changed: it retries only when the last request of a model ends, and it
does not trim after shutdown() starts. docs/findings.md has the current
numbers. Title: -->
# inference_model_manager: after a skipped post-load trim, the model cap stays exceeded while the server is idle

## What happens

With `INFERENCE_MAX_ACTIVE_MODELS=2`, two racing loads can leave 3 models
loaded while the models are busy. That part is intended:
`test_finished_load_reserves_no_slot_and_is_never_refused` asserts it. But the
third model also stays after every request ends. It goes away only at the
next model load or an explicit unload.

The docstring of `_select_and_pop_victims` says: "the cap may be exceeded by
the number of concurrent loads until each load's post-registration pass trims
back to it". Here that pass returns `None`, because every candidate is busy
at that moment, and no other code path trims when the requests end.

Is the overshoot also meant to stay while the server is idle? If yes, I can
send a docs change. If no, a prototype fix is below.

## Steps

Image: `roboflow/inference-server-experimental:cpu-0.4.4-1.10.1` (arm64). The
`model_manager.py` in the image has the same SHA-256 as the file at `main`
(`e81e9ea`).

1. Start the server with `INFERENCE_MAX_ACTIVE_MODELS=2`,
   `MAX_CONCURRENT_INFERENCE_REQUESTS=8`, and
   `ENABLE_CONTROL_PLANE_ROUTES=true`.
2. Load `yolov11n-640`, `yolov8n-640`, and `yolov8s-640`, in that order: send
   requests to each until one returns 200. Now `yolov8n-640` and
   `yolov8s-640` are loaded.
3. Send 4 requests/s for 40 s, in turn, to `yolov8n-640` and `yolov8s-640`.
4. From 10 s on, also send 1 request/s to `yolov11n-640` for 30 s.
5. After the last response, read `GET /v2/server/info` for 25 s.

Result: in 7 of 7 runs, `models_loaded` was 3 for 47–54 s, up to the end of
the run, so also for all 25 s with no traffic. It is a race: a shorter
script showed it in 1 of 3 runs, and in that run the 3 models stayed for all
180 s of idle time.

## Sequence

The pairs of models change from run to run. The pattern in the logs:

1. A load evicts a model X. A request for X arrives while that load runs,
   so X loads again. A load in progress holds no slot, so the load of X
   evicts nothing.
2. When a load finishes, every other model has a request in flight, so its
   post-load pass skips the trim (intended).
3. The requests end. No code path trims at that point, so the server stays
   at 3 models until the next load. I checked the unload paths in
   `model_manager.py`, `gateway.py`, `routers/v2_models.py`, and
   `legacy/bridge.py`: the load passes, explicit unloads, the dead-backend
   reload, and `shutdown()`.

## Options

**B: document it.** Keep the code, and say in the docstring and the README
that the cap can stay exceeded by one model for each racing load until the
next load. No runtime cost.

**A: trim when the models become idle (prototype).** When the post-load pass
skips the trim, record the model. When a request ends, retry the trim with
the same `_evict_for_capacity` path in a background thread. Without memory
pressure, the retry evicts only models that are not busy, by the existing
rule. A new test fails on `main` with `assert 3 == 2` and passes with the
patch. All tests in `test_model_manager.py` pass.

With the prototype mounted in the released image, the scenario ends at 2
models in 3 of 3 runs. The cost, with 3 active models and a cap of 2:

- 28–30 of 190 requests get the `SERVER_BUSY` 503 that `load()` raises when
  the cap is full and every other model is busy (1–7 without the patch).
  Most are `yolov8s` requests: 27–28 of 80.
- 85–89 evictions for each run, against 5–17. On a GPU, each reload costs
  more.

Known limits of the prototype:

- `test_finished_load_reserves_no_slot_and_is_never_refused` still passes,
  but only because it leaves `"b"` in `_loading_ids`. If its last assertion
  (both models stay after the requests end) is the intended behavior, then
  option B is the answer.
- It records one model. A second skipped pass replaces the first.
- While the server stays over the cap and busy, each request end can start
  one short trim thread.
- A trim thread that starts just before `shutdown()` can race with its
  unload loop (the unload then logs a warning).
- Under memory pressure, the retry can evict a busy model, as the existing
  pressure path does.

I can open a PR for either option.

Harness, logs, and the patch: https://github.com/jayantbansal21/inference-overload-lab

- Full write-up: https://github.com/jayantbansal21/inference-overload-lab/blob/main/docs/findings.md
- Run logs and JSON: https://github.com/jayantbansal21/inference-overload-lab/tree/main/evidence
- Prototype patch: https://github.com/jayantbansal21/inference-overload-lab/blob/main/patches/trim-model-cap-after-busy-requests.patch
- Repro script: https://github.com/jayantbansal21/inference-overload-lab/blob/main/repro/over_cap_after_concurrent_loads.py
