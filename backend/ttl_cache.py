"""Tiny per-process TTL cache for expensive, slowly changing reads (/brands, /stats)."""
import threading
import time
from typing import Callable

_lock = threading.Lock()
_store: dict = {}


def cached(key: str, ttl_seconds: float, compute: Callable):
    now = time.monotonic()
    hit = _store.get(key)
    if hit and now - hit[0] < ttl_seconds:
        return hit[1]
    value = compute()
    with _lock:
        _store[key] = (now, value)
    return value


def clear() -> None:
    with _lock:
        _store.clear()
