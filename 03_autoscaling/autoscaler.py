# Pure decision logic for scaling a model-serving deployment up or down,
# based on simulated metrics (queue depth per replica, GPU utilization).
# Deliberately no Kubernetes client, no cloud SDK - this is the part of an
# HPA/KEDA setup that's worth unit testing on its own: the policy that
# decides "should we add a replica right now, or is it too soon since the
# last time we touched this." See the README in this folder for how it maps
# onto an actual HPA/KEDA config.

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class ScaleAction(Enum):
    UP = "scale_up"
    DOWN = "scale_down"
    HOLD = "hold"


@dataclass
class ScalingConfig:
    min_replicas: int = 1
    max_replicas: int = 10
    target_queue_depth: int = 5  # requests queued per replica we're aiming for
    scale_up_utilization: float = 0.80
    scale_down_utilization: float = 0.30
    cooldown_seconds: float = 60.0
    scale_up_step: int = 2
    scale_down_step: int = 1

    def __post_init__(self):
        if self.min_replicas < 0:
            raise ValueError("min_replicas can't be negative")
        if self.max_replicas < self.min_replicas:
            raise ValueError("max_replicas must be >= min_replicas")
        if not (0 <= self.scale_down_utilization < self.scale_up_utilization <= 1):
            raise ValueError(
                "expected 0 <= scale_down_utilization < scale_up_utilization <= 1"
            )


@dataclass
class ScalingState:
    current_replicas: int
    last_scaled_at: float = 0.0  # time.monotonic() of the last UP/DOWN action


@dataclass
class Metrics:
    queue_depth: int
    gpu_utilization: float  # 0.0 - 1.0


@dataclass
class ScalingDecision:
    action: ScaleAction
    target_replicas: int
    reason: str


def decide(
    metrics: Metrics,
    state: ScalingState,
    config: ScalingConfig,
    now: Optional[float] = None,
) -> ScalingDecision:
    """
    One tick of the scaling loop. Doesn't mutate state - callers apply the
    decision themselves (see apply_decision) so this stays a pure function
    that's trivial to unit test with fabricated `now` values.
    """
    if now is None:
        now = time.monotonic()

    since_last_scale = now - state.last_scaled_at
    in_cooldown = since_last_scale < config.cooldown_seconds

    avg_queue_per_replica = metrics.queue_depth / max(state.current_replicas, 1)

    wants_up = (
        metrics.gpu_utilization >= config.scale_up_utilization
        or avg_queue_per_replica > config.target_queue_depth
    )
    wants_down = (
        metrics.gpu_utilization <= config.scale_down_utilization
        and avg_queue_per_replica <= config.target_queue_depth / 2
    )

    if wants_up:
        if state.current_replicas >= config.max_replicas:
            return ScalingDecision(
                ScaleAction.HOLD, state.current_replicas, "already at max_replicas"
            )
        if in_cooldown:
            return ScalingDecision(
                ScaleAction.HOLD,
                state.current_replicas,
                f"wants to scale up but still in cooldown "
                f"({since_last_scale:.1f}s / {config.cooldown_seconds:.0f}s)",
            )
        target = min(config.max_replicas, state.current_replicas + config.scale_up_step)
        return ScalingDecision(
            ScaleAction.UP, target, "utilization or queue depth over threshold"
        )

    if wants_down:
        if state.current_replicas <= config.min_replicas:
            return ScalingDecision(
                ScaleAction.HOLD, state.current_replicas, "already at min_replicas"
            )
        if in_cooldown:
            return ScalingDecision(
                ScaleAction.HOLD,
                state.current_replicas,
                f"wants to scale down but still in cooldown "
                f"({since_last_scale:.1f}s / {config.cooldown_seconds:.0f}s)",
            )
        target = max(
            config.min_replicas, state.current_replicas - config.scale_down_step
        )
        return ScalingDecision(
            ScaleAction.DOWN, target, "utilization and queue depth under threshold"
        )

    return ScalingDecision(ScaleAction.HOLD, state.current_replicas, "within target range")


def apply_decision(
    decision: ScalingDecision, state: ScalingState, now: Optional[float] = None
) -> ScalingState:
    """Fold a decision into a new state. Only bumps last_scaled_at when a
    real scaling action happened - a HOLD shouldn't reset the cooldown
    clock, otherwise a steady stream of "wants to scale but can't" ticks
    would keep pushing the cooldown out forever."""
    if now is None:
        now = time.monotonic()
    if decision.action is ScaleAction.HOLD:
        return state
    return ScalingState(current_replicas=decision.target_replicas, last_scaled_at=now)
