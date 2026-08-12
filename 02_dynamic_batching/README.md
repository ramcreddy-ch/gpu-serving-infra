# 02 - dynamic batching

`batcher.py` has the actual logic: `AsyncBatcher` queues up calls to
`submit()` and runs them through a `process_fn` together once either
`max_batch_size` is reached or `max_wait_seconds` has passed since the
first request in the current window arrived. Whichever comes first.

`batched_server.py` wires this into the same FastAPI shape as stage 1, but
`/predict` now awaits `batcher.submit(...)` instead of calling the model
directly. If ten requests land within a 20ms window they go through the
model as one `(10, 16)` numpy array instead of ten separate `(1, 16)` calls.

The tricky part wasn't the happy path, it was making sure a stale timer
from a batch that already flushed early (because it hit max_batch_size)
doesn't turn around later and flush a *different*, unrelated batch before
that batch's own timeout. `_flush_locked` cancels the pending timer handle
before it does anything else, which is what closes that gap - see
`test_multiple_batches_dont_leak_across_windows` in the test suite, that
test existed specifically because I hit this bug locally before fixing it.

Tradeoff worth calling out: `max_wait_seconds` is a straight latency/GPU-
utilization dial. Set it too low and you barely batch anything, might as
well not have this layer. Set it too high and every request pays that wait
even under light load, which shows up directly as p50 latency. Real
deployments typically also cap it based on observed traffic (e.g. Triton's
`max_queue_delay_microseconds`), and some let queue depth influence the
wait dynamically instead of using a fixed timeout - that's not implemented
here.
