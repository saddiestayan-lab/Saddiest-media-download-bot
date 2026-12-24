from __future__ import annotations
import os, json, time, logging, asyncio
import httpx
from bot.downloader import download_media
from bot.storage_b2 import upload_file, delete_file
from bot.logger import setup_logging

log = setup_logging("INFO")
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
REDIS_URL = (os.getenv("UPSTASH_REDIS_URL") or "").rstrip("/")
REDIS_TOKEN = os.getenv("UPSTASH_REDIS_TOKEN", "")
TG_API = os.getenv("LOCAL_BOT_API_URL", "https://api.telegram.org")


def _redis_cmd(*parts: str):
    if not REDIS_URL or not REDIS_TOKEN:
        return None
    url = f"{REDIS_URL}/{'/'.join(parts)}"
    try:
        r = httpx.post(url, headers={"Authorization": f"Bearer {REDIS_TOKEN}"}, timeout=15)
        if r.status_code == 200:
            return r.json().get("result")
    except Exception as e:
        log.warning("redis error: %s", e)
    return None


def _pop_job():
    raw = _redis_cmd("rpop", "saddiest:jobs")
    if not raw:
        return None
    try:
        return json.loads(raw)
    except Exception:
        return None


def _send_video(chat_id: int, path: str, caption: str, kind: str = "video"):
    url = f"{TG_API}/bot{BOT_TOKEN}/{'sendAudio' if kind == 'audio' else 'sendVideo'}"
    field = "audio" if kind == "audio" else "video"
    with open(path, "rb") as f:
        r = httpx.post(
            url,
            data={"chat_id": str(chat_id), "caption": caption[:200], "supports_streaming": "true"},
            files={field: (os.path.basename(path), f, "application/octet-stream")},
            timeout=300,
        )
    if r.status_code != 200:
        raise RuntimeError(f"tg upload {r.status_code}: {r.text[:200]}")


def process_one(job: dict) -> bool:
    job_id = job.get("job_id", "job")
    chat_id = int(job.get("chat_id", 0))
    msg_id = int(job.get("message_id", 0))
    media_url = job.get("url", "")
    kind = job.get("kind", "video")
    out_dir = os.path.join(os.getcwd(), "temp")
    os.makedirs(out_dir, exist_ok=True)

    log.info("processing job %s %s", job_id, media_url)
    try:
        path = download_media(media_url, out_dir, "video", None, kind)
        size = os.path.getsize(path)
        if size > 48 * 1024 * 1024:
            b2_key = upload_file(path, os.path.basename(path), folder="temp/")
            log.info("large file uploaded to B2: %s", b2_key)
        _send_video(chat_id, path, os.path.basename(path), kind)
        try:
            os.remove(path)
        except Exception:
            pass
        _redis_cmd("set", f"saddiest:job:{job_id}", json.dumps({"status": "done"}))
        return True
    except Exception as e:
        log.exception("job failed %s: %s", job_id, e)
        _redis_cmd("set", f"saddiest:job:{job_id}", json.dumps({"status": "failed", "error": str(e)[:200]}))
        return False


def main():
    done = 0
    for _ in range(10):
        job = _pop_job()
        if not job:
            break
        if process_one(job):
            done += 1
    log.info("worker finished, processed=%d", done)


if __name__ == "__main__":
    main()
