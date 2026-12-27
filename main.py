import asyncio
import logging
from aiogram import Bot, Dispatcher
from bot.config import config
from bot.database import init_db
from bot.handlers import router

async def main():
    if not config.token:
        raise RuntimeError('BOT_TOKEN is missing. Copy .env.example to .env and set your bot token.')
    logging.basicConfig(level=logging.INFO)
    await init_db()
    bot = Bot(token=config.token)
    dp = Dispatcher()
    dp.include_router(router)
    await dp.start_polling(bot)

if __name__ == '__main__':
    asyncio.run(main())
