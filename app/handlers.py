import secrets
from html import escape

from aiogram import Router, F
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery, LabeledPrice, PreCheckoutQuery

from app.config import settings
from app.db import (
    add_category, add_service, add_variant, add_keys, create_order,
    fulfill_paid_order, get_variant, inventory_counts, list_all_services,
    list_categories, list_services, list_variants, order_for_precheckout,
    upsert_user, user_orders, sales_stats,
)

router = Router()
ALLOWED_DURATIONS = {1, 7, 14, 30, 60}


class CategoryForm(StatesGroup):
    name = State()


class ServiceForm(StatesGroup):
    category_id = State()
    name = State()
    description = State()


class VariantForm(StatesGroup):
    service_id = State()
    duration = State()
    price = State()


class StockForm(StatesGroup):
    variant_id = State()
    keys = State()


def owner(user_id: int) -> bool:
    return user_id == settings.owner_id


def home_keyboard(user_id: int):
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    kb = InlineKeyboardBuilder()
    kb.button(text="🛍 Каталог", callback_data="catalog")
    kb.button(text="🧾 Мои заказы", callback_data="my_orders")
    if owner(user_id):
        kb.button(text="⚙️ Админ-панель", callback_data="admin")
    kb.adjust(1)
    return kb.as_markup()


async def show_admin(target):
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    kb = InlineKeyboardBuilder()
    kb.button(text="➕ Добавить категорию", callback_data="category_add")
    kb.button(text="➕ Добавить услугу", callback_data="service_add")
    kb.button(text="🗓 Добавить тариф", callback_data="variant_add")
    kb.button(text="🔑 Загрузить ключи", callback_data="stock_add")
    kb.button(text="📊 Остатки склада", callback_data="inventory")
    kb.button(text="📈 Статистика", callback_data="stats")
    kb.button(text="↩️ Главное меню", callback_data="home")
    kb.adjust(1)
    await target.answer("⚙️ <b>Админ-панель CrazyStore</b>", reply_markup=kb.as_markup())


@router.message(CommandStart())
async def start(message: Message):
    await upsert_user(message.from_user.id, message.from_user.username, message.from_user.full_name)
    await message.answer("🛒 <b>CrazyStore</b>\n\nДобро пожаловать!", reply_markup=home_keyboard(message.from_user.id))


@router.callback_query(F.data == "home")
async def home(call: CallbackQuery):
    await call.message.edit_text("🛒 <b>CrazyStore</b>", reply_markup=home_keyboard(call.from_user.id))
    await call.answer()


@router.callback_query(F.data == "catalog")
async def catalog(call: CallbackQuery):
    from aiogram.utils.keyboard import InlineKeyboardBuilder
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
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    try:
        category_id = int(call.data.split(":", 1)[1])
    except ValueError:
        await call.answer("Некорректная категория.", show_alert=True)
        return
    services = await list_services(category_id)
    kb = InlineKeyboardBuilder()
    for item in services:
        kb.button(text=item["name"], callback_data=f"service:{item['id']}")
    kb.button(text="↩️ К категориям", callback_data="catalog")
    kb.adjust(1)
    await call.message.edit_text("📦 <b>Выберите услугу</b>", reply_markup=kb.as_markup())
    await call.answer()


@router.callback_query(F.data.startswith("service:"))
async def service(call: CallbackQuery):
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    try:
        service_id = int(call.data.split(":", 1)[1])
    except ValueError:
        await call.answer("Некорректная услуга.", show_alert=True)
        return
    variants = await list_variants(service_id)
    kb = InlineKeyboardBuilder()
    lines = ["🗓 <b>Выберите срок действия</b>"]
    for item in variants:
        kb.button(
            text=f"{item['duration_days']} дн. · {item['price_stars']} ⭐ · в наличии: {item['stock']}",
            callback_data=f"buy:{item['id']}",
        )
    kb.button(text="↩️ Назад", callback_data="catalog")
    kb.adjust(1)
    if not variants:
        lines.append("\nТарифы пока не добавлены.")
    await call.message.edit_text("\n".join(lines), reply_markup=kb.as_markup())
    await call.answer()


