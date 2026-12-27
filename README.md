# CrazyStore

A Telegram store bot built with Python, aiogram 3 and SQLite.

## Included
- Category and service catalog
- Owner-only admin panel (OWNER_ID)
- Create service plans for 1, 7, 14, 30 and 60 days
- Bulk key-stock import (one key per line, up to 500 per message)
- Per-invoice inventory reservation to prevent overselling
- Telegram Stars invoices for digital goods sold inside Telegram
- Separate RollyPay checkout for admin-confirmed eligible external goods/services
- Signed RollyPay webhook with amount/currency/order verification and idempotent payment updates
- Payment pre-checkout validation and idempotent key delivery
- Customer order history
- Admin stock and sales overview

## Run locally or on Bothost
1. Install Python 3.12+.
2. Install dependencies: `pip install -r requirements.txt`.
3. Set environment variables in the host panel (or copy `.env.example` to `.env`):
   - `BOT_TOKEN`: token from @BotFather
   - `OWNER_ID`: `6780071717`
   - `DB_PATH`: path to persistent SQLite storage, e.g. `./data/crazystore.sqlite3`
   - `ROLLYPAY_API_KEY`: RollyPay terminal API key
   - `ROLLYPAY_SIGNING_SECRET`: RollyPay webhook signing secret
   - `ROLLYPAY_SUCCESS_URL` / `ROLLYPAY_FAIL_URL`: optional redirects
   - `PORT`: public HTTP port for webhook receiver (default `8080`)
4. Start command: `python main.py`.

Do not commit bot tokens, payment secrets or key stock. Use persistent storage for the database. The bot must be started with the new token for @CrazyMarketKeybot; no token is stored in this repository. Configure the RollyPay terminal callback URL as `https://YOUR_PUBLIC_HOST/webhooks/rollypay`.

## Payment note
Digital goods sold inside Telegram bots and Mini Apps must use Telegram Stars (XTR) under Telegram's current rules. This project uses Stars invoices. It does not integrate RollyPay for in-bot digital-key checkout. RollyPay is shown only in a separate catalog for offers the owner explicitly confirms are eligible for external payment. Do not list digital goods sold inside Telegram there. Payment is marked paid only after a valid HMAC-SHA256 callback whose order ID, amount and currency match the pending order.
