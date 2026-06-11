import logging
from typing import Any

from redis import Redis, RedisError
from rq import Queue

from config import Config

logger = logging.getLogger(__name__)

_redis_connection: Redis | None = None


def _get_redis_connection() -> Redis:
    global _redis_connection
    if _redis_connection is None:
        _redis_connection = Redis.from_url(Config.REDIS_URL)
    return _redis_connection


def _get_queue() -> Queue:
    return Queue(name=Config.QUEUE_NAME, connection=_get_redis_connection())


def enqueue_connection_save(
    user_data: dict[str, Any],
    context: dict[str, str],
    client_mac: str,
    authorization_response: dict[str, Any] | None,
) -> bool:
    if not Config.QUEUE_ENABLED:
        return False

    try:
        queue = _get_queue()
        queue.enqueue(
            "workers.portal_worker.save_connection_job",
            user_data,
            context,
            client_mac,
            authorization_response or {},
        )
        return True
    except RedisError as exc:
        logger.warning("Redis queue unavailable: %s", exc)
        return False
    except Exception:
        logger.exception("Failed to enqueue connection save job")
        return False
