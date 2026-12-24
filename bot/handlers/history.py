from __future__ import annotations
import os
from telegram import Update
from telegram.ext import ContextTypes

ADMIN_ID = int(os.getenv("ADMIN_ID", "8992135882"))
HIST_FILE = os.path.join(os.getcwd(), "history.txt")


async def on_history(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    user = update.effective_user
    if not msg or not user:
        return
    if not os.path.exists(HIST_FILE):
        await msg.reply_text("🎬 No downloads yet.")
        return

    try:
        lines = open(HIST_FILE, encoding="utf-8").read().splitlines()
    except Exception:
        await msg.reply_text("🎬 No downloads yet.")
        return

    if user.id == ADMIN_ID:
        selected = lines[-20:]
        title = "🎬 Last downloads (Admin)"
    else:
        prefix = f"{user.id} | "
        selected = [ln for ln in lines if ln.startswith(prefix)][-10:]
        title = "🎬 Your last downloads"

    if not selected:
        await msg.reply_text("🎬 No downloads yet.")
        return

    text = title + ":\n" + "\n".join(selected)
    await msg.reply_text(text[:3500])
