"""Reliability hooks for the frozen gateway (Parts B and C).

Standard library only; keep the hook signatures unchanged.
"""
from __future__ import annotations

import random
import threading
import time

# --------------------------------------------------------------------------
# Tunables. The lab reads these; justify each value in REPORT.md.
# --------------------------------------------------------------------------
CONFIG = {
    "primary_model": "main-large",
    "fallback_model": "fallback-small",          # smaller model when the primary is unavailable
    "max_attempts": 3,               # total tries per model (1 = no retry)
    "request_timeout_s": 10.0,       # per provider call
    "max_inflight": 12,            # gateway concurrency cap (C)
    "tenant_rate_per_s": 10.0,     # token-bucket refill per tenant, requests/s (C)
    "tenant_burst": 12,            # token-bucket capacity per tenant (C)
    "breaker_failure_threshold": 5,  # consecutive failures that open the breaker (B)
    "breaker_reset_s": 2.0,          # how long the breaker stays open (B)
}


# --------------------------------------------------------------------------
# B1 · Retry with backoff
# --------------------------------------------------------------------------
def backoff_delay(attempt: int, retry_after_s: float | None, rng: random.Random) -> float:
    """Seconds to wait before retry number `attempt` (1 = first retry).

    Full jitter caps ordinary backoff at 200 ms. The provider's retry-after
    is a minimum wait, even when it exceeds the TTFT budget.
    """
    delay = rng.uniform(0.0, min(0.2, 0.05 * 2 ** (attempt - 1)))
    return max(delay, retry_after_s or 0.0)


def is_retryable(status: int) -> bool:
    """Retry transient overload, rate limits and upstream failures."""
    return status in (429, 502, 503, 504)


# --------------------------------------------------------------------------
# B2 · Circuit breaker (one instance per model)
# --------------------------------------------------------------------------
class CircuitBreaker:
    """One breaker per model, with a single recovery probe."""

    def __init__(self, failure_threshold: int, reset_s: float):
        self.failure_threshold = failure_threshold
        self.reset_s = reset_s
        self.state = "closed"
        self.failures = 0
        self.opened_at = 0.0
        self.probe_thread = None
        self.lock = threading.Lock()

    def allow(self) -> bool:
        with self.lock:
            if self.state == "closed":
                return True
            if self.state == "open" and now() - self.opened_at >= self.reset_s:
                self.state = "half-open"
                self.probe_thread = threading.get_ident()
                return True
            return False

    def record(self, success: bool) -> None:
        with self.lock:
            # Ignore calls already in flight when the breaker opened.
            if self.state == "open":
                return
            if self.state == "half-open" and self.probe_thread != threading.get_ident():
                return
            if success:
                self.failures = 0
                self.state = "closed"
                self.probe_thread = None
            else:
                self.failures += 1
                if self.state == "half-open" or self.failures >= self.failure_threshold:
                    self.state = "open"
                    self.opened_at = now()
                    self.probe_thread = None


# --------------------------------------------------------------------------
# C1 · Per-tenant token bucket
# --------------------------------------------------------------------------
class TokenBucket:
    """Thread-safe request budget for one tenant."""

    def __init__(self, rate_per_s: float, burst: int):
        self.rate_per_s = rate_per_s
        self.burst = burst
        self.tokens = float(burst)
        self.updated_at = now()
        self.lock = threading.Lock()

    def allow(self) -> bool:
        with self.lock:
            current = now()
            self.tokens = min(self.burst, self.tokens + (current - self.updated_at) * self.rate_per_s)
            self.updated_at = current
            if self.tokens < 1:
                return False
            self.tokens -= 1
            return True


# --------------------------------------------------------------------------
# C2 · Admission control / load shedding
# --------------------------------------------------------------------------
def should_shed(inflight: int, recent_p95_ttft_ms: float | None) -> bool:
    """Called before a request is admitted. Return True to answer 503 now
    (fast failure) instead of queueing a request that will miss the SLO anyway.
    `inflight` = requests currently inside the gateway; `recent_p95_ttft_ms` =
    p95 TTFT of the last ~50 completed requests (None until enough data).
    Limit queued work using the concurrency signal from the gateway."""
    return inflight >= CONFIG["max_inflight"]


def now() -> float:
    return time.monotonic()
