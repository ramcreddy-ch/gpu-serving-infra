import pytest
from fastapi.testclient import TestClient

from cost import CATALOG, InstancePricing, cost_per_1k_requests, cost_per_hour, estimate_monthly_cost
from metrics_app import app


def test_cost_per_hour_single_instance():
    pricing = InstancePricing("g5.xlarge", hourly_usd=1.0, max_replicas_per_instance=1)
    assert cost_per_hour(pricing, replicas=1) == 1.0


def test_cost_per_hour_packs_replicas_onto_fewer_instances():
    # 4 replicas, 2 fit per instance -> 2 instances, not 4
    pricing = InstancePricing("g5.2xlarge", hourly_usd=2.0, max_replicas_per_instance=2)
    assert cost_per_hour(pricing, replicas=4) == 4.0


def test_cost_per_hour_rounds_up_partial_instance():
    # 3 replicas, 2 per instance -> needs 2 instances (ceil), not 1.5
    pricing = InstancePricing("g5.2xlarge", hourly_usd=2.0, max_replicas_per_instance=2)
    assert cost_per_hour(pricing, replicas=3) == 4.0


def test_cost_per_hour_zero_replicas_is_free():
    pricing = CATALOG["g5.xlarge"]
    assert cost_per_hour(pricing, replicas=0) == 0.0


def test_cost_per_1k_requests_scales_inversely_with_throughput():
    pricing = InstancePricing("g5.xlarge", hourly_usd=3.6, max_replicas_per_instance=1)
    slow = cost_per_1k_requests(pricing, replicas=1, requests_per_second=1)
    fast = cost_per_1k_requests(pricing, replicas=1, requests_per_second=10)
    # 10x the throughput on the same fleet -> 10x cheaper per 1k requests
    assert fast == pytest.approx(slow / 10)


def test_cost_per_1k_requests_rejects_nonpositive_throughput():
    pricing = CATALOG["g5.xlarge"]
    with pytest.raises(ValueError):
        cost_per_1k_requests(pricing, replicas=1, requests_per_second=0)


def test_estimate_monthly_cost_matches_hourly_times_hours():
    pricing = InstancePricing("g5.xlarge", hourly_usd=1.5, max_replicas_per_instance=1)
    assert estimate_monthly_cost(pricing, replicas=2, hours_per_month=100) == 300.0


def test_metrics_endpoint_exposes_request_counter_after_predict():
    with TestClient(app) as client:
        inputs = [0.1] * 16
        client.post("/predict", json={"inputs": inputs})
        resp = client.get("/metrics")
        assert resp.status_code == 200
        assert b"model_requests_total" in resp.content


def test_metrics_endpoint_counts_validation_errors():
    with TestClient(app) as client:
        client.post("/predict", json={"inputs": [0.1, 0.2]})  # wrong length
        resp = client.get("/metrics")
        body = resp.content.decode()
        assert 'model_requests_total{status="error"}' in body
