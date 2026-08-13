# 05 - multi-model gateway

Config-driven routing in front of multiple backend versions of the same
model. Two things it actually does:

- **canary / weighted routing** — split traffic between versions by
  percentage so a new model version earns its way onto full traffic instead
  of getting flipped on all at once
- **shadow traffic** — mirror requests to a candidate backend without using
  its response for anything user-facing, so you can compare it against
  production offline with zero blast radius if it's broken

Routing config lives in a plain dict (`config.py` loads it from JSON) rather
than being hardcoded, so promoting a canary to 100% or rolling it back is a
config change, not a code change.

The weighted split is decided per-request with `random.random()`, which
means any single request's outcome is noisy but the *aggregate* split
converges to what you configured - that's also how the tests verify it
(statistically, over thousands of dispatches, not on one call).

What's missing: no sticky routing (same user could hit different versions
on different requests), and no automatic promotion/rollback based on
canary error rates - that decision is still a human's job here.
