# Overload lab run

- **image**: `roboflow/inference-server-experimental:cpu-0.4.4-1.10.1`
- **host**: `Darwin arm64`
- **mount /app/inference_model_manager/inference_model_manager/model_manager.py**: `patches/model_manager.v2.py`

| Scenario | Check | Outcome | Evidence |
|---|---|---|---|
| load_during_traffic | bounded_outcome | pass | 190 requests, statuses {200: 160, 503: 30} |
| load_during_traffic | model_cap | pass | peak 2 models with a cap of 2 |
| load_during_traffic | gauges_return_to_zero | pass | both gauges read 0 on 75 points |
| load_during_traffic | bounded_outcome | pass | 190 requests, statuses {200: 162, 503: 28} |
| load_during_traffic | model_cap | pass | peak 2 models with a cap of 2 |
| load_during_traffic | gauges_return_to_zero | pass | both gauges read 0 on 75 points |
| load_during_traffic | bounded_outcome | pass | 190 requests, statuses {200: 160, 503: 30} |
| load_during_traffic | model_cap | pass | peak 2 models with a cap of 2 |
| load_during_traffic | gauges_return_to_zero | pass | both gauges read 0 on 75 points |

## load_during_traffic

Server settings:

- `INFERENCE_MAX_ACTIVE_MODELS=2`
- `MAX_CONCURRENT_INFERENCE_REQUESTS=8`

| Model | Outcome | Count | p50 s | p95 s | max s |
|---|---|---|---|---|---|
| yolov11n-640 | 200 | 28 | 0.379 | 0.409 | 0.409 |
| yolov11n-640 | 503 SERVER_BUSY | 2 | 0.011 | 0.012 | 0.012 |
| yolov8n-640 | 200 | 80 | 0.052 | 0.399 | 0.420 |
| yolov8s-640 | 200 | 52 | 0.238 | 0.558 | 0.580 |
| yolov8s-640 | 503 SERVER_BUSY | 28 | 0.045 | 0.075 | 0.080 |

Notes:

- yolov11n-640 200: 28 requests, max 0.41s
- yolov11n-640 503 SERVER_BUSY: 2 requests, max 0.01s
- yolov8n-640 200: 80 requests, max 0.42s
- yolov8s-640 200: 52 requests, max 0.58s
- yolov8s-640 503 SERVER_BUSY: 28 requests, max 0.08s
- container memory at end: 1632 MB

## load_during_traffic

Server settings:

- `INFERENCE_MAX_ACTIVE_MODELS=2`
- `MAX_CONCURRENT_INFERENCE_REQUESTS=8`

| Model | Outcome | Count | p50 s | p95 s | max s |
|---|---|---|---|---|---|
| yolov11n-640 | 200 | 29 | 0.378 | 0.440 | 0.453 |
| yolov11n-640 | 503 SERVER_BUSY | 1 | 0.013 | 0.013 | 0.013 |
| yolov8n-640 | 200 | 80 | 0.055 | 0.417 | 0.654 |
| yolov8s-640 | 200 | 53 | 0.238 | 0.581 | 0.591 |
| yolov8s-640 | 503 SERVER_BUSY | 27 | 0.043 | 0.086 | 0.093 |

Notes:

- yolov11n-640 200: 29 requests, max 0.45s
- yolov11n-640 503 SERVER_BUSY: 1 requests, max 0.01s
- yolov8n-640 200: 80 requests, max 0.65s
- yolov8s-640 200: 53 requests, max 0.59s
- yolov8s-640 503 SERVER_BUSY: 27 requests, max 0.09s
- container memory at end: 1748 MB

## load_during_traffic

Server settings:

- `INFERENCE_MAX_ACTIVE_MODELS=2`
- `MAX_CONCURRENT_INFERENCE_REQUESTS=8`

| Model | Outcome | Count | p50 s | p95 s | max s |
|---|---|---|---|---|---|
| yolov11n-640 | 200 | 28 | 0.385 | 0.420 | 0.422 |
| yolov11n-640 | 503 SERVER_BUSY | 2 | 0.009 | 0.310 | 0.310 |
| yolov8n-640 | 200 | 80 | 0.052 | 0.403 | 0.422 |
| yolov8s-640 | 200 | 52 | 0.240 | 0.569 | 0.576 |
| yolov8s-640 | 503 SERVER_BUSY | 28 | 0.056 | 0.075 | 0.082 |

Notes:

- yolov11n-640 200: 28 requests, max 0.42s
- yolov11n-640 503 SERVER_BUSY: 2 requests, max 0.31s
- yolov8n-640 200: 80 requests, max 0.42s
- yolov8s-640 200: 52 requests, max 0.58s
- yolov8s-640 503 SERVER_BUSY: 28 requests, max 0.08s
- container memory at end: 1782 MB
