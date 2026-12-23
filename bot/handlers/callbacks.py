from telegram import Update
from telegram.ext import ContextTypes
from bot.handlers import url as url_h

async def on_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if not q or not q.data:
        return
    await q.answer()

    data = q.data

    if data.startswith("dl:"):
        await url_h.handle_download_callback(update, context)
        return

    if data == "dl":
        await q.message.reply_text("🔗 Send me a video URL to download.")
        return

    if data == "premium":
        await q.message.reply_text("💎 Premium coming soon.")
        return

    if data == "queue":
        await q.message.reply_text("🔥 Queue is empty.")
        return

    if data == "history":
        await q.message.reply_text("🎬 No downloads yet.")
        return

    if data == "help":
        from bot.handlers import help as help_h
        await help_h.handle_help(update, context)
        return

    await q.message.reply_text("Unknown action.")
