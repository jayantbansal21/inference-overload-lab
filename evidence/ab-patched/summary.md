# Overload lab run

- **image**: `roboflow/inference-server-experimental:cpu-0.4.4-1.10.1`
- **host**: `Darwin arm64`
- **docker memory**: `3916 MB`
- **mount /app/inference_model_manager/inference_model_manager/model_manager.py**: `patches/model_manager.py`

| Scenario | Check | Outcome | Evidence |
|---|---|---|---|
| load_during_traffic | bounded_outcome | pass | 190 requests, statuses {200: 161, 503: 29} |
| load_during_traffic | model_cap | pass | peak 3 models with a cap of 2 |
| load_during_traffic | gauges_return_to_zero | pass | both gauges read 0 on 76 points |
| load_during_traffic | container_alive | pass | the container runs at the end |
| load_during_traffic | bounded_outcome | pass | 190 requests, statuses {200: 168, 503: 22} |
| load_during_traffic | model_cap | pass | peak 3 models with a cap of 2 |
| load_during_traffic | gauges_return_to_zero | pass | both gauges read 0 on 76 points |
| load_during_traffic | container_alive | pass | the container runs at the end |
| load_during_traffic | bounded_outcome | pass | 190 requests, statuses {200: 166, 503: 24} |
| load_during_traffic | model_cap | pass | peak 2 models with a cap of 2 |
| load_during_traffic | gauges_return_to_zero | pass | both gauges read 0 on 76 points |
| load_during_traffic | container_alive | pass | the container runs at the end |

## load_during_traffic

Server settings:

- `INFERENCE_MAX_ACTIVE_MODELS=2`
- `MAX_CONCURRENT_INFERENCE_REQUESTS=8`

| Model | Outcome | Count | p50 s | p95 s | max s |
|---|---|---|---|---|---|
| yolov11n-640 | 200 | 25 | 0.432 | 0.744 | 1.175 |
| yolov11n-640 | 503 SERVER_BUSY | 5 | 0.073 | 0.334 | 0.334 |
| yolov8n-640 | 200 | 76 | 0.064 | 0.631 | 1.633 |
| yolov8n-640 | 503 SERVER_BUSY | 4 | 0.022 | 0.341 | 0.341 |
| yolov8s-640 | 200 | 60 | 0.422 | 0.814 | 1.057 |
| yolov8s-640 | 503 SERVER_BUSY | 20 | 0.100 | 0.150 | 0.316 |

Notes:

- yolov11n-640 200: 25 requests, max 1.18s
- yolov11n-640 503 SERVER_BUSY: 5 requests, max 0.33s
- yolov8n-640 200: 76 requests, max 1.63s
- yolov8n-640 503 SERVER_BUSY: 4 requests, max 0.34s
- yolov8s-640 200: 60 requests, max 1.06s
- yolov8s-640 503 SERVER_BUSY: 20 requests, max 0.32s
- container memory at end: 2390 MB

## load_during_traffic

Server settings:

- `INFERENCE_MAX_ACTIVE_MODELS=2`
- `MAX_CONCURRENT_INFERENCE_REQUESTS=8`

| Model | Outcome | Count | p50 s | p95 s | max s |
|---|---|---|---|---|---|
| yolov11n-640 | 200 | 23 | 0.417 | 0.462 | 0.470 |
| yolov11n-640 | 503 SERVER_BUSY | 7 | 0.013 | 0.019 | 0.019 |
| yolov8n-640 | 200 | 80 | 0.062 | 0.427 | 0.461 |
| yolov8s-640 | 200 | 65 | 0.123 | 0.578 | 0.611 |
| yolov8s-640 | 503 SERVER_BUSY | 15 | 0.059 | 0.094 | 0.114 |

Notes:

- yolov11n-640 200: 23 requests, max 0.47s
- yolov11n-640 503 SERVER_BUSY: 7 requests, max 0.02s
- yolov8n-640 200: 80 requests, max 0.46s
- yolov8s-640 200: 65 requests, max 0.61s
- yolov8s-640 503 SERVER_BUSY: 15 requests, max 0.11s
- container memory at end: 1579 MB

## load_during_traffic

Server settings:

- `INFERENCE_MAX_ACTIVE_MODELS=2`
- `MAX_CONCURRENT_INFERENCE_REQUESTS=8`

| Model | Outcome | Count | p50 s | p95 s | max s |
|---|---|---|---|---|---|
| yolov11n-640 | 200 | 20 | 0.403 | 0.450 | 0.456 |
| yolov11n-640 | 503 SERVER_BUSY | 10 | 0.013 | 0.331 | 0.331 |
| yolov8n-640 | 200 | 80 | 0.061 | 0.436 | 0.480 |
| yolov8s-640 | 200 | 66 | 0.125 | 0.470 | 0.608 |
| yolov8s-640 | 503 SERVER_BUSY | 14 | 0.073 | 0.111 | 0.135 |

Notes:

- yolov11n-640 200: 20 requests, max 0.46s
- yolov11n-640 503 SERVER_BUSY: 10 requests, max 0.33s
- yolov8n-640 200: 80 requests, max 0.48s
- yolov8s-640 200: 66 requests, max 0.61s
- yolov8s-640 503 SERVER_BUSY: 14 requests, max 0.13s
- container memory at end: 1782 MB
