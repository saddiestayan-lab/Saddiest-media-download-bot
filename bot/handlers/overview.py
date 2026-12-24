from __future__ import annotations
import os, time, json, logging
from telegram import Update
from telegram.ext import ContextTypes
from bot.db import _POOL, _DB_OK
from bot.redis_queue import list_queue
from bot.job_store import get_active_jobs, get_errors

logger = logging.getLogger(__name__)
ADMIN_ID = int(os.getenv("ADMIN_ID", "8992135882"))


def _read_json(name: str, default):
    p = os.path.join(os.getcwd(), name)
    if not os.path.exists(p):
        return default
    try:
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


async def _get_overview_data() -> dict:
    now = int(time.time())
    day_ago = now - 86400
    week_ago = now - 7 * 86400
    data = {
        "total_users": 0,
        "users_24h": 0,
        "users_7d": 0,
        "new_users_24h": 0,
        "new_users_7d": 0,
        "total_downloads": 0,
        "downloads_24h": 0,
        "downloads_7d": 0,
        "top_users": [],
        "total_premium": 0,
        "active_premium": 0,
        "expiring_soon": 0,
        "expired_premium": 0,
        "banned": 0,
        "maintenance": False,
        "errors_count": 0,
        "last_error_ts": 0,
        "queue_queued": 0,
        "queue_active": 0,
        "db_connected": False,
    }

    if _DB_OK and _POOL:
        data["db_connected"] = True
        try:
            async with _POOL.acquire() as c:
                data["total_users"] = await c.fetchval("SELECT COUNT(*) FROM users") or 0
                data["users_24h"] = await c.fetchval("SELECT COUNT(*) FROM users WHERE last_seen >= $1", day_ago) or 0
                data["users_7d"] = await c.fetchval("SELECT COUNT(*) FROM users WHERE last_seen >= $1", week_ago) or 0
                data["new_users_24h"] = await c.fetchval("SELECT COUNT(*) FROM users WHERE first_seen >= $1", day_ago) or 0
                data["new_users_7d"] = await c.fetchval("SELECT COUNT(*) FROM users WHERE first_seen >= $1", week_ago) or 0

                data["total_downloads"] = await c.fetchval("SELECT COUNT(*) FROM history") or 0
                data["downloads_24h"] = await c.fetchval("SELECT COUNT(*) FROM history WHERE ts >= $1", day_ago) or 0
                data["downloads_7d"] = await c.fetchval("SELECT COUNT(*) FROM history WHERE ts >= $1", week_ago) or 0

                rows = await c.fetch(
                    "SELECT user_id, COUNT(*) AS cnt FROM history GROUP BY user_id ORDER BY cnt DESC LIMIT 5"
                )
                data["top_users"] = [(int(r["user_id"]), int(r["cnt"])) for r in rows]

                data["total_premium"] = await c.fetchval("SELECT COUNT(*) FROM premium") or 0
                data["active_premium"] = await c.fetchval("SELECT COUNT(*) FROM premium WHERE expiry > $1", now) or 0
                data["expiring_soon"] = await c.fetchval(
                    "SELECT COUNT(*) FROM premium WHERE expiry > $1 AND expiry <= $2", now, now + 7 * 86400
                ) or 0
                data["expired_premium"] = await c.fetchval("SELECT COUNT(*) FROM premium WHERE expiry <= $1", now) or 0

                data["banned"] = await c.fetchval("SELECT COUNT(*) FROM bans") or 0
                row = await c.fetchrow("SELECT on_flag FROM maintenance WHERE id=1")
                data["maintenance"] = bool(row["on_flag"]) if row else False

                data["errors_count"] = await c.fetchval("SELECT COUNT(*) FROM errors") or 0
                data["last_error_ts"] = await c.fetchval("SELECT MAX(ts) FROM errors") or 0
        except Exception as e:
            logger.warning("overview db query fail: %s", e)
    else:
        # JSON fallback
        users_hist = os.path.join(os.getcwd(), "history.txt")
        if os.path.exists(users_hist):
            lines = open(users_hist, encoding="utf-8").read().splitlines()
            data["total_downloads"] = len(lines)
            uids = set()
            for ln in lines:
                if " | " in ln:
                    u = ln.split(" | ")[0].strip()
                    if u.isdigit():
                        uids.add(int(u))
            data["total_users"] = len(uids)
        prem = _read_json("premium.json", {})
        data["total_premium"] = len(prem)
        data["active_premium"] = sum(1 for v in prem.values() if int(v or 0) > now)
        data["expiring_soon"] = sum(1 for v in prem.values() if now < int(v or 0) <= now + 7 * 86400)
        data["expired_premium"] = sum(1 for v in prem.values() if int(v or 0) <= now)
        data["banned"] = len(_read_json("banned.json", {}))
        data["maintenance"] = bool(_read_json("maintenance.json", {}).get("on", False))
        errs = _read_json("errors.json", [])
        data["errors_count"] = len(errs)
        if errs:
            data["last_error_ts"] = max(int(x.get("ts", 0)) for x in errs)

    data["queue_queued"] = len(list_queue(50) or [])
    data["queue_active"] = len(get_active_jobs() or [])
    return data


