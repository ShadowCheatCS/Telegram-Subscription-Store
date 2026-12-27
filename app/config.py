import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    bot_token: str = os.getenv("BOT_TOKEN", "")
    owner_id: int = int(os.getenv("OWNER_ID", "6780071717"))
    db_path: str = os.getenv("DB_PATH", "./data/crazystore.sqlite3")


settings = Settings()
