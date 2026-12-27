import logging
from html import escape

from aiogram import Router, F, Bot
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder

from .config import config
from .database import (
    upsert_user, get_user, get_reviewable_orders, add_review,
    get_recent_reviews, get_admin_stats, list_products, add_product, delete_product,
)
from .keyboards import main_menu, back_menu

router = Router()
log = logging.getLogger(__name__)


class ReviewForm(StatesGroup):
    waiting_for_comment = State()

class ProductForm(StatesGroup):
    waiting_for_name = State()
    waiting_for_description = State()
    waiting_for_price = State()


def review_order_keyboard(orders):
    kb = InlineKeyboardBuilder()
    for order in orders:
        kb.button(
            text=f"Заказ #{order['id']} · {order['product_name']}",
            callback_data=f"review_order:{order['id']}"
        )
    kb.button(text="↩️ Назад", callback_data="home")
    kb.adjust(1)
    return kb.as_markup()


def rating_keyboard(order_id: int):
    kb = InlineKeyboardBuilder()
    for rating in range(1, 6):
        kb.button(text="⭐" * rating, callback_data=f"review_rating:{order_id}:{rating}")
    kb.adjust(5)
    kb.button(text="Отмена", callback_data="review_cancel")
    return kb.as_markup()


@router.message(CommandStart())
async def start(message: Message):
    user = message.from_user
    await upsert_user(user.id, user.username, user.full_name)
    await message.answer(
        f"👋 Добро пожаловать, {escape(user.first_name)}!\n\n"
        "Здесь находится каталог цифровых подписок и услуг.",
        reply_markup=main_menu(message.from_user.id)
    )


@router.callback_query(F.data == "home")
async def home(call: CallbackQuery, state: FSMContext):
    await state.clear()
    await call.message.edit_text("🏠 Главное меню", reply_markup=main_menu(call.from_user.id))
    await call.answer()


@router.callback_query(F.data == "catalog")
async def catalog(call: CallbackQuery):
    products = await list_products()
    lines = ["🛍 <b>Каталог цифровых подписок и услуг</b>"]
    kb = InlineKeyboardBuilder()
    if products:
        for p in products:
            lines.append(f"\n<b>{escape(p['name'])}</b> — {p['price']:.2f}\n{escape(p['description'])}")
    else:
        lines.append("\nПока товаров нет.")
    kb.button(text="↩️ Назад", callback_data="home")
    kb.adjust(1)
    await call.message.edit_text("\n".join(lines), reply_markup=kb.as_markup(), parse_mode="HTML")
    await call.answer()


@router.callback_query(F.data == "profile_back")
async def profile_back(call: CallbackQuery):
    if call.message.photo:
        await call.message.edit_caption("🏠 Главное меню", reply_markup=main_menu(call.from_user.id))
    else:
        await call.message.edit_text("🏠 Главное меню", reply_markup=main_menu(call.from_user.id))
    await call.answer()


@router.callback_query(F.data == "profile")
async def profile(call: CallbackQuery, bot: Bot):
    user = await get_user(call.from_user.id)
    if not user:
        await upsert_user(call.from_user.id, call.from_user.username, call.from_user.full_name)
        user = await get_user(call.from_user.id)
    username = f"@{escape(user['username'])}" if user['username'] else "не указан"
    safe_name = escape(user['full_name'])
    text = (
        "👤 <b>Мой профиль</b>\n\n"
        f"🆔 ID: <code>{user['telegram_id']}</code>\n"
        f"Имя: {safe_name}\n"
        f"Username: {username}\n"
        f"🌐 Язык: {escape(user['language'])}\n"
        f"📅 Регистрация: {escape(user['created_at'])}\n"
        f"🛒 Покупок: {user['purchases_count']}\n"
        f"💰 Баланс: {user['balance']:.2f}"
    )
    profile_back = InlineKeyboardBuilder()
    profile_back.button(text="↩️ Назад", callback_data="profile_back")
    profile_back.adjust(1)
    try:
        photos = await bot.get_user_profile_photos(call.from_user.id, limit=1)
        if photos.total_count:
            photo_id = photos.photos[0][-1].file_id
            await call.message.answer_photo(photo_id, caption=text, reply_markup=profile_back.as_markup(), parse_mode="HTML")
        else:
            await call.message.answer(text, reply_markup=back_menu(), parse_mode="HTML")
    except Exception:
        log.exception("Could not load Telegram profile photo")
        await call.message.answer(text, reply_markup=back_menu(), parse_mode="HTML")
    await call.answer()


