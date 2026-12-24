from __future__ import annotations
import logging
from telegram import Bot, InlineKeyboardButton, InlineKeyboardMarkup
from bot.channel_store import get_channels, is_enabled

logger = logging.getLogger(__name__)


async def is_joined(bot: Bot, uid: int) -> bool:
    if not is_enabled():
        return True
    channels = get_channels()
    if not channels:
        return True
    for ch in channels:
        cid = (ch.get("chat_id") or "").strip()
        if not cid:
            # private channel with no chat_id -> can't verify -> fail-open
            continue
        try:
            m = await bot.get_chat_member(chat_id=cid, user_id=uid)
            if m.status not in ("member", "administrator", "creator"):
                return False
        except Exception as e:
            logger.warning("force_join check fail (%s) for %s — allowing user", e, cid)
            continue
    return True


def join_keyboard() -> InlineKeyboardMarkup:
    rows = []
    for ch in get_channels():
        name = ch.get("name") or "📢 Join Channel"
        url = (ch.get("url") or "").strip()
        if url:
            rows.append([InlineKeyboardButton(name, url=url)])
    rows.append([InlineKeyboardButton("✅ I've Joined", callback_data="fj:check")])
    return InlineKeyboardMarkup(rows)


async def prompt_join(msg) -> None:
    chs = get_channels()
    lines = ["📢 Force Join Required", "", "Bot use karne ke liye pehle ye channels join karo:"]
    for ch in chs:
        lines.append(f"• {ch.get('name') or 'Channel'}")
    lines.append("")
    lines.append("Sab join karke neeche '✅ I've Joined' dabao.")
    await msg.reply_text("\n".join(lines), reply_markup=join_keyboard())
