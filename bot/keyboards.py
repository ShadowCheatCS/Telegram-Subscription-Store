from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder
from .config import config

def main_menu() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text='🛍 Каталог', callback_data='catalog')
    kb.button(text='👤 Мой профиль', callback_data='profile')
    if config.reviews_url:
        kb.button(text='⭐ Отзывы', url=config.reviews_url)
    if config.support_url:
        kb.button(text='💬 Поддержка', url=config.support_url)
    kb.adjust(1)
    return kb.as_markup()

def back_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text='↩️ Назад', callback_data='home')]])
