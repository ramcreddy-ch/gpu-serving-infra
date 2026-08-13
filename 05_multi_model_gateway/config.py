# Loads model routing config from JSON. Went with plain json + stdlib
# instead of adding pyyaml as a dependency for what's really one small
# config file - if this grows into a directory of configs per environment
# it's probably worth switching to yaml then, not before.

import json
from pathlib import Path
from typing import Callable, Dict

from gateway import ModelRoute, build_route_from_config


def load_route(config_path: str, handlers: Dict[str, Callable[[dict], dict]]) -> ModelRoute:
    data = json.loads(Path(config_path).read_text())
    return build_route_from_config(data, handlers)
