from html import escape

from aiogram import Router, F
from aiogram.filters import CommandStart, Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.config import settings
from app.db import add_category, add_service, list_categories, list_services

router = Router()


class CategoryForm(StatesGroup):
    name = State()


class ServiceForm(StatesGroup):
    category = State()
    name = State()
    description = State()
    price = State()


def owner(user_id: int) -> bool:
    return user_id == settings.owner_id


def home_keyboard(user_id: int):
    kb = InlineKeyboardBuilder()
    kb.button(text="🛍 Каталог", callback_data="catalog")
    if owner(user_id):
        kb.button(text="⚙️ Админ-панель", callback_data="admin")
    kb.adjust(1)
    return kb.as_markup()


@router.message(CommandStart())
async def start(message: Message):
    await message.answer("🛒 <b>CrazyStore</b>\n\nДобро пожаловать!", reply_markup=home_keyboard(message.from_user.id))


@router.callback_query(F.data == "home")
async def home(call: CallbackQuery):
    await call.message.edit_text("🛒 <b>CrazyStore</b>", reply_markup=home_keyboard(call.from_user.id))
    await call.answer()


@router.callback_query(F.data == "catalog")
async def catalog(call: CallbackQuery):
    categories = await list_categories()
    kb = InlineKeyboardBuilder()
    for category in categories:
        kb.button(text=category["name"], callback_data=f"cat:{category['id']}")
    kb.button(text="↩️ Назад", callback_data="home")
    kb.adjust(1)
    await call.message.edit_text("🛍 <b>Каталог CrazyStore</b>\n\nВыберите категорию:", reply_markup=kb.as_markup())
    await call.answer()


@router.callback_query(F.data.startswith("cat:"))
async def category(call: CallbackQuery):
    category_id = int(call.data.split(":", 1)[1])
    services = await list_services(category_id)
    lines = ["📦 <b>Услуги</b>"]
    for item in services:
        lines.append(f"\n<b>{escape(item['name'])}</b> — {item['price_minor'] / 100:.2f}\n{escape(item['description'])}")
    if not services:
        lines.append("\nПока услуг нет.")
    kb = InlineKeyboardBuilder()
    kb.button(text="↩️ К категориям", callback_data="catalog")
    await call.message.edit_text("\n".join(lines), reply_markup=kb.as_markup())
    await call.answer()


@router.callback_query(F.data == "admin")
async def admin(call: CallbackQuery):
    if not owner(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    kb = InlineKeyboardBuilder()
    kb.button(text="➕ Добавить категорию", callback_data="category_add")
    kb.button(text="➕ Добавить услугу", callback_data="service_add")
    kb.button(text="↩️ Назад", callback_data="home")
    kb.adjust(1)
    await call.message.edit_text("⚙️ <b>Админ-панель CrazyStore</b>", reply_markup=kb.as_markup())
    await call.answer()


@router.callback_query(F.data == "category_add")
async def category_add(call: CallbackQuery, state: FSMContext):
    if not owner(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    await state.set_state(CategoryForm.name)
    await call.message.answer("Отправьте название новой категории:")
    await call.answer()


@router.message(CategoryForm.name)
async def category_save(message: Message, state: FSMContext):
    if not owner(message.from_user.id):
        await state.clear()
        return
    name = (message.text or "").strip()
    if not name or len(name) > 60:
        await message.answer("Название должно быть от 1 до 60 символов.")
        return
    try:
        await add_category(name)
    except Exception:
        await message.answer("Категория с таким названием уже существует.")
        return
    await state.clear()
    await message.answer("✅ Категория добавлена.")


@router.callback_query(F.data == "service_add")
async def service_add_start(call: CallbackQuery, state: FSMContext):
    if not owner(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    categories = await list_categories()
    if not categories:
        await call.answer("Сначала добавьте категорию.", show_alert=True)
        return
    kb = InlineKeyboardBuilder()
    for item in categories:
        kb.button(text=item["name"], callback_data=f"servicecat:{item['id']}")
    kb.adjust(1)
    await call.message.edit_text("Выберите категорию для услуги:", reply_markup=kb.as_markup())
    await call.answer()


@router.callback_query(F.data.startswith("servicecat:"))
async def service_choose_category(call: CallbackQuery, state: FSMContext):
    if not owner(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    await state.update_data(category_id=int(call.data.split(":", 1)[1]))
    await state.set_state(ServiceForm.name)
    await call.message.answer("Введите название услуги:")
    await call.answer()


@router.message(ServiceForm.name)
async def service_name(message: Message, state: FSMContext):
    name = (message.text or "").strip()
    if not name or len(name) > 80:
        await message.answer("Название должно быть от 1 до 80 символов.")
        return
    await state.update_data(name=name)
    await state.set_state(ServiceForm.description)
    await message.answer("Введите описание услуги или отправьте дефис:")


@router.message(ServiceForm.description)
async def service_description(message: Message, state: FSMContext):
    description = (message.text or "").strip()
    if len(description) > 500:
        await message.answer("Описание слишком длинное.")
        return
    await state.update_data(description="" if description == "-" else description)
    await state.set_state(ServiceForm.price)
    await message.answer("Введите цену в формате 12.50:")


@router.message(ServiceForm.price)
async def service_price(message: Message, state: FSMContext):
    if not owner(message.from_user.id):
        await state.clear()
        return
    try:
        raw = (message.text or "").strip().replace(",", ".")
        price_minor = round(float(raw) * 100)
        if price_minor < 0 or price_minor > 100_000_000:
            raise ValueError
    except ValueError:
        await message.answer("Введите корректную неотрицательную цену.")
        return
    data = await state.get_data()
    await add_service(data["category_id"], data["name"], data["description"], price_minor)
    await state.clear()
    await message.answer("✅ Услуга добавлена в каталог.")


@router.message(Command("admin"))
async def admin_command(message: Message):
    if not owner(message.from_user.id):
        await message.answer("Нет доступа.")
        return
    await message.answer("⚙️ <b>Админ-панель CrazyStore</b>", reply_markup=home_keyboard(message.from_user.id))
