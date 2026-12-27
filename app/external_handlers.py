from decimal import Decimal, InvalidOperation
from html import escape

from aiogram import Router, F
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.config import settings
from app.db import (
    add_external_offer, list_external_offers, get_external_offer,
    create_external_order, set_external_payment,
)
from app.rollypay import create_payment, RollyPayError

router = Router()


class ExternalOfferForm(StatesGroup):
    title = State()
    description = State()
    price = State()


def is_owner(user_id: int) -> bool:
    return user_id == settings.owner_id


@router.callback_query(F.data == "external_offer_add")
async def external_offer_add_start(call: CallbackQuery, state: FSMContext):
    if not is_owner(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    kb = InlineKeyboardBuilder()
    kb.button(text="Подтверждаю допустимость внешней оплаты", callback_data="external_eligibility_yes")
    kb.button(text="Отмена", callback_data="admin")
    kb.adjust(1)
    await call.message.edit_text(
        "Подтвердите: это не цифровой товар, продаваемый внутри Telegram, "
        "и для этой позиции разрешена внешняя оплата. Цифровые ключи остаются на Stars.",
        reply_markup=kb.as_markup(),
    )
    await call.answer()


@router.callback_query(F.data == "external_eligibility_yes")
async def external_offer_eligibility(call: CallbackQuery, state: FSMContext):
    if not is_owner(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    await state.set_state(ExternalOfferForm.title)
    await call.message.answer("Введите название товара или услуги:")
    await call.answer()


@router.message(ExternalOfferForm.title)
async def external_offer_title(message: Message, state: FSMContext):
    if not is_owner(message.from_user.id):
        await state.clear()
        return
    title = (message.text or "").strip()
    if not title or len(title) > 100:
        await message.answer("Название должно быть от 1 до 100 символов.")
        return
    await state.update_data(title=title)
    await state.set_state(ExternalOfferForm.description)
    await message.answer("Введите описание или отправьте дефис:")


@router.message(ExternalOfferForm.description)
async def external_offer_description(message: Message, state: FSMContext):
    if not is_owner(message.from_user.id):
        await state.clear()
        return
    description = (message.text or "").strip()
    if len(description) > 500:
        await message.answer("Описание слишком длинное.")
        return
    await state.update_data(description="" if description == "-" else description)
    await state.set_state(ExternalOfferForm.price)
    await message.answer("Введите цену в рублях, например 499 или 499.90:")


@router.message(ExternalOfferForm.price)
async def external_offer_price(message: Message, state: FSMContext):
    if not is_owner(message.from_user.id):
        await state.clear()
        return
    try:
        value = Decimal((message.text or "").strip().replace(",", "."))
        if value <= 0 or value > Decimal("1000000") or value.as_tuple().exponent < -2:
            raise ValueError
        amount_minor = int(value * 100)
    except (InvalidOperation, ValueError):
        await message.answer("Укажите цену от 0.01 до 1 000 000 ₽, максимум 2 знака после запятой.")
        return
    data = await state.get_data()
    offer_id = await add_external_offer(data["title"], data["description"], amount_minor)
    await state.clear()
    await message.answer(f"Внешняя позиция #{offer_id} добавлена. Оплата — RollyPay.")


@router.callback_query(F.data == "external_catalog")
async def external_catalog(call: CallbackQuery):
    offers = await list_external_offers()
    kb = InlineKeyboardBuilder()
    for offer in offers:
        amount = Decimal(offer["amount_minor"]) / Decimal(100)
        kb.button(text=f"{offer['title']} · {amount:.2f} ₽", callback_data=f"externalbuy:{offer['id']}")
    kb.button(text="↩️ Главное меню", callback_data="home")
    kb.adjust(1)
    message = "🧰 <b>Другие товары и услуги</b>\n\n"
    message += "Выберите позицию:" if offers else "Пока нет доступных позиций."
    await call.message.edit_text(message, reply_markup=kb.as_markup())
    await call.answer()


@router.callback_query(F.data.startswith("externalbuy:"))
async def external_buy(call: CallbackQuery):
    try:
        offer_id = int(call.data.split(":", 1)[1])
    except ValueError:
        await call.answer("Некорректная позиция.", show_alert=True)
        return
    offer = await get_external_offer(offer_id)
    if not offer:
        await call.answer("Позиция недоступна.", show_alert=True)
        return
    order = await create_external_order(call.from_user.id, offer_id)
    if not order:
        await call.answer("Не удалось создать заказ.", show_alert=True)
        return
    try:
        payment_id, pay_url = await create_payment(
            order_id=order["id"],
            amount_minor=order["amount_minor"],
            currency=order["currency"],
            description=f"CrazyStore: {offer['title']}",
        )
        await set_external_payment(order["id"], payment_id, pay_url)
    except Exception:
        await call.message.answer("Не удалось создать платёж RollyPay. Попробуйте позже.")
        await call.answer()
        return
    kb = InlineKeyboardBuilder()
    kb.button(text="💳 Перейти к оплате RollyPay", url=pay_url)
    kb.adjust(1)
    amount = Decimal(order["amount_minor"]) / Decimal(100)
    await call.message.answer(
        f"🧾 <b>Заказ #{order['id']}</b>\n{escape(offer['title'])}\n"
        f"Сумма: {amount:.2f} ₽\n\nПосле оплаты дождитесь подтверждения RollyPay.",
        reply_markup=kb.as_markup(),
    )
    await call.answer("Ссылка на оплату создана.")
