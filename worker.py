from redis import Redis
from rq import Worker

from config import Config


if __name__ == "__main__":
    redis_conn = Redis.from_url(Config.REDIS_URL)
    worker = Worker([Config.QUEUE_NAME], connection=redis_conn)
    worker.work()
