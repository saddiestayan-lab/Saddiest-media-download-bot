from __future__ import annotations
import os, json, time, logging, threading

logger = logging.getLogger(__name__)
_lock = threading.Lock()
ACTIVE_JOBS: dict[str, dict] = {}
FILE_CACHE: dict[str, dict] = {}
ERR_FILE = os.path.join(os.getcwd(), "errors.json")
ERRORS: list[dict] = []

if os.path.exists(ERR_FILE):
    try:
        with open(ERR_FILE, "r", encoding="utf-8") as f:
            ERRORS = json.load(f)
    except Exception:
        ERRORS = []


def _save_errors():
    try:
        with open(ERR_FILE, "w", encoding="utf-8") as f:
            json.dump(ERRORS[-100:], f)
    except Exception:
        pass


def log_error(err: str, where: str = ""):
    with _lock:
        ERRORS.append({"ts": int(time.time()), "where": where, "err": str(err)[:400]})
        _save_errors()


def get_errors(n: int = 15):
    return ERRORS[-n:]


def add_job(job_id: str, uid: int, chat_id: int, msg_id: int, url: str, kind: str):
    with _lock:
        ACTIVE_JOBS[job_id] = {
            "job_id": job_id, "uid": uid, "chat_id": chat_id,
            "msg_id": msg_id, "url": url, "kind": kind,
            "status": "downloading", "cancel": False,
            "started": int(time.time()),
        }


def update_job(job_id: str, **kw):
    with _lock:
        if job_id in ACTIVE_JOBS:
            ACTIVE_JOBS[job_id].update(kw)


def remove_job(job_id: str):
    with _lock:
        ACTIVE_JOBS.pop(job_id, None)


def is_cancelled(job_id: str) -> bool:
    with _lock:
        j = ACTIVE_JOBS.get(job_id)
        return bool(j and j.get("cancel"))


def get_active_jobs():
    with _lock:
        return list(ACTIVE_JOBS.values())


def cancel_user_jobs(uid: int) -> int:
    n = 0
    with _lock:
        for j in ACTIVE_JOBS.values():
            if j["uid"] == uid and not j.get("cancel"):
                j["cancel"] = True
                n += 1
    return n


def cache_file(token: str, path: str, uid: int):
    with _lock:
        FILE_CACHE[token] = {"path": path, "uid": uid, "created": time.time()}


def get_cached_file(token: str):
    with _lock:
        return FILE_CACHE.get(token)


def cleanup_expired(ttl_sec: int = 3600) -> int:
    removed = 0
    now = time.time()
    with _lock:
        for tok in list(FILE_CACHE.keys()):
            rec = FILE_CACHE[tok]
            if now - rec["created"] > ttl_sec:
                try:
                    if os.path.exists(rec["path"]):
                        os.remove(rec["path"])
                except Exception:
                    pass
                FILE_CACHE.pop(tok, None)
                removed += 1
    return removed
