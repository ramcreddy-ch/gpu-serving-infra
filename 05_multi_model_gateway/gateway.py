# Routes a request for a given model name to one of possibly several
# backend versions. Two traffic-shaping features live here:
#
# - canary / weighted routing: split traffic between versions of the same
#   model by percentage (e.g. 95% v1, 5% v2-canary) so a new version can
#   prove itself on real traffic before it takes over completely
# - shadow traffic: mirror a copy of the request to a backend without using
#   its response for anything, so a candidate model's output can be
#   compared against production offline, with zero user-facing risk
#
# Routing is decided per-request with plain random.random() against the
# configured weights. Over a handful of requests that's noisy, but over
# enough of them the observed split converges to the configured weights -
# which is exactly what the tests check for statistically, rather than
# asserting an exact split on a small sample.

import random
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional


@dataclass
class BackendVersion:
    name: str  # e.g. "v1", "v2-canary"
    handler: Callable[[dict], dict]
    weight: float = 0.0  # share of primary traffic, 0..1; ignored if shadow=True
    shadow: bool = False  # shadow versions never get "real" traffic, only mirrors


@dataclass
class ModelRoute:
    model_name: str
    versions: List[BackendVersion] = field(default_factory=list)

    def primary_versions(self) -> List[BackendVersion]:
        return [v for v in self.versions if not v.shadow]

    def shadow_versions(self) -> List[BackendVersion]:
        return [v for v in self.versions if v.shadow]


class Gateway:
    def __init__(
        self,
        routes: Optional[List[ModelRoute]] = None,
        rng: Optional[random.Random] = None,
    ):
        self._routes: Dict[str, ModelRoute] = {}
        # accepting an rng lets tests seed it for reproducible splits
        self._rng = rng or random.Random()
        for r in routes or []:
            self.register(r)

    def register(self, route: ModelRoute) -> None:
        primaries = route.primary_versions()
        total_weight = sum(v.weight for v in primaries)
        if primaries and abs(total_weight - 1.0) > 1e-6:
            raise ValueError(
                f"primary version weights for '{route.model_name}' must sum "
                f"to 1.0, got {total_weight}"
            )
        self._routes[route.model_name] = route

    def _get_route(self, model_name: str) -> ModelRoute:
        route = self._routes.get(model_name)
        if route is None:
            raise KeyError(f"no route registered for model '{model_name}'")
        return route

    def pick_version(self, model_name: str) -> BackendVersion:
        """Weighted-random choice among a model's primary (non-shadow)
        versions."""
        route = self._get_route(model_name)
        primaries = route.primary_versions()
        if not primaries:
            raise ValueError(f"model '{model_name}' has no primary versions")

        roll = self._rng.random()
        cumulative = 0.0
        for version in primaries:
            cumulative += version.weight
            if roll < cumulative:
                return version
        return primaries[-1]  # floating point rounding guard

    def dispatch(self, model_name: str, payload: dict) -> dict:
        """Run the request through the chosen primary version and mirror it,
        fire-and-forget, to any shadow versions. Shadow failures are
        swallowed - a broken shadow backend must never take down real
        traffic."""
        route = self._get_route(model_name)
        chosen = self.pick_version(model_name)
        result = chosen.handler(payload)

        for shadow in route.shadow_versions():
            try:
                shadow.handler(payload)
            except Exception:
                pass

        return {"version": chosen.name, "result": result}


def build_route_from_config(
    config: dict, handlers: Dict[str, Callable[[dict], dict]]
) -> ModelRoute:
    """Build a ModelRoute from a plain dict (loaded from JSON - see
    config.py). Keeps the routing config data-driven instead of hardcoded
    per environment."""
    versions = []
    for v in config["versions"]:
        handler = handlers.get(v["name"])
        if handler is None:
            raise KeyError(f"no handler registered for backend version '{v['name']}'")
        versions.append(
            BackendVersion(
                name=v["name"],
                handler=handler,
                weight=v.get("weight", 0.0),
                shadow=v.get("shadow", False),
            )
        )
    return ModelRoute(model_name=config["model_name"], versions=versions)
