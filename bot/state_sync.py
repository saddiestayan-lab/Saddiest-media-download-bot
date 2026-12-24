from __future__ import annotations
import os, logging, threading
from bot.storage_b2 import _client

logger = logging.getLogger(__name__)
STATE_FILES = [
    "premium.json",
    "limits.json",
    "settings.json",
    "banned.json",
    "maintenance.json",
    "history.txt",
    "errors.json",
]
_lock = threading.Lock()
_last_mtime: dict[str, float] = {}
_restored = False


def _bucket() -> str:
    return os.getenv("B2_BUCKET", "saddiest-media")


def restore_state() -> None:
    global _restored, _last_mtime
    if _restored:
        return
    _restored = True
    try:
        client = _client()
        bucket = _bucket()
        for name in STATE_FILES:
            local_path = os.path.join(os.getcwd(), name)
            key = f"state/{name}"
            try:
                resp = client.get_object(Bucket=bucket, Key=key)
                data = resp["Body"].read()
                with open(local_path, "wb") as f:
                    f.write(data)
                _last_mtime[name] = os.path.getmtime(local_path)
                logger.info("state restored: %s (%d bytes)", name, len(data))
            except Exception as e:
                logger.debug("state skip %s: %s", name, e)
                if os.path.exists(local_path):
                    _last_mtime[name] = os.path.getmtime(local_path)
    except Exception as e:
        logger.warning("state restore failed: %s", e)


def backup_state(force: bool = False) -> int:
    uploaded = 0
    try:
        client = _client()
        bucket = _bucket()
        with _lock:
            for name in STATE_FILES:
                local_path = os.path.join(os.getcwd(), name)
                if not os.path.exists(local_path):
                    continue
                mtime = os.path.getmtime(local_path)
                if not force and _last_mtime.get(name) == mtime:
                    continue
                key = f"state/{name}"
                try:
                    with open(local_path, "rb") as f:
                        client.put_object(Bucket=bucket, Key=key, Body=f)
                    _last_mtime[name] = mtime
                    uploaded += 1
                    logger.info("state backed up: %s", name)
                except Exception as e:
                    logger.warning("state backup fail %s: %s", name, e)
    except Exception as e:
        logger.warning("state backup outer fail: %s", e)
    return uploaded
