# Same server as stage 1, but /predict now goes through an AsyncBatcher
# instead of calling the model directly. Concurrent requests that land
# within the wait window get run through model.predict() together as one
# numpy batch call instead of one at a time.

from contextlib import asynccontextmanager
from typing import List

import numpy as np
from fastapi import FastAPI
from pydantic import BaseModel, field_validator

from batcher import AsyncBatcher
from model import INPUT_DIM, get_model

_batcher: AsyncBatcher | None = None


def _run_batch(payloads: List[List[float]]) -> List[List[float]]:
    model = get_model()
    x = np.array(payloads, dtype=np.float64)  # (batch, INPUT_DIM)
    out = model.predict(x)  # (batch, OUTPUT_DIM)
    return out.tolist()


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _batcher
    get_model()
    _batcher = AsyncBatcher(_run_batch, max_batch_size=16, max_wait_seconds=0.02)
    yield
    _batcher = None


app = FastAPI(title="gpu-serving-infra: batched model server", version="0.1.0", lifespan=lifespan)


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
    return {"status": "ok"}


@app.post("/predict", response_model=PredictResponse)
async def predict(req: PredictRequest):
    outputs = await _batcher.submit(req.inputs)
    return PredictResponse(outputs=outputs)
