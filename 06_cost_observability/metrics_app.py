# Same toy model server as stage 1, wrapped with real Prometheus
# instrumentation instead of nothing. request_count/latency/errors are the
# three numbers you actually look at first when a serving deployment is
# unhappy, so those are the ones wired up here rather than trying to be
# exhaustive.

import sys
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel
from starlette.responses import Response

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "01_model_server"))
from model import INPUT_DIM, get_model  # noqa: E402

REQUEST_COUNT = Counter(
    "model_requests_total", "Total prediction requests", ["status"]
)
REQUEST_LATENCY = Histogram(
    "model_request_latency_seconds", "Prediction request latency"
)

app = FastAPI(title="gpu-serving-infra: cost + observability")


class PredictRequest(BaseModel):
    inputs: list[float]


class PredictResponse(BaseModel):
    outputs: list[float]


@app.post("/predict", response_model=PredictResponse)
def predict(req: PredictRequest) -> PredictResponse:
    if len(req.inputs) != INPUT_DIM:
        REQUEST_COUNT.labels(status="error").inc()
        raise HTTPException(status_code=422, detail=f"expected {INPUT_DIM} inputs")

    start = time.perf_counter()
    try:
        result = get_model().predict(req.inputs)
    except Exception:
        REQUEST_COUNT.labels(status="error").inc()
        raise
    REQUEST_LATENCY.observe(time.perf_counter() - start)
    REQUEST_COUNT.labels(status="ok").inc()
    return PredictResponse(outputs=result[0].tolist())


@app.get("/metrics")
def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