def _fmt_ts(ts: int) -> str:
    if not ts:
        return "—"
    return time.strftime("%d-%m-%Y %H:%M", time.localtime(ts))


def _build_text(d: dict) -> str:
    now = int(time.time())
    revenue_est = d["active_premium"] * 49

    lines = []
    lines.append("📊 OVERVIEW — Saddiest Media DW")
    lines.append("")
    lines.append("👥 USERS")
    lines.append(f"  Total: {d['total_users']}")
    lines.append(f"  Active 24h: {d['users_24h']} · 7d: {d['users_7d']}")
    lines.append(f"  New 24h: {d['new_users_24h']} · 7d: {d['new_users_7d']}")
    lines.append("")
    lines.append("🎬 DOWNLOADS")
    lines.append(f"  Total: {d['total_downloads']}")
    lines.append(f"  Today: {d['downloads_24h']} · 7d: {d['downloads_7d']}")
    if d["top_users"]:
        lines.append("  Top users:")
        for uid, cnt in d["top_users"]:
            lines.append(f"    {uid} — {cnt} downloads")
    lines.append("")
    lines.append("💎 PREMIUM")
    lines.append(f"  Total ever: {d['total_premium']}")
    lines.append(f"  Active: {d['active_premium']}")
    lines.append(f"  Expiring ≤7d: {d['expiring_soon']}")
    lines.append(f"  Expired: {d['expired_premium']}")
    lines.append(f"  Est. revenue (active×₹49): ₹{revenue_est}")
    lines.append("")
    lines.append("🔧 SYSTEM")
    lines.append(f"  DB: {'✅ connected' if d['db_connected'] else '⚠️ JSON fallback'}")
    lines.append(f"  Banned users: {d['banned']}")
    lines.append(f"  Maintenance: {'ON 🔧' if d['maintenance'] else 'OFF'}")
    lines.append(f"  Queue — queued: {d['queue_queued']} · active: {d['queue_active']}")
    lines.append(f"  Errors total: {d['errors_count']}")
    lines.append(f"  Last error: {_fmt_ts(d['last_error_ts'])}")
    lines.append("")
    lines.append(f"🕒 {_fmt_ts(now)} UTC")
    return "\n".join(lines)


async def on_overview(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user or user.id != ADMIN_ID:
        return
    msg = update.effective_message
    if not msg:
        return
    status = await msg.reply_text("📊 Fetching overview...")
    try:
        data = await _get_overview_data()
        text = _build_text(data)
        await status.edit_text(text[:4000])
    except Exception as e:
        logger.exception("overview fail")
        try:
            await status.edit_text(f"⚠️ Overview error: {str(e)[:200]}")
        except Exception:
            pass
