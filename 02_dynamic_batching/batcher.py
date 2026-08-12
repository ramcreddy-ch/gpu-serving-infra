# Dynamic batching layer.
#
# GPUs are much more efficient running one batch of N requests through the
# model than N separate forward passes - most of the cost is launching the
# kernel and moving data onto the device, not the actual compute for a
# single small input. But callers don't show up in neat batches, they
# trickle in one at a time. This class sits between "a request arrived" and
# "run the model" and groups requests that land close together in time, up
# to a max batch size, or after a max wait so a lone request doesn't sit
# around forever waiting for company.
#
# This is a hand-rolled version of what Triton Inference Server's dynamic
# batcher or Ray Serve's @serve.batch do under the hood. I wrote my own here
# instead of pulling one of those in because I wanted to actually understand
# and be able to explain the queuing/timeout tradeoffs rather than treat it
# as a black box, and because Triton in particular means a whole
# model-repository + config.pbtxt setup that's overkill for a repo this
# size. If this were going into a real production stack I'd migrate to Ray
# Serve or Triton rather than keep hand-maintaining this - they cover a lot
# of edge cases I haven't touched here (adaptive batch sizing, backpressure
# when the queue itself gets too deep, multi-GPU sharding of a single batch).

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any, Callable, List, Optional


@dataclass
class _PendingRequest:
    payload: Any
    future: "asyncio.Future"
    arrived_at: float = field(default_factory=time.monotonic)


class AsyncBatcher:
    """
    Collects calls to `submit()` and runs them through `process_fn` in
    batches. `process_fn` takes a list of payloads and must return a list of
    results in the same order.

    A batch flushes when either:
      - `max_batch_size` requests are queued, or
      - `max_wait_seconds` have passed since the first request in the
        current batch arrived

    whichever happens first.
    """

    def __init__(
        self,
        process_fn: Callable[[List[Any]], List[Any]],
        max_batch_size: int = 8,
        max_wait_seconds: float = 0.01,
    ):
        if max_batch_size < 1:
            raise ValueError("max_batch_size must be >= 1")
        if max_wait_seconds <= 0:
            raise ValueError("max_wait_seconds must be > 0")

        self.process_fn = process_fn
        self.max_batch_size = max_batch_size
        self.max_wait_seconds = max_wait_seconds

        self._queue: List[_PendingRequest] = []
        self._lock = asyncio.Lock()
        self._flush_handle: Optional[asyncio.TimerHandle] = None
        self._batches_run = 0

    async def submit(self, payload: Any) -> Any:
        """Queue a payload and wait for its result. Safe to call from many
        concurrent coroutines at once - that's the whole point of this."""
        loop = asyncio.get_running_loop()
        fut: asyncio.Future = loop.create_future()
        req = _PendingRequest(payload=payload, future=fut)

        async with self._lock:
            self._queue.append(req)
            if len(self._queue) >= self.max_batch_size:
                await self._flush_locked()
            elif len(self._queue) == 1:
                # first request of a fresh batch - arm the wait timer. We
                # keep the handle so a size-triggered flush can cancel it;
                # otherwise a stale timer could fire later and flush
                # whatever batch happens to be queued at that point, even
                # though that batch has its own, separate timer already.
                self._flush_handle = loop.call_later(
                    self.max_wait_seconds, self._on_timeout
                )

        return await fut

    def _on_timeout(self):
        # call_later callbacks can't be coroutines, so hand off to a task
        asyncio.ensure_future(self._timeout_flush())

    async def _timeout_flush(self):
        async with self._lock:
            if self._queue:
                await self._flush_locked()

    async def _flush_locked(self):
        """Caller must hold self._lock."""
        if self._flush_handle is not None:
            self._flush_handle.cancel()
            self._flush_handle = None

        batch = self._queue
        self._queue = []
        if not batch:
            return

        self._batches_run += 1
        payloads = [r.payload for r in batch]

        try:
            results = self.process_fn(payloads)
            results = list(results)
            if len(results) != len(payloads):
                raise ValueError(
                    f"process_fn returned {len(results)} results for "
                    f"{len(payloads)} inputs - can't route these back safely"
                )
        except Exception as exc:
            # everyone in this batch fails together - there's no way to know
            # whose input caused it, and partial-batch retries are out of
            # scope here
            for r in batch:
                if not r.future.done():
                    r.future.set_exception(exc)
            return

        for r, result in zip(batch, results):
            if not r.future.done():
                r.future.set_result(result)

    @property
    def batches_run(self) -> int:
        return self._batches_run

    @property
    def queue_depth(self) -> int:
        return len(self._queue)
