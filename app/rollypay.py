import aiohttp
from decimal import Decimal
from urllib.parse import urlparse

from app.config import settings


class RollyPayError(RuntimeError):
    pass


async def create_payment(order_id: int, amount_minor: int, currency: str, description: str):
    if not settings.rollypay_api_key:
        raise RollyPayError("RollyPay API key is not configured")
    amount = f"{Decimal(amount_minor) / Decimal(100):.2f}"
    payload = {
        "amount": amount,
        "payment_currency": currency,
        "order_id": f"cs-{order_id}",
        "description": description[:200],
        "success_redirect_url": settings.rollypay_success_url or None,
        "fail_redirect_url": settings.rollypay_fail_url or None,
    }
    payload = {key: value for key, value in payload.items() if value is not None}
    timeout = aiohttp.ClientTimeout(total=20)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        async with session.post(
            "https://rollypay.io/api/v1/payments",
            json=payload,
            headers={
                "X-API-Key": settings.rollypay_api_key,
                "X-Nonce": __import__("uuid").uuid4().hex,
            },
        ) as response:
            data = await response.json(content_type=None)
            if response.status >= 400:
                raise RollyPayError(f"RollyPay API returned HTTP {response.status}")
    pay_url = data.get("pay_url")
    payment_id = data.get("payment_id")
    parsed = urlparse(pay_url or "")
    if not payment_id or parsed.scheme != "https" or not parsed.netloc:
        raise RollyPayError("RollyPay returned an invalid payment response")
    return payment_id, pay_url
