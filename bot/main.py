from __future__ import annotations
import asyncio, logging, os, time
from telegram import (
    Update, BotCommand, BotCommandScopeChat, BotCommandScopeDefault, MenuButtonCommands
)
from telegram.ext import (
    ApplicationBuilder, MessageHandler, CallbackQueryHandler,
    CommandHandler, filters, ContextTypes,
)
from telegram.request import HTTPXRequest

from bot.config import load_config
from bot.logger import setup_logging
from bot.middleware import RateLimiter
from bot.db import init_db, log_error_db
from bot.state_sync import restore_state, backup_state
from bot.job_store import cleanup_expired, log_error
from bot.handlers.channel_wizard import start_wizard
from bot.handlers import (
    start, help as help_h, message as msg_h, callbacks,
    history as hist_h, admin as admin_h, premium_pay,
    settings as st_h, user_extra, overview as ov_h,
)

log = setup_logging("INFO")

async def on_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await start.handle_start(update, context)

async def on_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await help_h.handle_help(update, context)

async def on_history(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await hist_h.on_history(update, context)

async def on_premium(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await premium_pay.show_premium(update, context)

async def on_settings(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await st_h.on_settings(update, context)

async def on_queue(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await user_extra.on_queue(update, context)

async def on_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await user_extra.on_cancel(update, context)

async def on_mystats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await user_extra.on_user_stats(update, context)

async def on_error(update, context: ContextTypes.DEFAULT_TYPE):
    log.exception("handler_error", exc_info=context.error)
    try:
        log_error(str(context.error), "handler")
        await log_error_db(str(context.error), "handler")
    except Exception:
        pass

async def _cleanup_loop():
    while True:
        try:
            cleanup_expired(3600)
            tmp = os.path.join(os.getcwd(), "temp")
            if os.path.isdir(tmp):
                now = time.time()
                for f in os.listdir(tmp):
                    p = os.path.join(tmp, f)
                    try:
                        if os.path.isfile(p) and now - os.path.getmtime(p) > 7200:
                            os.remove(p)
                    except Exception:
                        pass
        except Exception:
            pass
        await asyncio.sleep(1800)

async def _state_backup_loop():
    while True:
        try:
            await asyncio.sleep(20)
            await asyncio.to_thread(backup_state)
        except Exception:
            pass

async def _post_init(app):
    try:
        await asyncio.to_thread(restore_state)
    except Exception as e:
        log.warning("state restore error: %s", e)
    try:
        await init_db()
    except Exception as e:
        log.warning("db init error: %s", e)

    try:
        user_cmds = [
            BotCommand("start", "Start the bot"),
            BotCommand("help", "How to use"),
            BotCommand("premium", "Premium plans"),
            BotCommand("history", "My downloads"),
            BotCommand("queue", "Live queue"),
            BotCommand("cancel", "Cancel current download"),
            BotCommand("mystats", "My usage"),
            BotCommand("settings", "Settings"),
        ]
        admin_cmds = user_cmds + [
            BotCommand("admin", "Admin panel"),
            BotCommand("overview", "Full A-Z stats"),
            BotCommand("stats", "Quick stats"),
            BotCommand("broadcast", "Broadcast message"),
            BotCommand("addpremium", "Add premium"),
            BotCommand("removepremium", "Remove premium"),
            BotCommand("ban", "Ban user"),
            BotCommand("unban", "Unban user"),
            BotCommand("errors", "Recent errors"),
            BotCommand("maintenance", "Maintenance on/off"),
            BotCommand("channels", "Force join channels"),
            BotCommand("setchannel", "Add channel wizard"),
            BotCommand("setchatid", "Set channel chat_id"),
            BotCommand("delchannel", "Delete channel"),
            BotCommand("forcejoin", "Force join on/off"),
        ]
        await app.bot.set_my_commands(user_cmds, scope=BotCommandScopeDefault())
        admin_id = int(os.getenv("ADMIN_ID", "8992135882"))
        try:
            await app.bot.set_my_commands(admin_cmds, scope=BotCommandScopeChat(chat_id=admin_id))
        except Exception as e:
            log.warning("admin menu scope fail: %s", e)
        await app.bot.set_chat_menu_button(menu_button=MenuButtonCommands())
        log.info("menus set: users=%d, admin=%d", len(user_cmds), len(admin_cmds))
    except Exception as e:
        log.warning("menu setup fail: %s", e)

    asyncio.create_task(_cleanup_loop())
    asyncio.create_task(_state_backup_loop())

def _build_app(cfg):
    req = HTTPXRequest(connection_pool_size=8, connect_timeout=30.0, read_timeout=180.0, write_timeout=180.0, pool_timeout=30.0)
    get_updates_req = HTTPXRequest(connection_pool_size=4, connect_timeout=30.0, read_timeout=60.0, write_timeout=60.0, pool_timeout=30.0)
    app = (
        ApplicationBuilder()
        .token(cfg.bot_token)
        .request(req)
        .get_updates_request(get_updates_req)
        .post_init(_post_init)
        .build()
    )
    app.bot_data["config"] = cfg
    app.bot_data["limiter"] = RateLimiter()

    app.add_handler(CommandHandler("start", on_start))
    app.add_handler(CommandHandler("help", on_help))
    app.add_handler(CommandHandler("history", on_history))
    app.add_handler(CommandHandler("premium", on_premium))
    app.add_handler(CommandHandler("settings", on_settings))
    app.add_handler(CommandHandler("queue", on_queue))
    app.add_handler(CommandHandler("cancel", on_cancel))
    app.add_handler(CommandHandler("mystats", on_mystats))

    app.add_handler(CommandHandler("admin", admin_h.admin_panel))
    app.add_handler(CommandHandler("overview", ov_h.on_overview))
    app.add_handler(CommandHandler("stats", admin_h.stats))
    app.add_handler(CommandHandler("broadcast", admin_h.broadcast))
    app.add_handler(CommandHandler("addpremium", admin_h.add_prem))
    app.add_handler(CommandHandler("removepremium", admin_h.rem_prem))
    app.add_handler(CommandHandler("ban", admin_h.ban_user))
    app.add_handler(CommandHandler("unban", admin_h.unban_user))
    app.add_handler(CommandHandler("errors", admin_h.show_errors))
    app.add_handler(CommandHandler("maintenance", admin_h.maintenance))
    app.add_handler(CommandHandler("channels", admin_h.channels_cmd))
    app.add_handler(CommandHandler("setchannel", start_wizard))
    app.add_handler(CommandHandler("setchatid", admin_h.setchatid_cmd))
    app.add_handler(CommandHandler("delchannel", admin_h.delchannel_cmd))
    app.add_handler(CommandHandler("forcejoin", admin_h.forcejoin_cmd))

    app.add_handler(CallbackQueryHandler(callbacks.on_callback))
    app.add_handler(MessageHandler(filters.PHOTO, premium_pay.on_photo))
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
            app.run_polling(drop_pending_updates=False, allowed_updates=Update.ALL_TYPES, close_loop=False)
        except KeyboardInterrupt:
            break
        except Exception as e:
            log.warning("network/runtime error: %s — retrying in 10s", e)
            time.sleep(10)

if __name__ == "__main__":
    main()
