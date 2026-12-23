from __future__ import annotations
import os
from telegram import Update
from telegram.ext import ContextTypes

HIST_FILE = os.path.join(os.getcwd(), "history.txt")

async def on_history(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not os.path.exists(HIST_FILE):
        await update.message.reply_text("🎬 No downloads yet.")
        return
    lines = open(HIST_FILE).read().splitlines()[-10:]
    await update.message.reply_text("🎬 Last downloads:\n" + "\n".join(lines))
