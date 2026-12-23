import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()

@dataclass
class Config:
    bot_token: str
    admin_id: int
    database_url: str
    redis_url: str
    redis_token: str
    b2_key_id: str
    b2_app_key: str
    b2_bucket: str
    b2_endpoint: str
    api_id: int
    api_hash: str
    local_bot_api: str = "http://127.0.0.1:8081"

def load_config() -> Config:
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError("BOT_TOKEN missing")
    return Config(
        bot_token=token,
        admin_id=int(os.getenv("ADMIN_ID", "0")),
        database_url=os.getenv("DATABASE_URL", ""),
        redis_url=os.getenv("UPSTASH_REDIS_URL", ""),
        redis_token=os.getenv("UPSTASH_REDIS_TOKEN", ""),
        b2_key_id=os.getenv("B2_KEY_ID", ""),
        b2_app_key=os.getenv("B2_APP_KEY", ""),
        b2_bucket=os.getenv("B2_BUCKET", "saddiest-media"),
        b2_endpoint=os.getenv("B2_ENDPOINT", ""),
        api_id=int(os.getenv("TELEGRAM_API_ID", "0")),
        api_hash=os.getenv("TELEGRAM_API_HASH", ""),
        local_bot_api=os.getenv("LOCAL_BOT_API_URL", "http://127.0.0.1:8081"),
    )
