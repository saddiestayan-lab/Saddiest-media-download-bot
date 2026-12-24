from __future__ import annotations
import logging
import time
from telegram import Update
from telegram.ext import (
    ApplicationBuilder, MessageHandler, CallbackQueryHandler, CommandHandler, filters, ContextTypes
)
from telegram.request import HTTPXRequest
from bot.config import load_config
from bot.logger import setup_logging
from bot.middleware import RateLimiter
from bot.handlers import start, help as help_h, message as msg_h, callbacks, history as hist_h, admin as admin_h, premium_h, settings as st_h, user_extra

log = setup_logging("INFO")

async def on_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await start.handle_start(update, context)

async def on_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await help_h.handle_help(update, context)

async def on_history(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await hist_h.on_history(update, context)

async def on_premium(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await premium_h.show_premium(update, context)

async def on_settings(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await st_h.on_settings(update, context)

async def on_error(update, context: ContextTypes.DEFAULT_TYPE):
    log.exception("handler_error", exc_info=context.error)

def _build_app(cfg):
    req = HTTPXRequest(
        connection_pool_size=8,
        connect_timeout=30.0,
        read_timeout=300.0,
        write_timeout=300.0,
        pool_timeout=30.0,
    )
    get_updates_req = HTTPXRequest(
        connection_pool_size=4,
        connect_timeout=30.0,
        read_timeout=60.0,
        write_timeout=60.0,
        pool_timeout=30.0,
    )
    app = (
        ApplicationBuilder()
        .token(cfg.bot_token)
        .request(req)
        .get_updates_request(get_updates_req)
        .build()
    )
    app.bot_data["config"] = cfg
    app.bot_data["limiter"] = RateLimiter()
    async def on_queue(update: Update, context: ContextTypes.DEFAULT_TYPE):
        await user_extra.on_queue(update, context)

    async def on_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
        await user_extra.on_cancel(update, context)

    async def on_my_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
        await user_extra.on_user_stats(update, context)

    app.add_handler(CommandHandler("start", on_start))
    app.add_handler(CommandHandler("queue", on_queue))
    app.add_handler(CommandHandler("cancel", on_cancel))
    app.add_handler(CommandHandler("mystats", on_my_stats))
    app.add_handler(CommandHandler("help", on_help))
    app.add_handler(CommandHandler("history", on_history))
    app.add_handler(CommandHandler("premium", on_premium))
    app.add_handler(CommandHandler("settings", on_settings))
    app.add_handler(CommandHandler("admin", admin_h.admin_panel))
    app.add_handler(CommandHandler("broadcast", admin_h.broadcast))
    app.add_handler(CommandHandler("addpremium", admin_h.add_prem))
    app.add_handler(CommandHandler("removepremium", admin_h.rem_prem))
    app.add_handler(CommandHandler("stats", admin_h.stats))
    app.add_handler(CommandHandler("ban", admin_h.ban_user))
    app.add_handler(CommandHandler("unban", admin_h.unban_user))
    app.add_handler(CommandHandler("errors", admin_h.show_errors))
    app.add_handler(CommandHandler("maintenance", admin_h.maintenance))

    app.add_handler(CallbackQueryHandler(callbacks.on_callback))
    app.add_handler(MessageHandler(filters.ALL, msg_h.on_message))
    app.add_error_handler(on_error)
    return app

def main():
    cfg = load_config()
    log.info("bot starting", extra={"cmd": "boot"})
    attempt = 0
    while True:
        attempt += 1
        try:
            log.info("starting attempt %d", attempt)
            app = _build_app(cfg)
            app.run_polling(drop_pending_updates=True, allowed_updates=Update.ALL_TYPES, close_loop=False)
            log.info("polling stopped cleanly, restarting...")
        except KeyboardInterrupt:
            log.info("stopped by user")
            break
        except Exception as e:
            log.warning("network/runtime error: %s — retrying in 10s", e)
            time.sleep(10)

if __name__ == "__main__":
    main()
