from __future__ import annotations
from telegram import Update
from telegram.ext import ContextTypes


async def handle_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    if not msg:
        return
    text = (
        "📖 Saddiest Media DW — Guide\n\n"
        "How to use:\n"
        "1. Send any video link\n"
        "2. Pick quality\n"
        "3. File arrives here\n\n"
        "Commands:\n"
        "/start — main menu\n"
        "/help — this message\n"
        "/premium — premium plans\n"
        "/history — my last downloads\n"
        "/queue — live queue\n"
        "/cancel — abort current download\n"
        "/mystats — your usage\n"
        "/settings — watermark toggle\n\n"
        "Free: 10 downloads/day · 720p max\n"
        "Premium: unlimited · 1080p · ₹49/month\n"
        "Files up to 2GB supported via secure link."
    )
    await msg.reply_text(text)
