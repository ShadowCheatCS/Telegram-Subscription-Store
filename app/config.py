import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    bot_token: str = os.getenv("BOT_TOKEN", "")
    owner_id: int = int(os.getenv("OWNER_ID", "6780071717"))
    db_path: str = os.getenv("DB_PATH", "./data/crazystore.sqlite3")
    rollypay_api_key: str = os.getenv("ROLLYPAY_API_KEY", "")
    rollypay_signing_secret: str = os.getenv("ROLLYPAY_SIGNING_SECRET", "")
    rollypay_success_url: str = os.getenv("ROLLYPAY_SUCCESS_URL", "")
    rollypay_fail_url: str = os.getenv("ROLLYPAY_FAIL_URL", "")
    web_host: str = os.getenv("WEB_HOST", "0.0.0.0")
    web_port: int = int(os.getenv("PORT", os.getenv("WEB_PORT", "8080")))


settings = Settings()
