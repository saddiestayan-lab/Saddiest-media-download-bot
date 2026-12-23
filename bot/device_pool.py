from __future__ import annotations

import json
import os
import random
import hashlib
import base64
import logging
from typing import Optional

logger = logging.getLogger(__name__)

_POOL: list[dict] = []
_LOADED = False


def _load() -> None:
    global _POOL, _LOADED
    if _LOADED:
        return
    _LOADED = True
    path = os.path.join(os.getcwd(), "devices.json")
    if not os.path.exists(path):
        logger.warning("devices.json not found at %s", path)
        return
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            _POOL = [v for v in data.values() if isinstance(v, dict)]
        elif isinstance(data, list):
            _POOL = [v for v in data if isinstance(v, dict)]
        logger.info("device pool loaded: %d devices", len(_POOL))
    except Exception as e:
        logger.warning("device pool load failed: %s", e)


def pick_device() -> Optional[dict]:
    _load()
    if not _POOL:
        return None
    return random.choice(_POOL)


def device_visitor_data(dev: dict) -> str:
    uid = dev.get("unique_device_id") or ""
    h = hashlib.sha256(uid.encode()).digest()
    return base64.urlsafe_b64encode(h[:16]).decode().rstrip("=")


def device_user_agent(dev: dict) -> str:
    model = dev.get("model") or "SM-G998B"
    sw = dev.get("system_software") or "Android OS 12 / API-31"
    ver = "12"
    if "OS" in sw:
        try:
            ver = sw.split("OS")[1].strip().split("/")[0].strip()
        except Exception:
            pass
    return (
        f"Mozilla/5.0 (Linux; Android {ver}; {model}) "
        f"AppleWebKit/537.36 (KHTML, like Gecko) "
        f"Chrome/126.0.0.0 Mobile Safari/537.36"
    )


def apply_to_ytdlp_opts(opts: dict) -> dict:
    dev = pick_device()
    if not dev:
        return opts
    ua = device_user_agent(dev)
    headers = dict(opts.get("http_headers") or {})
    headers["User-Agent"] = ua
    headers.setdefault("Accept-Language", "en-US,en;q=0.9")
    opts["http_headers"] = headers

    ea = dict(opts.get("extractor_args") or {})
    yt = dict(ea.get("youtube") or {})
    yt.setdefault("player_client", ["android_vr", "ios", "mweb", "web_safari"])
    yt.setdefault("visitor_data", [device_visitor_data(dev)])
    ea["youtube"] = yt
    opts["extractor_args"] = ea
    return opts
