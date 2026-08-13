# gpu-serving-infra

Infra-engineering side of serving ML models, not the modeling side. This
covers the pieces I've actually had to build or debug when a model needs to
go from "works in a notebook" to "serves production traffic reliably and
doesn't burn money doing it": a serving layer, request batching, autoscaling
policy, the IaC for the GPU capacity itself, routing across model versions,
and enough observability to know what any of it is costing.

There's no real GPU or cloud account behind this repo. I simulate the
metrics an autoscaler would react to, and the "model" is a small
deterministic numpy computation instead of a loaded checkpoint - the point
was to get the *decision logic* right and genuinely unit-tested, not to
stand up real infrastructure for a portfolio project. Everywhere that
matters I've tried to be explicit in the stage READMEs about what a real
deployment would bolt on that isn't here.

## Stages

- **01_model_server** — FastAPI wrapping a stand-in model, with
  health/ready/predict endpoints.
- **02_dynamic_batching** — an async layer that batches concurrent requests
  within a time window before running them through the model together. This
  is the actual GPU-utilization lever in most serving stacks (Triton,
  TorchServe, vLLM all have some version of this); worth understanding on
  its own before reaching for a framework that hides it.
- **03_autoscaling** — pure scale-up/scale-down decision functions driven by
  simulated queue depth and utilization, with a cooldown so it doesn't
  flap. Maps onto Kubernetes HPA / KEDA custom metrics in a real cluster.
- **04_infra_terraform** — a Terraform module provisioning a GPU-backed EKS
  managed node group. Reference IaC, not applied against a real account -
  `terraform` isn't installed on the machine I wrote this on, so I'm not
  claiming a `terraform validate` run that didn't happen. I read through it
  by hand instead.
- **05_multi_model_gateway** — routes requests across backend versions of a
  model with weighted canary splits and shadow traffic, config-driven.
- **06_cost_observability** — turns instance pricing + replica count +
  throughput into a $/1k-requests and monthly estimate, plus a real
  `/metrics` endpoint (prometheus_client) on the model server.

Each stage folder has its own README with more detail and the specific
tradeoffs I hit building it - that's where the actually interesting stuff
is, this file is just the map.

## Running it

```
python -m venv .venv
.venv\Scripts\activate      # or source .venv/Scripts/activate on git-bash
pip install -r requirements.txt
pytest -q
```

40 tests, all passing as of this commit.

## Tradeoffs I made on purpose

- Simulated GPU/queue metrics instead of requiring real hardware. This
  repo is about the serving/routing/scaling *logic*, and that logic is
  identical whether the numbers come from a real DCGM exporter or a test
  fixture - so I optimized for the logic being genuinely correct and
  tested, not for the metrics being real.
- Hand-rolled the batching layer instead of pulling in Ray Serve or
  NVIDIA Triton. Those are the right call at real scale - they handle
  multi-model, multi-GPU placement, and dynamic batching with a lot more
  sophistication than 100 lines of asyncio. I wanted to understand the
  mechanism first.

## Known limitations

- No sticky session routing in the multi-model gateway - the same caller
  can land on different backend versions across requests.
- The autoscaler has no defense against a metrics source that's lying to
  it (e.g. a broken exporter reporting 0% utilization forever) - it trusts
  its inputs completely.
- Cost figures in `06_cost_observability/cost.py` are a pricing snapshot,
  not live billing data - don't use them for anything beyond rough
  order-of-magnitude estimates.
