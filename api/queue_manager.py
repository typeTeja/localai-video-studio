import asyncio
import json
import time
from typing import Optional

import redis

from . import db
from .config import REDIS_URL

QUEUE_KEY = "vs:queue:v5"
PROGRESS_PREFIX = "vs:progress:"

_sync_redis = redis.from_url(REDIS_URL, decode_responses=True) if REDIS_URL else None
_mem_queue: asyncio.Queue = asyncio.Queue()


def redis_ping() -> bool:
    if not _sync_redis:
        return False
    try:
        return bool(_sync_redis.ping())
    except Exception:
        return False


def queue_length() -> int:
    if _sync_redis:
        try:
            return int(_sync_redis.llen(QUEUE_KEY))
        except Exception:
            pass
    return _mem_queue.qsize()


async def enqueue_task(task: dict):
    raw = json.dumps(task)
    if _sync_redis:
        try:
            await asyncio.to_thread(_sync_redis.lpush, QUEUE_KEY, raw)
            return
        except Exception:
            pass
    await _mem_queue.put(task)


async def dequeue_task(timeout: int = 3) -> Optional[dict]:
    if _sync_redis:
        try:
            item = await asyncio.to_thread(_sync_redis.brpop, QUEUE_KEY, timeout)
            if item:
                _, raw = item
                return json.loads(raw)
            return None
        except Exception:
            pass
    try:
        return await asyncio.wait_for(_mem_queue.get(), timeout=float(timeout))
    except asyncio.TimeoutError:
        return None


def set_progress(job_id: str, progress: int, stage: str, status: Optional[str] = None):
    pct = max(0, min(100, int(progress)))
    fields: dict = {"progress": pct, "stage": stage}
    if status:
        fields["status"] = status
    try:
        db.update_job(job_id, **fields)
    except Exception:
        pass
    if _sync_redis:
        try:
            _sync_redis.setex(
                f"{PROGRESS_PREFIX}{job_id}",
                3600 * 6,
                json.dumps({"progress": pct, "stage": stage, "status": status, "ts": time.time()}),
            )
        except Exception:
            pass
