from contextlib import contextmanager
from typing import Iterator

import redis

from app.config import get_settings

_settings = get_settings()
_redis: redis.Redis | None = None


def get_redis() -> redis.Redis:
    global _redis
    if _redis is None:
        _redis = redis.from_url(_settings.redis_url, decode_responses=True)
    return _redis


@contextmanager
def booking_lock(resource_id: int, slot_id: int, ttl_seconds: int) -> Iterator[None]:
    """Distributed lock for (resource, slot) to serialize concurrent booking attempts."""
    r = get_redis()
    key = f"lock:booking:{resource_id}:{slot_id}"
    lock = r.lock(
        key,
        timeout=ttl_seconds,
        blocking=True,
        blocking_timeout=ttl_seconds,
    )
    with lock:
        yield


def availability_cache_key(resource_id: int) -> str:
    return f"availability:resource:{resource_id}"


def invalidate_availability_cache(resource_id: int) -> None:
    r = get_redis()
    r.delete(availability_cache_key(resource_id))
