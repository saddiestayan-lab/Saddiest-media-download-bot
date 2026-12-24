from __future__ import annotations
import os, logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from bot.channel_store import add_channel

logger = logging.getLogger(__name__)
ADMIN_ID = int(os.getenv("ADMIN_ID", "8992135882"))


async def _check_bot_admin(bot, chat_id) -> bool:
    try:
        me = await bot.get_me()
        m = await bot.get_chat_member(chat_id, me.id)
        return m.status in ("administrator", "creator")
    except Exception as e:
        logger.warning("bot admin check fail %s: %s", chat_id, e)
        return False


async def _get_chat_info(bot, chat_ref):
    try:
        return await bot.get_chat(chat_ref)
    except Exception as e:
        logger.warning("get_chat fail %s: %s", chat_ref, e)
        return None


def _type_kb():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🔒 Private Channel", callback_data="cw:private"),
         InlineKeyboardButton("🌐 Public Channel", callback_data="cw:public")],
        [InlineKeyboardButton("✖️ Cancel", callback_data="cw:cancel")],
    ])


def _method_kb():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🆔 Enter Chat ID", callback_data="cw:chatid"),
         InlineKeyboardButton("📩 Forward a Message", callback_data="cw:forward")],
        [InlineKeyboardButton("✖️ Cancel", callback_data="cw:cancel")],
    ])


def _confirm_kb():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ Confirm & Save", callback_data="cw:confirm"),
         InlineKeyboardButton("✖️ Cancel", callback_data="cw:cancel")],
    ])


def _extract_forwarded_channel(msg):
    # legacy field
    fwd = getattr(msg, "forward_from_chat", None)
    if fwd and getattr(fwd, "type", "") == "channel":
        return fwd
    # Bot API 7+ forward_origin
    orig = getattr(msg, "forward_origin", None)
    if orig:
        chat = getattr(orig, "chat", None)
        if chat and getattr(chat, "type", "") == "channel":
            return chat
        if getattr(orig, "type", "") == "channel" and getattr(orig, "sender_chat", None):
            return orig.sender_chat
    return None


