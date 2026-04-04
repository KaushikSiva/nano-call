from __future__ import annotations

from uuid import UUID

import redis

from app.core.config import get_settings


_KEY_PREFIX = "call_next_turn_override"
_TTL_SECONDS = 3600


def _key(call_id: UUID) -> str:
    return f"{_KEY_PREFIX}:{call_id}"


def _client() -> redis.Redis:
    settings = get_settings()
    return redis.Redis.from_url(settings.redis_url, decode_responses=True)


def set_next_turn_override(call_id: UUID, text: str) -> None:
    _client().set(_key(call_id), text, ex=_TTL_SECONDS)


def get_next_turn_override(call_id: UUID) -> str | None:
    value = _client().get(_key(call_id))
    return value if isinstance(value, str) and value else None


def consume_next_turn_override(call_id: UUID) -> str | None:
    client = _client()
    key = _key(call_id)

    if hasattr(client, "getdel"):
        value = client.getdel(key)
        return value if isinstance(value, str) and value else None

    pipeline = client.pipeline(transaction=True)
    pipeline.get(key)
    pipeline.delete(key)
    value, _ = pipeline.execute()
    return value if isinstance(value, str) and value else None


def clear_next_turn_override(call_id: UUID) -> None:
    _client().delete(_key(call_id))
