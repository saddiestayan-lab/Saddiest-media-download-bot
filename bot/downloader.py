from __future__ import annotations

import re
import logging
from dataclasses import dataclass
from typing import Any, Callable, Optional
from urllib.parse import parse_qs

import yt_dlp
from yt_dlp.utils import DownloadError, ExtractorError

from bot.errors import (
    DownloadFailed,
    UnsupportedSource,
    GeoRestricted,
    AgeRestricted,
)

logger = logging.getLogger(__name__)

_YOUTU_BE_RE = re.compile(r"^https?://youtu\.be/([A-Za-z0-9_-]{11})")
_YT_WATCH_RE = re.compile(r"^https?://(?:www\.|m\.)?youtube\.com/watch\?(.+)$")
_YT_SHORTS_RE = re.compile(r"^https?://(?:www\.|m\.)?youtube\.com/shorts/([A-Za-z0-9_-]{11})")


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


def _base_opts(extra: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    opts: dict[str, Any] = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "skip_download": True,
        "socket_timeout": 30,
        "retries": 3,
        "fragment_retries": 3,
        "extractor_retries": 3,
        "http_headers": {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            "Accept-Language": "en-US,en;q=0.9",
        },
        "extractor_args": {
            "youtube": {
                "player_client": ["android_vr", "ios", "web_safari", "tv"],
            },
        },
    }
    if extra:
        opts.update(extra)
    return opts


def _map_ytdlp_error(err: Exception, url: str) -> Exception:
    msg = str(err).lower()
    if "age" in msg and ("restrict" in msg or "confirm" in msg or "sign in" in msg):
        return AgeRestricted(f"Age-restricted content: {url}")
    if "geo" in msg or "not available in your country" in msg or "region" in msg:
        return GeoRestricted(f"Region-locked content: {url}")
    if "unsupported url" in msg:
        return UnsupportedSource(f"Unsupported URL: {url}")
    if "private video" in msg or "video unavailable" in msg:
        return UnsupportedSource(f"Video unavailable or private: {url}")
    if "timed out" in msg or "timeout" in msg:
        return DownloadFailed(f"Network timeout while fetching: {url}")
    return DownloadFailed("unsupported or unreachable source.")


def fetch_metadata(raw_url: str) -> MediaMeta:
    canonical = normalize_url(raw_url)
    logger.info("fetch_metadata: canonical=%s", canonical)
    opts = _base_opts()
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(canonical, download=False)
    except (DownloadError, ExtractorError) as e:
        logger.warning("yt-dlp extract failed: %s", e)
        raise _map_ytdlp_error(e, canonical) from e
    except Exception as e:
        logger.exception("Unexpected metadata error")
        raise DownloadFailed("Couldn't fetch that link.") from e

    if not info:
        raise UnsupportedSource(f"Unsupported URL: {raw_url}")

    if info.get("_type") == "playlist" and info.get("entries"):
        entries = [e for e in info["entries"] if e]
        if not entries:
            raise UnsupportedSource("Empty playlist.")
        info = entries[0]

    formats = []
    for f in info.get("formats") or []:
        if f.get("vcodec") == "none" and f.get("acodec") == "none":
            continue
        formats.append({
            "format_id": f.get("format_id"),
            "ext": f.get("ext"),
            "height": f.get("height"),
            "width": f.get("width"),
            "vcodec": f.get("vcodec"),
            "acodec": f.get("acodec"),
            "filesize": f.get("filesize") or f.get("filesize_approx"),
            "tbr": f.get("tbr"),
            "abr": f.get("abr"),
            "url": f.get("url"),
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


def download_media(
    raw_url: str,
    out_dir: str,
    format_selector: str,
    progress_hook: Optional[Callable[[dict[str, Any]], None]] = None,
) -> str:
    canonical = normalize_url(raw_url)
    logger.info("download_media: %s fmt=%s", canonical, format_selector)
    extra = {
        "skip_download": False,
        "outtmpl": f"{out_dir}/%(title).80s-%(id)s.%(ext)s",
        "format": format_selector,
        "merge_output_format": "mp4",
        "postprocessors": [{"key": "FFmpegVideoRemuxer", "preferedformat": "mp4"}],
        "progress_hooks": [progress_hook] if progress_hook else [],
        "nocheckcertificate": True,
        "overwrites": True,
    }
    opts = _base_opts(extra)
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(canonical, download=True)
    except (DownloadError, ExtractorError) as e:
        logger.warning("yt-dlp download failed: %s", e)
        raise _map_ytdlp_error(e, canonical) from e
    except Exception as e:
        logger.exception("Unexpected download error")
        raise DownloadFailed("Download failed.") from e

    if info and info.get("requested_downloads"):
        rd = info["requested_downloads"][0]
        path = rd.get("filepath") or rd.get("_filename")
        if path:
            return path

    with yt_dlp.YoutubeDL(opts) as ydl:
        return ydl.prepare_filename(info)


def pick_best_video_format() -> str:
    return (
        "bestvideo[ext=mp4][height<=1080]+bestaudio[ext=m4a]/"
        "bestvideo[height<=1080]+bestaudio/"
        "best[height<=1080]/best"
    )


def pick_best_audio_format() -> str:
    return "bestaudio[ext=m4a]/bestaudio/best"
