from __future__ import annotations
import os
from telegram import Update
from telegram.ext import ContextTypes
from bot.handlers import url as url_h
from bot.force_join import is_joined, prompt_join

ADMIN_ID = int(os.getenv("ADMIN_ID", "8992135882"))


async def on_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    if not msg:
        return
    if msg.photo:
        return

    # Channel forward -> admin ko chat_id batao
    fwd = msg.forward_from_chat
    if fwd and getattr(fwd, "type", "") == "channel":
        if update.effective_user and update.effective_user.id == ADMIN_ID:
            await msg.reply_text(
                f"📌 Channel ID detected\n\n"
                f"Name: {fwd.title}\n"
                f"Chat ID: `{fwd.id}`\n\n"
                f"Use `/channels` to see list, then `/setchatid <index> {fwd.id}`",
                parse_mode="Markdown",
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
