import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TypeVar

T = TypeVar("T")


class TransientWebhookError(RuntimeError):
    """Simulated or real transient downstream error eligible for retry."""


@dataclass
class RetryOutcome[T]:
    result: T
    attempts: int
    retry_delays_ms: list[int] = field(default_factory=list)


def execute_with_backoff[T](
    operation: Callable[[int], T],
    *,
    max_attempts: int = 4,
    base_delay_ms: int = 25,
    sleep_fn: Callable[[float], None] | None = None,
) -> RetryOutcome[T]:
    """Run an operation with exponential backoff on TransientWebhookError."""
    sleeper = sleep_fn or time.sleep
    delays_ms: list[int] = []

    for attempt in range(1, max_attempts + 1):
        try:
            result = operation(attempt)
            return RetryOutcome(result=result, attempts=attempt, retry_delays_ms=delays_ms)
        except TransientWebhookError:
            if attempt >= max_attempts:
                raise
            delay_ms = base_delay_ms * (2 ** (attempt - 1))
            delays_ms.append(delay_ms)
            sleeper(delay_ms / 1000.0)

    raise RuntimeError("Unreachable retry state")
