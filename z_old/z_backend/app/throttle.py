import time
from collections import defaultdict, deque

from .errors import AppError


class FailureThrottle:
    """In-memory sliding-window limiter for failed logins (single-process deployment)."""

    def __init__(self, max_failures: int, window_seconds: int):
        self.max = max_failures
        self.window = window_seconds
        self._events: dict[str, deque[float]] = defaultdict(deque)

    def _prune(self, key: str) -> deque[float]:
        q = self._events[key]
        cutoff = time.monotonic() - self.window
        while q and q[0] < cutoff:
            q.popleft()
        if not q:
            self._events.pop(key, None)
            return self._events[key]
        return q

    def check(self, key: str) -> None:
        q = self._prune(key)
        if len(q) >= self.max:
            retry = max(1, int(self.window - (time.monotonic() - q[0])))
            raise AppError(
                429, "too_many_attempts", "Too many failed attempts. Try again later.",
                headers={"Retry-After": str(retry)},
            )

    def fail(self, key: str) -> None:
        self._prune(key).append(time.monotonic())

    def reset(self, key: str) -> None:
        self._events.pop(key, None)