@router.callback_query(F.data.startswith("buy:"))
async def buy(call: CallbackQuery):
    try:
        variant_id = int(call.data.split(":", 1)[1])
    except ValueError:
        await call.answer("Некорректный тариф.", show_alert=True)
        return
    variant = await get_variant(variant_id)
    if not variant:
        await call.answer("Тариф недоступен.", show_alert=True)
        return
    payload = secrets.token_urlsafe(24)
    order = await create_order(call.from_user.id, variant_id, payload)
    if not order:
        await call.answer("Ключей для этого тарифа пока нет.", show_alert=True)
        return
    await call.bot.send_invoice(
        chat_id=call.from_user.id,
        title=f"{variant['service_name']} · {variant['duration_days']} дней",
        description=f"Цифровой ключ CrazyStore на {variant['duration_days']} дней",
        payload=payload,
        provider_token="",
        currency="XTR",
        prices=[LabeledPrice(label=f"Ключ на {variant['duration_days']} дней", amount=order["amount_stars"])],
    )
    await call.answer("Счёт создан.")


@router.pre_checkout_query()
async def pre_checkout(query: PreCheckoutQuery):
    order = await order_for_precheckout(query.invoice_payload, query.from_user.id, query.total_amount)
    if not order:
        await query.answer(ok=False, error_message="Заказ недоступен или ключи закончились. Вернитесь в каталог.")
        return
    await query.answer(ok=True)


@router.message(F.successful_payment)
async def successful_payment(message: Message):
    payment = message.successful_payment
    result = await fulfill_paid_order(
        payment.invoice_payload,
        message.from_user.id,
        payment.total_amount,
        payment.telegram_payment_charge_id,
    )
    if not result:
        await message.answer("Оплата получена, но заказ не удалось автоматически сопоставить. Обратитесь в поддержку и укажите ID платежа.")
        return
    if not result["delivered"]:
        await message.answer(
            f"Оплата заказа #{result['order_id']} получена, но остаток ключей закончился в момент выдачи. "
            "Пожалуйста, обратитесь в поддержку для завершения заказа."
        )
        return
    await message.answer(
        f"✅ <b>Оплата прошла!</b>\nЗаказ: #{result['order_id']}\n\n"
        f"🔑 Ваш ключ:\n<code>{escape(result['key'])}</code>\n\n"
        "Сохраните его в надёжном месте."
    )




@router.callback_query(F.data == "my_orders")
async def my_orders(call: CallbackQuery):
    rows = await user_orders(call.from_user.id)
    lines = ["🧾 <b>Ваши последние заказы</b>"]
    labels = {
        "pending": "Ожидает оплаты",
        "paid": "Оплачен, требуется проверка выдачи",
        "fulfilled": "Выдан",
        "failed": "Истёк или отменён",
    }
    for row in rows:
        lines.append(
            f"\nЗаказ #{row['id']} · {escape(row['service_name'])} · {row['duration_days']} дн. "
            f"— {row['amount_stars']} ⭐\nСтатус: {labels.get(row['status'], row['status'])}"
        )
    for row in rows:
        if row["status"] == "fulfilled" and row["delivered_key"]:
            lines.append(f"\nКлюч заказа #{row['id']}: <code>{escape(row['delivered_key'])}</code>")
    if not rows:
        lines.append("\nПокупок пока нет.")
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    kb = InlineKeyboardBuilder()
    kb.button(text="↩️ Главное меню", callback_data="home")
    await call.message.edit_text("\n".join(lines), reply_markup=kb.as_markup())
    await call.answer()


