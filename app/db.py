import os
import aiosqlite

from app.config import settings


async def connect():
    folder = os.path.dirname(settings.db_path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    db = await aiosqlite.connect(settings.db_path)
    db.row_factory = aiosqlite.Row
    await db.execute("PRAGMA foreign_keys=ON")
    return db


async def init_db():
    async with await connect() as db:
        await db.executescript("""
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
            price_minor INTEGER NOT NULL DEFAULT 0 CHECK(price_minor >= 0),
            active INTEGER NOT NULL DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS users (
            telegram_id INTEGER PRIMARY KEY,
            username TEXT,
            full_name TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS variants (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            service_id INTEGER NOT NULL REFERENCES services(id),
            duration_days INTEGER NOT NULL CHECK(duration_days > 0),
            price_stars INTEGER NOT NULL CHECK(price_stars > 0),
            active INTEGER NOT NULL DEFAULT 1,
            UNIQUE(service_id, duration_days)
        );
        CREATE TABLE IF NOT EXISTS key_stock (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            variant_id INTEGER NOT NULL REFERENCES variants(id),
            key_value TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'available' CHECK(status IN ('available','sold')),
            order_id INTEGER,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(variant_id, key_value)
        );
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            payload TEXT NOT NULL UNIQUE,
            telegram_id INTEGER NOT NULL,
            variant_id INTEGER NOT NULL REFERENCES variants(id),
            amount_stars INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','paid','fulfilled','failed')),
            telegram_charge_id TEXT UNIQUE,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            paid_at TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_stock_available ON key_stock(variant_id,status);
        CREATE INDEX IF NOT EXISTS idx_orders_user ON orders(telegram_id,created_at);
        CREATE TABLE IF NOT EXISTS external_offers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            amount_minor INTEGER NOT NULL CHECK(amount_minor > 0),
            currency TEXT NOT NULL DEFAULT 'RUB',
            payment_method TEXT NOT NULL DEFAULT 'rollypay' CHECK(payment_method='rollypay'),
            eligibility_confirmed INTEGER NOT NULL DEFAULT 0 CHECK(eligibility_confirmed=1),
            active INTEGER NOT NULL DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS external_orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            telegram_id INTEGER NOT NULL,
            offer_id INTEGER NOT NULL REFERENCES external_offers(id),
            amount_minor INTEGER NOT NULL,
            currency TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'creating' CHECK(status IN ('creating','pending','paid','failed','expired')),
            payment_id TEXT UNIQUE,
            pay_url TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            paid_at TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_external_orders_user ON external_orders(telegram_id,created_at);
        """)
        await db.commit()


async def upsert_user(telegram_id: int, username: str | None, full_name: str):
    async with await connect() as db:
        await db.execute(
            "INSERT INTO users(telegram_id,username,full_name) VALUES(?,?,?) "
            "ON CONFLICT(telegram_id) DO UPDATE SET username=excluded.username,full_name=excluded.full_name",
            (telegram_id, username, full_name),
        )
        await db.commit()


async def list_categories():
    async with await connect() as db:
        cur = await db.execute("SELECT id,name FROM categories WHERE active=1 ORDER BY name")
        return await cur.fetchall()


async def list_services(category_id: int):
    async with await connect() as db:
        cur = await db.execute(
            "SELECT id,name,description FROM services WHERE category_id=? AND active=1 ORDER BY name",
            (category_id,),
        )
        return await cur.fetchall()


async def list_all_services():
    async with await connect() as db:
        cur = await db.execute(
            "SELECT s.id,s.name,c.name AS category_name FROM services s "
            "JOIN categories c ON c.id=s.category_id WHERE s.active=1 ORDER BY c.name,s.name"
        )
        return await cur.fetchall()


async def list_variants(service_id: int):
    async with await connect() as db:
        cur = await db.execute(
            "SELECT v.id,v.duration_days,v.price_stars,"
            "(SELECT COUNT(*) FROM key_stock k WHERE k.variant_id=v.id AND k.status='available' AND k.order_id IS NULL) AS stock "
            "FROM variants v WHERE v.service_id=? AND v.active=1 ORDER BY v.duration_days",
            (service_id,),
        )
        return await cur.fetchall()


async def add_category(name: str):
    async with await connect() as db:
        await db.execute("INSERT INTO categories(name) VALUES(?)", (name,))
        await db.commit()


async def add_service(category_id: int, name: str, description: str):
    async with await connect() as db:
        await db.execute(
            "INSERT INTO services(category_id,name,description) VALUES(?,?,?)",
            (category_id, name, description),
        )
        await db.commit()


async def add_variant(service_id: int, duration_days: int, price_stars: int):
    async with await connect() as db:
        await db.execute(
            "INSERT INTO variants(service_id,duration_days,price_stars) VALUES(?,?,?)",
            (service_id, duration_days, price_stars),
        )
        await db.commit()


async def add_keys(variant_id: int, keys: list[str]) -> tuple[int, int]:
    added = 0
    duplicates = 0
    async with await connect() as db:
        for value in keys:
            cur = await db.execute(
                "INSERT OR IGNORE INTO key_stock(variant_id,key_value) VALUES(?,?)",
                (variant_id, value),
            )
            if cur.rowcount:
                added += 1
            else:
                duplicates += 1
        await db.commit()
    return added, duplicates


async def get_variant(variant_id: int):
    async with await connect() as db:
        cur = await db.execute(
            "SELECT v.id,v.service_id,v.duration_days,v.price_stars,s.name AS service_name "
            "FROM variants v JOIN services s ON s.id=v.service_id "
            "WHERE v.id=? AND v.active=1 AND s.active=1",
            (variant_id,),
        )
        return await cur.fetchone()


async def create_order(telegram_id: int, variant_id: int, payload: str):
    async with await connect() as db:
        await db.execute("BEGIN IMMEDIATE")
        # Release inventory held by abandoned invoices after one hour.
        await db.execute(
            "UPDATE key_stock SET order_id=NULL WHERE status='available' AND order_id IN "
            "(SELECT id FROM orders WHERE status='pending' AND created_at < datetime('now','-1 hour'))"
        )
        await db.execute(
            "UPDATE orders SET status='failed' WHERE status='pending' AND created_at < datetime('now','-1 hour')"
        )
        cur = await db.execute(
            "SELECT v.price_stars FROM variants v JOIN services s ON s.id=v.service_id "
            "WHERE v.id=? AND v.active=1 AND s.active=1",
            (variant_id,),
        )
        variant = await cur.fetchone()
        if not variant:
            await db.rollback()
            return None
        cur = await db.execute(
            "SELECT COUNT(*) AS n FROM key_stock WHERE variant_id=? AND status='available' AND order_id IS NULL",
            (variant_id,),
        )
        if (await cur.fetchone())["n"] < 1:
            await db.rollback()
            return None
        cur = await db.execute(
            "INSERT INTO orders(payload,telegram_id,variant_id,amount_stars) VALUES(?,?,?,?)",
            (payload, telegram_id, variant_id, variant["price_stars"]),
        )
        order_id = cur.lastrowid
        cur = await db.execute(
            "UPDATE key_stock SET order_id=? WHERE id=(SELECT id FROM key_stock "
            "WHERE variant_id=? AND status='available' AND order_id IS NULL ORDER BY id LIMIT 1)",
            (order_id, variant_id),
        )
        if cur.rowcount != 1:
            await db.rollback()
            return None
        await db.commit()
        return {"id": order_id, "amount_stars": variant["price_stars"]}


async def order_for_precheckout(payload: str, telegram_id: int, amount: int):
    async with await connect() as db:
        cur = await db.execute(
            "SELECT o.id,o.status,o.amount_stars,o.variant_id,"
            "(SELECT COUNT(*) FROM key_stock k WHERE k.variant_id=o.variant_id AND k.status='available' AND k.order_id=o.id) AS stock "
            "FROM orders o WHERE o.payload=? AND o.telegram_id=?",
            (payload, telegram_id),
        )
        order = await cur.fetchone()
        if not order or order["status"] != "pending" or order["amount_stars"] != amount or order["stock"] < 1:
            return None
        return order


async def fulfill_paid_order(payload: str, telegram_id: int, amount: int, charge_id: str):
    async with await connect() as db:
        await db.execute("BEGIN IMMEDIATE")
        cur = await db.execute(
            "SELECT id,variant_id,status,amount_stars FROM orders "
            "WHERE payload=? AND telegram_id=?",
            (payload, telegram_id),
        )
        order = await cur.fetchone()
        if not order or order["amount_stars"] != amount:
            await db.rollback()
            return None
        if order["status"] == "fulfilled":
            cur = await db.execute("SELECT key_value FROM key_stock WHERE order_id=? AND status='sold'", (order["id"],))
            existing = await cur.fetchone()
            await db.commit()
            return {"delivered": bool(existing), "key": existing["key_value"] if existing else None, "order_id": order["id"]}
        if order["status"] not in ("pending", "paid"):
            await db.rollback()
            return None
        cur = await db.execute(
            "SELECT id,key_value FROM key_stock WHERE variant_id=? AND order_id=? AND status='available' LIMIT 1",
            (order["variant_id"], order["id"]),
        )
        stock = await cur.fetchone()
        if not stock:
            await db.execute(
                "UPDATE orders SET status='paid',telegram_charge_id=?,paid_at=CURRENT_TIMESTAMP WHERE id=? AND status='pending'",
                (charge_id, order["id"]),
            )
            await db.commit()
            return {"delivered": False, "key": None, "order_id": order["id"]}
        await db.execute(
            "UPDATE key_stock SET status='sold' WHERE id=? AND order_id=? AND status='available'",
            (stock["id"], order["id"]),
        )
        await db.execute(
            "UPDATE orders SET status='fulfilled',telegram_charge_id=?,paid_at=COALESCE(paid_at,CURRENT_TIMESTAMP) WHERE id=?",
            (charge_id, order["id"]),
        )
        await db.commit()
        return {"delivered": True, "key": stock["key_value"], "order_id": order["id"]}


async def inventory_counts():
    async with await connect() as db:
        cur = await db.execute(
            "SELECT c.name AS category,s.name AS service,v.duration_days,v.price_stars,"
            "SUM(CASE WHEN k.status='available' AND k.order_id IS NULL THEN 1 ELSE 0 END) AS available "
            "FROM variants v JOIN services s ON s.id=v.service_id "
            "JOIN categories c ON c.id=s.category_id LEFT JOIN key_stock k ON k.variant_id=v.id "
            "GROUP BY v.id ORDER BY c.name,s.name,v.duration_days"
        )
        return await cur.fetchall()



async def user_orders(telegram_id: int):
    async with await connect() as db:
        cur = await db.execute(
            "SELECT o.id,o.status,o.amount_stars,o.created_at,s.name AS service_name,v.duration_days,"
            "(SELECT k.key_value FROM key_stock k WHERE k.order_id=o.id AND k.status='sold' LIMIT 1) AS delivered_key "
            "FROM orders o JOIN variants v ON v.id=o.variant_id "
            "JOIN services s ON s.id=v.service_id WHERE o.telegram_id=? "
            "ORDER BY o.id DESC LIMIT 20",
            (telegram_id,),
        )
        return await cur.fetchall()


async def sales_stats():
    async with await connect() as db:
        cur = await db.execute(
            "SELECT COUNT(*) AS orders_count,"
            "COALESCE(SUM(CASE WHEN status='fulfilled' THEN amount_stars ELSE 0 END),0) AS revenue_stars,"
            "SUM(CASE WHEN status='fulfilled' THEN 1 ELSE 0 END) AS fulfilled_count "
            "FROM orders"
        )
        totals = await cur.fetchone()
        cur = await db.execute("SELECT COUNT(*) AS users_count FROM users")
        users = await cur.fetchone()
        cur = await db.execute("SELECT COUNT(*) AS stock_count FROM key_stock WHERE status='available' AND order_id IS NULL")
        stock = await cur.fetchone()
        return {
            "orders": totals["orders_count"],
            "revenue": totals["revenue_stars"],
            "fulfilled": totals["fulfilled_count"],
            "users": users["users_count"],
            "stock": stock["stock_count"],
        }


async def add_external_offer(title: str, description: str, amount_minor: int):
    async with await connect() as db:
        cur = await db.execute(
            "INSERT INTO external_offers(title,description,amount_minor,currency,payment_method,eligibility_confirmed) "
            "VALUES(?,?,?,'RUB','rollypay',1)",
            (title, description, amount_minor),
        )
        await db.commit()
        return cur.lastrowid


async def list_external_offers():
    async with await connect() as db:
        cur = await db.execute(
            "SELECT id,title,description,amount_minor,currency FROM external_offers "
            "WHERE active=1 ORDER BY id DESC"
        )
        return await cur.fetchall()


async def get_external_offer(offer_id: int):
    async with await connect() as db:
        cur = await db.execute(
            "SELECT id,title,description,amount_minor,currency FROM external_offers "
            "WHERE id=? AND active=1 AND eligibility_confirmed=1",
            (offer_id,),
        )
        return await cur.fetchone()


async def create_external_order(telegram_id: int, offer_id: int):
    async with await connect() as db:
        cur = await db.execute(
            "SELECT amount_minor,currency FROM external_offers "
            "WHERE id=? AND active=1 AND eligibility_confirmed=1",
            (offer_id,),
        )
        offer = await cur.fetchone()
        if not offer:
            return None
        cur = await db.execute(
            "INSERT INTO external_orders(telegram_id,offer_id,amount_minor,currency) VALUES(?,?,?,?)",
            (telegram_id, offer_id, offer["amount_minor"], offer["currency"]),
        )
        await db.commit()
        return {"id": cur.lastrowid, "amount_minor": offer["amount_minor"], "currency": offer["currency"]}


async def set_external_payment(order_id: int, payment_id: str, pay_url: str):
    async with await connect() as db:
        await db.execute(
            "UPDATE external_orders SET payment_id=?,pay_url=?,status='pending' "
            "WHERE id=? AND status='creating'",
            (payment_id, pay_url, order_id),
        )
        await db.commit()


async def mark_external_paid(order_id: int, payment_id: str, amount: str, currency: str):
    from decimal import Decimal, InvalidOperation
    async with await connect() as db:
        await db.execute("BEGIN IMMEDIATE")
        cur = await db.execute(
            "SELECT id,telegram_id,amount_minor,currency,status,payment_id "
            "FROM external_orders WHERE id=?",
            (order_id,),
        )
        order = await cur.fetchone()
        if not order:
            await db.rollback()
            return None
        try:
            paid_minor = int(Decimal(amount) * 100)
        except (InvalidOperation, ValueError):
            await db.rollback()
            return None
        if paid_minor != order["amount_minor"] or currency != order["currency"]:
            await db.rollback()
            return None
        if order["payment_id"] and order["payment_id"] != payment_id:
            await db.rollback()
            return None
        if order["status"] == "paid":
            await db.commit()
            return {"telegram_id": order["telegram_id"], "order_id": order_id, "already_paid": True}
        if order["status"] != "pending":
            await db.rollback()
            return None
        await db.execute(
            "UPDATE external_orders SET status='paid',paid_at=CURRENT_TIMESTAMP WHERE id=?",
            (order_id,),
        )
        await db.commit()
        return {"telegram_id": order["telegram_id"], "order_id": order_id, "already_paid": False}
