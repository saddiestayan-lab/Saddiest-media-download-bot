from __future__ import annotations
import os
from telegram import Update
from telegram.ext import ContextTypes
from bot.handlers import url as url_h
from bot.force_join import is_joined, prompt_join
from bot.handlers.channel_wizard import on_wizard_message

ADMIN_ID = int(os.getenv("ADMIN_ID", "8992135882"))

async def on_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    if not msg:
        return
    if msg.photo:
        return

    if await on_wizard_message(update, context):
        return

    fwd = getattr(msg, "forward_from_chat", None)
    orig = getattr(msg, "forward_origin", None)
    if (not fwd and orig):
        fwd = getattr(orig, "chat", None)
    if fwd and getattr(fwd, "type", "") == "channel":
        if update.effective_user and update.effective_user.id == ADMIN_ID:
            await msg.reply_text(
                f"📌 Channel ID detected\nName: {fwd.title}\nChat ID: {fwd.id}\n\n"
                f"/setchatid <index> {fwd.id} se set karo."
            )
            return

    if not msg.text:
        return
    if msg.text.startswith("/"):
        return

    if "http" in msg.text:
        user = update.effective_user
        if user and not await is_joined(context.bot, user.id):
            await prompt_join(msg)
            return
        await url_h.handle_url_message(update, context)
        return

    await msg.reply_text("Send a valid video URL to download.")
