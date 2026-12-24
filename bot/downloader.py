from __future__ import annotations
import re, os, logging
from dataclasses import dataclass
from typing import Any, Optional
import yt_dlp
from yt_dlp.utils import DownloadError, ExtractorError
from bot.device_pool import apply_to_ytdlp_opts
from bot.errors import DownloadFailed, UnsupportedSource, GeoRestricted, AgeRestricted

logger = logging.getLogger(__name__)
_YT_RE = re.compile(r"(youtu\.be/|youtube\.com/(watch\?v=|shorts/))([A-Za-z0-9_-]{11})")


def extract_video_id(url: str) -> Optional[str]:
    m = _YT_RE.search(url or "")
    return m.group(3) if m else None


def normalize_url(raw: str) -> str:
    vid = extract_video_id(raw)
    if vid:
        return f"https://www.youtube.com/watch?v={vid}"
    return (raw or "").strip()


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


def _ytdlp_opts(extra: Optional[dict] = None) -> dict:
    opts = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "skip_download": True,
        "socket_timeout": 15,
        "retries": 2,
        "extractor_retries": 2,
        "fragment_retries": 2,
        "http_headers": {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
            "Accept-Language": "en-US,en;q=0.9",
        },
        "extractor_args": {
            "youtube": {"player_client": ["android_vr", "ios", "mweb"]},
        },
    }
    ck = os.getenv("YT_COOKIES_PATH")
    if ck and os.path.exists(ck):
        opts["cookiefile"] = ck
    px = os.getenv("YT_PROXY") or os.getenv("TOR_PROXY")
    if px:
        opts["proxy"] = px
    if extra:
        opts.update(extra)
    try:
        opts = apply_to_ytdlp_opts(opts)
    except Exception:
        pass
    return opts


def _height_candidates(h: int) -> list[Optional[str]]:
    return [
        f"bestvideo[ext=mp4][height<={h}]+bestaudio[ext=m4a]/best[ext=mp4][height<={h}]/best[ext=mp4]/best",
        f"bestvideo[height<={h}]+bestaudio/best[height<={h}]/best",
        "bestvideo+bestaudio/best",
        None,
    ]


def _format_candidates(kind: str) -> list[Optional[str]]:
    if kind == "audio":
        return ["bestaudio[ext=m4a]/bestaudio/best", "bestaudio/best", None]
    if kind in ("best", "8k", "4320", "2160", "4k", "1440", "2k"):
        m = {"8k": 4320, "4320": 4320, "2160": 2160, "4k": 2160, "1440": 1440, "2k": 1440}
        if kind in m:
            return _height_candidates(m[kind])
        return [
            "bestvideo+bestaudio/best",
            "bestvideo[height<=2160]+bestaudio/best",
            "best[height<=2160]/best",
            None,
        ]
    if kind.isdigit():
        return _height_candidates(int(kind))
    if kind == "video1080":
        return _height_candidates(1080)
    return _height_candidates(720)


def fetch_metadata(raw_url: str) -> MediaMeta:
    canonical = normalize_url(raw_url)
    try:
        with yt_dlp.YoutubeDL(_ytdlp_opts()) as ydl:
            info = ydl.extract_info(canonical, download=False)
        if not info:
            raise UnsupportedSource(canonical)
        if info.get("_type") == "playlist" and info.get("entries"):
            entries = [e for e in info["entries"] if e]
            if entries:
                info = entries[0]
        formats = []
        for f in (info.get("formats") or []):
            if f.get("vcodec") == "none" and f.get("acodec") == "none":
                continue
            formats.append({
                "format_id": f.get("format_id"),
                "ext": f.get("ext"),
                "height": f.get("height") or 0,
                "url": f.get("url"),
                "http_headers": f.get("http_headers") or {},
            })
        return MediaMeta(
            url=canonical,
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
        msg = str(e).lower()
        if "sign in" in msg or "not a bot" in msg or "login" in msg:
            raise DownloadFailed("Source requires login or IP blocked.") from e
        if "age" in msg:
            raise AgeRestricted(canonical) from e
        if "geo" in msg or "region" in msg:
            raise GeoRestricted(canonical) from e
        raise UnsupportedSource(canonical) from e
    except Exception as e:
        raise DownloadFailed(f"Metadata error: {str(e)[:150]}") from e


def download_media(raw_url: str, out_dir: str, format_selector: str, progress_hook=None, kind: str = "video") -> str:
    canonical = normalize_url(raw_url)
    os.makedirs(out_dir, exist_ok=True)
    last_err: Optional[Exception] = None
    for fmt in _format_candidates(kind):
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
        if fmt is None:
            extra.pop("format", None)
        opts = _ytdlp_opts(extra)
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(canonical, download=True)
            if info and info.get("requested_downloads"):
                rd = info["requested_downloads"][0]
                p = rd.get("filepath") or rd.get("_filename")
                if p:
                    return p
            with yt_dlp.YoutubeDL(opts) as ydl:
                return ydl.prepare_filename(info)
        except Exception as e:
            last_err = e
            logger.warning("format %s failed: %s", fmt, str(e)[:120])
            continue
    raise DownloadFailed(str(last_err)[:300] if last_err else "Download failed")


def pick_best_video_format() -> str:
    return "video"


def pick_best_audio_format() -> str:
    return "audio"
