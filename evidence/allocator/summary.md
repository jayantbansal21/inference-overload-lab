# Overload lab run

- **image**: `roboflow/inference-server-experimental:cpu-0.4.4-1.10.1`
- **host**: `Darwin arm64`

| Scenario | Check | Outcome | Evidence |
|---|---|---|---|
| churn_allocator | bounded_outcome | pass | 2880 requests, statuses {200: 2870, 503: 10} |
| churn_allocator | arena_limit_reduces_growth | pass | RSS growth in 360s: defaults 430 MB (983 -> 1413, 62.6 MB/min); MALLOC_ARENA_MAX=2 148 MB (975 -> 1123, 18.9 MB/min) |

## churn_allocator

Server settings:

- `INFERENCE_MAX_ACTIVE_MODELS=2`
- `run 2: MALLOC_ARENA_MAX=2`

| Model | Outcome | Count | p50 s | p95 s | max s |
|---|---|---|---|---|---|
| yolov11n-640 | 200 | 716 | 0.196 | 0.236 | 2.476 |
| yolov11n-640 | 503 SERVER_BUSY | 4 | 0.007 | 0.732 | 0.732 |
| yolov11s-640 | 200 | 720 | 0.228 | 0.434 | 2.128 |
| yolov8n-640 | 200 | 716 | 0.204 | 0.244 | 1.418 |
| yolov8n-640 | 503 SERVER_BUSY | 4 | 0.010 | 1.147 | 1.147 |
| yolov8s-640 | 200 | 718 | 0.238 | 0.437 | 1.815 |
| yolov8s-640 | 503 SERVER_BUSY | 2 | 0.007 | 0.011 | 0.011 |

Notes:

- defaults: 1439 of 1440 with 200, p50 218 ms, p95 412 ms
- MALLOC_ARENA_MAX=2: 1431 of 1440 with 200, p50 223 ms, p95 436 ms
- container memory at end: 1602 MB
