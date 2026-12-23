from __future__ import annotations

import re
import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes

from bot.downloader import (
    fetch_metadata,
    normalize_url,
    pick_best_video_format,
    pick_best_audio_format,
    MediaMeta,
)
from bot.errors import (
    DownloadFailed,
    UnsupportedSource,
    GeoRestricted,
    AgeRestricted,
)
from bot.redis_queue import enqueue_job

logger = logging.getLogger(__name__)

_YT_URL_RE = re.compile(
    r"(?:https?://)?(?:www\.|m\.)?"
    r"(?:youtube\.com/(?:watch\?v=|shorts/)|youtu\.be/)"
    r"[A-Za-z0-9_-]{11}",
    re.IGNORECASE,
)


def _extract_url(text: str) -> str | None:
    m = _YT_URL_RE.search(text or "")
    return m.group(0) if m else None


def _quality_keyboard(canonical: str) -> InlineKeyboardMarkup:
    kb = [
        [InlineKeyboardButton("🎬 Best Video", callback_data=f"dl:video:{canonical}")],
        [InlineKeyboardButton("🎵 Audio Only", callback_data=f"dl:audio:{canonical}")],
        [InlineKeyboardButton("✖️ Cancel", callback_data="dl:cancel")],
    ]
    return InlineKeyboardMarkup(kb)


async def handle_url_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    if not msg or not msg.text:
        return
    url = _extract_url(msg.text)
    if not url:
        return

    status = await msg.reply_text("🔎 Fetching metadata...")
    try:
        meta: MediaMeta = fetch_metadata(url)
    except AgeRestricted:
        await status.edit_text("🔞 This video is age-restricted and requires login.")
        return
    except GeoRestricted:
        await status.edit_text("🌍 This video is region-locked.")
        return
    except UnsupportedSource:
        await status.edit_text("❌ Couldn't fetch that link.\n\nReason: unsupported or private source.")
        return
    except DownloadFailed as e:
        await status.edit_text(f"❌ Couldn't fetch that link.\n\nReason: {e}")
        return
    except Exception:
        logger.exception("metadata fetch unexpected error")
        await status.edit_text("❌ Couldn't fetch that link.\n\nReason: unsupported or unreachable source.")
        return

    if meta.is_live:
        await status.edit_text("🔴 Live streams are not supported yet.")
        return

    context.user_data["pending_meta"] = meta
    caption = f"📺 **{meta.title}**\n👤 {meta.uploader or 'Unknown'}\n⏱️ {meta.duration}s"
    await status.edit_text(caption, parse_mode="Markdown", reply_markup=_quality_keyboard(meta.canonical_url))


async def handle_download_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    if not q or not q.data:
        return
    await q.answer()

    parts = q.data.split(":", 2)
    if len(parts) < 2:
        return
    action = parts[1]
    if action == "cancel":
        await q.edit_message_text("❎ Cancelled.")
        return
    if action not in ("video", "audio") or len(parts) < 3:
        return

    url = parts[2]
    fmt = pick_best_video_format() if action == "video" else pick_best_audio_format()
    job_id = enqueue_job(
        chat_id=q.message.chat_id,
        message_id=q.message.message_id,
        url=url,
        format_selector=fmt,
        kind=action,
    )
    await q.edit_message_text(
        f"📥 Queued ({action})...\n🆔 Job: `{job_id}`\nProgress update yahin aayega.",
        parse_mode="Markdown",
    )
