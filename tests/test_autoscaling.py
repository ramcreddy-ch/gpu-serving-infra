import pytest

from autoscaler import (
    Metrics,
    ScaleAction,
    ScalingConfig,
    ScalingState,
    apply_decision,
    decide,
)


def make_config(**overrides):
    defaults = dict(
        min_replicas=1,
        max_replicas=10,
        target_queue_depth=5,
        scale_up_utilization=0.80,
        scale_down_utilization=0.30,
        cooldown_seconds=60.0,
        scale_up_step=2,
        scale_down_step=1,
    )
    defaults.update(overrides)
    return ScalingConfig(**defaults)


def test_scales_up_on_high_utilization():
    config = make_config()
    state = ScalingState(current_replicas=3, last_scaled_at=0.0)
    metrics = Metrics(queue_depth=0, gpu_utilization=0.95)

    decision = decide(metrics, state, config, now=1000.0)

    assert decision.action is ScaleAction.UP
    assert decision.target_replicas == 5  # +scale_up_step


def test_scales_up_on_deep_queue_even_with_low_utilization():
    config = make_config()
    state = ScalingState(current_replicas=2, last_scaled_at=0.0)
    # 20 queued / 2 replicas = 10 per replica, over target of 5
    metrics = Metrics(queue_depth=20, gpu_utilization=0.10)

    decision = decide(metrics, state, config, now=1000.0)

    assert decision.action is ScaleAction.UP


def test_scales_down_when_quiet():
    config = make_config()
    state = ScalingState(current_replicas=4, last_scaled_at=0.0)
    metrics = Metrics(queue_depth=1, gpu_utilization=0.05)

    decision = decide(metrics, state, config, now=1000.0)

    assert decision.action is ScaleAction.DOWN
    assert decision.target_replicas == 3  # -scale_down_step


def test_holds_within_target_band():
    config = make_config()
    state = ScalingState(current_replicas=3, last_scaled_at=0.0)
    metrics = Metrics(queue_depth=10, gpu_utilization=0.5)  # comfortably mid-range

    decision = decide(metrics, state, config, now=1000.0)

    assert decision.action is ScaleAction.HOLD
    assert decision.target_replicas == 3


def test_does_not_scale_up_past_max_replicas():
    config = make_config(max_replicas=5)
    state = ScalingState(current_replicas=5, last_scaled_at=0.0)
    metrics = Metrics(queue_depth=100, gpu_utilization=0.99)

    decision = decide(metrics, state, config, now=1000.0)

    assert decision.action is ScaleAction.HOLD
    assert decision.target_replicas == 5
    assert "max_replicas" in decision.reason


def test_does_not_scale_down_past_min_replicas():
    config = make_config(min_replicas=2)
    state = ScalingState(current_replicas=2, last_scaled_at=0.0)
    metrics = Metrics(queue_depth=0, gpu_utilization=0.0)

    decision = decide(metrics, state, config, now=1000.0)

    assert decision.action is ScaleAction.HOLD
    assert decision.target_replicas == 2
    assert "min_replicas" in decision.reason


def test_scale_up_step_is_capped_by_max_replicas():
    config = make_config(max_replicas=6, scale_up_step=5)
    state = ScalingState(current_replicas=4, last_scaled_at=0.0)
    metrics = Metrics(queue_depth=100, gpu_utilization=0.99)

    decision = decide(metrics, state, config, now=1000.0)

    assert decision.action is ScaleAction.UP
    assert decision.target_replicas == 6  # not 9


def test_cooldown_blocks_a_second_scale_up_too_soon():
    config = make_config(cooldown_seconds=60.0)
    state = ScalingState(current_replicas=2, last_scaled_at=100.0)
    metrics = Metrics(queue_depth=50, gpu_utilization=0.95)

    # only 10s after the last scale action - still in cooldown
    decision = decide(metrics, state, config, now=110.0)

    assert decision.action is ScaleAction.HOLD
    assert "cooldown" in decision.reason


def test_scale_up_allowed_again_once_cooldown_elapses():
    config = make_config(cooldown_seconds=60.0)
    state = ScalingState(current_replicas=2, last_scaled_at=100.0)
    metrics = Metrics(queue_depth=50, gpu_utilization=0.95)

    decision = decide(metrics, state, config, now=161.0)

    assert decision.action is ScaleAction.UP


def test_hold_does_not_reset_cooldown_clock():
    """A HOLD tick shouldn't push last_scaled_at forward, otherwise a
    metric that oscillates around the threshold could keep the cooldown
    perpetually active and the autoscaler would never act."""
    config = make_config(cooldown_seconds=30.0)
    state = ScalingState(current_replicas=3, last_scaled_at=0.0)

    calm_metrics = Metrics(queue_depth=10, gpu_utilization=0.5)
    hold_decision = decide(calm_metrics, state, config, now=10.0)
    assert hold_decision.action is ScaleAction.HOLD

    state_after_hold = apply_decision(hold_decision, state, now=10.0)
    assert state_after_hold.last_scaled_at == 0.0  # unchanged

    busy_metrics = Metrics(queue_depth=200, gpu_utilization=0.99)
    decision = decide(busy_metrics, state_after_hold, config, now=35.0)
    assert decision.action is ScaleAction.UP  # cooldown from t=0 has elapsed


def test_cooldown_prevents_flapping_across_many_ticks():
    """Simulate a metric that alternates between "wants up" and "wants
    down" every tick, one second apart, well inside a 60s cooldown. The
    replica count should barely move, not flap on every tick."""
    config = make_config(cooldown_seconds=60.0, scale_up_step=1, scale_down_step=1)
    state = ScalingState(current_replicas=3, last_scaled_at=0.0)

    actions_taken = 0
    for t in range(1, 200):
        metrics = (
            Metrics(queue_depth=50, gpu_utilization=0.95)
            if t % 2 == 0
            else Metrics(queue_depth=0, gpu_utilization=0.0)
        )
        decision = decide(metrics, state, config, now=float(t))
        if decision.action is not ScaleAction.HOLD:
            actions_taken += 1
        state = apply_decision(decision, state, now=float(t))

    # 200 seconds of ticking against a 60s cooldown should allow only a
    # handful of real actions, not ~100 (which is what you'd see with no
    # cooldown at all, given it alternates every tick)
    assert actions_taken <= 4


def test_invalid_config_rejected():
    with pytest.raises(ValueError):
        ScalingConfig(min_replicas=5, max_replicas=2)
    with pytest.raises(ValueError):
        ScalingConfig(scale_down_utilization=0.9, scale_up_utilization=0.5)
