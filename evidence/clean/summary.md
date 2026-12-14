# Overload lab run

- **image**: `roboflow/inference-server-experimental:cpu-0.4.4-1.10.1`
- **host**: `Darwin arm64`
- **docker memory**: `3916 MB`

| Scenario | Check | Outcome | Evidence |
|---|---|---|---|
| baseline | bounded_outcome | pass | 150 requests, statuses {200: 150} |
| baseline | gauges_return_to_zero | pass | both gauges read 0 on 11 points |
| baseline | rejections_match | pass | client saw 0 concurrency-limit 503s, counter grew by 0 |
| baseline | readiness_held | pass | ready on all 143 reads outside the allowed gaps |
| baseline | container_alive | pass | the container runs at the end |
| model_churn | bounded_outcome | pass | 1440 requests, statuses {200: 1438, 503: 2} |
| model_churn | model_cap | pass | peak 2 models with a cap of 2 |
| model_churn | gauges_return_to_zero | pass | both gauges read 0 on 74 points |
| model_churn | readiness_held | pass | ready on all 1420 reads outside the allowed gaps |
| model_churn | memory_trend | FAIL | 66.5 MB/min over 175s (1065 -> 1175 MB, 610 samples, limit 10.0 MB/min) |
| model_churn | container_alive | pass | the container runs at the end |
| churn_allocator | bounded_outcome | pass | 4320 requests, statuses {200: 4313, 503: 7} |
| churn_allocator | arena_limit_reduces_growth | pass | RSS growth in 360s: defaults 402 MB (944 -> 1346, 58.1 MB/min); MALLOC_ARENA_MAX=2 142 MB (942 -> 1085, 16.4 MB/min) |
| churn_allocator | container_alive | pass | the container runs at the end |
| queue_burst | bounded_outcome | pass | 40 requests, statuses {200: 15, 503: 25} |
| queue_burst | gauges_return_to_zero | pass | both gauges read 0 on 11 points |
| queue_burst | rejections_match | pass | client saw 25 concurrency-limit 503s, counter grew by 25 |
| queue_burst | readiness_held | pass | ready on all 38 reads outside the allowed gaps |
| queue_burst | container_alive | pass | the container runs at the end |
| cancel_queued | gauges_return_to_zero | pass | both gauges read 0 on 19 points |
| cancel_queued | slot_released | pass | probe after the cancels: 200 in 0.39s |
| cancel_queued | container_alive | pass | the container runs at the end |
| load_during_traffic | bounded_outcome | pass | 190 requests, statuses {200: 190} |
| load_during_traffic | model_cap | FAIL | 3 models stayed loaded for 53.9s with a cap of 2: ['yolov11n-640', 'yolov8n-640', 'yolov8s-640'] |
| load_during_traffic | gauges_return_to_zero | pass | both gauges read 0 on 74 points |
| load_during_traffic | container_alive | pass | the container runs at the end |
| slow_neighbor | bounded_outcome | pass | 368 requests, statuses {200: 368} |
| slow_neighbor | fast_model_protected | pass | yolov11n-640 p95 3.87s with the cap off, 0.16s with the cap on (limit 1.0s) |
| slow_neighbor | container_alive | pass | the container runs at the end |
| crash_recover | bounded_outcome | pass | 109 requests, statuses {200: 109} |
| crash_recover | readiness_held | pass | ready on all 174 reads outside the allowed gaps |
| crash_recover | pinned_model_ready | pass | first request after readiness: 200 in 1.12s, x-model-cold-start=False |
| crash_recover | container_alive | pass | the container runs at the end |

## baseline

Server settings:

- `MAX_CONCURRENT_INFERENCE_REQUESTS=8`

| Model | Outcome | Count | p50 s | p95 s | max s |
|---|---|---|---|---|---|
| yolov8n-640 | 200 | 150 | 0.056 | 0.067 | 0.082 |

Notes:

- cold start of yolov8n-640: 2.1s
- container memory at end: 1826 MB

## model_churn

Server settings:

- `INFERENCE_MAX_ACTIVE_MODELS=2`
- `MAX_CONCURRENT_INFERENCE_REQUESTS=8`

| Model | Outcome | Count | p50 s | p95 s | max s |
|---|---|---|---|---|---|
| yolov11n-640 | 200 | 178 | 0.190 | 0.236 | 0.438 |
| yolov11n-640 | 503 SERVER_BUSY | 2 | 0.033 | 0.721 | 0.721 |
| yolov11s-640 | 200 | 180 | 0.221 | 0.436 | 1.012 |
| yolov8n-640 | 200 | 180 | 0.199 | 0.239 | 1.232 |
| yolov8s-640 | 200 | 180 | 0.233 | 0.433 | 1.126 |

Failures:

- **memory_trend**: 66.5 MB/min over 175s (1065 -> 1175 MB, 610 samples, limit 10.0 MB/min)

Notes:

- control phase (2 models, no eviction): RSS 0.7 MB/min, container 0.6 MB/min
- churn phase: container memory 54.3 MB/min (includes the page cache of model files)
- churn phase: 718 of 720 requests with 200
- container memory at end: 1563 MB

## churn_allocator

Server settings:

