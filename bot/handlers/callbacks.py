from telegram import Update
from telegram.ext import ContextTypes
from bot.handlers import url as url_h, premium_h, settings as st_h


async def on_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if not q or not q.data:
        return
    await q.answer()
    d = q.data
    if d.startswith("dl:"):
        await url_h.handle_download_callback(update, context)
        return
    if d == "dl":
        await q.message.reply_text("🔗 Send me a video URL to download.")
        return
    if d == "premium":
        await premium_h.show_premium(update, context)
        return
    if d == "queue":
        await q.message.reply_text("🔥 Queue is empty.")
        return
    if d == "history":
        await q.message.reply_text("🎬 Use /history for last downloads.")
        return
    if d == "help":
        from bot.handlers import help as help_h
        await help_h.handle_help(update, context)
        return
    if d.startswith("st:"):
        await st_h.on_settings_cb(update, context)
        return
    await q.message.reply_text("Unknown action.")
