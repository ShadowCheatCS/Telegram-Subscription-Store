import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()

def read_id(name: str) -> int:
    value = os.getenv(name, '').strip()
    return int(value) if value.isdigit() else 0

@dataclass(frozen=True)
class Config:
    token: str = os.getenv('BOT_TOKEN', '')
    db_path: str = os.getenv('DB_PATH', 'store.db').strip() or 'store.db'
    owner_id: int = read_id('OWNER_ID')
    admin_ids: tuple[int, ...] = tuple(dict.fromkeys(
        ([read_id('OWNER_ID')] if read_id('OWNER_ID') else []) +
        [
            int(value.strip()) for value in os.getenv('ADMIN_IDS', '').split(',')
            if value.strip().isdigit()
        ]
    ))
    reviews_url: str = os.getenv('REVIEWS_URL', '')
    support_url: str = os.getenv('SUPPORT_URL', '')
    reviews_chat_id: str = os.getenv('REVIEWS_CHAT_ID', '')

config = Config()
