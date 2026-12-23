from __future__ import annotations
import os
from telegram import Update
from telegram.ext import ContextTypes
from bot.premium import add_premium, remove_premium, is_premium

ADMIN_ID = int(os.getenv("ADMIN_ID", "8992135882"))

async def admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    await update.message.reply_text(
        "🛠 Admin Panel\n"
        "/broadcast <text>\n"
        "/addpremium <user_id>\n"
        "/removepremium <user_id>\n"
        "/stats"
    )

async def broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    text = update.message.text.partition(" ")[2]
    if not text:
        await update.message.reply_text("Usage: /broadcast message")
        return
    await update.message.reply_text(f"📢 Broadcast queued: {text[:50]}...")

async def add_prem(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    try:
        uid = int(update.message.text.split()[1])
        add_premium(uid)
        await update.message.reply_text(f"✅ Premium added: {uid}")
    except Exception:
        await update.message.reply_text("Usage: /addpremium <user_id>")

async def rem_prem(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    try:
        uid = int(update.message.text.split()[1])
        remove_premium(uid)
        await update.message.reply_text(f"❎ Premium removed: {uid}")
    except Exception:
        await update.message.reply_text("Usage: /removepremium <user_id>")

async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    await update.message.reply_text("📊 Stats: running ✅")
