import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()

@dataclass(frozen=True)
class Config:
    token: str = os.getenv('BOT_TOKEN', '')
    admin_ids: tuple[int, ...] = tuple(
        int(value.strip()) for value in os.getenv('ADMIN_IDS', '').split(',')
        if value.strip().isdigit()
    )
    reviews_url: str = os.getenv('REVIEWS_URL', '')
    support_url: str = os.getenv('SUPPORT_URL', '')
    reviews_chat_id: str = os.getenv('REVIEWS_CHAT_ID', '')

config = Config()
