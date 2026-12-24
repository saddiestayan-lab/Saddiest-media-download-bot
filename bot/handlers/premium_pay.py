from __future__ import annotations
import os, time, logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from bot.premium import add_premium, is_premium, premium_expiry

logger = logging.getLogger(__name__)
ADMIN_ID = int(os.getenv("ADMIN_ID", "8992135882"))
UPI_ID = "Saddiestayan@okicici"
SUPPORT = "@qtsaddiestt"


def premium_text(uid: int) -> str:
    extra = ""
    if is_premium(uid):
        extra = f"\n\n✅ Aap premium ho — expiry: {time.strftime('%d-%m-%Y', time.localtime(premium_expiry(uid)))}"
    return (
        "💎 Saddiest Premium\n\n"
        "Free limits:\n• 10 downloads / day\n• Max 720p video\n\n"
        "Premium benefits:\n• Unlimited downloads\n• Up to 1080p video\n• Priority queue\n• No watermark\n\n"
        f"Price: ₹49 / month\nUPI: {UPI_ID}\n\n"
        f"Pay karke screenshot bhej: {SUPPORT}\nActivation 5 min me ho jayega." + extra
    )


def pay_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ I've Paid — Send Screenshot", callback_data="pay:send")],
    ])


async def show_premium(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    msg = update.effective_message
    if msg:
        await msg.reply_text(premium_text(uid), reply_markup=pay_keyboard())


async def on_pay_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if not q or not q.data:
        return
    await q.answer()
    uid = q.from_user.id
    if q.data == "pay:send":
        context.user_data["awaiting_payment_shot"] = True
        await q.message.reply_text("📸 Screenshot bhejo. Admin verify karke premium activate kar dega.")
        return
    parts = q.data.split(":")
    if len(parts) >= 3 and parts[1] == "ok":
        try:
            uid_target = int(parts[2])
            days = int(parts[3]) if len(parts) > 3 else 30
        except Exception:
            await q.message.reply_text("Invalid.")
            return
        add_premium(uid_target, days)
        try:
            await context.bot.send_message(chat_id=uid_target, text=f"✅ Premium activated! {days} days")
        except Exception:
            pass
        try:
            await q.message.edit_text(f"✅ Approved {uid_target} for {days} days.")
        except Exception:
            pass
        return
    if len(parts) >= 3 and parts[1] == "no":
        try:
            uid_target = int(parts[2])
        except Exception:
            return
        try:
            await context.bot.send_message(chat_id=uid_target, text="❌ Payment verify nahi hua. Support: " + SUPPORT)
        except Exception:
            pass
        try:
            await q.message.edit_text(f"❌ Rejected {uid_target}.")
        except Exception:
            pass
        return


async def on_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    user = update.effective_user
    if not msg or not msg.photo or not user:
        return
    if not context.user_data.get("awaiting_payment_shot"):
        return
    context.user_data["awaiting_payment_shot"] = False
    uid = user.id
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ Approve 30d", callback_data=f"pay:ok:{uid}:30"),
         InlineKeyboardButton("❌ Reject", callback_data=f"pay:no:{uid}")]
    ])
    caption = f"💳 Payment screenshot\n👤 {user.first_name or 'Unknown'}\n🆔 {uid}\n🏷️ @{user.username or 'none'}"
    try:
        await context.bot.send_photo(chat_id=ADMIN_ID, photo=msg.photo[-1].file_id, caption=caption, reply_markup=kb)
    except Exception as e:
        logger.warning("admin forward fail: %s", e)
    await msg.reply_text("📨 Screenshot admin ko bhej diya. Approval ke baad premium activate ho jayega.")
