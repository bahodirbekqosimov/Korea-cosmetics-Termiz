"""Qidiruv tarixi (Redis): mijozning oxirgi so'rovlari va admin uchun kunlik statistika
(eng ko'p qidirilgan va hech narsa topilmagan so'rovlar). Redis ishlamasa jim o'tadi."""

import logging
from datetime import date, timedelta

from redis.exceptions import RedisError

from app.core.redis import redis
from app.core.text import search_key
from app.core.timeutil import tashkent_date
from app.schemas.products import ProductFilter
from app.schemas.reports import SearchQuery, SearchReport, SearchStat

logger = logging.getLogger(__name__)
RECENT_LIMIT = 10
RECENT_TTL = 90 * 86400
STATS_DAYS = 30


def _recent_key(user_id: int) -> str:
    return f"search:recent:{user_id}"


def _stats_key(kind: str, day: date) -> str:
    return f"search:{kind}:{day.isoformat()}"


async def record(user_id: int | None, f: ProductFilter, found: int) -> None:
    """Mijoz qidiruvining birinchi sahifasi yoziladi (keyingi sahifalar — o'sha qidiruv)."""
    if user_id is None or not f.q or f.offset:
        return
    text, key = " ".join(f.q.split()), search_key(f.q)
    if len(key) < 2:
        return
    recent, day = _recent_key(user_id), tashkent_date()
    try:
        async with redis.pipeline(transaction=False) as pipe:
            pipe.lrem(recent, 0, text)
            pipe.lpush(recent, text)
            pipe.ltrim(recent, 0, RECENT_LIMIT - 1)
            pipe.expire(recent, RECENT_TTL)
            for kind in ("all", "empty") if found == 0 else ("all",):
                pipe.zincrby(_stats_key(kind, day), 1, key)
                pipe.expire(_stats_key(kind, day), (STATS_DAYS + 1) * 86400)
            await pipe.execute()
    except RedisError:
        logger.warning("Redis ishlamayapti, qidiruv yozilmadi")


async def recent(user_id: int) -> list[str]:
    try:
        return await redis.lrange(_recent_key(user_id), 0, RECENT_LIMIT - 1)
    except RedisError:
        return []


async def clear(user_id: int) -> None:
    try:
        await redis.delete(_recent_key(user_id))
    except RedisError:
        logger.warning("Redis ishlamayapti, qidiruv tarixi o'chirilmadi")


async def _top(kind: str, query: SearchQuery) -> list[SearchStat]:
    today = tashkent_date()
    keys = [_stats_key(kind, today - timedelta(days=n)) for n in range(query.days)]
    temp = f"search:tmp:{kind}"
    async with redis.pipeline(transaction=True) as pipe:  # MULTI: vaqtinchalik kalit to'qnashmaydi
        pipe.zunionstore(temp, keys)
        pipe.zrange(temp, 0, query.limit - 1, desc=True, withscores=True)
        pipe.delete(temp)
        _, rows, _ = await pipe.execute()
    return [SearchStat(query=text, count=int(score)) for text, score in rows]


async def report(query: SearchQuery) -> SearchReport:
    try:
        return SearchReport(top=await _top("all", query), not_found=await _top("empty", query))
    except RedisError:
        logger.warning("Redis ishlamayapti, qidiruv statistikasi bo'sh")
        return SearchReport(top=[], not_found=[])
