# 03 - autoscaling logic

`autoscaler.py` is `decide()`: given current `Metrics` (queue depth, GPU
utilization), the current `ScalingState` (replica count, when we last
scaled), and a `ScalingConfig` (thresholds, min/max, cooldown), it returns
one of UP / DOWN / HOLD plus a target replica count and a human-readable
reason. `apply_decision()` folds that back into a new state. Everything
takes `now` as an explicit argument instead of calling `time.monotonic()`
internally by default, specifically so tests can fast-forward time without
sleeping.

Scale-up triggers if GPU utilization is at or above `scale_up_utilization`
*or* the average queue depth per replica is over `target_queue_depth` -
either signal alone is enough, since a queue building up is often the
earlier warning sign, utilization can look fine for a few seconds while
requests are already piling up behind it. Scale-down requires both
utilization and queue depth to be comfortably low, so we don't yank
capacity away just because one metric had a good tick.

The cooldown is the part actually worth testing carefully: without it, a
metric hovering right at the threshold causes the replica count to
oscillate every tick (flap), which for GPU instances is expensive and slow
- pods take a while to come up, especially anything pulling a large image
or provisioning a new node. `cooldown_seconds` blocks a new UP/DOWN action
until that many seconds have passed since the *last* action, not the last
tick, and HOLD ticks don't reset that clock (see the comment on
`apply_decision` - this tripped me up once during testing, a HOLD that kept
extending the cooldown effectively meant it could never fire).

## mapping to Kubernetes

This isn't a Kubernetes controller, but the shape of `decide()` matches
what you'd wire up with a KEDA `ScaledObject` and a custom metrics
provider, or a Horizontal Pod Autoscaler pointed at custom/external
metrics:

- `Metrics.queue_depth` / `Metrics.gpu_utilization` would come from
  whatever you're exporting to Prometheus (see stage 6's `/metrics`) -
  KEDA's `prometheus` trigger can query these directly, or you expose them
  as a Kubernetes `external.metrics.k8s.io` metric via the Prometheus
  adapter and point a stock HPA at them.
- `target_queue_depth` corresponds to a KEDA trigger `threshold`, or the
  `targetValue` on an HPA `MetricSpec`.
- `scale_up_step` / `scale_down_step` and the cooldown map onto the HPA's
  `behavior.scaleUp.policies` / `scaleDown.policies` and
  `stabilizationWindowSeconds` - Kubernetes actually has its own cooldown
  concept, in a real deployment you'd only need one, not both this and the
  HPA's stabilization window. I implemented the logic here anyway because
  it's the interesting part to write and test, not because you'd literally
  deploy this exact class next to an HPA.
- `min_replicas` / `max_replicas` are `minReplicas` / `maxReplicas` on the
  HPA or ScaledObject spec, and would also cap a cluster-autoscaler /
  Karpenter node group provisioning the underlying GPU instances (see
  stage 4).
