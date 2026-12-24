from telegram import Update
from telegram.ext import ContextTypes
from bot.handlers import url as url_h, media_tools, premium_pay, settings as st_h


async def on_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if not q or not q.data:
        return
    d = q.data
    if d.startswith("dl:"):
        await url_h.handle_download_callback(update, context)
        return
    if d.startswith("mt:"):
        await media_tools.on_tools_callback(update, context)
        return
    if d.startswith("pay:"):
        await q.answer()
        await premium_pay.on_pay_callback(update, context)
        return
    if d.startswith("st:"):
        await q.answer()
        await st_h.on_settings_cb(update, context)
        return
    await q.answer()
    if d == "dl":
        await q.message.reply_text("🔗 Send me a video URL to download.")
        return
    if d == "premium":
        await premium_pay.show_premium(update, context)
        return
    if d == "queue":
        from bot.handlers import user_extra
        await user_extra.on_queue(update, context)
        return
    if d == "history":
        await q.message.reply_text("🎬 Use /history for last downloads.")
        return
    if d == "help":
        from bot.handlers import help as help_h
        await help_h.handle_help(update, context)
        return
    await q.message.reply_text("Unknown action.")
