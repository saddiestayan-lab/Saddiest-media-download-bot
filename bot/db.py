from __future__ import annotations
import os, json, time, logging, asyncio
from typing import Any, Optional

logger = logging.getLogger(__name__)
_POOL = None
_DB_OK = False
_FALLBACK_DIR = os.getcwd()

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
    user_id BIGINT PRIMARY KEY,
    username TEXT,
    first_name TEXT,
    first_seen BIGINT,
    last_seen BIGINT
);
CREATE TABLE IF NOT EXISTS premium (
    user_id BIGINT PRIMARY KEY,
    expiry BIGINT NOT NULL
);
CREATE TABLE IF NOT EXISTS limits (
    user_id BIGINT,
    day TEXT,
    count INT DEFAULT 0,
    PRIMARY KEY (user_id, day)
);
CREATE TABLE IF NOT EXISTS history (
    id SERIAL PRIMARY KEY,
    user_id BIGINT,
    url TEXT,
    kind TEXT,
    ts BIGINT
);
CREATE TABLE IF NOT EXISTS bans (
    user_id BIGINT PRIMARY KEY,
    ts BIGINT
);
CREATE TABLE IF NOT EXISTS settings (
    user_id BIGINT PRIMARY KEY,
    data JSONB DEFAULT '{}'::jsonb
);
CREATE TABLE IF NOT EXISTS maintenance (
    id INT PRIMARY KEY DEFAULT 1,
    on_flag BOOLEAN DEFAULT FALSE,
    ts BIGINT
);
CREATE TABLE IF NOT EXISTS jobs (
    job_id TEXT PRIMARY KEY,
    user_id BIGINT,
    chat_id BIGINT,
    message_id BIGINT,
    url TEXT,
    kind TEXT,
    status TEXT,
    error TEXT,
    created BIGINT,
    updated BIGINT
);
CREATE TABLE IF NOT EXISTS errors (
    id SERIAL PRIMARY KEY,
    ts BIGINT,
    where_src TEXT,
    err TEXT
);
"""


def _read_json(name: str, default):
    p = os.path.join(_FALLBACK_DIR, name)
    if not os.path.exists(p):
        return default
    try:
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def _write_json(name: str, data):
    p = os.path.join(_FALLBACK_DIR, name)
    try:
        with open(p, "w", encoding="utf-8") as f:
            json.dump(data, f)
    except Exception:
        pass


async def init_db() -> bool:
    global _POOL, _DB_OK
    url = os.getenv("DATABASE_URL")
    if not url:
        logger.warning("DATABASE_URL missing, DB fallback to JSON")
        return False
    try:
        import asyncpg
        _POOL = await asyncpg.create_pool(dsn=url, min_size=1, max_size=5, command_timeout=15)
        async with _POOL.acquire() as conn:
            await conn.execute(SCHEMA_SQL)
        _DB_OK = True
        logger.info("Neon Postgres connected + schema ready")
        return True
    except Exception as e:
        logger.warning("DB init failed (%s), using JSON fallback", e)
        _DB_OK = False
        return False


async def touch_user(uid: int, username: str = "", first_name: str = ""):
    if not _DB_OK or not _POOL:
        return
    now = int(time.time())
    try:
        async with _POOL.acquire() as c:
            await c.execute(
                """INSERT INTO users(user_id, username, first_name, first_seen, last_seen)
                   VALUES($1,$2,$3,$4,$4)
                   ON CONFLICT(user_id) DO UPDATE SET username=$2, first_name=$3, last_seen=$4""",
                uid, username or "", first_name or "", now,
            )
    except Exception as e:
        logger.debug("touch_user fail: %s", e)


async def is_premium_db(uid: int) -> bool:
    now = int(time.time())
    if _DB_OK and _POOL:
        try:
            async with _POOL.acquire() as c:
                row = await c.fetchrow("SELECT expiry FROM premium WHERE user_id=$1", uid)
                if row and int(row["expiry"]) > now:
                    return True
                if row:
                    await c.execute("DELETE FROM premium WHERE user_id=$1", uid)
                return False
        except Exception as e:
            logger.debug("is_premium_db fail: %s", e)
    d = _read_json("premium.json", {})
    exp = int(d.get(str(uid), 0) or 0)
    return exp > now


async def add_premium_db(uid: int, days: int = 30) -> int:
    exp = int(time.time()) + days * 86400
    if _DB_OK and _POOL:
        try:
            async with _POOL.acquire() as c:
                await c.execute(
                    """INSERT INTO premium(user_id, expiry) VALUES($1,$2)
                       ON CONFLICT(user_id) DO UPDATE SET expiry=$2""",
                    uid, exp,
                )
            return exp
        except Exception as e:
            logger.debug("add_premium_db fail: %s", e)
    d = _read_json("premium.json", {})
    d[str(uid)] = exp
    _write_json("premium.json", d)
    return exp


async def remove_premium_db(uid: int):
    if _DB_OK and _POOL:
        try:
            async with _POOL.acquire() as c:
                await c.execute("DELETE FROM premium WHERE user_id=$1", uid)
            return
        except Exception as e:
            logger.debug("remove_premium_db fail: %s", e)
    d = _read_json("premium.json", {})
    d.pop(str(uid), None)
    _write_json("premium.json", d)


async def premium_expiry_db(uid: int) -> int:
    if _DB_OK and _POOL:
        try:
            async with _POOL.acquire() as c:
                row = await c.fetchrow("SELECT expiry FROM premium WHERE user_id=$1", uid)
                return int(row["expiry"]) if row else 0
        except Exception:
            pass
    return int(_read_json("premium.json", {}).get(str(uid), 0) or 0)


async def check_and_inc_limit_db(uid: int, is_prem: bool, free_limit: int = 10) -> tuple[bool, int]:
    day = time.strftime("%Y-%m-%d")
    limit = 999999 if is_prem else free_limit
    if _DB_OK and _POOL:
        try:
            async with _POOL.acquire() as c:
                row = await c.fetchrow("SELECT count FROM limits WHERE user_id=$1 AND day=$2", uid, day)
                cnt = int(row["count"]) if row else 0
                if cnt >= limit:
                    return False, 0
                cnt += 1
                await c.execute(
                    """INSERT INTO limits(user_id, day, count) VALUES($1,$2,$3)
                       ON CONFLICT(user_id, day) DO UPDATE SET count=$3""",
                    uid, day, cnt,
                )
                return True, max(0, limit - cnt)
        except Exception as e:
            logger.debug("limit db fail: %s", e)
    d = _read_json("limits.json", {})
    rec = d.get(str(uid)) or {}
    if rec.get("date") != day:
        rec = {"date": day, "count": 0}
    cnt = int(rec.get("count", 0))
    if cnt >= limit:
        return False, 0
    rec["count"] = cnt + 1
    d[str(uid)] = rec
    _write_json("limits.json", d)
    return True, max(0, limit - rec["count"])


async def remaining_limit_db(uid: int, is_prem: bool, free_limit: int = 10) -> int:
    day = time.strftime("%Y-%m-%d")
    limit = 999999 if is_prem else free_limit
    if _DB_OK and _POOL:
        try:
            async with _POOL.acquire() as c:
                row = await c.fetchrow("SELECT count FROM limits WHERE user_id=$1 AND day=$2", uid, day)
                cnt = int(row["count"]) if row else 0
                return max(0, limit - cnt)
        except Exception:
            pass
    rec = _read_json("limits.json", {}).get(str(uid)) or {}
    if rec.get("date") != day:
        return limit
    return max(0, limit - int(rec.get("count", 0)))


async def add_history_db(uid: int, url: str, kind: str):
    now = int(time.time())
    if _DB_OK and _POOL:
        try:
            async with _POOL.acquire() as c:
                await c.execute(
                    "INSERT INTO history(user_id, url, kind, ts) VALUES($1,$2,$3,$4)",
                    uid, url, kind, now,
                )
        except Exception as e:
            logger.debug("history db fail: %s", e)
    with open(os.path.join(_FALLBACK_DIR, "history.txt"), "a", encoding="utf-8") as f:
        f.write(f"{uid} | {url} | {kind}\n")


async def get_history_db(uid: int, is_admin: bool, limit: int = 15) -> list[str]:
    if _DB_OK and _POOL:
        try:
            async with _POOL.acquire() as c:
                if is_admin:
                    rows = await c.fetch("SELECT user_id, url, kind, ts FROM history ORDER BY id DESC LIMIT $1", limit)
                else:
                    rows = await c.fetch("SELECT user_id, url, kind, ts FROM history WHERE user_id=$1 ORDER BY id DESC LIMIT $2", uid, limit)
            out = []
            for r in rows:
                ts = time.strftime("%d-%m %H:%M", time.localtime(int(r["ts"])))
                out.append(f"{r['user_id']} | {ts} | {r['kind']} | {r['url'][:60]}")
            return out
        except Exception:
            pass
    p = os.path.join(_FALLBACK_DIR, "history.txt")
    if not os.path.exists(p):
        return []
    lines = open(p, encoding="utf-8").read().splitlines()
    if not is_admin:
        lines = [x for x in lines if x.startswith(f"{uid} | ")]
    return lines[-limit:]


async def is_banned_db(uid: int) -> bool:
    if _DB_OK and _POOL:
        try:
            async with _POOL.acquire() as c:
                row = await c.fetchrow("SELECT 1 FROM bans WHERE user_id=$1", uid)
                return row is not None
        except Exception:
            pass
    return str(uid) in _read_json("banned.json", {})


async def ban_user_db(uid: int, ban: bool = True):
    if _DB_OK and _POOL:
        try:
            async with _POOL.acquire() as c:
                if ban:
                    await c.execute("INSERT INTO bans(user_id, ts) VALUES($1,$2) ON CONFLICT(user_id) DO NOTHING", uid, int(time.time()))
                else:
                    await c.execute("DELETE FROM bans WHERE user_id=$1", uid)
        except Exception:
            pass
    d = _read_json("banned.json", {})
    if ban:
        d[str(uid)] = int(time.time())
    else:
        d.pop(str(uid), None)
    _write_json("banned.json", d)


async def get_maintenance_db() -> bool:
    if _DB_OK and _POOL:
        try:
            async with _POOL.acquire() as c:
                row = await c.fetchrow("SELECT on_flag FROM maintenance WHERE id=1")
                return bool(row["on_flag"]) if row else False
        except Exception:
            pass
    return bool(_read_json("maintenance.json", {}).get("on", False))


async def set_maintenance_db(on: bool):
    if _DB_OK and _POOL:
        try:
            async with _POOL.acquire() as c:
                await c.execute(
                    """INSERT INTO maintenance(id, on_flag, ts) VALUES(1,$1,$2)
                       ON CONFLICT(id) DO UPDATE SET on_flag=$1, ts=$2""",
                    on, int(time.time()),
                )
        except Exception:
            pass
    _write_json("maintenance.json", {"on": on, "ts": int(time.time())})


async def log_error_db(err: str, where_src: str = ""):
    now = int(time.time())
    if _DB_OK and _POOL:
        try:
            async with _POOL.acquire() as c:
                await c.execute("INSERT INTO errors(ts, where_src, err) VALUES($1,$2,$3)", now, where_src, str(err)[:500])
        except Exception:
            pass
    d = _read_json("errors.json", [])
    d.append({"ts": now, "where": where_src, "err": str(err)[:400]})
    _write_json("errors.json", d[-100:])


async def get_errors_db(limit: int = 15) -> list[str]:
    if _DB_OK and _POOL:
        try:
            async with _POOL.acquire() as c:
                rows = await c.fetch("SELECT ts, where_src, err FROM errors ORDER BY id DESC LIMIT $1", limit)
            return [f"[{time.strftime('%d-%m %H:%M', time.localtime(int(r['ts'])))}] ({r['where_src']}) {r['err'][:150]}" for r in rows]
        except Exception:
            pass
    d = _read_json("errors.json", [])[-limit:]
    return [f"[{time.strftime('%d-%m %H:%M', time.localtime(int(x['ts'])))}] ({x.get('where','')}) {x.get('err','')[:150]}" for x in d]


async def get_setting_db(uid: int, key: str, default=None):
    if _DB_OK and _POOL:
        try:
            async with _POOL.acquire() as c:
                row = await c.fetchrow("SELECT data FROM settings WHERE user_id=$1", uid)
                if row and row["data"]:
                    data = json.loads(row["data"]) if isinstance(row["data"], str) else row["data"]
                    return data.get(key, default)
                return default
        except Exception:
            pass
    return (_read_json("settings.json", {}).get(str(uid)) or {}).get(key, default)


async def set_setting_db(uid: int, key: str, value):
    if _DB_OK and _POOL:
        try:
            async with _POOL.acquire() as c:
                row = await c.fetchrow("SELECT data FROM settings WHERE user_id=$1", uid)
                data = {}
                if row and row["data"]:
                    data = json.loads(row["data"]) if isinstance(row["data"], str) else dict(row["data"])
                data[key] = value
                await c.execute(
                    """INSERT INTO settings(user_id, data) VALUES($1,$2::jsonb)
                       ON CONFLICT(user_id) DO UPDATE SET data=$2::jsonb""",
                    uid, json.dumps(data),
                )
        except Exception:
            pass
    d = _read_json("settings.json", {})
    u = d.get(str(uid)) or {}
    u[key] = value
    d[str(uid)] = u
    _write_json("settings.json", d)