@router.callback_query(F.data == "stats")
async def stats(call: CallbackQuery):
    if not owner(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    data = await sales_stats()
    await call.message.edit_text(
        "📈 <b>Статистика CrazyStore</b>\n\n"
        f"Пользователей: {data['users']}\n"
        f"Всего заказов: {data['orders']}\n"
        f"Успешно выдано: {data['fulfilled']}\n"
        f"Выручка: {data['revenue']} ⭐\n"
        f"Свободных ключей на складе: {data['stock']}",
        reply_markup=home_keyboard(call.from_user.id),
    )
    await call.answer()


@router.callback_query(F.data == "admin")
async def admin(call: CallbackQuery):
    if not owner(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    kb = InlineKeyboardBuilder()
    kb.button(text="➕ Добавить категорию", callback_data="category_add")
    kb.button(text="➕ Добавить услугу", callback_data="service_add")
    kb.button(text="🗓 Добавить тариф", callback_data="variant_add")
    kb.button(text="🔑 Загрузить ключи", callback_data="stock_add")
    kb.button(text="📊 Остатки склада", callback_data="inventory")
    kb.button(text="📈 Статистика", callback_data="stats")
    kb.button(text="💳 Настройка платежей", callback_data="payment_settings")
    kb.button(text="↩️ Назад", callback_data="home")
    kb.adjust(1)
    await call.message.edit_text("⚙️ <b>Админ-панель CrazyStore</b>", reply_markup=kb.as_markup())
    await call.answer()


@router.callback_query(F.data == "payment_settings")
async def payment_settings(call: CallbackQuery):
    if not owner(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    api_ready = bool(settings.rollypay_api_key)
    webhook_ready = bool(settings.rollypay_signing_secret)
    api_status = "✅ задан" if api_ready else "❌ не задан"
    webhook_status = "✅ задан" if webhook_ready else "❌ не задан"
    overall = "🟢 Переменные найдены" if api_ready and webhook_ready else "🟠 Требуется настройка"
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    kb = InlineKeyboardBuilder()
    kb.button(text="🔌 Подключить RollyPay", callback_data="rollypay_connect_info")
    kb.button(text="🔄 Проверить настройки", callback_data="rollypay_check")
    kb.button(text="↩️ В админ-панель", callback_data="admin")
    kb.adjust(1)
    await call.message.edit_text(
        "💳 <b>Настройка платежей CrazyStore</b>\\n\\n"
        "Цифровые ключи внутри Telegram: <b>Telegram Stars</b>.\\n"
        "RollyPay можно использовать только для отдельных внешних услуг, если такая оплата разрешена.\\n\\n"
        f"Статус RollyPay: {overall}\\n"
        f"API Key: {api_status}\\n"
        f"Webhook Secret: {webhook_status}\\n\\n"
        "Нажмите «Подключить RollyPay», чтобы увидеть порядок безопасной настройки.",
        reply_markup=kb.as_markup(),
    )
    await call.answer()


@router.callback_query(F.data == "rollypay_connect_info")
async def rollypay_connect_info(call: CallbackQuery):
    if not owner(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    kb = InlineKeyboardBuilder()
    kb.button(text="🔄 Проверить настройки", callback_data="rollypay_check")
    kb.button(text="↩️ Назад", callback_data="payment_settings")
    kb.adjust(1)
    await call.message.edit_text(
        "🔌 <b>Подключение RollyPay</b>\\n\\n"
        "1. Совершеннолетний владелец платёжного аккаунта получает API Key и секрет подписи webhook в кабинете RollyPay.\\n"
        "2. В панели хостинга Bothost откройте настройки проекта → переменные окружения (Environment Variables / Secrets).\\n"
        "3. Добавьте переменные с точными именами:\\n"
        "<code>ROLLYPAY_API_KEY</code> — API Key\\n"
        "<code>ROLLYPAY_SIGNING_SECRET</code> — секрет подписи webhook\\n"
        "4. Укажите в кабинете провайдера HTTPS-адрес webhook вашего бота, заканчивающийся на <code>/webhooks/rollypay</code>, если этот формат поддерживается кабинетом.\\n"
        "5. Перезапустите бота и нажмите «Проверить настройки».\\n\\n"
        "⚠️ Не отправляйте ключи боту, в Telegram или в GitHub. Не вставляйте секреты в сообщения и логи. "
        "Текущий webhook необходимо сверить с официальным форматом подписи и событий RollyPay до включения реальных платежей.",
        reply_markup=kb.as_markup(),
    )
    await call.answer()


@router.callback_query(F.data == "rollypay_check")
async def rollypay_check(call: CallbackQuery):
    if not owner(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    api_ready = bool(settings.rollypay_api_key.strip())
    secret_ready = bool(settings.rollypay_signing_secret.strip())
    if api_ready and secret_ready:
        status = "🟢 Обе переменные найдены в окружении бота."
    elif api_ready:
        status = "🟠 API Key найден, но Webhook Secret отсутствует."
    elif secret_ready:
        status = "🟠 Webhook Secret найден, но API Key отсутствует."
    else:
        status = "🔴 Переменные RollyPay не найдены."
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    kb = InlineKeyboardBuilder()
    kb.button(text="↩️ К настройкам платежей", callback_data="payment_settings")
    kb.adjust(1)
    await call.message.edit_text(
        "🔎 <b>Проверка настроек RollyPay</b>\\n\\n"
        f"{status}\\n\\n"
        "Эта проверка подтверждает только наличие переменных в окружении. Она не выполняет тестовый запрос к RollyPay "
        "и не подтверждает, что webhook настроен и принимает подпись провайдера.",
        reply_markup=kb.as_markup(),
    )
    await call.answer()


@router.callback_query(F.data == "category_add")
async def category_add_start(call: CallbackQuery, state: FSMContext):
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
    from aiogram.utils.keyboard import InlineKeyboardBuilder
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
    if not owner(message.from_user.id):
        await state.clear()
        return
    name = (message.text or "").strip()
    if not name or len(name) > 80:
        await message.answer("Название должно быть от 1 до 80 символов.")
        return
    await state.update_data(name=name)
    await state.set_state(ServiceForm.description)
    await message.answer("Введите описание услуги или отправьте дефис:")


@router.message(ServiceForm.description)
async def service_description(message: Message, state: FSMContext):
    if not owner(message.from_user.id):
        await state.clear()
        return
    description = (message.text or "").strip()
    if len(description) > 500:
        await message.answer("Описание слишком длинное.")
        return
    data = await state.get_data()
    await add_service(data["category_id"], data["name"], "" if description == "-" else description)
    await state.clear()
    await message.answer("✅ Услуга добавлена. Теперь добавьте для неё тарифы.")


@router.callback_query(F.data == "variant_add")
async def variant_add_start(call: CallbackQuery, state: FSMContext):
    if not owner(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    services = await list_all_services()
    if not services:
        await call.answer("Сначала добавьте услугу.", show_alert=True)
        return
    kb = InlineKeyboardBuilder()
    for item in services:
        kb.button(text=f"{item['category_name']} · {item['name']}", callback_data=f"variantservice:{item['id']}")
    kb.adjust(1)
    await call.message.edit_text("Выберите услугу для нового тарифа:", reply_markup=kb.as_markup())
    await call.answer()


@router.callback_query(F.data.startswith("variantservice:"))
async def variant_choose_service(call: CallbackQuery, state: FSMContext):
    if not owner(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    await state.update_data(service_id=int(call.data.split(":", 1)[1]))
    await state.set_state(VariantForm.duration)
    await call.message.answer("Введите срок: 1, 7, 14, 30 или 60 дней.")
    await call.answer()


@router.message(VariantForm.duration)
async def variant_duration(message: Message, state: FSMContext):
    if not owner(message.from_user.id):
        await state.clear()
        return
    try:
        duration = int((message.text or "").strip())
        if duration not in ALLOWED_DURATIONS:
            raise ValueError
    except ValueError:
        await message.answer("Допустимые сроки: 1, 7, 14, 30, 60.")
        return
    await state.update_data(duration=duration)
    await state.set_state(VariantForm.price)
    await message.answer("Введите цену в Telegram Stars (целое число, например 100):")


@router.message(VariantForm.price)
async def variant_price(message: Message, state: FSMContext):
    if not owner(message.from_user.id):
        await state.clear()
        return
    try:
        price = int((message.text or "").strip())
        if not 1 <= price <= 100000:
            raise ValueError
    except ValueError:
        await message.answer("Цена должна быть целым числом от 1 до 100000 Stars.")
        return
    data = await state.get_data()
    try:
        await add_variant(data["service_id"], data["duration"], price)
    except Exception:
        await message.answer("Такой тариф уже существует для этой услуги.")
        return
    await state.clear()
    await message.answer("✅ Тариф добавлен. Теперь можно загрузить ключи для него.")


@router.callback_query(F.data == "stock_add")
async def stock_add_start(call: CallbackQuery, state: FSMContext):
    if not owner(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    services = await list_all_services()
    kb = InlineKeyboardBuilder()
    for service_item in services:
        kb.button(text=f"{service_item['category_name']} · {service_item['name']}", callback_data=f"stockservice:{service_item['id']}")
    kb.adjust(1)
    await call.message.edit_text("Выберите услугу для загрузки ключей:", reply_markup=kb.as_markup())
    await call.answer()


@router.callback_query(F.data.startswith("stockservice:"))
async def stock_choose_service(call: CallbackQuery, state: FSMContext):
    if not owner(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    service_id = int(call.data.split(":", 1)[1])
    variants = await list_variants(service_id)
    kb = InlineKeyboardBuilder()
    for item in variants:
        kb.button(text=f"{item['duration_days']} дн. · {item['price_stars']} ⭐", callback_data=f"stockvariant:{item['id']}")
    kb.adjust(1)
    if not variants:
        await call.answer("Сначала добавьте тариф.", show_alert=True)
        return
    await call.message.edit_text("Выберите тариф для загрузки ключей:", reply_markup=kb.as_markup())
    await call.answer()


@router.callback_query(F.data.startswith("stockvariant:"))
async def stock_choose_variant(call: CallbackQuery, state: FSMContext):
    if not owner(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    await state.update_data(variant_id=int(call.data.split(":", 1)[1]))
    await state.set_state(StockForm.keys)
    await call.message.answer(
        "Отправьте ключи одним сообщением: один ключ на строку.\n"
        "Максимум 500 строк за раз. Повторяющиеся ключи будут пропущены."
    )
    await call.answer()


@router.message(StockForm.keys)
async def stock_save(message: Message, state: FSMContext):
    if not owner(message.from_user.id):
        await state.clear()
        return
    raw = (message.text or "").splitlines()
    keys = list(dict.fromkeys(line.strip() for line in raw if line.strip()))
    if not keys or len(keys) > 500 or any(len(key) > 512 for key in keys):
        await message.answer("Нужно отправить от 1 до 500 ключей, каждый не длиннее 512 символов.")
        return
    data = await state.get_data()
    added, duplicates = await add_keys(data["variant_id"], keys)
    await state.clear()
    await message.answer(f"✅ Добавлено ключей: {added}\nПропущено повторов: {duplicates}")


@router.callback_query(F.data == "inventory")
async def inventory(call: CallbackQuery):
    if not owner(call.from_user.id):
        await call.answer("Нет доступа", show_alert=True)
        return
    rows = await inventory_counts()
    lines = ["📊 <b>Остатки склада CrazyStore</b>"]
    for row in rows:
        lines.append(
            f"\n{escape(row['category'])} / {escape(row['service'])} · {row['duration_days']} дн. "
            f"— {row['available']} шт. · {row['price_stars']} ⭐"
        )
    if not rows:
        lines.append("\nПока нет тарифов и ключей.")
    await call.message.edit_text("\n".join(lines), reply_markup=home_keyboard(call.from_user.id))
    await call.answer()
