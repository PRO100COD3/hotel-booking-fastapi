import json
import logging

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.config import REDIS_URL

redis = Redis.from_url(
    REDIS_URL, decode_responses=True, socket_connect_timeout=1, socket_timeout=1
)
logger = logging.getLogger(__name__)


async def cached_ids(key):
    try:
        value = await redis.get(key)
        return json.loads(value) if value else None
    except RedisError:
        logger.warning("Кеш рекомендаций недоступен")
        return None


async def store_ids(key, ids):
    try:
        await redis.set(key, json.dumps(ids), ex=60)
    except RedisError:
        logger.warning("Не удалось сохранить рейтинг в Redis")


async def publish_status(booking_id, status):
    # Событие отправляется после commit. Источник статуса — PostgreSQL.
    try:
        await redis.publish(
            "booking.status", json.dumps({"booking_id": booking_id, "status": status})
        )
    except RedisError:
        logger.warning("Не удалось опубликовать статус брони %s", booking_id)
