from __future__ import annotations
import json, os, logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes

logger = logging.getLogger(__name__)
FILE = os.path.join(os.getcwd(), "settings.json")


def _load() -> dict:
    if not os.path.exists(FILE):
        return {}
    try:
        with open(FILE, "r", encoding="utf-8") as f:
            return json.load(f) or {}
    except Exception:
        return {}


def _save(d: dict) -> None:
    try:
        with open(FILE, "w", encoding="utf-8") as f:
            json.dump(d, f)
    except Exception:
        pass


def get_setting(uid: int, key: str, default):
    return (_load().get(str(uid)) or {}).get(key, default)


def set_setting(uid: int, key: str, value) -> None:
    d = _load()
    u = d.get(str(uid)) or {}
    u[key] = value
    d[str(uid)] = u
    _save(d)


def _kb(uid: int):
    wm = get_setting(uid, "watermark", False)
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(f"💧 Watermark: {'ON' if wm else 'OFF'}", callback_data="st:wm")],
        [InlineKeyboardButton("🔙 Close", callback_data="st:close")],
    ])


async def on_settings(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    msg = update.effective_message
    if msg:
        await msg.reply_text("⚙️ Settings\n\nWatermark toggle:", reply_markup=_kb(uid))


async def on_settings_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if not q or not q.data:
        return
    await q.answer()
    uid = q.from_user.id
    d = q.data
    if d == "st:wm":
        cur = bool(get_setting(uid, "watermark", False))
        set_setting(uid, "watermark", not cur)
        try:
            await q.message.edit_text("⚙️ Settings\n\nWatermark toggle:", reply_markup=_kb(uid))
        except Exception:
            pass
        return
    if d == "st:close":
        try:
            await q.message.edit_text("⚙️ Settings closed.")
        except Exception:
            pass
        return
