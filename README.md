# CrazyStore

A new Telegram shop bot project. This repository's previous Telegram-Subscription-Store implementation has been replaced with a clean CrazyStore codebase.

## Stack
- Python 3.12+
- aiogram 3
- SQLite via aiosqlite

## Setup
1. Copy `.env.example` to `.env`.
2. Set `BOT_TOKEN` from @BotFather and `OWNER_ID=6780071717`.
3. Install: `pip install -r requirements.txt`.
4. Run: `python main.py`.

For Bothost, set the same values as environment variables in the service panel and use `python main.py` as the start command. Keep the database on persistent storage.

## Current scope
- `/start` and main menu
- Catalog categories and services
- Owner-only category and service creation
- SQLite persistence

Payments, stock import, duration variants, order fulfillment, and sales analytics are not implemented yet. Integrate payment providers only for supported checkout flows, using official APIs and verified server notifications. Follow Telegram's current rules for digital goods sold in bots and Mini Apps.

Never commit bot tokens, payment secrets, or customer key inventory.
