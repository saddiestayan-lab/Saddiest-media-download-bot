from __future__ import annotations

import re
import os
import logging
import httpx
from dataclasses import dataclass
from typing import Any, Callable, Optional
from urllib.parse import parse_qs

import yt_dlp
from yt_dlp.utils import DownloadError, ExtractorError

from bot.errors import DownloadFailed, UnsupportedSource, GeoRestricted, AgeRestricted

logger = logging.getLogger(__name__)

_YOUTU_BE_RE = re.compile(r"^https?://youtu\.be/([A-Za-z0-9_-]{11})")
_YT_WATCH_RE = re.compile(r"^https?://(?:www\.|m\.)?youtube\.com/watch\?(.+)$")
_YT_SHORTS_RE = re.compile(r"^https?://(?:www\.|m\.)?youtube\.com/shorts/([A-Za-z0-9_-]{11})")

_UA_ANDROID = "com.google.android.youtube/19.09.37 (Linux; U; Android 11) gzip"

_COBALT_INSTANCES = [
    "https://api.cobalt.tools",
    "https://cobalt-api.kwiatekmiki.com",
    "https://co.eepy.today",
    "https://cobalt-backend.canine.tools",
    "https://cobalt-api.ayo.tf",
    "https://cobalt.255x.ru",
    "https://api.cobalt.best",
    "https://cobalt-api.meowing.de",
    "https://cobalt-backend.kizuki.lol",
    "https://api.dl.ixhby.dev",
    "https://co.wuk.sh",
    "https://cobalt-api.3kh0.net",
]


def normalize_url(raw: str) -> str:
    url = (raw or "").strip()
    m = _YOUTU_BE_RE.match(url)
    if m:
        return f"https://www.youtube.com/watch?v={m.group(1)}"
    m = _YT_SHORTS_RE.match(url)
    if m:
        return f"https://www.youtube.com/watch?v={m.group(1)}"
    m = _YT_WATCH_RE.match(url)
    if m:
        vid = parse_qs(m.group(1)).get("v", [None])[0]
        if vid:
            return f"https://www.youtube.com/watch?v={vid}"
    return url


def extract_video_id(url: str) -> Optional[str]:
    m = re.search(r"(?:v=|youtu\.be/|shorts/)([A-Za-z0-9_-]{11})", url)
    return m.group(1) if m else None


@dataclass(slots=True)
class MediaMeta:
    url: str
    canonical_url: str
    title: str
    duration: int
    thumbnail: Optional[str]
    uploader: Optional[str]
    formats: list[dict[str, Any]]
    is_live: bool
    view_count: Optional[int]
    cobalt_url: Optional[str] = None


def _cobalt_request(url: str, kind: str, quality: str = "720") -> Optional[str]:
    payload = {
        "url": url,
        "videoQuality": quality,
        "audioFormat": "mp3" if kind == "audio" else "best",
        "downloadMode": "auto",
        "filenameStyle": "basic",
    }
    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    }
    for base in _COBALT_INSTANCES:
        try:
            r = httpx.post(base + "/", json=payload, headers=headers, timeout=20, follow_redirects=True)
            if r.status_code not in (200, 201):
                logger.debug("cobalt %s status=%s", base, r.status_code)
                continue
            d = r.json()
            if d.get("status") in ("stream", "redirect", "tunnel") and d.get("url"):
                logger.info("cobalt ok via %s", base)
                return d["url"]
            logger.debug("cobalt %s rejected: %s", base, d.get("status") or d.get("error"))
        except Exception as e:
            logger.debug("cobalt %s err=%s", base, e)
    return None


def _ytdlp_opts(extra: Optional[dict] = None) -> dict:
    opts = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "skip_download": True,
        "socket_timeout": 20,
        "retries": 3,
        "source_address": "0.0.0.0",
        "http_headers": {
            "User-Agent": _UA_ANDROID,
            "Accept-Language": "en-US,en;q=0.9",
        },
        "extractor_args": {
            "youtube": {
                "player_client": ["android_vr", "ios", "mweb"],
            },
        },
    }
    if extra:
        opts.update(extra)
    return opts


