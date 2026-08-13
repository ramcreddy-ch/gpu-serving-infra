# 06 - cost + observability

Two things, both aimed at "what is this deployment actually costing me and
is it healthy":

- `cost.py` — turns instance type + hourly rate + replica count + throughput
  into $/1k-requests and estimated monthly spend. The catalog prices are a
  snapshot from when I wrote this, not live data - see the top-level README
  for why this doesn't pull real billing numbers.
- `metrics_app.py` — the stage-1 model server again, this time with
  `prometheus_client` counters/histograms wired in and a real `/metrics`
  endpoint. Request count (split by ok/error) and request latency are the
  two signals I'd actually want paged on, so those are what's here.

In a real deployment `cost.py`'s numbers would get reconciled against actual
cloud billing exports (AWS Cost Explorer, GCP billing export, whatever),
and `/metrics` would get scraped by Prometheus and graphed in Grafana rather
than read by curl. Neither of those integrations is in scope for this repo.
