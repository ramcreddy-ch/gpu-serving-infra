import numpy as np
from fastapi.testclient import TestClient

from app import app
from model import INPUT_DIM, ToyModel


def test_health_always_ok():
    with TestClient(app) as client:
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json() == {"status": "ok"}


def test_ready_after_startup():
    # TestClient as a context manager runs the lifespan startup, so by the
    # time we get here the model should already be loaded.
    with TestClient(app) as client:
        resp = client.get("/ready")
        assert resp.status_code == 200


def test_predict_rejects_wrong_input_length():
    with TestClient(app) as client:
        resp = client.post("/predict", json={"inputs": [0.1, 0.2]})
        assert resp.status_code == 422


def test_predict_matches_direct_model_call():
    with TestClient(app) as client:
        inputs = [float(i) / 10 for i in range(INPUT_DIM)]
        resp = client.post("/predict", json={"inputs": inputs})
        assert resp.status_code == 200
        api_output = resp.json()["outputs"]

    # the server uses the same ToyModel(seed=42) default, so this should
    # match exactly, not just in shape
    direct = ToyModel(seed=42).predict(np.array(inputs))[0]
    assert np.allclose(api_output, direct, atol=1e-9)
