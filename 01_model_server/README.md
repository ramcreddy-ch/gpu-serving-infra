# 01 - model server basics

The simplest possible serving wrapper: FastAPI in front of `model.py`'s
`ToyModel`, one request handled at a time.

Endpoints:

- `GET /health` - liveness, always 200 once the process is up
- `GET /ready` - readiness, 503 until the model singleton has loaded
- `POST /predict` - body `{"inputs": [16 floats]}`, returns `{"outputs": [4 floats]}`

Run it:

```
uvicorn app:app --app-dir 01_model_server --reload
```

then

```
curl -X POST localhost:8000/predict -H "content-type: application/json" \
  -d '{"inputs": [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.3, 1.4, 1.5, 1.6]}'
```

`model.py` is deliberately not a real model - see the comment at the top of
that file. It's a fixed-weight numpy forward pass so the rest of the repo
(batching, gateway routing, metrics) has something real to call without
needing a GPU or a checkpoint file. Everything downstream only depends on
`get_model().predict(x)`, so pointing this at an actual model is a matter of
swapping that one function.