@router.callback_query(F.data == "reviews")
async def reviews(call: CallbackQuery):
    orders = await get_reviewable_orders(call.from_user.id)
    recent = await get_recent_reviews(5)
    lines = ["⭐ <b>Отзывы</b>"]
    if recent:
        lines.append("\n<b>Последние отзывы:</b>")
        for item in recent:
            lines.append(
                f"\n{ '⭐' * item['rating'] } · {escape(item['full_name'] or 'Покупатель')}\n"
                f"{escape(item['comment'])}"
            )
    else:
        lines.append("\nПока отзывов нет.")
    if orders:
        lines.append("\nВыберите завершённый заказ, чтобы оставить отзыв:")
        await call.message.edit_text(
            "\n".join(lines), reply_markup=review_order_keyboard(orders), parse_mode="HTML"
        )
    else:
        lines.append("\nОставить отзыв можно после завершённого заказа.")
        await call.message.edit_text("\n".join(lines), reply_markup=back_menu(), parse_mode="HTML")
    await call.answer()


@router.callback_query(F.data.startswith("review_order:"))
async def choose_review_order(call: CallbackQuery):
    order_id = int(call.data.split(":")[1])
    eligible = await get_reviewable_orders(call.from_user.id)
    if not any(row["id"] == order_id for row in eligible):
        await call.answer("Этот заказ уже оценён или недоступен.", show_alert=True)
        return
    await call.message.edit_text(
        f"Оцените заказ #{order_id}:",
        reply_markup=rating_keyboard(order_id)
    )
    await call.answer()


@router.callback_query(F.data.startswith("review_rating:"))
async def choose_rating(call: CallbackQuery, state: FSMContext):
    _, order_id, rating = call.data.split(":")
    order_id, rating = int(order_id), int(rating)
    if rating not in range(1, 6):
        await call.answer("Некорректная оценка.", show_alert=True)
        return
    eligible = await get_reviewable_orders(call.from_user.id)
    if not any(row["id"] == order_id for row in eligible):
        await call.answer("Заказ недоступен для отзыва.", show_alert=True)
        return
    await state.update_data(order_id=order_id, rating=rating)
    await state.set_state(ReviewForm.waiting_for_comment)
    await call.message.answer("Напишите отзыв одним сообщением (до 700 символов).")
    await call.answer()


@router.message(ReviewForm.waiting_for_comment)
async def receive_review(message: Message, state: FSMContext, bot: Bot):
    comment = (message.text or "").strip()
    if not comment or len(comment) > 700:
        await message.answer("Отправьте текст отзыва длиной от 1 до 700 символов.")
        return
    data = await state.get_data()
    ok = await add_review(message.from_user.id, data["order_id"], data["rating"], comment)
    await state.clear()
    if not ok:
        await message.answer("Не удалось сохранить отзыв: заказ уже оценён или не завершён.")
        return
    await message.answer("Спасибо! Отзыв сохранён.")
    if config.reviews_chat_id:
        try:
            await bot.send_message(
                config.reviews_chat_id,
                f"⭐ <b>Новый отзыв</b>\nОценка: {'⭐' * data['rating']}\n"
                f"Заказ: #{data['order_id']}\n"
                f"Покупатель: {escape(message.from_user.full_name)}\n\n{escape(comment)}",
                parse_mode="HTML"
            )
        except Exception:
            log.exception("Could not publish review to configured chat")


@router.callback_query(F.data == "review_cancel")
async def cancel_review(call: CallbackQuery, state: FSMContext):
    await state.clear()
    await call.message.edit_text("Оставление отзыва отменено.", reply_markup=back_menu())
    await call.answer()


@router.callback_query(F.data == "admin")
async def admin_panel(call: CallbackQuery):
    if call.from_user.id not in config.admin_ids:
        await call.answer("Нет доступа.", show_alert=True)
        return
    users, completed, reviews_count = await get_admin_stats()
    products = await list_products(active_only=False)
    kb = InlineKeyboardBuilder()
    kb.button(text="➕ Добавить товар", callback_data="product_add")
    kb.button(text="📦 Список товаров", callback_data="product_list")
    kb.button(text="↩️ Назад", callback_data="home")
    kb.adjust(1)
    await call.message.edit_text(
        "🛠 <b>Панель администратора</b>\n\n"
        f"👥 Пользователей: {users}\n"
        f"✅ Завершённых заказов: {completed}\n"
        f"⭐ Отзывов: {reviews_count}\n"
        f"📦 Активных товаров: {sum(1 for p in products if p['active'])}",
        reply_markup=kb.as_markup(), parse_mode="HTML"
    )
    await call.answer()