async def start_wizard(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user or user.id != ADMIN_ID:
        return
    context.user_data["cw"] = {"step": "await_name"}
    await update.effective_message.reply_text(
        "📢 Add Force-Join Channel\n\n"
        "Step 1/5: Custom button name bhej (jo user ko dikhega)\n"
        "Example: 📢 Update Channel\n\n"
        "Cancel karne ke liye /cancel bhej"
    )


async def _verify_and_confirm(update, context, chat_ref: str, msg_src):
    bot = context.bot
    state = context.user_data.get("cw") or {}
    ref = (chat_ref or "").strip()

    if ref and not ref.startswith("@") and not ref.startswith("-") and not ref.lstrip("-").isdigit():
        ref = "@" + ref

    chat = await _get_chat_info(bot, ref)
    if not chat:
        await msg_src.reply_text(
            "❌ Channel nahi mila.\n\n"
            "Possible reasons:\n"
            "1. Username / Chat ID galat hai\n"
            "2. Bot us channel me admin nahi hai"
        )
        context.user_data["cw"] = None
        return

    is_admin = await _check_bot_admin(bot, chat.id)
    if not is_admin:
        await msg_src.reply_text(
            "❌ First make Bot to admin in your channel\n\n"
            "Steps:\n"
            "Channel → Administrators → Add Admin → Bot select → Save\n\n"
            "Phir /setchannel dobara chalao."
        )
        context.user_data["cw"] = None
        return

    state["chat_id"] = str(chat.id)
    state["real_name"] = chat.title
    if state.get("type") == "public":
        uname = (chat.username or "").lstrip("@")
        if uname:
            state["url"] = f"https://t.me/{uname}"
        elif not state.get("url"):
            state["url"] = f"https://t.me/{ref.lstrip('@')}"
    context.user_data["cw"] = state

    await msg_src.reply_text(
        f"📋 Confirm karo:\n\n"
        f"Button name: {state.get('name')}\n"
        f"Channel real name: {chat.title}\n"
        f"Chat ID: {chat.id}\n"
        f"Link: {state.get('url')}\n"
        f"Bot admin: ✅ yes",
        reply_markup=_confirm_kb(),
    )


async def on_wizard_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    user = update.effective_user
    if not user or user.id != ADMIN_ID:
        return False
    state = (context.user_data or {}).get("cw")
    if not state:
        return False
    msg = update.effective_message
    if not msg:
        return False

    if msg.text and msg.text.startswith("/"):
        return False

    step = state.get("step")

    if step == "await_forward":
        ch = _extract_forwarded_channel(msg)
        if not ch:
            await msg.reply_text("❌ Channel se koi message yahan forward karo.")
            return True
        await _verify_and_confirm(update, context, str(ch.id), msg)
        return True

    if step == "await_chatid":
        if not msg.text:
            await msg.reply_text("❌ Chat ID text me bhej.")
            return True
        await _verify_and_confirm(update, context, msg.text.strip(), msg)
        return True

    if step == "await_username":
        if not msg.text:
            await msg.reply_text("❌ Username text me bhej.")
            return True
        await _verify_and_confirm(update, context, msg.text.strip(), msg)
        return True

    if step == "await_link":
        if not msg.text:
            await msg.reply_text("❌ Invite link text me bhej.")
            return True
        link = msg.text.strip()
        if not link.startswith("http"):
            await msg.reply_text("❌ Sahi link bhej (https://t.me/+...).")
            return True
        state["url"] = link
        state["step"] = "await_method"
        context.user_data["cw"] = state
        await msg.reply_text("Step 4/5: Chat ID kaise dena hai?", reply_markup=_method_kb())
        return True

    if step == "await_name":
        if not msg.text:
            await msg.reply_text("❌ Naam text me bhej.")
            return True
        state["name"] = msg.text.strip()[:50]
        state["step"] = "await_type"
        context.user_data["cw"] = state
        await msg.reply_text("Step 2/5: Channel type?", reply_markup=_type_kb())
        return True

    return False


async def on_wizard_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    q = update.callback_query
    if not q or not q.data or not q.data.startswith("cw:"):
        return False
    # callbacks.py pehle hi answer kar chuka hai

    state = (context.user_data or {}).get("cw")
    if not state:
        await q.message.reply_text("Wizard expired. /setchannel dobara chalao.")
        return True

    action = q.data.split(":", 1)[1]

    if action == "cancel":
        context.user_data["cw"] = None
        try:
            await q.message.edit_text("❎ Cancelled.")
        except Exception:
            await q.message.reply_text("❎ Cancelled.")
        return True

    if action == "private":
        state["type"] = "private"
        state["step"] = "await_link"
        context.user_data["cw"] = state
        try:
            await q.message.edit_text(
                "Step 3/5: Private channel ka invite link bhej\nExample: https://t.me/+xxxxx"
            )
        except Exception:
            await q.message.reply_text("Step 3/5: Private channel invite link bhej")
        return True

    if action == "public":
        state["type"] = "public"
        state["step"] = "await_username"
        context.user_data["cw"] = state
        try:
            await q.message.edit_text(
                "Step 3/5: Channel username bhej\nExample: @saddiestupdates"
            )
        except Exception:
            await q.message.reply_text("Step 3/5: Channel username bhej")
        return True

    if action == "chatid":
        state["step"] = "await_chatid"
        context.user_data["cw"] = state
        try:
            await q.message.edit_text("Step 4/5: Chat ID bhej\nExample: -1001234567890")
        except Exception:
            await q.message.reply_text("Step 4/5: Chat ID bhej")
        return True

    if action == "forward":
        state["step"] = "await_forward"
        context.user_data["cw"] = state
        try:
            await q.message.edit_text("Step 4/5: Us channel se koi bhi message yahan forward karo")
        except Exception:
            await q.message.reply_text("Step 4/5: Channel se message forward karo")
        return True

    if action == "confirm":
        name = state.get("name") or "📢 Channel"
        url = state.get("url") or ""
        cid = state.get("chat_id") or ""
        if not cid:
            await q.message.edit_text("❌ Chat ID missing.")
            return True
        add_channel(name, url, cid)
        context.user_data["cw"] = None
        try:
            await q.message.edit_text(
                f"✅ Force-Join Channel added successfully!\n\n"
                f"Name: {name}\n"
                f"Chat ID: {cid}\n"
                f"Link: {url}"
            )
        except Exception:
            await q.message.reply_text("✅ Channel add ho gaya.")
        return True

    return True
