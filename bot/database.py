from pathlib import Path

import aiosqlite

from .config import config

DB_PATH = config.db_path
Path(DB_PATH).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)

async def init_db() -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute('''CREATE TABLE IF NOT EXISTS users (
            telegram_id INTEGER PRIMARY KEY,
            username TEXT,
            full_name TEXT NOT NULL,
            language TEXT NOT NULL DEFAULT 'ru',
            balance REAL NOT NULL DEFAULT 0,
            purchases_count INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )''')
        await db.execute('''CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            telegram_id INTEGER NOT NULL,
            product_name TEXT NOT NULL,
            amount REAL NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )''')
        await db.execute('''CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            price REAL NOT NULL CHECK(price >= 0),
            active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )''')
        await db.execute('''CREATE TABLE IF NOT EXISTS categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )''')
        await db.execute('''CREATE TABLE IF NOT EXISTS balance_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            telegram_id INTEGER NOT NULL,
            amount REAL NOT NULL,
            note TEXT NOT NULL DEFAULT '',
            admin_id INTEGER NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )''')
        # Backward-compatible migration for existing databases.
        columns = await (await db.execute("PRAGMA table_info(products)")).fetchall()
        if not any(row[1] == "category_id" for row in columns):
            await db.execute("ALTER TABLE products ADD COLUMN category_id INTEGER")
        await db.execute('''CREATE TABLE IF NOT EXISTS reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            telegram_id INTEGER NOT NULL,
            order_id INTEGER NOT NULL UNIQUE,
            rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
            comment TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )''')
        await db.commit()

async def upsert_user(telegram_id: int, username: str | None, full_name: str) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute('''INSERT INTO users (telegram_id, username, full_name)
            VALUES (?, ?, ?)
            ON CONFLICT(telegram_id) DO UPDATE SET username=excluded.username,
            full_name=excluded.full_name''', (telegram_id, username, full_name))
        await db.commit()

async def get_user(telegram_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute('SELECT * FROM users WHERE telegram_id=?', (telegram_id,))
        return await cur.fetchone()

async def get_reviewable_orders(telegram_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute('''
            SELECT o.id, o.product_name, o.created_at
            FROM orders o
            LEFT JOIN reviews r ON r.order_id=o.id
            WHERE o.telegram_id=? AND o.status='completed' AND r.id IS NULL
            ORDER BY o.id DESC
        ''', (telegram_id,))
        return await cur.fetchall()

async def add_review(telegram_id: int, order_id: int, rating: int, comment: str) -> bool:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute('''
            SELECT id FROM orders
            WHERE id=? AND telegram_id=? AND status='completed'
        ''', (order_id, telegram_id))
        if not await cur.fetchone():
            return False
        try:
            await db.execute('''
                INSERT INTO reviews (telegram_id, order_id, rating, comment)
                VALUES (?, ?, ?, ?)
            ''', (telegram_id, order_id, rating, comment))
        except aiosqlite.IntegrityError:
            return False
        await db.commit()
        return True

async def get_recent_reviews(limit: int = 10):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute('''
            SELECT r.rating, r.comment, r.created_at, u.full_name
            FROM reviews r LEFT JOIN users u ON u.telegram_id=r.telegram_id
            ORDER BY r.id DESC LIMIT ?
        ''', (limit,))
        return await cur.fetchall()

async def get_admin_stats():
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute('SELECT COUNT(*) FROM users')
        users = (await cur.fetchone())[0]
        cur = await db.execute("SELECT COUNT(*) FROM orders WHERE status='completed'")
        completed = (await cur.fetchone())[0]
        cur = await db.execute('SELECT COUNT(*) FROM reviews')
        reviews = (await cur.fetchone())[0]
        return users, completed, reviews


async def list_products(active_only: bool = True):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        query = "SELECT * FROM products WHERE active=1 ORDER BY id DESC" if active_only else "SELECT * FROM products ORDER BY id DESC"
        cur = await db.execute(query)
        return await cur.fetchall()

async def add_product(name: str, description: str, price: float) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "INSERT INTO products (name, description, price) VALUES (?, ?, ?)",
            (name, description, price)
        )
        await db.commit()
        return cur.lastrowid

async def delete_product(product_id: int) -> bool:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "UPDATE products SET active=0 WHERE id=? AND active=1", (product_id,)
        )
        await db.commit()
        return cur.rowcount > 0


async def list_categories(active_only: bool = True):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        query = "SELECT * FROM categories WHERE active=1 ORDER BY name" if active_only else "SELECT * FROM categories ORDER BY id DESC"
        return await (await db.execute(query)).fetchall()

async def add_category(name: str) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("INSERT INTO categories (name) VALUES (?)", (name,))
        await db.commit()
        return cur.lastrowid

async def delete_category(category_id: int) -> bool:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("UPDATE categories SET active=0 WHERE id=? AND active=1", (category_id,))
        await db.execute("UPDATE products SET active=0 WHERE category_id=?", (category_id,))
        await db.commit()
        return cur.rowcount > 0

async def add_service(name: str, description: str, price: float, category_id: int) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "INSERT INTO products (name, description, price, category_id) VALUES (?, ?, ?, ?)",
            (name, description, price, category_id)
        )
        await db.commit()
        return cur.lastrowid

async def find_users(query: str, limit: int = 10):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        if query.isdigit():
            cur = await db.execute(
                "SELECT telegram_id, username, full_name, balance FROM users WHERE telegram_id=? LIMIT ?",
                (int(query), limit)
            )
        else:
            cur = await db.execute(
                "SELECT telegram_id, username, full_name, balance FROM users WHERE username LIKE ? OR full_name LIKE ? ORDER BY created_at DESC LIMIT ?",
                (f"%{query.lstrip('@')}%", f"%{query}%", limit)
            )
        return await cur.fetchall()

async def change_balance(telegram_id: int, amount: float, note: str, admin_id: int) -> bool:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT balance FROM users WHERE telegram_id=?", (telegram_id,))
        row = await cur.fetchone()
        if not row or row[0] + amount < 0:
            return False
        await db.execute("UPDATE users SET balance=balance+? WHERE telegram_id=?", (amount, telegram_id))
        await db.execute(
            "INSERT INTO balance_history (telegram_id, amount, note, admin_id) VALUES (?, ?, ?, ?)",
            (telegram_id, amount, note, admin_id)
        )
        await db.commit()
        return True
