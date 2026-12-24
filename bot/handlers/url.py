from __future__ import annotations
import re, os, asyncio, logging, hashlib, uuid
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from bot.downloader import fetch_metadata, download_media, pick_best_audio_format
from bot.errors import DownloadFailed, UnsupportedSource, GeoRestricted, AgeRestricted
from bot.premium import is_premium
from bot.limits import check_and_inc, remaining
from bot.handlers.admin import is_banned, is_maintenance
from bot.job_store import add_job, update_job, remove_job, is_cancelled, cache_file, log_error
from bot.handlers.media_tools import tools_keyboard

logger = logging.getLogger(__name__)
_URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)
HIST_FILE = os.path.join(os.getcwd(), "history.txt")
META_TIMEOUT = 25
DL_TIMEOUT = 180
_URL_CACHE: dict[str, str] = {}


def _friendly_error(err: Exception) -> str:
    msg = str(err).lower()
    if any(k in msg for k in ("403", "forbidden", "sign in", "not a bot", "login", "blocked")):
        return "⚠️ Server is busy right now.\nPlease try again in a few minutes."
    if any(k in msg for k in ("timeout", "timed out")):
        return "⏱️ Request timed out.\nPlease try again."
    if "age" in msg:
        return "🔞 This content is age-restricted and cannot be downloaded."
    if any(k in msg for k in ("geo", "region", "country")):
        return "🌍 This content is region-locked."
    if any(k in msg for k in ("private", "unavailable", "unsupported", "not available")):
        return "❌ This link is private or not supported."
    if any(k in msg for k in ("format", "no video", "no audio")):
        return "⚠️ Media format is not available for this link."
    return "⚠️ Couldn't process this link right now.\nPlease try again later."


async def _safe_edit(msg, text: str):
    try:
        await msg.edit_text(text[:1000])
    except Exception:
        pass


def _extract_url(text: str):
    m = _URL_RE.search(text or "")
    return m.group(0) if m else None


def _short_token(url: str) -> str:
    tok = hashlib.md5(url.encode("utf-8")).hexdigest()[:10]
    _URL_CACHE[tok] = url
    return tok


def _quality_keyboard(token: str, prem: bool):
    rows = []
    if prem:
        rows.append([InlineKeyboardButton("🎬 1080p Best Video", callback_data=f"dl:1080:{token}")])
    rows.append([
        InlineKeyboardButton("📹 720p HD", callback_data=f"dl:720:{token}"),
        InlineKeyboardButton("📱 480p SD", callback_data=f"dl:480:{token}"),
    ])
    rows.append([InlineKeyboardButton("🎵 Audio Only", callback_data=f"dl:audio:{token}")])
    rows.append([InlineKeyboardButton("✖️ Cancel", callback_data="dl:cancel")])
    return InlineKeyboardMarkup(rows)


async def handle_url_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    if not msg or not msg.text:
        return
    uid = update.effective_user.id if update.effective_user else 0
    if is_banned(uid):
        await msg.reply_text("🚫 You are banned.")
        return
    url = _extract_url(msg.text)
    if not url:
        await msg.reply_text("❌ Invalid URL.")
        return
    status = await msg.reply_text("🔎 Fetching metadata...")
    try:
        meta = await asyncio.wait_for(asyncio.to_thread(fetch_metadata, url), timeout=META_TIMEOUT)
    except asyncio.TimeoutError:
        log_error("metadata timeout", "url")
        await _safe_edit(status, "⏱️ Request timed out.\nPlease try again.")
        return
    except AgeRestricted:
        await _safe_edit(status, "🔞 This content is age-restricted.")
        return
    except GeoRestricted:
        await _safe_edit(status, "🌍 This content is region-locked.")
        return
    except UnsupportedSource:
        await _safe_edit(status, "❌ This link is private or not supported.")
        return
    except DownloadFailed as e:
        log_error(str(e), "url")
        await _safe_edit(status, _friendly_error(e))
        return
    except Exception as e:
        logger.exception("meta unexpected")
        log_error(str(e), "url")
        await _safe_edit(status, "⚠️ Couldn't process this link right now.\nPlease try again later.")
        return
    if meta.is_live:
        await _safe_edit(status, "🔴 Live streams are not supported.")
        return
    token = _short_token(meta.canonical_url)
    prem = is_premium(uid)
    caption = f"📺 {meta.title}\n👤 {meta.uploader or 'Unknown'}\n⏱️ {meta.duration}s\n\n👇 Quality select karo:"
    await status.edit_text(caption[:1000], reply_markup=_quality_keyboard(token, prem))


