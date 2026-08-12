# Stage 1: bare-bones model server. One request in, one response out, no
# batching yet (that shows up in stage 2). This is really just here to
# establish the health/readiness contract everything else in the repo
# builds on top of.

from contextlib import asynccontextmanager
from typing import List

import numpy as np
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, field_validator

from model import INPUT_DIM, get_model

_state = {"ready": False}


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Loading the model here rather than at import time means /health can
    # come up and answer immediately even if model loading is slow, and
    # /ready can honestly report "not yet" until it's actually done.
    get_model()
    _state["ready"] = True
    yield
    _state["ready"] = False


app = FastAPI(title="gpu-serving-infra: model server", version="0.1.0", lifespan=lifespan)


class PredictRequest(BaseModel):
    inputs: List[float]

    @field_validator("inputs")
    @classmethod
    def check_length(cls, v):
        if len(v) != INPUT_DIM:
            raise ValueError(f"expected {INPUT_DIM} floats, got {len(v)}")
        return v


class PredictResponse(BaseModel):
    outputs: List[float]


@app.get("/health")
def health():
    """Liveness. Process can answer HTTP - doesn't say anything about the
    model being loaded yet."""
    return {"status": "ok"}


@app.get("/ready")
def ready():
    """Readiness. Only returns 200 once the model is actually loaded, so a
    load balancer / k8s readiness probe won't send traffic too early."""
    if not _state["ready"]:
        raise HTTPException(status_code=503, detail="model not loaded yet")
    return {"status": "ready"}


@app.post("/predict", response_model=PredictResponse)
def predict(req: PredictRequest):
    model = get_model()
    x = np.array(req.inputs, dtype=np.float64)
    out = model.predict(x)[0]
    return PredictResponse(outputs=out.tolist())
