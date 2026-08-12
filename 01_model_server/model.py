# Stand-in for a real model artifact (a loaded PyTorch checkpoint, an ONNX
# session, whatever). I didn't want this whole project to require a GPU or
# a few hundred MB of weights just to demonstrate the serving path, so this
# is a small deterministic numpy computation that behaves like a model:
# fixed weights, a forward pass, real matrix multiplies. Swap ToyModel for
# something that wraps torch.load()/session.run() and nothing else in this
# repo (batching, routing, autoscaling, metrics) needs to change - they all
# only care that there's a .predict(x) -> array.

import numpy as np

INPUT_DIM = 16
HIDDEN_DIM = 32
OUTPUT_DIM = 4


class ToyModel:
    """Fixed-weight two-layer network. Weights are seeded so predictions are
    reproducible - useful for tests, and honestly also just easier to debug
    than dealing with nondeterminism while building the rest of the stack."""

    def __init__(self, seed: int = 42):
        rng = np.random.default_rng(seed)
        self.w1 = rng.normal(scale=0.1, size=(INPUT_DIM, HIDDEN_DIM))
        self.b1 = np.zeros(HIDDEN_DIM)
        self.w2 = rng.normal(scale=0.1, size=(HIDDEN_DIM, OUTPUT_DIM))
        self.b2 = np.zeros(OUTPUT_DIM)

    def predict(self, x: np.ndarray) -> np.ndarray:
        """x: (batch, INPUT_DIM) -> (batch, OUTPUT_DIM). Accepts a single
        1-D vector too, for convenience, and treats it as a batch of one."""
        x = np.asarray(x, dtype=np.float64)
        if x.ndim == 1:
            x = x[None, :]
        if x.shape[-1] != INPUT_DIM:
            raise ValueError(f"expected last dim {INPUT_DIM}, got {x.shape[-1]}")
        h = np.tanh(x @ self.w1 + self.b1)
        return h @ self.w2 + self.b2


# Process-wide singleton so we don't reinitialize weights per request. A real
# model loader would do the equivalent thing - load once at startup, reuse.
_model = None


def get_model() -> ToyModel:
    global _model
    if _model is None:
        _model = ToyModel()
    return _model
