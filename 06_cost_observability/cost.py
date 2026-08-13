# Back-of-envelope cost math for a GPU-backed serving deployment. Nothing
# clever here on purpose - the useful part isn't the formula, it's having a
# single place that turns "instance type, hourly rate, requests/sec" into a
# dollar figure so a capacity conversation doesn't happen entirely in your
# head. Real cost tracking would pull actual cloud billing data instead of
# assuming a fixed $/hr, see the README for why I didn't wire that up here.

from dataclasses import dataclass


@dataclass(frozen=True)
class InstancePricing:
    name: str  # e.g. "g5.xlarge"
    hourly_usd: float
    max_replicas_per_instance: int = 1  # >1 if you pack several model replicas per GPU box


def cost_per_hour(pricing: InstancePricing, replicas: int) -> float:
    if replicas < 0:
        raise ValueError("replicas can't be negative")
    instances_needed = _instances_needed(replicas, pricing.max_replicas_per_instance)
    return instances_needed * pricing.hourly_usd


def _instances_needed(replicas: int, per_instance: int) -> int:
    if replicas == 0:
        return 0
    return -(-replicas // per_instance)  # ceil division without importing math


def cost_per_1k_requests(pricing: InstancePricing, replicas: int, requests_per_second: float) -> float:
    """What it costs to serve 1000 requests at a given sustained throughput,
    given the fleet you're running to serve them. This is deliberately a
    function of throughput, not just instance price - the same fleet costs
    more per request if it's mostly idle."""
    if requests_per_second <= 0:
        raise ValueError("requests_per_second must be positive")
    hourly = cost_per_hour(pricing, replicas)
    requests_per_hour = requests_per_second * 3600
    if requests_per_hour == 0:
        raise ValueError("requests_per_hour resolved to 0")
    return (hourly / requests_per_hour) * 1000


def estimate_monthly_cost(pricing: InstancePricing, replicas: int, hours_per_month: float = 730.0) -> float:
    return cost_per_hour(pricing, replicas) * hours_per_month


# A couple of instance types I priced from public on-demand rates at the time
# of writing - these will drift, don't treat them as current. Point is the
# shape of the data (name, $/hr, how many replicas fit per box), not the
# specific numbers.
CATALOG = {
    "g5.xlarge": InstancePricing("g5.xlarge", hourly_usd=1.006, max_replicas_per_instance=1),
    "g5.2xlarge": InstancePricing("g5.2xlarge", hourly_usd=1.212, max_replicas_per_instance=2),
    "g5.12xlarge": InstancePricing("g5.12xlarge", hourly_usd=5.672, max_replicas_per_instance=4),
}
