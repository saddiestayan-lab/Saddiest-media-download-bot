from __future__ import annotations
from telegram import Update
from telegram.ext import ContextTypes
from bot.handlers import url as url_h


async def on_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    if not msg:
        return
    if msg.photo:
        return
    if not msg.text:
        return
    if msg.text.startswith("/"):
        return
    if "http" in msg.text:
        await url_h.handle_url_message(update, context)
        return
    await msg.reply_text("Send a valid video URL to download.")
