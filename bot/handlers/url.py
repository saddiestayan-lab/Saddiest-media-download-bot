from __future__ import annotations
import re, os, asyncio, logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from bot.downloader import fetch_metadata, download_media, pick_best_video_format, pick_best_audio_format
from bot.errors import DownloadFailed, UnsupportedSource, GeoRestricted, AgeRestricted

logger = logging.getLogger(__name__)
_URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)
HIST_FILE = os.path.join(os.getcwd(), "history.txt")

def _extract_url(text: str):
    m = _URL_RE.search(text or "")
    return m.group(0) if m else None

def _keyboard(url: str):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🎬 Best Video", callback_data=f"dl:video:{url}")],
        [InlineKeyboardButton("🎵 Audio Only", callback_data=f"dl:audio:{url}")],
        [InlineKeyboardButton("✖️ Cancel", callback_data="dl:cancel")],
    ])

async def handle_url_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    if not msg or not msg.text: return
    url = _extract_url(msg.text)
    if not url:
        await msg.reply_text("❌ Invalid URL.")
        return
    status = await msg.reply_text("🔎 Fetching metadata...")
    try:
        meta = await asyncio.to_thread(fetch_metadata, url)
    except AgeRestricted:
        await status.edit_text("🔞 Age-restricted."); return
    except GeoRestricted:
        await status.edit_text("🌍 Region-locked."); return
    except UnsupportedSource:
        await status.edit_text("❌ Unsupported or private URL."); return
    except DownloadFailed as e:
        await status.edit_text(f"❌ {e}"); return
    except Exception:
        logger.exception("meta fail")
        await status.edit_text("❌ Couldn't fetch."); return
    if meta.is_live:
        await status.edit_text("🔴 Live not supported."); return
    caption = f"📺 **{meta.title}**\n👤 {meta.uploader or 'Unknown'}\n⏱️ {meta.duration}s"
    await status.edit_text(caption, parse_mode="Markdown", reply_markup=_keyboard(meta.canonical_url))

async def handle_download_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if not q or not q.data: return
    await q.answer()
    parts = q.data.split(":", 2)
    if len(parts) < 2: return
    action = parts[1]
    if action == "cancel":
        await q.edit_message_text("❎ Cancelled."); return
    if action not in ("video", "audio") or len(parts) < 3: return
    url = parts[2]
    fmt = pick_best_video_format() if action == "video" else pick_best_audio_format()
    status = await q.edit_message_text("📥 Downloading...")
    out_dir = os.path.join(os.getcwd(), "temp"); os.makedirs(out_dir, exist_ok=True)
    try:
        path = await asyncio.to_thread(download_media, url, out_dir, fmt, None, action)
    except Exception as e:
        logger.exception("dl fail")
        await status.edit_text(f"❌ Download failed: {e}"); return
    size_mb = os.path.getsize(path)/(1024*1024)
    await status.edit_text(f"⬆️ Uploading ({size_mb:.1f} MB)...")
    try:
        with open(path, "rb") as f:
            if action == "audio":
                await q.message.reply_audio(audio=f, caption=os.path.basename(path))
            else:
                await q.message.reply_video(video=f, caption=os.path.basename(path), supports_streaming=True)
        await status.edit_text("✅ Done!")
        with open(HIST_FILE, "a") as hf:
            hf.write(f"{q.message.chat_id} | {url} | {action}\n")
    except Exception as e:
        logger.exception("upload fail")
        await status.edit_text(f"❌ Upload failed: {e}")
    finally:
        try: os.remove(path)
        except Exception: pass
