from __future__ import annotations
from telegram import Update
from telegram.ext import ContextTypes
from bot.handlers import url as url_h, media_tools, premium_pay, settings as st_h, history as hist_h
from bot.handlers.channel_wizard import on_wizard_callback
from bot.force_join import is_joined, join_keyboard

async def on_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if not q or not q.data:
        return
    d = q.data
    if await on_wizard_callback(update, context):
        try:
            await q.answer()
        except Exception:
            pass
        return
    await q.answer()

    if d.startswith("dl:"):
        await url_h.handle_download_callback(update, context)
        return
    if d.startswith("mt:"):
        await media_tools.on_tools_callback(update, context)
        return
    if d.startswith("pay:"):
        await premium_pay.on_pay_callback(update, context)
        return
    if d.startswith("st:"):
        await st_h.on_settings_cb(update, context)
        return
    if d == "fj:check":
        uid = q.from_user.id
        if await is_joined(context.bot, uid):
            try:
                await q.message.edit_text("✅ Verified! Ab link bhejo aur download karo.")
            except Exception:
                await q.message.reply_text("✅ Verified! Ab link bhejo.")
        else:
            try:
                await q.answer("❌ Abhi sab channels join nahi kiye.", show_alert=True)
            except Exception:
                pass
            try:
                await q.message.edit_reply_markup(reply_markup=join_keyboard())
            except Exception:
                pass
        return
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
        await hist_h.on_history(update, context)
        return
    if d == "help":
        from bot.handlers import help as help_h
        await help_h.handle_help(update, context)
        return
    await q.message.reply_text("Unknown action.")
