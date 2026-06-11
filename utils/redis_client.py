import logging

from redis import Redis, RedisError

from config import Config

logger = logging.getLogger(__name__)

_redis_client: Redis | None = None


def get_redis_client() -> Redis:
    global _redis_client
    if _redis_client is None:
        _redis_client = Redis.from_url(Config.REDIS_URL)
        try:
            _redis_client.ping()
        except RedisError as exc:
            logger.warning("Redis ping failed: %s", exc)
    return _redis_client
