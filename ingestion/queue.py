import os

from redis import Redis
from rq import Queue

from db.database import REDIS_URL


redis_connection = Redis.from_url(REDIS_URL)
ingestion_queue = Queue(
    "ingestion",
    connection=redis_connection,
    default_timeout=int(os.getenv("INGESTION_JOB_TIMEOUT", "1800"))
)
