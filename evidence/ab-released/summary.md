# Overload lab run

- **image**: `roboflow/inference-server-experimental:cpu-0.4.4-1.10.1`
- **host**: `Darwin arm64`

| Scenario | Check | Outcome | Evidence |
|---|---|---|---|
| load_during_traffic | bounded_outcome | pass | 190 requests, statuses {200: 185, 503: 5} |
| load_during_traffic | model_cap | FAIL | 3 models stayed loaded for 49.6s with a cap of 2: ['yolov11n-640', 'yolov8n-640', 'yolov8s-640'] |
| load_during_traffic | gauges_return_to_zero | pass | both gauges read 0 on 75 points |
| load_during_traffic | bounded_outcome | pass | 190 requests, statuses {200: 189, 503: 1} |
| load_during_traffic | model_cap | FAIL | 3 models stayed loaded for 53.5s with a cap of 2: ['yolov11n-640', 'yolov8n-640', 'yolov8s-640'] |
| load_during_traffic | gauges_return_to_zero | pass | both gauges read 0 on 74 points |
| load_during_traffic | bounded_outcome | pass | 190 requests, statuses {200: 183, 503: 7} |
| load_during_traffic | model_cap | FAIL | 3 models stayed loaded for 47.5s with a cap of 2: ['yolov11n-640', 'yolov8n-640', 'yolov8s-640'] |
| load_during_traffic | gauges_return_to_zero | pass | both gauges read 0 on 75 points |

## load_during_traffic

Server settings:

- `INFERENCE_MAX_ACTIVE_MODELS=2`
- `MAX_CONCURRENT_INFERENCE_REQUESTS=8`

| Model | Outcome | Count | p50 s | p95 s | max s |
|---|---|---|---|---|---|
| yolov11n-640 | 200 | 30 | 0.124 | 0.375 | 0.409 |
| yolov8n-640 | 200 | 80 | 0.062 | 0.372 | 0.399 |
| yolov8s-640 | 200 | 75 | 0.100 | 0.295 | 0.458 |
| yolov8s-640 | 503 SERVER_BUSY | 5 | 0.048 | 0.071 | 0.071 |

Failures:

- **model_cap**: 3 models stayed loaded for 49.6s with a cap of 2: ['yolov11n-640', 'yolov8n-640', 'yolov8s-640']

Notes:

- yolov11n-640 200: 30 requests, max 0.41s
- yolov8n-640 200: 80 requests, max 0.40s
- yolov8s-640 200: 75 requests, max 0.46s
- yolov8s-640 503 SERVER_BUSY: 5 requests, max 0.07s
- container memory at end: 1572 MB

## load_during_traffic

Server settings:

- `INFERENCE_MAX_ACTIVE_MODELS=2`
- `MAX_CONCURRENT_INFERENCE_REQUESTS=8`

| Model | Outcome | Count | p50 s | p95 s | max s |
|---|---|---|---|---|---|
| yolov11n-640 | 200 | 30 | 0.111 | 0.139 | 0.419 |
| yolov8n-640 | 200 | 80 | 0.058 | 0.116 | 0.434 |
| yolov8s-640 | 200 | 79 | 0.090 | 0.130 | 0.448 |
| yolov8s-640 | 503 SERVER_BUSY | 1 | 0.072 | 0.072 | 0.072 |

Failures:

- **model_cap**: 3 models stayed loaded for 53.5s with a cap of 2: ['yolov11n-640', 'yolov8n-640', 'yolov8s-640']

Notes:

- yolov11n-640 200: 30 requests, max 0.42s
- yolov8n-640 200: 80 requests, max 0.43s
- yolov8s-640 200: 79 requests, max 0.45s
- yolov8s-640 503 SERVER_BUSY: 1 requests, max 0.07s
- container memory at end: 1451 MB

## load_during_traffic

Server settings:

- `INFERENCE_MAX_ACTIVE_MODELS=2`
- `MAX_CONCURRENT_INFERENCE_REQUESTS=8`

| Model | Outcome | Count | p50 s | p95 s | max s |
|---|---|---|---|---|---|
| yolov11n-640 | 200 | 28 | 0.087 | 0.391 | 0.394 |
| yolov11n-640 | 503 SERVER_BUSY | 2 | 0.008 | 0.012 | 0.012 |
| yolov8n-640 | 200 | 80 | 0.055 | 0.339 | 0.404 |
| yolov8s-640 | 200 | 75 | 0.086 | 0.246 | 0.424 |
| yolov8s-640 | 503 SERVER_BUSY | 5 | 0.046 | 0.064 | 0.064 |

Failures:

- **model_cap**: 3 models stayed loaded for 47.5s with a cap of 2: ['yolov11n-640', 'yolov8n-640', 'yolov8s-640']

Notes:

- yolov11n-640 200: 28 requests, max 0.39s
- yolov11n-640 503 SERVER_BUSY: 2 requests, max 0.01s
- yolov8n-640 200: 80 requests, max 0.40s
- yolov8s-640 200: 75 requests, max 0.42s
- yolov8s-640 503 SERVER_BUSY: 5 requests, max 0.06s
- container memory at end: 1715 MB
