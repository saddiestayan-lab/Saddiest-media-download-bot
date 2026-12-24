from __future__ import annotations
import os, json, uuid, logging
import httpx
import redis

logger = logging.getLogger(__name__)
_redis = None
_rest_url = ""
_rest_token = ""


def _is_rest(url: str) -> bool:
    return url.startswith("http://") or url.startswith("https://")


def _cfg():
    global _rest_url, _rest_token
    raw = (os.getenv("UPSTASH_REDIS_URL") or "").strip().rstrip("/")
    tok = (os.getenv("UPSTASH_REDIS_TOKEN") or "").strip()
    if _is_rest(raw):
        _rest_url = raw
        _rest_token = tok
    return raw, tok


def _normalize_redis_url(url: str) -> str:
    if url.startswith(("redis://", "rediss://", "unix://")):
        return url
    return f"rediss://{url}:6379"


def _get_client():
    global _redis
    if _redis is None:
        raw, tok = _cfg()
        if not raw:
            raise RuntimeError("UPSTASH_REDIS_URL missing")
        if _is_rest(raw):
            return None
        kwargs = {"decode_responses": True, "socket_connect_timeout": 5, "socket_timeout": 5}
        if tok and "@" not in raw:
            kwargs["password"] = tok
        _redis = redis.from_url(_normalize_redis_url(raw), **kwargs)
    return _redis


def _rest_cmd(*parts: str):
    raw, tok = _cfg()
    if not raw or not _is_rest(raw):
        return None
    try:
        url = f"{raw}/{'/'.join(parts)}"
        r = httpx.post(url, headers={"Authorization": f"Bearer {tok}"}, timeout=10)
        if r.status_code == 200:
            return r.json().get("result")
    except Exception as e:
        logger.debug("rest_cmd fail: %s", e)
    return None


def enqueue_job(*, chat_id: int, message_id: int, url: str, format_selector: str, kind: str, user_id: int = 0) -> str:
    job_id = uuid.uuid4().hex[:12]
    payload = {
        "job_id": job_id, "chat_id": chat_id, "message_id": message_id,
        "user_id": user_id, "url": url, "format_selector": format_selector,
        "kind": kind, "status": "queued",
    }
    raw, _ = _cfg()
    if raw and not _is_rest(raw):
        try:
            r = _get_client()
            r.lpush("saddiest:jobs", json.dumps(payload))
            r.set(f"saddiest:job:{job_id}", json.dumps(payload), ex=86400)
        except Exception as e:
            logger.debug("enqueue redis fail: %s", e)
    else:
        _rest_cmd("lpush", "saddiest:jobs", json.dumps(payload))
        _rest_cmd("set", f"saddiest:job:{job_id}", json.dumps(payload))
    return job_id


def pop_job():
    raw, _ = _cfg()
    if raw and not _is_rest(raw):
        try:
            v = _get_client().rpop("saddiest:jobs")
            return json.loads(v) if v else None
        except Exception:
            return None
    v = _rest_cmd("rpop", "saddiest:jobs")
    if not v:
        return None
    try:
        return json.loads(v)
    except Exception:
        return None


def set_job_status(job_id: str, status: str, error: str = ""):
    payload = json.dumps({"job_id": job_id, "status": status, "error": error[:200]})
    raw, _ = _cfg()
    if raw and not _is_rest(raw):
        try:
            _get_client().set(f"saddiest:job:{job_id}", payload, ex=86400)
            return
        except Exception:
            pass
    _rest_cmd("set", f"saddiest:job:{job_id}", payload)


def request_cancel(job_id: str):
    raw, _ = _cfg()
    if raw and not _is_rest(raw):
        try:
            _get_client().set(f"saddiest:cancel:{job_id}", "1", ex=3600)
            return
        except Exception:
            pass
    _rest_cmd("set", f"saddiest:cancel:{job_id}", "1")


def is_cancelled(job_id: str) -> bool:
    raw, _ = _cfg()
    if raw and not _is_rest(raw):
        try:
            return bool(_get_client().get(f"saddiest:cancel:{job_id}"))
        except Exception:
            return False
    return bool(_rest_cmd("get", f"saddiest:cancel:{job_id}"))


def list_queue(max_items: int = 10) -> list[dict]:
    raw, _ = _cfg()
    out = []
    if raw and not _is_rest(raw):
        try:
            items = _get_client().lrange("saddiest:jobs", 0, max_items - 1) or []
            for it in items:
                try:
                    out.append(json.loads(it))
                except Exception:
                    pass
            return out
        except Exception:
            return []
    res = _rest_cmd("lrange", "saddiest:jobs", "0", str(max_items - 1))
    if isinstance(res, list):
        for it in res:
            try:
                out.append(json.loads(it))
            except Exception:
                pass
    return out
