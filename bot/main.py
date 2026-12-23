from telegram import Update
from telegram.ext import (
    ApplicationBuilder, MessageHandler, CallbackQueryHandler, filters, ContextTypes
)
from bot.config import load_config
from bot.logger import setup_logging
from bot.middleware import RateLimiter
from bot.router import ROUTER
from bot.handlers import start, help as help_h, message as msg_h, callbacks

log = setup_logging("INFO")

ROUTER.command("start")(start.handle_start)
ROUTER.command("help")(help_h.handle_help)

async def on_error(update, context: ContextTypes.DEFAULT_TYPE):
    log.exception("handler_error", exc_info=context.error)

def main():
    cfg = load_config()
    log.info("bot starting", extra={"cmd": "boot"})
    app = ApplicationBuilder().token(cfg.bot_token).build()
    app.bot_data["config"] = cfg
    app.bot_data["limiter"] = RateLimiter()
    app.add_error_handler(on_error)
    app.add_handler(CallbackQueryHandler(callbacks.on_callback))
    app.add_handler(MessageHandler(filters.ALL, msg_h.on_message))
    app.run_polling()

if __name__ == "__main__":
    main()
