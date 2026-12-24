from __future__ import annotations
import os, asyncio, logging, subprocess, json
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from bot.job_store import get_cached_file
from bot import processor

logger = logging.getLogger(__name__)


def tools_keyboard(token: str):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🗜️ Compress", callback_data=f"mt:comp:{token}"),
         InlineKeyboardButton("🎵 Audio", callback_data=f"mt:audio:{token}")],
        [InlineKeyboardButton("✂️ Trim 15s", callback_data=f"mt:trim:{token}"),
         InlineKeyboardButton("🎞️ GIF", callback_data=f"mt:gif:{token}")],
        [InlineKeyboardButton("📸 Screenshot", callback_data=f"mt:shot:{token}"),
         InlineKeyboardButton("💧 Watermark", callback_data=f"mt:wm:{token}")],
        [InlineKeyboardButton("🧽 Remove Watermark", callback_data=f"mt:delogo:{token}")],
    ])


def _probe_dims(path: str):
    try:
        r = subprocess.run(["ffprobe", "-v", "quiet", "-print_format", "json", "-show_streams", path], capture_output=True, text=True)
        d = json.loads(r.stdout or "{}")
        for s in d.get("streams", []):
            if s.get("codec_type") == "video" and s.get("width"):
                return int(s["width"]), int(s["height"])
    except Exception:
        pass
    return 720, 1280


def _delogo_run(src, x, y, w, h, out):
    r = subprocess.run(["ffmpeg", "-y", "-i", src, "-vf", f"delogo=x={x}:y={y}:w={w}:h={h}", out], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr[-300:])
    return out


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
            await asyncio.to_thread(processor.compress, src, out, 28)
            kind = "video"
        elif op == "audio":
            out = os.path.join(out_dir, f"{base}.mp3")
            await asyncio.to_thread(processor.extract_audio, src, out)
            kind = "audio"
        elif op == "trim":
            out = os.path.join(out_dir, f"{base}_t.mp4")
            await asyncio.to_thread(processor.trim, src, "0", "15", out)
            kind = "video"
        elif op == "gif":
            out = os.path.join(out_dir, f"{base}.gif")
            await asyncio.to_thread(processor.to_gif, src, out)
            kind = "photo"
        elif op == "shot":
            out = os.path.join(out_dir, f"{base}.jpg")
            await asyncio.to_thread(processor.screenshot, src, "00:00:01", out)
            kind = "photo"
        elif op == "wm":
            out = os.path.join(out_dir, f"{base}_w.mp4")
            await asyncio.to_thread(processor.watermark, src, "Saddiest Media DW", out)
            kind = "video"
        elif op == "delogo":
            w, h = _probe_dims(src)
            bx, by = int(w * 0.72), int(h * 0.04)
            bw, bh = int(w * 0.26), int(h * 0.10)
            out = os.path.join(out_dir, f"{base}_clean.mp4")
            await asyncio.to_thread(_delogo_run, src, bx, by, bw, bh, out)
            kind = "video"
        else:
            await status.edit_text("❌ Unknown tool.")
            return
    except Exception as e:
        logger.exception("tool fail: %s", e)
        await status.edit_text("⚠️ Couldn't process this file. Try again.")
        return

    try:
        await status.edit_text("⬆️ Uploading...")
        with open(out, "rb") as f:
            if kind == "video":
                await asyncio.wait_for(q.message.reply_video(video=f, caption=f"🛠️ {op} result", supports_streaming=True), timeout=120)
            elif kind == "audio":
                await asyncio.wait_for(q.message.reply_audio(audio=f, caption=f"🛠️ {op} result"), timeout=120)
            else:
                await asyncio.wait_for(q.message.reply_photo(photo=f, caption=f"🛠️ {op} result"), timeout=120)
        await status.edit_text("✅ Done!")
        try:
            os.remove(out)
        except Exception:
            pass
    except Exception as e:
        logger.exception("tool upload fail: %s", e)
        await status.edit_text("⚠️ Upload failed. Please try again.")
