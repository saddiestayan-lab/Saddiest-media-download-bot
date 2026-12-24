from __future__ import annotations
import time, logging
from telegram import Update
from telegram.ext import ContextTypes
from bot.db import is_premium_db, premium_expiry_db, remaining_limit_db
from bot.redis_queue import list_queue, request_cancel
from bot.job_store import get_active_jobs

logger = logging.getLogger(__name__)


async def on_queue(update: Update, context: ContextTypes.DEFAULT_TYPE):
    jobs_r = list_queue(10) or []
    jobs_m = get_active_jobs() or []
    total = len(jobs_r) + len(jobs_m)
    if total == 0:
        if update.effective_message:
            await update.effective_message.reply_text("🔥 Live Queue\n\nAbhi koi job active nahi hai.")
        return
    lines = [f"🔥 Live Queue ({total} active)"]
    for j in jobs_r[:10]:
        lines.append(f"⏳ {str(j.get('job_id',''))[:8]} — {j.get('kind','video')} — queued")
    for j in jobs_m[:10]:
        st = "✖️" if j.get("cancel") else "⏳"
        lines.append(f"{st} {j['job_id'][:8]} — {j['kind']} — {j['status']}")
    if update.effective_message:
        await update.effective_message.reply_text("\n".join(lines[:15]))


async def on_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # agar channel wizard chal raha hai toh use cancel karo
    if (context.user_data or {}).get("cw"):
        context.user_data["cw"] = None
        if update.effective_message:
            await update.effective_message.reply_text("❎ Wizard cancelled.")
        return
    uid = update.effective_user.id
    n = 0
    for j in get_active_jobs():
        if j["uid"] == uid:
            request_cancel(j["job_id"])
            n += 1
    if update.effective_message:
        await update.effective_message.reply_text("✖️ Cancel request bhej di." if n else "✖️ Koi active download nahi hai.")


async def on_user_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    prem = await is_premium_db(uid)
    rem = await remaining_limit_db(uid, prem)
    if prem:
        exp = await premium_expiry_db(uid)
        exp_text = f"\n💎 Premium expiry: {time.strftime('%d-%m-%Y', time.localtime(exp))}"
    else:
        exp_text = "\n💎 Plan: Free (Upgrade: /premium)"
    if update.effective_message:
        await update.effective_message.reply_text(
            f"📊 Your Usage\n\n👤 ID: {uid}\n📥 Remaining today: {rem}{exp_text}"
        )
