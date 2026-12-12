"""Redis mijozi va oddiy rate limit."""

import logging

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.config import get_settings
from app.core.errors import AppError

logger = logging.getLogger(__name__)


def _create_client() -> Redis:
    url = get_settings().redis_url
    if url.startswith("memory://"):  # testlar uchun: jarayon ichidagi soxta Redis
        from fakeredis import FakeAsyncRedis

        return FakeAsyncRedis(decode_responses=True)
    return Redis.from_url(url, decode_responses=True)


redis = _create_client()


async def rate_limit(key: str, limit: int, window: int) -> None:
    """`window` soniya ichida `limit` dan ortiq urinish bo'lsa 429. Redis ishlamasa cheklamaydi."""
    name = f"rl:{key}"
    try:
        async with redis.pipeline(transaction=True) as pipe:
            pipe.incr(name)
            pipe.expire(name, window, nx=True)
            count, _ = await pipe.execute()
        if count <= limit:
            return
        retry_after = max(await redis.ttl(name), 1)
    except RedisError:
        logger.warning("Redis ishlamayapti, rate limit tekshirilmadi")
        return
    raise AppError(
        429,
        "rate_limited",
        "Juda ko'p urinish. Birozdan keyin qayta urinib ko'ring",
        {"Retry-After": str(retry_after)},
    )
