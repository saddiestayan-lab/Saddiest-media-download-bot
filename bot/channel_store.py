from __future__ import annotations
import os, json, logging

logger = logging.getLogger(__name__)
FILE = os.path.join(os.getcwd(), "channel.json")

DEFAULT = {
    "enabled": True,
    "channels": [
        {
            "name": "📢 Update Channel",
            "url": "https://t.me/+OY3mHaUodR1kYzBl",
            "chat_id": "",
        },
        {
            "name": "🌐 Official Channel",
            "url": "https://t.me/+EEs3YWwp-fZiOWM9",
            "chat_id": "",
        },
    ],
}


def _load() -> dict:
    if not os.path.exists(FILE):
        try:
            with open(FILE, "w", encoding="utf-8") as f:
                json.dump(DEFAULT, f, indent=2)
        except Exception:
            pass
        return DEFAULT
    try:
        with open(FILE, "r", encoding="utf-8") as f:
            d = json.load(f)
        if not isinstance(d, dict):
            return DEFAULT
        d.setdefault("enabled", True)
        d.setdefault("channels", [])
        return d
    except Exception:
        return DEFAULT


def _save(d: dict) -> None:
    try:
        with open(FILE, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=2)
    except Exception as e:
        logger.warning("channel save fail: %s", e)


def is_enabled() -> bool:
    return bool(_load().get("enabled", True))


def set_enabled(on: bool) -> None:
    d = _load()
    d["enabled"] = bool(on)
    _save(d)


def get_channels() -> list[dict]:
    return _load().get("channels", [])


def add_channel(name: str, url: str, chat_id: str = "") -> None:
    d = _load()
    ch = d.setdefault("channels", [])
    for c in ch:
        if c.get("url") == url or (chat_id and c.get("chat_id") == chat_id):
            c["name"] = name
            c["url"] = url
            if chat_id:
                c["chat_id"] = chat_id
            _save(d)
            return
    ch.append({"name": name, "url": url, "chat_id": chat_id})
    _save(d)


def del_channel(index: int) -> bool:
    d = _load()
    ch = d.get("channels", [])
    if 0 <= index < len(ch):
        ch.pop(index)
        _save(d)
        return True
    return False


def set_chat_id(index: int, chat_id: str) -> bool:
    d = _load()
    ch = d.get("channels", [])
    if 0 <= index < len(ch):
        ch[index]["chat_id"] = chat_id
        _save(d)
        return True
    return False
