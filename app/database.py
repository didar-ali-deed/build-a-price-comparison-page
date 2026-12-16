"""SQLite persistence for the PricePilot catalog and price history."""

from __future__ import annotations

import os
import sqlite3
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
        """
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
        connection.execute("DELETE FROM offers WHERE product_id = ?", (product.id,))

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


def initialize_database() -> None:
    """Create the SQLite schema and seed the catalog on first run."""
    connection = _connect()
    try:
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
