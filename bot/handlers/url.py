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
from bot.storage_b2 import upload_file, presigned_url
from bot.force_join import is_joined, join_keyboard

logger = logging.getLogger(__name__)
_URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)
HIST_FILE = os.path.join(os.getcwd(), "history.txt")
META_TIMEOUT = 25
DL_TIMEOUT = 240
MAX_DIRECT_MB = 48
MAX_B2_MB = 2000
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
        rows.append([
            InlineKeyboardButton("🔥 8K/4K Best (Doc)", callback_data=f"dl:docbest:{token}"),
            InlineKeyboardButton("🎬 2K/4K (Doc)", callback_data=f"dl:doc2160:{token}"),
        ])
        rows.append([
            InlineKeyboardButton("🎬 1440p 2K (Doc)", callback_data=f"dl:doc1440:{token}"),
            InlineKeyboardButton("🎬 1080p Best", callback_data=f"dl:1080:{token}"),
        ])
    rows.append([
        InlineKeyboardButton("📹 720p HD", callback_data=f"dl:720:{token}"),
        InlineKeyboardButton("📱 480p SD", callback_data=f"dl:480:{token}"),
    ])
    rows.append([InlineKeyboardButton("🎵 Audio Only", callback_data=f"dl:audio:{token}")])
    rows.append([InlineKeyboardButton("✖️ Cancel", callback_data="dl:cancel")])
    return InlineKeyboardMarkup(rows)


async def _send_via_b2(chat_msg, path: str, status):
    size_mb = os.path.getsize(path) / (1024 * 1024)
    if size_mb > MAX_B2_MB:
        await _safe_edit(status, f"⚠️ File {size_mb:.1f} MB — max limit {MAX_B2_MB} MB.")
        return False
    await _safe_edit(status, f"⬆️ File {size_mb:.1f} MB — B2 pe upload ho rahi hai...")
    key_name = f"{uuid.uuid4().hex[:10]}_{os.path.basename(path)}"
    key = await asyncio.to_thread(upload_file, path, key_name, "temp/")
    if not key:
        await _safe_edit(status, "⚠️ B2 upload failed. Please try again.")
        return False
    link = await asyncio.to_thread(presigned_url, key, 86400 * 3)
    if not link:
        await _safe_edit(status, "⚠️ Link generate failed.")
        return False
    await chat_msg.reply_text(
        f"✅ Ready ({size_mb:.1f} MB)\n\n"
        f"📥 Download link (3 din valid):\n{link}\n\n"
        f"Note: 50MB+ file Telegram direct upload pe nahi ja sakti, isliye B2 secure link bheja hai."
    )
    await _safe_edit(status, "✅ Done! (B2 link bheja)")
    return True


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
    if len(parts) < 3:
        return

    # allowed actions
    allowed = ("480", "720", "1080", "1440", "2160", "audio", "docbest", "doc2160", "doc1440", "doc1080")
    if action not in allowed:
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
    if not await is_joined(context.bot, uid):
        await _safe_edit(q.message, "📢 Pehle saare channels join karo, phir download karo.")
        await q.message.reply_text("📢 Join required:", reply_markup=join_keyboard())
        return

    prem = is_premium(uid)

    # Premium gating for 2K/4K/8K/doc
    prem_only = ("1080", "1440", "2160", "docbest", "doc2160", "doc1440", "doc1080")
    if action in prem_only and not prem:
        await _safe_edit(q.message, "💎 1080p/2K/4K/8K aur Document quality sirf Premium ke liye hai.\nUpgrade: /premium")
        return

    ok, rem = check_and_inc(uid, prem)
    if not ok:
        await _safe_edit(q.message, "⚠️ Daily limit reached.\nUpgrade to Premium: /premium")
        return

    is_doc = action.startswith("doc")
    if action == "audio":
        kind = "audio"
        fmt = pick_best_audio_format()
    elif is_doc:
        h = action.replace("doc", "") or "best"
        kind = h if h != "1080" else "1080"
        fmt = "video"
    else:
        kind = action
        fmt = "video"

    job_id = uuid.uuid4().hex[:10]
    add_job(job_id, uid, q.message.chat_id, q.message.message_id, url, kind)
    label = f"{action} (document)" if is_doc else action
    status = await q.message.reply_text(f"📥 Downloading {label}...")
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

    size_mb = os.path.getsize(path) / (1024 * 1024)
    file_token = uuid.uuid4().hex[:10]
    cache_file(file_token, path, uid)

    # >48MB -> B2 link (document ya video dono ke liye)
    if size_mb > MAX_DIRECT_MB:
        update_job(job_id, status="b2_upload")
        ok_b2 = await _send_via_b2(q.message, path, status)
        remove_job(job_id)
        if ok_b2:
            with open(HIST_FILE, "a") as hf:
                hf.write(f"{q.message.chat_id} | {url} | {action}\n")
        try:
            os.remove(path)
        except Exception:
            pass
        return

    update_job(job_id, status="uploading")
    await _safe_edit(status, f"⬆️ Uploading ({size_mb:.1f} MB)...")
    uploaded = False
    last_err = None
    for attempt in range(3):
        try:
            with open(path, "rb") as f:
                if action == "audio":
                    await asyncio.wait_for(
                        q.message.reply_audio(
                            audio=f, caption=os.path.basename(path)[:200],
                            read_timeout=90, write_timeout=90,
                            reply_markup=tools_keyboard(file_token),
                        ), timeout=120,
                    )
                elif is_doc:
                    await asyncio.wait_for(
                        q.message.reply_document(
                            document=f,
                            caption=f"{os.path.basename(path)[:180]}\n💎 Original quality (no Telegram compression)",
                            read_timeout=90, write_timeout=90,
                        ), timeout=120,
                    )
                else:
                    await asyncio.wait_for(
                        q.message.reply_video(
                            video=f, caption=os.path.basename(path)[:200],
                            supports_streaming=True,
                            read_timeout=90, write_timeout=90,
                            reply_markup=tools_keyboard(file_token),
                        ), timeout=120,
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
