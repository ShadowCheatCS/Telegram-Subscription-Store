# CrazyStore

A Telegram store bot built with Python, aiogram 3 and SQLite.

## Included
- Category and service catalog
- Owner-only admin panel (OWNER_ID)
- Create service plans for 1, 7, 14, 30 and 60 days
- Bulk key-stock import (one key per line, up to 500 per message)
- Per-invoice inventory reservation to prevent overselling
- Telegram Stars invoices for digital goods sold inside Telegram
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
4. Start command: `python main.py`.

Do not commit bot tokens, payment secrets or key stock. Use persistent storage for the database. The bot must be started with the new token for @CrazyMarketKeybot; no token is stored in this repository.

## Payment note
Digital goods sold inside Telegram bots and Mini Apps must use Telegram Stars (XTR) under Telegram's current rules. This project uses Stars invoices. It does not integrate RollyPay for in-bot digital-key checkout.