async def handle_download_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if not q or not q.data:
        return
    await q.answer()
    parts = q.data.split(":", 2)
    if len(parts) < 2:
        return
    action = parts[1]
    if action == "cancel":
        await _safe_edit(q.message, "❎ Cancelled.")
        return
    if action not in ("1080", "720", "480", "audio") or len(parts) < 3:
        return
    key = parts[2]
    url = _URL_CACHE.get(key) or key
    uid = q.from_user.id
    if is_banned(uid):
        await _safe_edit(q.message, "🚫 You are banned.")
        return
    if is_maintenance() and uid != 8992135882:
        await _safe_edit(q.message, "🔧 Bot is under maintenance. Please try again later.")
        return
    prem = is_premium(uid)
    if action == "1080" and not prem:
        await _safe_edit(q.message, "💎 1080p Best Video sirf Premium ke liye hai.\nUpgrade: /premium")
        return
    ok, rem = check_and_inc(uid, prem)
    if not ok:
        await _safe_edit(q.message, "⚠️ Daily limit reached.\nUpgrade to Premium: /premium")
        return

    kind = "audio" if action == "audio" else action
    fmt = pick_best_audio_format() if action == "audio" else "video"
    job_id = uuid.uuid4().hex[:10]
    add_job(job_id, uid, q.message.chat_id, q.message.message_id, url, kind)
    status = await q.message.reply_text(f"📥 Downloading ({action})...")
    out_dir = os.path.join(os.getcwd(), "temp")
    os.makedirs(out_dir, exist_ok=True)

    def hook(d):
        if is_cancelled(job_id):
            raise RuntimeError("Cancelled by user")

    try:
        path = await asyncio.wait_for(
            asyncio.to_thread(download_media, url, out_dir, fmt, hook, kind),
            timeout=DL_TIMEOUT,
        )
    except asyncio.TimeoutError:
        update_job(job_id, status="timeout")
        remove_job(job_id)
        log_error("download timeout", "url")
        await _safe_edit(status, "⏱️ Download timed out.\nPlease try again.")
        return
    except Exception as e:
        remove_job(job_id)
        if "cancelled by user" in str(e).lower():
            await _safe_edit(status, "✖️ Cancelled.")
            return
        logger.exception("download failed")
        log_error(str(e), "url")
        await _safe_edit(status, _friendly_error(e))
        return

    if not path or not os.path.exists(path):
        remove_job(job_id)
        await _safe_edit(status, "⚠️ Couldn't download this media right now.\nPlease try again later.")
        return

    update_job(job_id, status="uploading")
    size_mb = os.path.getsize(path) / (1024 * 1024)
    await _safe_edit(status, f"⬆️ Uploading ({size_mb:.1f} MB)...")

    file_token = uuid.uuid4().hex[:10]
    cache_file(file_token, path, uid)
    uploaded = False
    last_err = None
    for attempt in range(3):
        try:
            with open(path, "rb") as f:
                if action == "audio":
                    await asyncio.wait_for(
                        q.message.reply_audio(
                            audio=f,
                            caption=os.path.basename(path)[:200],
                            read_timeout=90, write_timeout=90,
                            reply_markup=tools_keyboard(file_token),
                        ),
                        timeout=120,
                    )
                else:
                    await asyncio.wait_for(
                        q.message.reply_video(
                            video=f,
                            caption=os.path.basename(path)[:200],
                            supports_streaming=True,
                            read_timeout=90, write_timeout=90,
                            reply_markup=tools_keyboard(file_token),
                        ),
                        timeout=120,
                    )
            uploaded = True
            break
        except Exception as e:
            last_err = e
            logger.warning("upload attempt %d failed: %s", attempt + 1, str(e)[:150])
            await asyncio.sleep(3)

    remove_job(job_id)
    if uploaded:
        await _safe_edit(status, f"✅ Done! (remaining today: {remaining(uid, prem)})")
        with open(HIST_FILE, "a") as hf:
            hf.write(f"{q.message.chat_id} | {url} | {action}\n")
    else:
        log_error(str(last_err), "upload")
        await _safe_edit(status, "⚠️ Upload failed due to network issue.\nPlease try again.")