- `INFERENCE_MAX_ACTIVE_MODELS=2`
- `run 2: MALLOC_ARENA_MAX=2`
- `run 3: MALLOC_MMAP_THRESHOLD_=1048576`

| Model | Outcome | Count | p50 s | p95 s | max s |
|---|---|---|---|---|---|
| yolov11n-640 | 200 | 1077 | 0.188 | 0.225 | 0.985 |
| yolov11n-640 | 503 SERVER_BUSY | 3 | 0.024 | 0.079 | 0.079 |
| yolov11s-640 | 200 | 1078 | 0.219 | 0.421 | 1.202 |
| yolov11s-640 | 503 SERVER_BUSY | 2 | 0.008 | 0.012 | 0.012 |
| yolov8n-640 | 200 | 1080 | 0.197 | 0.233 | 1.797 |
| yolov8s-640 | 200 | 1078 | 0.233 | 0.426 | 1.253 |
| yolov8s-640 | 503 SERVER_BUSY | 2 | 0.030 | 0.061 | 0.061 |

Notes:

- defaults: 1437 of 1440 with 200, p50 212 ms, p95 256 ms
- MALLOC_ARENA_MAX=2: 1439 of 1440 with 200, p50 210 ms, p95 252 ms
- MALLOC_MMAP_THRESHOLD_=1048576: 1437 of 1440 with 200, p50 217 ms, p95 426 ms
- MALLOC_MMAP_THRESHOLD_=1048576: RSS growth 184 MB (915 -> 1098, 29.6 MB/min)
- container memory at end: 1509 MB

## queue_burst

Server settings:

- `CONCURRENT_INFERENCE_REQUESTS_QUEUE_TIMEOUT=2`
- `MAX_CONCURRENT_INFERENCE_REQUESTS=2`

| Model | Outcome | Count | p50 s | p95 s | max s |
|---|---|---|---|---|---|
| yolov8m-640 | 200 | 15 | 1.253 | 2.072 | 2.193 |
| yolov8m-640 | 503 CONCURRENCY_LIMIT | 25 | 2.033 | 2.039 | 2.040 |

Notes:

- 15 served, 25 rejected by the queue, peak queue 38
- container memory at end: 1404 MB

## cancel_queued

Server settings:

- `CONCURRENT_INFERENCE_REQUESTS_QUEUE_TIMEOUT=30`
- `MAX_CONCURRENT_INFERENCE_REQUESTS=2`

| Model | Outcome | Count | p50 s | p95 s | max s |
|---|---|---|---|---|---|
| yolov8x-640 | 200 | 2 | 0.390 | 0.449 | 0.449 |
| yolov8x-640 | cancelled | 19 | 0.507 | 0.507 | 0.507 |

Notes:

- 19 of 20 clients left the queue; 20 requests acquired a slot and 0 counted as cancelled, so 19 ran the model for a gone client (documented: a disconnect while queued is not detected)
- container memory at end: 1712 MB

## load_during_traffic

Server settings:

- `INFERENCE_MAX_ACTIVE_MODELS=2`
- `MAX_CONCURRENT_INFERENCE_REQUESTS=8`

| Model | Outcome | Count | p50 s | p95 s | max s |
|---|---|---|---|---|---|
| yolov11n-640 | 200 | 30 | 0.109 | 0.129 | 0.656 |
| yolov8n-640 | 200 | 80 | 0.060 | 0.113 | 0.619 |
| yolov8s-640 | 200 | 80 | 0.086 | 0.119 | 0.489 |

Failures:

- **model_cap**: 3 models stayed loaded for 53.9s with a cap of 2: ['yolov11n-640', 'yolov8n-640', 'yolov8s-640']

Notes:

- yolov11n-640 200: 30 requests, max 0.66s
- yolov8n-640 200: 80 requests, max 0.62s
- yolov8s-640 200: 80 requests, max 0.49s
- container memory at end: 1484 MB

## slow_neighbor

Server settings:

- `INFERENCE_DIRECT_MAX_WORKERS=2`
- `INFERENCE_MAX_INFLIGHT_PER_MODEL=0`
- `MAX_CONCURRENT_INFERENCE_REQUESTS=32`
- `phase 2: INFERENCE_MAX_INFLIGHT_PER_MODEL=1`

| Model | Outcome | Count | p50 s | p95 s | max s |
|---|---|---|---|---|---|
| yolov11n-640 | 200 | 240 | 0.197 | 3.787 | 3.970 |
| yolov8x-640 | 200 | 128 | 4.208 | 4.555 | 4.777 |

Notes:

- cap off: 66 slow requests served
- cap 1: 62 slow requests served
- container memory at end: 1709 MB

## crash_recover

Server settings:

- `MAX_CONCURRENT_INFERENCE_REQUESTS=8`
- `PINNED_MODELS=yolov8n-640`

| Model | Outcome | Count | p50 s | p95 s | max s |
|---|---|---|---|---|---|
| yolov8n-640 | 200 | 113 | 0.058 | 0.092 | 1.447 |
| yolov8n-640 | connection | 8 | 0.004 | 0.004 | 0.004 |

Notes:

- restart to ready: 3.5s; 11 requests in the window ended with ['200', 'connection']
- container memory at end: 1198 MB
