"""SQLite persistence for the PricePilot catalog and price history."""

from __future__ import annotations

import os
import sqlite3
from decimal import Decimal
from datetime import datetime, timezone
from pathlib import Path

from app.data import PRODUCTS
from app.schemas import PriceOffer, Product

DB_PATH = Path(
    os.getenv(
        "PRICEPILOT_DB_PATH",
        str(Path(__file__).resolve().parent.parent / "data" / "pricepilot.sqlite3"),
    )
)


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 10000")
    return connection


def _create_schema(connection: sqlite3.Connection) -> None:
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS products (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            brand TEXT NOT NULL,
            category TEXT NOT NULL,
            description TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS offers (
            id TEXT PRIMARY KEY,
            product_id TEXT NOT NULL REFERENCES products(id) ON DELETE CASCADE,
            store TEXT NOT NULL,
            price TEXT NOT NULL,
            currency TEXT NOT NULL,
            stock_status TEXT NOT NULL,
            product_url TEXT,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS price_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            offer_id TEXT NOT NULL REFERENCES offers(id) ON DELETE CASCADE,
            price TEXT NOT NULL,
            currency TEXT NOT NULL,
            recorded_at TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_offers_product_id
            ON offers(product_id);
        CREATE INDEX IF NOT EXISTS idx_price_history_offer_recorded
            ON price_history(offer_id, recorded_at);

        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL UNIQUE COLLATE NOCASE,
            password_hash TEXT NOT NULL,
            password_salt TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS wishlist_items (
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            product_id TEXT NOT NULL REFERENCES products(id) ON DELETE CASCADE,
            created_at TEXT NOT NULL,
            PRIMARY KEY (user_id, product_id)
        );

        CREATE TABLE IF NOT EXISTS price_alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            product_id TEXT NOT NULL REFERENCES products(id) ON DELETE CASCADE,
            target_price TEXT NOT NULL,
            currency TEXT NOT NULL,
            is_active INTEGER NOT NULL DEFAULT 1,
            triggered_at TEXT,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            alert_id INTEGER REFERENCES price_alerts(id) ON DELETE SET NULL,
            message TEXT NOT NULL,
            created_at TEXT NOT NULL,
            read_at TEXT
        );

        CREATE INDEX IF NOT EXISTS idx_wishlist_user ON wishlist_items(user_id);
        CREATE INDEX IF NOT EXISTS idx_alerts_user_active ON price_alerts(user_id, is_active);
        CREATE INDEX IF NOT EXISTS idx_notifications_user ON notifications(user_id, created_at);
        """
    )
    user_columns = {
        row["name"] for row in connection.execute("PRAGMA table_info(users)").fetchall()
    }
    if "is_admin" not in user_columns:
        connection.execute(
            "ALTER TABLE users ADD COLUMN is_admin INTEGER NOT NULL DEFAULT 0"
        )


def _save_product(
    connection: sqlite3.Connection,
    product: Product,
    *,
    replace_offers: bool = False,
) -> None:
    now = datetime.now(timezone.utc).isoformat()
    connection.execute(
        """
        INSERT INTO products (id, name, brand, category, description, updated_at)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            name = excluded.name,
            brand = excluded.brand,
            category = excluded.category,
            description = excluded.description,
            updated_at = excluded.updated_at
        """,
        (product.id, product.name, product.brand, product.category, product.description, now),
    )

    if replace_offers:
        incoming_ids = [offer.id for offer in product.offers]
        placeholders = ",".join("?" for _ in incoming_ids)
        connection.execute(
            f"UPDATE offers SET stock_status = 'Out of stock' "
            f"WHERE product_id = ? AND id NOT IN ({placeholders})",
            (product.id, *incoming_ids),
        )

    for offer in product.offers:
        existing = connection.execute(
            "SELECT price, currency FROM offers WHERE id = ?",
            (offer.id,),
        ).fetchone()
        connection.execute(
            """
            INSERT INTO offers
                (id, product_id, store, price, currency, stock_status, product_url, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                product_id = excluded.product_id,
                store = excluded.store,
                price = excluded.price,
                currency = excluded.currency,
                stock_status = excluded.stock_status,
                product_url = excluded.product_url,
                updated_at = excluded.updated_at
            """,
            (
                offer.id,
                product.id,
                offer.store,
                str(offer.price),
                offer.currency,
                offer.stock_status,
                offer.product_url,
                now,
            ),
        )
        if existing is None or (
            existing["price"] != str(offer.price)
            or existing["currency"] != offer.currency
        ):
            connection.execute(
                """
                INSERT INTO price_history (offer_id, price, currency, recorded_at)
                VALUES (?, ?, ?, ?)
                """,
                (offer.id, str(offer.price), offer.currency, now),
            )

    _evaluate_price_alerts(connection, product.id)


def _evaluate_price_alerts(connection: sqlite3.Connection, product_id: str) -> None:
    """Trigger active alerts when an available offer reaches the target price."""
    best_prices = connection.execute(
        """
        SELECT currency, MIN(CAST(price AS NUMERIC)) AS best_price
        FROM offers
        WHERE product_id = ? AND stock_status != 'Out of stock'
        GROUP BY currency
        """,
        (product_id,),
    ).fetchall()
    prices_by_currency = {row["currency"]: row["best_price"] for row in best_prices}
    if not prices_by_currency:
        return

    alerts = connection.execute(
        """
        SELECT id, user_id, target_price, currency
        FROM price_alerts
        WHERE product_id = ? AND is_active = 1 AND triggered_at IS NULL
        """,
        (product_id,),
    ).fetchall()
    now = datetime.now(timezone.utc).isoformat()
    for alert in alerts:
        current_price = prices_by_currency.get(alert["currency"])
        if (
            current_price is not None
            and Decimal(str(current_price)) <= Decimal(alert["target_price"])
        ):
            connection.execute(
                """
                UPDATE price_alerts
                SET is_active = 0, triggered_at = ?
                WHERE id = ?
                """,
                (now, alert["id"]),
            )
            connection.execute(
                """
                INSERT INTO notifications (user_id, alert_id, message, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (
                    alert["user_id"],
                    alert["id"],
                    f"Your price target was reached for product {product_id}.",
                    now,
                ),
            )


def initialize_database() -> None:
    """Create the SQLite schema and seed the catalog on first run."""
    connection = _connect()
    try:
        connection.execute("PRAGMA journal_mode = WAL")
        _create_schema(connection)
        count = connection.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        if count == 0:
            for product in PRODUCTS.values():
                _save_product(connection, product)
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def upsert_product(product: Product, *, replace_offers: bool = False) -> None:
    """Insert or update a product and its retailer offers."""
    connection = _connect()
    try:
        _create_schema(connection)
        _save_product(connection, product, replace_offers=replace_offers)
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def _product_from_row(row: sqlite3.Row, offers: list[PriceOffer]) -> Product:
    return Product(
        id=row["id"],
        name=row["name"],
        brand=row["brand"],
        category=row["category"],
        description=row["description"],
        offers=offers,
    )


def _load_offers(connection: sqlite3.Connection, product_id: str) -> list[PriceOffer]:
    rows = connection.execute(
        "SELECT * FROM offers WHERE product_id = ? ORDER BY price ASC",
        (product_id,),
    ).fetchall()
    return [
        PriceOffer(
            id=row["id"],
            store=row["store"],
            price=row["price"],
            currency=row["currency"],
            stock_status=row["stock_status"],
            product_url=row["product_url"],
        )
        for row in rows
    ]


def get_products() -> list[Product]:
    connection = _connect()
    try:
        rows = connection.execute("SELECT * FROM products ORDER BY name COLLATE NOCASE").fetchall()
        return [
            _product_from_row(row, _load_offers(connection, row["id"]))
            for row in rows
        ]
    finally:
        connection.close()


def get_product_by_id(product_id: str) -> Product | None:
    connection = _connect()
    try:
        row = connection.execute(
            "SELECT * FROM products WHERE id = ?",
            (product_id,),
        ).fetchone()
        if row is None:
            return None
        return _product_from_row(row, _load_offers(connection, product_id))
    finally:
        connection.close()


def get_product_price_history(product_id: str) -> list[dict[str, str]]:
    connection = _connect()
    try:
        rows = connection.execute(
            """
            SELECT h.offer_id, o.store, h.price, h.currency, h.recorded_at
            FROM price_history AS h
            JOIN offers AS o ON o.id = h.offer_id
            WHERE o.product_id = ?
            ORDER BY h.recorded_at ASC, o.store COLLATE NOCASE
            """,
            (product_id,),
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        connection.close()



def create_user(email: str, password_hash: str, password_salt: str) -> dict[str, str] | None:
    connection = _connect()
    try:
        now = datetime.now(timezone.utc).isoformat()
        cursor = connection.execute(
            """
            INSERT INTO users (email, password_hash, password_salt, created_at, is_admin)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                email.lower(),
                password_hash,
                password_salt,
                now,
                int(
                    bool(os.getenv("PRICEPILOT_ADMIN_EMAIL"))
                    and email.lower() == os.getenv("PRICEPILOT_ADMIN_EMAIL", "").strip().lower()
                ),
            ),
        )
        connection.commit()
        return get_user_by_id(cursor.lastrowid)
    except sqlite3.IntegrityError:
        connection.rollback()
        return None
    finally:
        connection.close()


def get_user_by_email(email: str) -> dict[str, str] | None:
    connection = _connect()
    try:
        row = connection.execute(
            "SELECT * FROM users WHERE email = ? COLLATE NOCASE",
            (email,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        connection.close()


def get_user_by_id(user_id: int) -> dict[str, str] | None:
    connection = _connect()
    try:
        row = connection.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return dict(row) if row else None
    finally:
        connection.close()


def add_wishlist_item(user_id: int, product_id: str) -> bool:
    connection = _connect()
    try:
        cursor = connection.execute(
            """
            INSERT OR IGNORE INTO wishlist_items (user_id, product_id, created_at)
            VALUES (?, ?, ?)
            """,
            (user_id, product_id, datetime.now(timezone.utc).isoformat()),
        )
        connection.commit()
        return cursor.rowcount > 0
    finally:
        connection.close()


def remove_wishlist_item(user_id: int, product_id: str) -> bool:
    connection = _connect()
    try:
        cursor = connection.execute(
            "DELETE FROM wishlist_items WHERE user_id = ? AND product_id = ?",
            (user_id, product_id),
        )
        connection.commit()
        return cursor.rowcount > 0
    finally:
        connection.close()


def get_wishlist_records(user_id: int) -> list[dict[str, str]]:
    connection = _connect()
    try:
        rows = connection.execute(
            """
            SELECT product_id, created_at
            FROM wishlist_items
            WHERE user_id = ?
            ORDER BY created_at DESC
            """,
            (user_id,),
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        connection.close()


def create_price_alert(
    user_id: int,
    product_id: str,
    target_price: str,
    currency: str,
) -> dict[str, str | int | None]:
    connection = _connect()
    try:
        now = datetime.now(timezone.utc).isoformat()
        cursor = connection.execute(
            """
            INSERT INTO price_alerts (user_id, product_id, target_price, currency, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (user_id, product_id, target_price, currency, now),
        )
        alert_id = cursor.lastrowid
        _evaluate_price_alerts(connection, product_id)
        connection.commit()
        row = connection.execute(
            "SELECT * FROM price_alerts WHERE id = ?",
            (alert_id,),
        ).fetchone()
        return dict(row)
    finally:
        connection.close()


def get_price_alerts(user_id: int) -> list[dict[str, str | int | None]]:
    connection = _connect()
    try:
        rows = connection.execute(
            """
            SELECT a.*, p.name AS product_name
            FROM price_alerts AS a
            JOIN products AS p ON p.id = a.product_id
            WHERE a.user_id = ?
            ORDER BY a.created_at DESC
            """,
            (user_id,),
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        connection.close()


def delete_price_alert(user_id: int, alert_id: int) -> bool:
    connection = _connect()
    try:
        cursor = connection.execute(
            "DELETE FROM price_alerts WHERE id = ? AND user_id = ?",
            (alert_id, user_id),
        )
        connection.commit()
        return cursor.rowcount > 0
    finally:
        connection.close()


def get_user_notifications(user_id: int) -> list[dict[str, str | int | None]]:
    connection = _connect()
    try:
        rows = connection.execute(
            """
            SELECT * FROM notifications
            WHERE user_id = ?
            ORDER BY created_at DESC
            LIMIT 100
            """,
            (user_id,),
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        connection.close()


def mark_notification_read(user_id: int, notification_id: int) -> bool:
    connection = _connect()
    try:
        cursor = connection.execute(
            """
            UPDATE notifications SET read_at = ?
            WHERE id = ? AND user_id = ? AND read_at IS NULL
            """,
            (datetime.now(timezone.utc).isoformat(), notification_id, user_id),
        )
        connection.commit()
        return cursor.rowcount > 0
    finally:
        connection.close()



def delete_product(product_id: str) -> bool:
    connection = _connect()
    try:
        cursor = connection.execute("DELETE FROM products WHERE id = ?", (product_id,))
        connection.commit()
        return cursor.rowcount > 0
    finally:
        connection.close()
