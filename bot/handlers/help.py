from telegram import Update
from telegram.ext import ContextTypes

HELP_TEXT = (
    "📖 *SADDIEST MEDIA DW — Guide*\n\n"
    "*How to use:*\n"
    "1. Send any video link\n"
    "2. Pick quality\n"
    "3. File arrives here\n\n"
    "*Commands:*\n"
    "/start — main menu\n"
    "/help — this message\n"
    "/history — last downloads\n"
    "/settings — quality, format\n"
    "/queue — live jobs\n"
    "/cancel — abort current job\n"
    "/stats — your usage\n"
    "/premium — plans\n\n"
    "*Limits:* 5/min · 30/hour · 20/day"
)

async def handle_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(HELP_TEXT, parse_mode="Markdown")
