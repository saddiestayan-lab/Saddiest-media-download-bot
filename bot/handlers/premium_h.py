from __future__ import annotations
import time
from telegram import Update
from telegram.ext import ContextTypes
from bot.premium import is_premium, premium_expiry

UPI_ID = "Saddiestayan@okicici"
SUPPORT = "@qtsaddiestt"

TEXT = (
    "💎 Saddiest Premium\n\n"
    "Free limits:\n"
    "• 10 downloads / day\n"
    "• Max 720p video\n\n"
    "Premium benefits:\n"
    "• Unlimited downloads\n"
    "• Up to 1080p video\n"
    "• Priority queue\n"
    "• No watermark\n\n"
    "Price: ₹49 / month\n"
    f"UPI: {UPI_ID}\n\n"
    f"Pay karke screenshot bhej: {SUPPORT}\n"
    "Activation 5 min me ho jayega."
)


async def show_premium(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    extra = ""
    if is_premium(uid):
        exp = premium_expiry(uid)
        extra = f"\n\n✅ Aap premium ho — expiry: {time.strftime('%d-%m-%Y', time.localtime(exp))}"
    msg = update.effective_message
    if msg:
        await msg.reply_text(TEXT + extra)
