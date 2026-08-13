import random

import pytest

from gateway import BackendVersion, Gateway, ModelRoute, build_route_from_config


def make_handler(tag):
    def handler(payload):
        return {"tag": tag, "echo": payload}

    return handler


def test_register_rejects_weights_not_summing_to_one():
    route = ModelRoute(
        model_name="fraud-classifier",
        versions=[BackendVersion("v1", make_handler("v1"), weight=0.5)],
    )
    gw = Gateway()
    with pytest.raises(ValueError):
        gw.register(route)


def test_single_version_always_dispatches_to_it():
    route = ModelRoute(
        model_name="fraud-classifier",
        versions=[BackendVersion("v1", make_handler("v1"), weight=1.0)],
    )
    gw = Gateway(routes=[route])
    result = gw.dispatch("fraud-classifier", {"amount": 10})
    assert result["version"] == "v1"
    assert result["result"]["tag"] == "v1"


def test_unknown_model_raises():
    gw = Gateway()
    with pytest.raises(KeyError):
        gw.dispatch("nonexistent", {})


def test_canary_split_converges_to_configured_weights():
    route = ModelRoute(
        model_name="fraud-classifier",
        versions=[
            BackendVersion("v1", make_handler("v1"), weight=0.9),
            BackendVersion("v2-canary", make_handler("v2"), weight=0.1),
        ],
    )
    gw = Gateway(routes=[route], rng=random.Random(1234))

    n = 5000
    counts = {"v1": 0, "v2-canary": 0}
    for _ in range(n):
        result = gw.dispatch("fraud-classifier", {})
        counts[result["version"]] += 1

    v1_share = counts["v1"] / n
    assert v1_share == pytest.approx(0.9, abs=0.03)


def test_shadow_version_receives_traffic_but_never_wins_dispatch():
    calls = []

    def shadow_handler(payload):
        calls.append(payload)
        return {"shadow": True}

    route = ModelRoute(
        model_name="fraud-classifier",
        versions=[
            BackendVersion("v1", make_handler("v1"), weight=1.0),
            BackendVersion("v2-shadow", shadow_handler, shadow=True),
        ],
    )
    gw = Gateway(routes=[route])

    for _ in range(20):
        result = gw.dispatch("fraud-classifier", {"x": 1})
        assert result["version"] == "v1"  # shadow never chosen as the primary

    assert len(calls) == 20  # but it did get mirrored every time


def test_shadow_failure_does_not_break_primary_response():
    def broken_shadow(payload):
        raise RuntimeError("shadow backend is down")

    route = ModelRoute(
        model_name="fraud-classifier",
        versions=[
            BackendVersion("v1", make_handler("v1"), weight=1.0),
            BackendVersion("v2-shadow", broken_shadow, shadow=True),
        ],
    )
    gw = Gateway(routes=[route])
    result = gw.dispatch("fraud-classifier", {})
    assert result["version"] == "v1"


def test_build_route_from_config():
    config = {
        "model_name": "fraud-classifier",
        "versions": [
            {"name": "v1", "weight": 0.8},
            {"name": "v2-canary", "weight": 0.2},
        ],
    }
    handlers = {"v1": make_handler("v1"), "v2-canary": make_handler("v2")}
    route = build_route_from_config(config, handlers)
    assert route.model_name == "fraud-classifier"
    assert len(route.versions) == 2


def test_build_route_from_config_missing_handler_raises():
    config = {"model_name": "x", "versions": [{"name": "no-handler", "weight": 1.0}]}
    with pytest.raises(KeyError):
        build_route_from_config(config, handlers={})
