from __future__ import annotations
import json, os, time, logging

logger = logging.getLogger(__name__)
FILE = os.path.join(os.getcwd(), "premium.json")


def _load() -> dict[str, int]:
    if not os.path.exists(FILE):
        return {}
    try:
        with open(FILE, "r", encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _save(d: dict[str, int]) -> None:
    try:
        with open(FILE, "w", encoding="utf-8") as f:
            json.dump(d, f)
    except Exception as e:
        logger.warning("premium save fail: %s", e)


def is_premium(uid: int) -> bool:
    d = _load()
    exp = int(d.get(str(uid), 0) or 0)
    if exp and exp > time.time():
        return True
    if str(uid) in d:
        d.pop(str(uid), None)
        _save(d)
    return False


def add_premium(uid: int, days: int = 30) -> int:
    d = _load()
    exp = int(time.time()) + days * 86400
    d[str(uid)] = exp
    _save(d)
    return exp


def remove_premium(uid: int) -> None:
    d = _load()
    d.pop(str(uid), None)
    _save(d)


def premium_expiry(uid: int) -> int:
    return int(_load().get(str(uid), 0) or 0)
