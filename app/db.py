import os
import aiosqlite

from app.config import settings


async def connect():
    folder = os.path.dirname(settings.db_path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    db = await aiosqlite.connect(settings.db_path)
    db.row_factory = aiosqlite.Row
    return db


async def init_db():
    async with await connect() as db:
        await db.executescript("""
        PRAGMA foreign_keys=ON;
        CREATE TABLE IF NOT EXISTS categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            active INTEGER NOT NULL DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS services (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            category_id INTEGER NOT NULL REFERENCES categories(id),
            name TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            price_minor INTEGER NOT NULL CHECK(price_minor >= 0),
            active INTEGER NOT NULL DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS users (
            telegram_id INTEGER PRIMARY KEY,
            username TEXT,
            full_name TEXT NOT NULL
        );
        """)
        await db.commit()


async def list_categories():
    async with await connect() as db:
        cur = await db.execute("SELECT id,name FROM categories WHERE active=1 ORDER BY name")
        return await cur.fetchall()


async def list_services(category_id: int):
    async with await connect() as db:
        cur = await db.execute("SELECT id,name,description,price_minor FROM services WHERE category_id=? AND active=1 ORDER BY name", (category_id,))
        return await cur.fetchall()


async def add_category(name: str):
    async with await connect() as db:
        await db.execute("INSERT INTO categories(name) VALUES(?)", (name,))
        await db.commit()


async def add_service(category_id: int, name: str, description: str, price_minor: int):
    async with await connect() as db:
        await db.execute("INSERT INTO services(category_id,name,description,price_minor) VALUES(?,?,?,?)", (category_id, name, description, price_minor))
        await db.commit()
