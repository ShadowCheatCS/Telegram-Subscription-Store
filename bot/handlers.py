from aiogram import Router, F
from aiogram.filters import CommandStart
from aiogram.types import Message, CallbackQuery
from .database import upsert_user, get_user
from .keyboards import main_menu, back_menu

router = Router()

@router.message(CommandStart())
async def start(message: Message):
    user = message.from_user
    await upsert_user(user.id, user.username, user.full_name)
    await message.answer(
        f'👋 Добро пожаловать, {user.first_name}!\n\n'
        'Здесь находится каталог цифровых подписок и услуг.',
        reply_markup=main_menu()
    )

@router.callback_query(F.data == 'home')
async def home(call: CallbackQuery):
    await call.message.edit_text('🏠 Главное меню', reply_markup=main_menu())
    await call.answer()

@router.callback_query(F.data == 'catalog')
async def catalog(call: CallbackQuery):
    await call.message.edit_text(
        '🛍 <b>Каталог</b>\n\nКаталог пока настраивается. Доступные цифровые подписки появятся здесь.',
        reply_markup=back_menu(), parse_mode='HTML'
    )
    await call.answer()

@router.callback_query(F.data == 'profile')
async def profile(call: CallbackQuery):
    user = await get_user(call.from_user.id)
    if not user:
        await upsert_user(call.from_user.id, call.from_user.username, call.from_user.full_name)
        user = await get_user(call.from_user.id)
    username = f"@{user['username']}" if user['username'] else 'не указан'
    text = (
        '👤 <b>Мой профиль</b>\n\n'
        f"🆔 ID: <code>{user['telegram_id']}</code>\n"
        f"Имя: {user['full_name']}\n"
        f"Username: {username}\n"
        f"🌐 Язык: {user['language']}\n"
        f"📅 Регистрация: {user['created_at']}\n"
        f"🛒 Покупок: {user['purchases_count']}\n"
        f"💰 Баланс: {user['balance']:.2f}"
    )
    # Telegram profile photo is fetched separately by Telegram API; use the user's actual avatar where supported.
    await call.message.edit_text(text, reply_markup=back_menu(), parse_mode='HTML')
    await call.answer()
