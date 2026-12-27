# CrazyStore

Telegram shop foundation built with Python, Aiogram 3 and SQLite.

## Current functionality
- /start registration and CrazyStore main menu
- Catalog navigation: categories to services
- Owner/admin-only management panel
- Add, list and archive categories and services
- User lookup and administrator balance adjustments with an audit history
- User profiles and reviews for completed orders

## Owner setup
Owner Telegram ID: 6780071717. Set OWNER_ID=6780071717 in the hosting environment.

## Deploy on Bothost
1. Upload this repository or its ZIP archive to a Python service.
2. Install dependencies from requirements.txt.
3. Set BOT_TOKEN from @BotFather in the hosting environment. Never commit it.
4. Set OWNER_ID=6780071717 and SUPPORT_URL.
5. Set DB_PATH to a persistent storage path provided by the host.
6. Start command: python main.py.

## Payment and key delivery status
Payment processing, stock-based key delivery and duration-based variants are not implemented yet. Do not mark an order paid based on a browser redirect. Any provider integration must use its official API, verified server-to-server notifications, idempotency and reconciliation. Digital goods sold inside Telegram bots must follow Telegram's current Stars requirements; external checkout must not be used to bypass platform rules.

## Security
- Never commit .env, bot tokens, payment secrets or customer key stock.
- Store secrets only in hosting environment variables.
- Keep operational repositories private where appropriate.
- Store SQLite data on persistent host storage to survive restarts.
