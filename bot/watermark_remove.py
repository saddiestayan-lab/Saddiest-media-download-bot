from __future__ import annotations
import os, logging, subprocess
logger = logging.getLogger(__name__)

def delogo(src: str, x: int, y: int, w: int, h: int, out: str) -> str:
    r = subprocess.run(
        ["ffmpeg", "-y", "-i", src, "-vf", f"delogo=x={x}:y={y}:w={w}:h={h}", out],
        capture_output=True, text=True
    )
    if r.returncode != 0:
        raise RuntimeError(r.stderr[-400:])
    return out

def crop(src: str, w: int, h: int, x: int, y: int, out: str) -> str:
    r = subprocess.run(
        ["ffmpeg", "-y", "-i", src, "-vf", f"crop={w}:{h}:{x}:{y}", out],
        capture_output=True, text=True
    )
    if r.returncode != 0:
        raise RuntimeError(r.stderr[-400:])
    return out
