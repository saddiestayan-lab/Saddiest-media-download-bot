from __future__ import annotations
import os, json, time, logging
from telegram import Update
from telegram.ext import ContextTypes
from bot.premium import add_premium, remove_premium, is_premium
from bot.channel_store import (
    get_channels, add_channel, del_channel, set_chat_id, is_enabled, set_enabled
)

logger = logging.getLogger(__name__)
ADMIN_ID = int(os.getenv("ADMIN_ID", "8992135882"))

BAN_FILE = os.path.join(os.getcwd(), "banned.json")
MAINT_FILE = os.path.join(os.getcwd(), "maintenance.json")
ERR_FILE = os.path.join(os.getcwd(), "errors.log")

def _load_json(path: str, default):
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default

def _save_json(path: str, data) -> None:
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)
    except Exception as e:
        logger.warning("save_json fail %s: %s", path, e)

def is_banned(uid: int) -> bool:
    return str(uid) in (_load_json(BAN_FILE, {}) or {})

def is_maintenance() -> bool:
    return bool((_load_json(MAINT_FILE, {}) or {}).get("on", False))

def log_error(err: str) -> None:
    try:
        with open(ERR_FILE, "a", encoding="utf-8") as f:
            f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {str(err)[:500]}\n")
    except Exception:
        pass

async def admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    await update.effective_message.reply_text(
        "🛠 Admin Panel\n\n"
        "/stats — quick stats\n"
        "/overview — full detailed stats\n"
        "/broadcast <text>\n"
        "/ban <uid> / /unban <uid>\n"
        "/addpremium <uid> [days]\n"
        "/removepremium <uid>\n"
        "/errors — recent errors\n"
        "/maintenance on|off\n"
        "/channels — force join list\n"
        "/setchannel — add channel wizard\n"
        "/setchatid <index> <chat_id>\n"
        "/delchannel <index>\n"
        "/forcejoin on|off"
    )

async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    prem_data = _load_json(os.path.join(os.getcwd(), "premium.json"), {}) or {}
    ban_data = _load_json(BAN_FILE, {}) or {}
    hist_lines = 0
    hist_file = os.path.join(os.getcwd(), "history.txt")
    if os.path.exists(hist_file):
        hist_lines = len(open(hist_file, encoding="utf-8").read().splitlines())
    await update.effective_message.reply_text(
        f"📊 Bot Stats\n\n"
        f"👑 Premium users: {len(prem_data)}\n"
        f"🚫 Banned users: {len(ban_data)}\n"
        f"🎬 Total downloads: {hist_lines}\n"
        f"🔧 Maintenance: {'ON' if is_maintenance() else 'OFF'}"
    )

async def broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    text = update.message.text.partition(" ")[2]
    if not text:
        await update.message.reply_text("Usage: /broadcast <message>")
        return
    hist_file = os.path.join(os.getcwd(), "history.txt")
    uids = set()
    if os.path.exists(hist_file):
        for line in open(hist_file, encoding="utf-8").read().splitlines():
            parts = line.split(" | ")
            if parts and parts[0].strip().isdigit():
                uids.add(int(parts[0].strip()))
    prem = _load_json(os.path.join(os.getcwd(), "premium.json"), {}) or {}
    for k in prem.keys():
        if k.isdigit():
            uids.add(int(k))
    sent = 0
    for uid in uids:
        try:
            await context.bot.send_message(chat_id=uid, text=f"📢 {text}")
            sent += 1
        except Exception:
            continue
    await update.message.reply_text(f"✅ Broadcast sent to {sent} users.")

async def ban_user(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    try:
        uid = int(update.message.text.split()[1])
        d = _load_json(BAN_FILE, {}) or {}
        d[str(uid)] = int(time.time())
        _save_json(BAN_FILE, d)
        await update.message.reply_text(f"🚫 Banned: {uid}")
    except Exception:
        await update.message.reply_text("Usage: /ban <uid>")

async def unban_user(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    try:
        uid = int(update.message.text.split()[1])
        d = _load_json(BAN_FILE, {}) or {}
        d.pop(str(uid), None)
        _save_json(BAN_FILE, d)
        await update.message.reply_text(f"✅ Unbanned: {uid}")
    except Exception:
        await update.message.reply_text("Usage: /unban <uid>")

async def add_prem(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    try:
        parts = update.message.text.split()
        uid = int(parts[1])
        days = int(parts[2]) if len(parts) > 2 else 30
        add_premium(uid, days)
        await update.message.reply_text(f"✅ Premium added: {uid} for {days} days")
    except Exception:
        await update.message.reply_text("Usage: /addpremium <uid> [days]")

async def rem_prem(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    try:
        uid = int(update.message.text.split()[1])
        remove_premium(uid)
        await update.message.reply_text(f"❎ Premium removed: {uid}")
    except Exception:
        await update.message.reply_text("Usage: /removepremium <uid>")

async def show_errors(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    if not os.path.exists(ERR_FILE):
        await update.message.reply_text("✅ No errors logged.")
        return
    lines = open(ERR_FILE, encoding="utf-8").read().splitlines()[-15:]
    await update.message.reply_text("⚠️ Recent errors:\n\n" + "\n".join(lines)[:3500])

async def maintenance(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    try:
        mode = update.message.text.split()[1].lower()
        on = mode in ("on", "1", "true")
        _save_json(MAINT_FILE, {"on": on, "ts": int(time.time())})
        await update.message.reply_text(f"🔧 Maintenance: {'ON' if on else 'OFF'}")
    except Exception:
        await update.message.reply_text("Usage: /maintenance on|off")

async def channels_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    chs = get_channels()
    if not chs:
        await update.message.reply_text("No channels configured. /setchannel se add karo.")
        return
    lines = [f"📢 Force Join: {'ON' if is_enabled() else 'OFF'}", "", "Channels:"]
    for i, ch in enumerate(chs):
        cid = ch.get("chat_id") or "—"
        lines.append(f"{i}. {ch.get('name')}\n   url: {ch.get('url')}\n   chat_id: {cid}")
    await update.message.reply_text("\n".join(lines)[:3500])

async def setchannel_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    await update.message.reply_text("Use /setchannel wizard ke liye (new version).")

async def setchatid_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    try:
        parts = update.message.text.split()
        idx = int(parts[1])
        cid = parts[2].strip()
        if set_chat_id(idx, cid):
            await update.message.reply_text(f"✅ Chat ID set for channel #{idx}: {cid}")
        else:
            await update.message.reply_text("❌ Invalid index.")
    except Exception:
        await update.message.reply_text("Usage: /setchatid <index> <chat_id>")

async def delchannel_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    try:
        idx = int(update.message.text.split()[1])
        if del_channel(idx):
            await update.message.reply_text(f"✅ Channel #{idx} deleted.")
        else:
            await update.message.reply_text("❌ Invalid index.")
    except Exception:
        await update.message.reply_text("Usage: /delchannel <index>")

async def forcejoin_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    args = (update.message.text or "").split()
    if len(args) < 2 or args[1].lower() not in ("on", "off"):
        await update.message.reply_text("Usage: /forcejoin on|off")
        return
    on = args[1].lower() == "on"
    set_enabled(on)
    await update.message.reply_text(f"📢 Force Join: {'ON' if on else 'OFF'}")