def fetch_metadata(raw_url: str) -> MediaMeta:
    canonical = normalize_url(raw_url)
    logger.info("fetch_metadata: %s", canonical)

    # 1. yt-dlp for metadata (works most times on android_vr)
    try:
        with yt_dlp.YoutubeDL(_ytdlp_opts()) as ydl:
            info = ydl.extract_info(canonical, download=False)
        if info:
            if info.get("_type") == "playlist" and info.get("entries"):
                entries = [e for e in info["entries"] if e]
                if entries:
                    info = entries[0]
            formats = []
            for f in info.get("formats") or []:
                if f.get("vcodec") == "none" and f.get("acodec") == "none":
                    continue
                formats.append({
                    "format_id": f.get("format_id"),
                    "ext": f.get("ext"),
                    "height": f.get("height") or 0,
                    "vcodec": f.get("vcodec"),
                    "acodec": f.get("acodec"),
                    "url": f.get("url"),
                    "http_headers": dict(f.get("http_headers") or {}),
                })
            return MediaMeta(
                url=raw_url,
                canonical_url=canonical,
                title=info.get("title") or "Untitled",
                duration=int(info.get("duration") or 0),
                thumbnail=info.get("thumbnail"),
                uploader=info.get("uploader"),
                formats=formats,
                is_live=bool(info.get("is_live")),
                view_count=info.get("view_count"),
            )
    except (DownloadError, ExtractorError) as e:
        logger.warning("yt-dlp metadata failed: %s", e)
    except Exception as e:
        logger.warning("yt-dlp unexpected: %s", e)

    # 2. Cobalt for metadata fallback (only title etc)
    vid = extract_video_id(canonical)
    if not vid:
        raise UnsupportedSource(f"Unsupported URL: {raw_url}")

    # Try oEmbed for basic title
    title = "YouTube Video"
    thumbnail = f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"
    uploader = None
    try:
        r = httpx.get(
            "https://www.youtube.com/oembed",
            params={"url": canonical, "format": "json"},
            timeout=10,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        if r.status_code == 200:
            d = r.json()
            title = d.get("title") or title
            uploader = d.get("author_name")
    except Exception:
        pass

    return MediaMeta(
        url=raw_url,
        canonical_url=canonical,
        title=title,
        duration=0,
        thumbnail=thumbnail,
        uploader=uploader,
        formats=[],
        is_live=False,
        view_count=None,
        cobalt_url=None,
    )


def _download_via_httpx(url: str, out_path: str, progress_hook=None) -> str:
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    }
    transport = httpx.HTTPTransport(local_address="0.0.0.0")
    with httpx.Client(transport=transport, follow_redirects=True, timeout=300) as client:
        with client.stream("GET", url, headers=headers) as r:
            r.raise_for_status()
            total = int(r.headers.get("content-length", 0))
            done = 0
            with open(out_path, "wb") as fh:
                for chunk in r.iter_bytes(131072):
                    if chunk:
                        fh.write(chunk)
                        done += len(chunk)
                        if progress_hook:
                            progress_hook({
                                "status": "downloading",
                                "downloaded_bytes": done,
                                "total_bytes": total,
                                "speed": 0,
                                "eta": 0,
                            })
    if progress_hook:
        progress_hook({"status": "finished"})
    return out_path


def download_media(
    raw_url: str,
    out_dir: str,
    format_selector: str,
    progress_hook: Optional[Callable[[dict[str, Any]], None]] = None,
    kind: str = "video",
) -> str:
    canonical = normalize_url(raw_url)
    os.makedirs(out_dir, exist_ok=True)
    vid = extract_video_id(canonical) or "video"
    ext = "mp3" if kind == "audio" else "mp4"
    out_path = os.path.join(out_dir, f"{vid}.{ext}")

    logger.info("download via cobalt: %s kind=%s", canonical, kind)
    cobalt_url = _cobalt_request(canonical, kind)
    if cobalt_url:
        return _download_via_httpx(cobalt_url, out_path, progress_hook)

    logger.warning("cobalt failed, trying yt-dlp fallback")
    fmt = "bestaudio[ext=m4a]/bestaudio/best" if kind == "audio" else "best[ext=mp4][height<=720]/best[ext=mp4]/best"
    extra = {
        "skip_download": False,
        "outtmpl": f"{out_dir}/%(title).80s-%(id)s.%(ext)s",
        "format": fmt,
        "merge_output_format": "mp4",
        "progress_hooks": [progress_hook] if progress_hook else [],
        "nocheckcertificate": True,
        "overwrites": True,
        "continuedl": True,
        "concurrent_fragment_downloads": 4,
    }
    opts = _ytdlp_opts(extra)
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(canonical, download=True)
        if info and info.get("requested_downloads"):
            rd = info["requested_downloads"][0]
            p = rd.get("filepath") or rd.get("_filename")
            if p:
                return p
        raise DownloadFailed("No file after yt-dlp.")
    except DownloadFailed:
        raise
    except Exception as e:
        raise DownloadFailed(f"All download sources failed: {e}")


def pick_best_video_format() -> str:
    return "video"


def pick_best_audio_format() -> str:
    return "audio"
