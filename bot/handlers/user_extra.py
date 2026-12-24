from __future__ import annotations
import os, logging
from telegram import Update
from telegram.ext import ContextTypes
from bot.premium import is_premium, premium_expiry
from bot.limits import remaining
from bot.job_store import get_active_jobs, cancel_user_jobs

logger = logging.getLogger(__name__)


async def on_queue(update: Update, context: ContextTypes.DEFAULT_TYPE):
    jobs = get_active_jobs()
    if not jobs:
        if update.effective_message:
            await update.effective_message.reply_text("🔥 Live Queue\n\nAbhi koi job active nahi hai.")
        return
    lines = [f"🔥 Live Queue ({len(jobs)} active)"]
    for j in jobs[:10]:
        st = "⏳" if not j.get("cancel") else "✖️"
        lines.append(f"{st} {j['job_id'][:8]} — {j['kind']} — {j['status']}")
    if update.effective_message:
        await update.effective_message.reply_text("\n".join(lines))


async def on_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    n = cancel_user_jobs(uid)
    if update.effective_message:
        await update.effective_message.reply_text("✖️ Cancel request bhej di." if n else "✖️ Koi active download nahi hai.")


async def on_user_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    prem = is_premium(uid)
    rem = remaining(uid, prem)
    if prem:
        import time
        exp = f"\n💎 Premium expiry: {time.strftime('%d-%m-%Y', time.localtime(premium_expiry(uid)))}"
    else:
        exp = "\n💎 Plan: Free (Upgrade: /premium)"
    if update.effective_message:
        await update.effective_message.reply_text(
            f"📊 Your Usage\n\n👤 ID: {uid}\n📥 Remaining today: {rem}{exp}"
        )
