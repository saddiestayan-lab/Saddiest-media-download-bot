from __future__ import annotations
import json, os, time, logging

logger = logging.getLogger(__name__)
FILE = os.path.join(os.getcwd(), "limits.json")
FREE_LIMIT = 10


def _load() -> dict[str, dict]:
    if not os.path.exists(FILE):
        return {}
    try:
        with open(FILE, "r", encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _save(d: dict[str, dict]) -> None:
    try:
        with open(FILE, "w", encoding="utf-8") as f:
            json.dump(d, f)
    except Exception as e:
        logger.warning("limits save fail: %s", e)


def check_and_inc(uid: int, is_prem: bool) -> tuple[bool, int]:
    today = time.strftime("%Y-%m-%d")
    d = _load()
    rec = d.get(str(uid)) or {}
    if rec.get("date") != today:
        rec = {"date": today, "count": 0}
    limit = 999999 if is_prem else FREE_LIMIT
    if int(rec.get("count", 0)) >= limit:
        return False, limit - int(rec.get("count", 0))
    rec["count"] = int(rec.get("count", 0)) + 1
    d[str(uid)] = rec
    _save(d)
    return True, limit - rec["count"]


def remaining(uid: int, is_prem: bool) -> int:
    today = time.strftime("%Y-%m-%d")
    rec = _load().get(str(uid)) or {}
    if rec.get("date") != today:
        return 999999 if is_prem else FREE_LIMIT
    limit = 999999 if is_prem else FREE_LIMIT
    return max(0, limit - int(rec.get("count", 0)))
