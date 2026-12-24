from __future__ import annotations
import os, subprocess, logging
logger = logging.getLogger(__name__)


def _run(cmd: list[str]) -> str:
    logger.info("ffmpeg: %s", " ".join(cmd))
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr[-500:])
    return r.stdout


def merge_av(video: str, audio: str, out: str) -> str:
    _run(["ffmpeg", "-y", "-i", video, "-i", audio, "-c:v", "copy", "-c:a", "aac", "-shortest", out])
    return out


def trim(src: str, start: str, dur: str, out: str) -> str:
    _run(["ffmpeg", "-y", "-ss", start, "-t", dur, "-i", src, "-c", "copy", out])
    return out


def extract_audio(src: str, out: str) -> str:
    _run(["ffmpeg", "-y", "-i", src, "-vn", "-acodec", "libmp3lame", "-q:a", "2", out])
    return out


def screenshot(src: str, t: str, out: str) -> str:
    _run(["ffmpeg", "-y", "-ss", t, "-i", src, "-frames:v", "1", out])
    return out


def compress(src: str, out: str, crf: int = 28) -> str:
    try:
        _run(["ffmpeg", "-y", "-i", src,
              "-vf", "scale='min(720,iw)':-2",
              "-vcodec", "libx264", "-crf", str(crf),
              "-preset", "fast", "-acodec", "aac", "-b:a", "128k", out])
        return out
    except Exception as e:
        logger.warning("libx264 fail, mpeg4 fallback: %s", str(e)[:120])
        _run(["ffmpeg", "-y", "-i", src,
              "-vf", "scale='min(720,iw)':-2",
              "-vcodec", "mpeg4", "-q:v", "7",
              "-acodec", "aac", "-b:a", "128k", out])
        return out


def watermark(src: str, text: str, out: str) -> str:
    _run(["ffmpeg", "-y", "-i", src, "-vf",
          f"drawtext=text='{text}':fontcolor=white@0.8:fontsize=32:x=10:y=10",
          "-codec:a", "copy", out])
    return out


def to_gif(src: str, out: str, fps: int = 10, w: int = 480) -> str:
    _run(["ffmpeg", "-y", "-i", src, "-vf", f"fps={fps},scale={w}:-1:flags=lanczos", out])
    return out
