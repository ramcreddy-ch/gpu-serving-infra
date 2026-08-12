# The stage folders are numbered (01_model_server, 02_dynamic_batching, ...)
# which isn't a valid Python package name, so rather than rename everything
# just to satisfy import machinery, each stage dir gets added to sys.path
# and tests import its modules directly (model, batcher, autoscaler, ...).
# Module names don't collide across stages so this stays simple.

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]

STAGE_DIRS = [
    "01_model_server",
    "02_dynamic_batching",
    "03_autoscaling",
    "05_multi_model_gateway",
    "06_cost_observability",
]

for stage in STAGE_DIRS:
    path = str(ROOT / stage)
    if path not in sys.path:
        sys.path.insert(0, path)
