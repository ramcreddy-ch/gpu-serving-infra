import asyncio
import time

from batcher import AsyncBatcher


def test_concurrent_requests_group_into_one_batch_call():
    calls = []

    def process_fn(payloads):
        calls.append(list(payloads))
        return [p * 2 for p in payloads]

    async def scenario():
        batcher = AsyncBatcher(process_fn, max_batch_size=4, max_wait_seconds=0.5)
        return await asyncio.gather(*(batcher.submit(i) for i in range(4)))

    results = asyncio.run(scenario())
    assert results == [0, 2, 4, 6]
    assert len(calls) == 1
    assert sorted(calls[0]) == [0, 1, 2, 3]


def test_results_route_back_to_the_correct_caller():
    def process_fn(payloads):
        # transform depends on the value, not position, so a bug that
        # shuffles results before handing them back would get caught here
        return [p**2 + 1 for p in payloads]

    async def scenario():
        batcher = AsyncBatcher(process_fn, max_batch_size=5, max_wait_seconds=0.5)
        inputs = [3, 1, 4, 1, 5]
        results = await asyncio.gather(*(batcher.submit(x) for x in inputs))
        return inputs, results

    inputs, results = asyncio.run(scenario())
    for x, r in zip(inputs, results):
        assert r == x**2 + 1


def test_batch_flushes_on_timeout_when_never_full():
    def process_fn(payloads):
        return list(payloads)

    async def scenario():
        batcher = AsyncBatcher(process_fn, max_batch_size=10, max_wait_seconds=0.05)
        start = time.monotonic()
        result = await batcher.submit("lonely")
        elapsed = time.monotonic() - start
        return result, elapsed, batcher.batches_run

    result, elapsed, batches_run = asyncio.run(scenario())
    assert result == "lonely"
    assert batches_run == 1
    assert 0.02 < elapsed < 1.0


def test_batch_flushes_early_once_max_size_reached():
    def process_fn(payloads):
        return list(payloads)

    async def scenario():
        # wait window is long on purpose - if size-triggered flush wasn't
        # working this would take ~5s instead of finishing almost instantly
        batcher = AsyncBatcher(process_fn, max_batch_size=3, max_wait_seconds=5.0)
        start = time.monotonic()
        results = await asyncio.gather(*(batcher.submit(i) for i in range(3)))
        elapsed = time.monotonic() - start
        return results, elapsed

    results, elapsed = asyncio.run(scenario())
    assert results == [0, 1, 2]
    assert elapsed < 1.0


def test_multiple_batches_dont_leak_across_windows():
    calls = []

    def process_fn(payloads):
        calls.append(list(payloads))
        return list(payloads)

    async def scenario():
        batcher = AsyncBatcher(process_fn, max_batch_size=2, max_wait_seconds=0.05)
        first = await asyncio.gather(*(batcher.submit(i) for i in [1, 2]))
        # give a stale timer a chance to misfire if the cancel-on-flush
        # logic is broken
        await asyncio.sleep(0.1)
        second = await batcher.submit(99)
        return first, second

    first, second = asyncio.run(scenario())
    assert first == [1, 2]
    assert second == 99
    assert calls == [[1, 2], [99]]


def test_exception_in_process_fn_propagates_to_every_waiter():
    def process_fn(payloads):
        raise RuntimeError("model blew up")

    async def scenario():
        batcher = AsyncBatcher(process_fn, max_batch_size=3, max_wait_seconds=0.5)
        tasks = [batcher.submit(i) for i in range(3)]
        return await asyncio.gather(*tasks, return_exceptions=True)

    results = asyncio.run(scenario())
    assert len(results) == 3
    assert all(isinstance(r, RuntimeError) for r in results)


def test_mismatched_result_length_is_reported_as_an_error():
    def process_fn(payloads):
        return [0]  # wrong length on purpose

    async def scenario():
        batcher = AsyncBatcher(process_fn, max_batch_size=3, max_wait_seconds=0.5)
        tasks = [batcher.submit(i) for i in range(3)]
        return await asyncio.gather(*tasks, return_exceptions=True)

    results = asyncio.run(scenario())
    assert all(isinstance(r, ValueError) for r in results)