@router.callback_query(F.data == "product_add")
async def product_add_start(call: CallbackQuery, state: FSMContext):
    if call.from_user.id not in config.admin_ids:
        await call.answer("Нет доступа.", show_alert=True)
        return
    await state.set_state(ProductForm.waiting_for_name)
    await call.message.answer("Введите название цифровой подписки или услуги:")
    await call.answer()

@router.message(ProductForm.waiting_for_name)
async def product_name(message: Message, state: FSMContext):
    name = (message.text or "").strip()
    if not name or len(name) > 80:
        await message.answer("Название должно содержать от 1 до 80 символов.")
        return
    await state.update_data(name=name)
    await state.set_state(ProductForm.waiting_for_description)
    await message.answer("Введите описание товара (до 500 символов). Для пустого описания отправьте дефис -")

@router.message(ProductForm.waiting_for_description)
async def product_description(message: Message, state: FSMContext):
    description = (message.text or "").strip()
    if len(description) > 500:
        await message.answer("Описание слишком длинное. Максимум 500 символов.")
        return
    await state.update_data(description="" if description == "-" else description)
    await state.set_state(ProductForm.waiting_for_price)
    await message.answer("Введите цену числом, например 9.99:")

@router.message(ProductForm.waiting_for_price)
async def product_price(message: Message, state: FSMContext):
    raw = (message.text or "").strip().replace(",", ".")
    try:
        price = float(raw)
        if price < 0 or price > 1000000:
            raise ValueError
    except ValueError:
        await message.answer("Введите корректную неотрицательную цену, например 9.99.")
        return
    data = await state.get_data()
    await add_product(data["name"], data["description"], price)
    await state.clear()
    await message.answer("✅ Товар добавлен в каталог. Откройте админ-панель, чтобы продолжить.")

@router.callback_query(F.data == "product_list")
async def product_list(call: CallbackQuery):
    if call.from_user.id not in config.admin_ids:
        await call.answer("Нет доступа.", show_alert=True)
        return
    products = await list_products(active_only=False)
    kb = InlineKeyboardBuilder()
    lines = ["📦 <b>Товары</b>"]
    for p in products:
        status = "активен" if p["active"] else "скрыт"
        lines.append(f"\n#{p['id']} · {escape(p['name'])} · {p['price']:.2f} · {status}")
        if p["active"]:
            kb.button(text=f"🗑 Удалить #{p['id']}", callback_data=f"product_delete:{p['id']}")
    if not products:
        lines.append("\nТоваров пока нет.")
    kb.button(text="↩️ В админ-панель", callback_data="admin")
    kb.adjust(1)
    await call.message.edit_text("\n".join(lines), reply_markup=kb.as_markup(), parse_mode="HTML")
    await call.answer()

@router.callback_query(F.data.startswith("product_delete:"))
async def product_delete(call: CallbackQuery):
    if call.from_user.id not in config.admin_ids:
        await call.answer("Нет доступа.", show_alert=True)
        return
    try:
        product_id = int(call.data.split(":")[1])
    except (ValueError, IndexError):
        await call.answer("Некорректный товар.", show_alert=True)
        return
    deleted = await delete_product(product_id)
    await call.answer("Товар удалён из каталога." if deleted else "Товар не найден.")
    products = await list_products(active_only=False)
    kb = InlineKeyboardBuilder()
    lines = ["📦 <b>Товары</b>"]
    for p in products:
        status = "активен" if p["active"] else "скрыт"
        lines.append(f"\n#{p['id']} · {escape(p['name'])} · {p['price']:.2f} · {status}")
        if p["active"]:
            kb.button(text=f"🗑 Удалить #{p['id']}", callback_data=f"product_delete:{p['id']}")
    kb.button(text="↩️ В админ-панель", callback_data="admin")
    kb.adjust(1)
    await call.message.edit_text("\n".join(lines), reply_markup=kb.as_markup(), parse_mode="HTML")
