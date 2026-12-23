from telegram import Update
from telegram.ext import (
    ApplicationBuilder, MessageHandler, CallbackQueryHandler, CommandHandler, filters, ContextTypes
)
from bot.config import load_config
from bot.logger import setup_logging
from bot.middleware import RateLimiter
from bot.handlers import start, help as help_h, message as msg_h, callbacks, history as hist_h, admin as admin_h

log = setup_logging("INFO")

async def on_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await start.handle_start(update, context)

async def on_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await help_h.handle_help(update, context)

async def on_history(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await hist_h.on_history(update, context)

async def on_error(update, context: ContextTypes.DEFAULT_TYPE):
    log.exception("handler_error", exc_info=context.error)

def main():
    cfg = load_config()
    log.info("bot starting", extra={"cmd": "boot"})
    app = ApplicationBuilder().token(cfg.bot_token).build()
    app.bot_data["config"] = cfg
    app.bot_data["limiter"] = RateLimiter()
    app.add_handler(CommandHandler("start", on_start))
    app.add_handler(CommandHandler("help", on_help))
    app.add_handler(CommandHandler("history", on_history))
    app.add_handler(CommandHandler("admin", admin_h.admin_panel))
    app.add_handler(CommandHandler("broadcast", admin_h.broadcast))
    app.add_handler(CommandHandler("addpremium", admin_h.add_prem))
    app.add_handler(CommandHandler("removepremium", admin_h.rem_prem))
    app.add_handler(CommandHandler("stats", admin_h.stats))
    app.add_handler(CallbackQueryHandler(callbacks.on_callback))
    app.add_handler(MessageHandler(filters.ALL, msg_h.on_message))
    app.add_error_handler(on_error)
    app.run_polling()

if __name__ == "__main__":
    main()
