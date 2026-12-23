from __future__ import annotations
import os, logging, time
logger = logging.getLogger(__name__)
PREMIUM_USERS_FILE = os.path.join(os.getcwd(), "premium_users.txt")

def _load() -> set[int]:
    if not os.path.exists(PREMIUM_USERS_FILE):
        return set()
    with open(PREMIUM_USERS_FILE) as f:
        return {int(x.strip()) for x in f if x.strip().isdigit()}

def is_premium(user_id: int) -> bool:
    return user_id in _load()

def add_premium(user_id: int) -> None:
    s = _load(); s.add(user_id)
    with open(PREMIUM_USERS_FILE, "w") as f:
        f.write("\n".join(map(str, s)))

def remove_premium(user_id: int) -> None:
    s = _load(); s.discard(user_id)
    with open(PREMIUM_USERS_FILE, "w") as f:
        f.write("\n".join(map(str, s)))
