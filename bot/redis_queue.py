import requests

class Queue:
    def __init__(self, url, token):
        self.url = url.rstrip("/")
        self.headers = {"Authorization": f"Bearer {token}"}

    def _cmd(self, *args):
        r = requests.post(self.url, headers=self.headers, json={"command": list(args)}, timeout=10)
        return r.json()

    def push(self, key, value):
        return self._cmd("RPUSH", key, value)

    def pop(self, key):
        return self._cmd("LPOP", key)

    def set(self, key, value, ex=3600):
        return self._cmd("SET", key, value, "EX", ex)

    def get(self, key):
        return self._cmd("GET", key)

import json
import uuid
import os
import redis

_redis = None

def _get_client():
    global _redis
    if _redis is None:
        url = os.getenv("UPSTASH_REDIS_URL")
        token = os.getenv("UPSTASH_REDIS_TOKEN")
        if not url:
            raise RuntimeError("UPSTASH_REDIS_URL missing")
        _redis = redis.from_url(url, password=token or None, decode_responses=True)
    return _redis

def enqueue_job(*, chat_id: int, message_id: int, url: str, format_selector: str, kind: str) -> str:
    job_id = uuid.uuid4().hex[:12]
    payload = {
        "job_id": job_id,
        "chat_id": chat_id,
        "message_id": message_id,
        "url": url,
        "format_selector": format_selector,
        "kind": kind,
    }
    r = _get_client()
    r.lpush("saddiest:jobs", json.dumps(payload))
    r.set(f"saddiest:job:{job_id}", json.dumps({"status": "queued", **payload}), ex=86400)
    return job_id
