from telegram import Update
from telegram.ext import ContextTypes
from bot.handlers import url as url_h

async def on_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if not q or not q.data:
        return
    if q.data.startswith("dl:"):
        await url_h.handle_download_callback(update, context)
        return
    await q.answer("Unknown action.")
