import time
from typing import Any


class TTLCache:
    def __init__(self, ttl: float, maxsize: int = 2000):
        self.ttl = ttl
        self.maxsize = maxsize
        self._d: dict[Any, tuple[float, Any]] = {}

    def get(self, key):
        item = self._d.get(key)
        if item is None:
            return None
        expires, value = item
        if expires < time.monotonic():
            self._d.pop(key, None)
            return None
        return value

    def set(self, key, value) -> None:
        if len(self._d) >= self.maxsize:
            self._d.pop(next(iter(self._d)), None)
        self._d[key] = (time.monotonic() + self.ttl, value)

    def clear(self) -> None:
        self._d.clear()
