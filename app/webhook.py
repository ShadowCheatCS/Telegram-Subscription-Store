import hashlib
import hmac
import json
import logging

from aiohttp import web

from app.config import settings
from app.db import mark_external_paid

log = logging.getLogger(__name__)


def _valid_signature(raw_body: bytes, timestamp: str, signature: str) -> bool:
    if not settings.rollypay_signing_secret or not timestamp or not signature:
        return False
    signed = timestamp.encode("utf-8") + b"." + raw_body
    expected = hmac.new(
        settings.rollypay_signing_secret.encode("utf-8"),
        signed,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, signature)


def create_web_app(bot):
    async def rollypay_callback(request: web.Request):
        raw_body = await request.read()
        timestamp = request.headers.get("X-Timestamp", "")
        signature = request.headers.get("X-Signature", "")
        if not _valid_signature(raw_body, timestamp, signature):
            return web.Response(status=403, text="Invalid signature")

        try:
            event = json.loads(raw_body)
        except (json.JSONDecodeError, UnicodeDecodeError):
            return web.Response(status=400, text="Invalid JSON")

        if event.get("event_type") != "payment.paid" or event.get("status") != "paid":
            return web.Response(status=200, text="Ignored")

        raw_order_id = str(event.get("order_id", ""))
        if not raw_order_id.startswith("cs-"):
            return web.Response(status=200, text="Not a CrazyStore order")
        try:
            order_id = int(raw_order_id[3:])
        except ValueError:
            return web.Response(status=400, text="Invalid order id")

        result = await mark_external_paid(
            order_id=order_id,
            payment_id=str(event.get("payment_id", "")),
            amount=str(event.get("amount", "")),
            currency=str(event.get("currency", "")),
        )
        if result is None:
            log.warning("RollyPay callback did not match a pending CrazyStore order: %s", raw_order_id)
            return web.Response(status=409, text="Order mismatch or not pending")

        if not result["already_paid"]:
            user_id = result["telegram_id"]
            try:
                await bot.send_message(
                    user_id,
                    f"✅ <b>Оплата заказа #{order_id} подтверждена RollyPay.</b>\n"
                    "Заказ принят. Для получения товара или услуги ожидайте связи продавца.",
                )
                if settings.owner_id:
                    await bot.send_message(
                        settings.owner_id,
                        f"💳 RollyPay: заказ #{order_id} оплачен. Покупатель: <code>{user_id}</code>.",
                    )
            except Exception:
                log.exception("Could not send RollyPay payment notification for order %s", order_id)
        return web.Response(status=200, text="OK")

    app = web.Application(client_max_size=64 * 1024)
    app.router.add_post("/webhooks/rollypay", rollypay_callback)
    return app
