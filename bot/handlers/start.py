from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes

async def handle_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("⚡ Download Video", callback_data="dl")],
        [InlineKeyboardButton("💎 Upgrade Premium", callback_data="premium")],
        [InlineKeyboardButton("🔥 Live Queue", callback_data="queue"),
         InlineKeyboardButton("🎬 History", callback_data="history")],
        [InlineKeyboardButton("📖 Help", callback_data="help")],
    ])
    await update.message.reply_text(
        "👋 *Hlw cutie!*\n"
        "I'm a media downloader bot by *Saddiest Era* 🌸\n"
        "👑 *Owner:* @qtsaddiestt\n\n"
        "📥 *Just send me a video URL*\n"
        "📤 *I'll send you the video*\n\n"
        "✨ *Features*\n"
        "⚡ 1800+ sites supported\n"
        "💾 1 MB to 2 GB files supported (B2 link)\n\n"
        "🌙 *Saddiest Media DW* — fast, clean, unlimited.",
        reply_markup=kb,
        parse_mode="Markdown"
    )
