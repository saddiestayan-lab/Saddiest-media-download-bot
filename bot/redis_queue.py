from __future__ import annotations

import json
import os
import uuid
import logging
import redis
from urllib.parse import urlparse

logger = logging.getLogger(__name__)
_redis = None


def _normalize_url(url: str) -> str:
    url = (url or "").strip()
    if not url:
        return url
    if url.startswith(("redis://", "rediss://", "unix://")):
        return url
    if url.startswith(("http://", "https://")):
        host = urlparse(url).netloc or url.replace("https://", "").replace("http://", "").strip("/")
        token = os.getenv("UPSTASH_REDIS_TOKEN") or ""
        if token:
            return f"rediss://default:{token}@{host}:6379"
        return f"rediss://{host}:6379"
    return f"rediss://{url}"


def _get_client() -> redis.Redis:
    global _redis
    if _redis is None:
        raw_url = os.getenv("UPSTASH_REDIS_URL") or ""
        token = os.getenv("UPSTASH_REDIS_TOKEN") or ""
        url = _normalize_url(raw_url)
        if not url:
            raise RuntimeError("UPSTASH_REDIS_URL missing")
        kwargs = {"decode_responses": True, "socket_connect_timeout": 5, "socket_timeout": 5}
        if token and "@" not in url:
            kwargs["password"] = token
        _redis = redis.from_url(url, **kwargs)
    return _redis


def enqueue_job(*, chat_id: int, message_id: int, url: str,
                format_selector: str, kind: str) -> str:
    job_id = uuid.uuid4().hex[:12]
    payload = {
        "job_id": job_id,
        "chat_id": chat_id,
        "message_id": message_id,
        "url": url,
        "format_selector": format_selector,
        "kind": kind,
    }
    try:
        r = _get_client()
        r.lpush("saddiest:jobs", json.dumps(payload))
        r.set(f"saddiest:job:{job_id}", json.dumps({"status": "queued", **payload}), ex=86400)
    except Exception as e:
        logger.warning("queue unavailable, running without redis: %s", e)
    return job_id
