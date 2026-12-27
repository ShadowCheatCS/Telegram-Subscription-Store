from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder
from .config import config

def main_menu(user_id: int | None = None) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text='🛍 Каталог', callback_data='catalog')
    kb.button(text='👤 Мой профиль', callback_data='profile')
    kb.button(text='⭐ Отзывы', callback_data='reviews')
    if config.support_url:
        kb.button(text='💬 Поддержка', url=config.support_url)
    if user_id is not None and user_id in config.admin_ids:
        kb.button(text='🛠 Админ-панель', callback_data='admin')
    kb.adjust(1)
    return kb.as_markup()

def back_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text='↩️ Назад', callback_data='home')]])
