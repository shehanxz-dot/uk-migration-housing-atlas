"""Thread-safe in-memory TTL cache for read-heavy analytics endpoints."""

from __future__ import annotations

import threading
from typing import Any, Callable, TypeVar

from cachetools import TTLCache

from app.config import get_settings

T = TypeVar("T")


class ApiTTLCache:
    """Simple thread-safe TTL cache with explicit clear support."""

    def __init__(self, maxsize: int = 256, ttl: int | None = None) -> None:
        resolved_ttl = ttl if ttl is not None else get_settings().cache_ttl_seconds
        self._cache: TTLCache[str, Any] = TTLCache(maxsize=maxsize, ttl=resolved_ttl)
        self._lock = threading.RLock()

    def get(self, key: str) -> Any | None:
        with self._lock:
            return self._cache.get(key)

    def set(self, key: str, value: Any) -> None:
        with self._lock:
            self._cache[key] = value

    def get_or_compute(self, key: str, fn: Callable[[], T]) -> T:
        with self._lock:
            if key in self._cache:
                return self._cache[key]
        value = fn()
        with self._lock:
            self._cache[key] = value
        return value

    def clear(self) -> None:
        with self._lock:
            self._cache.clear()


api_cache = ApiTTLCache(maxsize=256)
