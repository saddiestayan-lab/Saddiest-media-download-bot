from __future__ import annotations
import os, logging
from telegram import Update
from telegram.ext import ContextTypes
from bot.premium import is_premium, premium_expiry
from bot.limits import remaining
from bot.processor import extract_audio, compress, trim, screenshot, watermark, to_gif

logger = logging.getLogger(__name__)
HIST_FILE = os.path.join(os.getcwd(), "history.txt")


async def on_queue(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    if msg:
        await msg.reply_text("🔥 Live Queue\n\nAbhi koi job pending nahi hai.\nLink bhejo aur download shuru karo.")


async def on_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    if msg:
        await msg.reply_text("✖️ Abhi koi active download nahi hai.")


async def on_user_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    prem = is_premium(uid)
    rem = remaining(uid, prem)
    exp_text = ""
    if prem:
        import time
        exp_text = f"\n💎 Premium expiry: {time.strftime('%d-%m-%Y', time.localtime(premium_expiry(uid)))}"
    else:
        exp_text = "\n💎 Plan: Free (Upgrade: /premium)"
    if update.effective_message:
        await update.effective_message.reply_text(
            f"📊 Your Usage\n\n👤 ID: {uid}\n"
            f"📥 Remaining today: {rem}\n"
            f"{exp_text}"
        )


async def on_audio_extract(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text("🎵 Audio Only button link ke niche milega — link bhejo.")


async def on_compress(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text("🗜️ Video compress karne ke liye pehle video download karo, phir /compress reply karo.")
