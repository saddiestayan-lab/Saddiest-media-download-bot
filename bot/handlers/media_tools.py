from __future__ import annotations
import os, asyncio, logging, uuid, subprocess, json
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from bot.job_store import get_cached_file
from bot.storage_b2 import upload_file, presigned_url
from bot import processor
from bot.watermark_remove import remove_moving_watermark_cv, _detect_corner_roi

logger = logging.getLogger(__name__)
MAX_UPLOAD_MB = 48
UPLOAD_TIMEOUT = 90


def tools_keyboard(token: str):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🗜️ Compress", callback_data=f"mt:comp:{token}"),
         InlineKeyboardButton("🎵 Audio", callback_data=f"mt:audio:{token}")],
        [InlineKeyboardButton("✂️ Trim 15s", callback_data=f"mt:trim:{token}"),
         InlineKeyboardButton("🎞️ GIF", callback_data=f"mt:gif:{token}")],
        [InlineKeyboardButton("📸 Screenshot", callback_data=f"mt:shot:{token}"),
         InlineKeyboardButton("💧 Watermark", callback_data=f"mt:wm:{token}")],
        [InlineKeyboardButton("🧽 AI Remove Watermark", callback_data=f"mt:delogo:{token}")],
    ])


def _delogo_run(src, out):
    import cv2
    cap = cv2.VideoCapture(src)
    ok, f = cap.read()
    cap.release()
    if ok and f is not None:
        x, y, w, h = _detect_corner_roi(f)
        return remove_moving_watermark_cv(src, out, roi=(x, y, w, h))
    raise RuntimeError("No video frame")


async def on_tools_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if not q or not q.data:
        return
    await q.answer()
    parts = q.data.split(":", 2)
    if len(parts) < 3:
        return
    op, token = parts[1], parts[2]
    rec = get_cached_file(token)
    if not rec or not os.path.exists(rec.get("path", "")):
        await q.message.reply_text("⚠️ File expired. Link dobara bhejo.")
        return
    src = rec["path"]
    out_dir = os.path.join(os.getcwd(), "temp")
    os.makedirs(out_dir, exist_ok=True)
    base = os.path.splitext(os.path.basename(src))[0]
    status = await q.message.reply_text("🛠️ Processing...")
    kind = "video"
    out = ""
    try:
        if op == "comp":
            out = os.path.join(out_dir, f"{base}_c.mp4")
            await asyncio.wait_for(asyncio.to_thread(processor.compress, src, out, 28), timeout=180)
            try:
                if os.path.getsize(out) >= os.path.getsize(src):
                    os.remove(out)
                    out = src
            except Exception:
                pass
        elif op == "audio":
            out = os.path.join(out_dir, f"{base}.mp3")
            await asyncio.wait_for(asyncio.to_thread(processor.extract_audio, src, out), timeout=120)
            kind = "audio"
        elif op == "trim":
            out = os.path.join(out_dir, f"{base}_t.mp4")
            await asyncio.wait_for(asyncio.to_thread(processor.trim, src, "0", "15", out), timeout=120)
        elif op == "gif":
            out = os.path.join(out_dir, f"{base}.gif")
            await asyncio.wait_for(asyncio.to_thread(processor.to_gif, src, out), timeout=120)
            kind = "photo"
        elif op == "shot":
            out = os.path.join(out_dir, f"{base}.jpg")
            await asyncio.wait_for(asyncio.to_thread(processor.screenshot, src, "00:00:01", out), timeout=60)
            kind = "photo"
        elif op == "wm":
            out = os.path.join(out_dir, f"{base}_w.mp4")
            await asyncio.wait_for(asyncio.to_thread(processor.watermark, src, "Saddiest Media DW", out), timeout=120)
        elif op == "delogo":
            out = os.path.join(out_dir, f"{base}_clean.mp4")
            await asyncio.wait_for(asyncio.to_thread(_delogo_run, src, out), timeout=300)
        else:
            await status.edit_text("❌ Unknown tool.")
            return
    except asyncio.TimeoutError:
        await status.edit_text("⏱️ Processing timed out.")
        return
    except Exception as e:
        logger.exception("tool fail: %s", e)
        await status.edit_text("⚠️ Couldn't process this file. Try again.")
        return

    if not out or not os.path.exists(out):
        await status.edit_text("⚠️ Processing failed.")
        return

    size_mb = os.path.getsize(out) / (1024 * 1024)
    if size_mb > MAX_UPLOAD_MB:
        await status.edit_text(f"⬆️ File {size_mb:.1f} MB — B2 pe upload ho rahi hai...")
        key_name = f"{uuid.uuid4().hex[:10]}_{os.path.basename(out)}"
        key = await asyncio.to_thread(upload_file, out, key_name, "temp/")
        if key:
            link = await asyncio.to_thread(presigned_url, key, 86400 * 3)
            if link:
                await q.message.reply_text(f"✅ Result ready ({size_mb:.1f} MB)\n\n📥 Link (3 din valid):\n{link}")
                await status.edit_text("✅ Done! (B2 link bheja)")
            else:
                await status.edit_text("⚠️ Link generate failed.")
        else:
            await status.edit_text("⚠️ B2 upload failed.")
        if out != src:
            try:
                os.remove(out)
            except Exception:
                pass
        return

    await status.edit_text(f"⬆️ Uploading ({size_mb:.1f} MB)...")
    try:
        with open(out, "rb") as f:
            if kind == "video":
                await asyncio.wait_for(
                    q.message.reply_video(video=f, caption=f"🛠️ {op} result", supports_streaming=True, read_timeout=60, write_timeout=UPLOAD_TIMEOUT),
                    timeout=UPLOAD_TIMEOUT + 15,
                )
            elif kind == "audio":
                await asyncio.wait_for(
                    q.message.reply_audio(audio=f, caption=f"🛠️ {op} result", read_timeout=60, write_timeout=UPLOAD_TIMEOUT),
                    timeout=UPLOAD_TIMEOUT + 15,
                )
            else:
                await asyncio.wait_for(
                    q.message.reply_photo(photo=f, caption=f"🛠️ {op} result", read_timeout=60, write_timeout=UPLOAD_TIMEOUT),
                    timeout=UPLOAD_TIMEOUT + 15,
                )
        await status.edit_text("✅ Done!")
    except asyncio.TimeoutError:
        await status.edit_text("⚠️ Upload timed out.")
    except Exception as e:
        logger.exception("tool upload fail: %s", e)
        await status.edit_text("⚠️ Upload failed. Please try again.")
    finally:
        if out and out != src and os.path.exists(out):
            try:
                os.remove(out)
            except Exception:
                pass
