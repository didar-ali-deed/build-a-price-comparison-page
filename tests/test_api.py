"""API contract tests for the sample catalog and comparison workflow."""

from decimal import Decimal

import pytest
from pydantic import ValidationError
from fastapi.testclient import TestClient

from app import database
from app.main import app
from app.schemas import PriceOffer

client = TestClient(app)


@pytest.fixture(autouse=True)
def isolated_sqlite_database(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "pricepilot-test.sqlite3")
    database.initialize_database()


def test_health_endpoint() -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_catalog_returns_products_and_demo_notice() -> None:
    response = client.get("/api/products")
    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] >= 6
    assert payload["items"]
    assert "Demo catalog" in payload["data_notice"]


def test_catalog_search_and_category_filters() -> None:
    response = client.get("/api/products", params={"q": "wireless", "category": "Audio"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 1
    assert payload["items"][0]["id"] == "headphones-01"


def test_catalog_sorts_by_lowest_price() -> None:
    response = client.get("/api/products", params={"sort_by": "price_asc"})
    prices = [Decimal(str(item["lowest_price"])) for item in response.json()["items"]]
    assert prices == sorted(prices)


def test_product_detail_sorts_offers_from_lowest_price() -> None:
    response = client.get("/api/products/headphones-01")
    assert response.status_code == 200
    prices = [Decimal(str(offer["price"])) for offer in response.json()["offers"]]
    assert prices == sorted(prices)


def test_unknown_product_returns_404() -> None:
    response = client.get("/api/products/not-a-product")
    assert response.status_code == 404


def test_compare_returns_best_offer_and_price_spread() -> None:
    response = client.post(
        "/api/compare",
        json={"product_ids": ["headphones-01", "watch-01"]},
    )
    assert response.status_code == 200
    payload = response.json()
    assert len(payload["items"]) == 2
    best_price = Decimal(str(payload["items"][0]["best_offer"]["price"]))
    savings = Decimal(str(payload["potential_savings"]))
    assert best_price == Decimal("12499")
    assert savings > 0


def test_compare_rejects_duplicate_products() -> None:
    response = client.post(
        "/api/compare",
        json={"product_ids": ["watch-01", "watch-01"]},
    )
    assert response.status_code == 422


def test_compare_requires_at_least_two_products() -> None:
    response = client.post("/api/compare", json={"product_ids": ["watch-01"]})
    assert response.status_code == 422


def test_compare_unknown_product_returns_404() -> None:
    response = client.post(
        "/api/compare",
        json={"product_ids": ["watch-01", "missing-product"]},
    )
    assert response.status_code == 404


def test_homepage_is_served() -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert "PricePilot" in response.text



def test_product_summary_prefers_a_purchasable_offer() -> None:
    original = database.get_product_by_id("headphones-01")
    assert original is not None
    product = original.model_copy(
        update={
            "offers": [
                PriceOffer(
                    id="cheap-oos",
                    store="Unavailable Shop",
                    price=100,
                    stock_status="Out of stock",
                ),
                PriceOffer(
                    id="available",
                    store="Available Shop",
                    price=200,
                    stock_status="In stock",
                ),
            ]
        }
    )
    database.upsert_product(product, replace_offers=True)

    response = client.get("/api/products/headphones-01")

    assert response.status_code == 200
    assert Decimal(str(response.json()["product"]["lowest_price"])) == Decimal("200")
    assert response.json()["offers"][0]["id"] == "available"


def test_comparison_ignores_out_of_stock_offers() -> None:
    original = database.get_product_by_id("headphones-01")
    assert original is not None
    product = original.model_copy(
        update={
            "offers": [
                PriceOffer(
                    id="cheap-oos",
                    store="Unavailable Shop",
                    price=100,
                    stock_status="Out of stock",
                ),
                PriceOffer(
                    id="available",
                    store="Available Shop",
                    price=200,
                    stock_status="In stock",
                ),
                PriceOffer(
                    id="limited",
                    store="Limited Shop",
                    price=250,
                    stock_status="Limited stock",
                ),
            ]
        }
    )
    database.upsert_product(product, replace_offers=True)

    response = client.post(
        "/api/compare",
        json={"product_ids": ["headphones-01", "watch-01"]},
    )

    assert response.status_code == 200
    item = response.json()["items"][0]
    assert item["best_offer"]["id"] == "available"
    assert [offer["id"] for offer in item["offers"]] == ["available", "limited"]
    assert Decimal(str(item["price_spread"])) == Decimal("50")


def test_comparison_returns_conflict_when_product_is_out_of_stock() -> None:
    original = database.get_product_by_id("watch-01")
    assert original is not None
    product = original.model_copy(
        update={
            "offers": [
                PriceOffer(
                    id="unavailable-a",
                    store="Store A",
                    price=100,
                    stock_status="Out of stock",
                ),
                PriceOffer(
                    id="unavailable-b",
                    store="Store B",
                    price=120,
                    stock_status="Out of stock",
                ),
            ]
        }
    )
    database.upsert_product(product, replace_offers=True)

    response = client.post(
        "/api/compare",
        json={"product_ids": ["headphones-01", "watch-01"]},
    )

    assert response.status_code == 409
    assert "No in-stock offers" in response.json()["detail"]



def test_product_offer_rejects_unsafe_product_urls() -> None:
    with pytest.raises(ValidationError):
        PriceOffer(
            id="unsafe",
            store="Untrusted Store",
            price=100,
            product_url="javascript:alert(1)",
        )


def test_product_offer_accepts_https_product_urls() -> None:
    offer = PriceOffer(
        id="safe",
        store="Trusted Store",
        price=100,
        product_url="https://example.com/product",
    )

    assert offer.product_url == "https://example.com/product"



def test_price_history_endpoint_returns_seeded_observations() -> None:
    response = client.get("/api/products/headphones-01/price-history")

    assert response.status_code == 200
    history = response.json()
    assert len(history) == 3
    assert {point["store"] for point in history} == {
        "Tech Avenue",
        "Gadget House",
        "Digital Depot",
    }


def test_price_history_returns_404_for_unknown_product() -> None:
    response = client.get("/api/products/not-a-product/price-history")

    assert response.status_code == 404


def test_sqlite_product_updates_persist_across_connections() -> None:
    original = database.get_product_by_id("watch-01")
    assert original is not None
    updated = original.model_copy(update={"name": "Updated Smart Watch"})
    database.upsert_product(updated)

    reloaded = database.get_product_by_id("watch-01")

    assert reloaded is not None
    assert reloaded.name == "Updated Smart Watch"



def test_catalog_filters_by_brand_and_price_range() -> None:
    response = client.get(
        "/api/products",
        params={"brand": "SonicWave", "min_price": "6000", "max_price": "13000"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 2
    assert all(item["brand"] == "SonicWave" for item in payload["items"])
    assert all(6000 <= float(item["lowest_price"]) <= 13000 for item in payload["items"])


def test_catalog_supports_offset_pagination() -> None:
    first_page = client.get("/api/products", params={"limit": 3, "offset": 0})
    second_page = client.get("/api/products", params={"limit": 3, "offset": 3})

    assert first_page.status_code == 200
    assert second_page.status_code == 200
    assert first_page.json()["total"] == second_page.json()["total"]
    assert len(first_page.json()["items"]) == 3
    assert len(second_page.json()["items"]) == 3
    assert {
        item["id"] for item in first_page.json()["items"]
    }.isdisjoint({item["id"] for item in second_page.json()["items"]})


def test_catalog_rejects_invalid_price_range() -> None:
    response = client.get(
        "/api/products",
        params={"min_price": "10000", "max_price": "5000"},
    )

    assert response.status_code == 422



def register_test_user(email: str = "shopper@example.com") -> tuple[str, int]:
    response = client.post(
        "/api/auth/register",
        json={"email": email, "password": "correct-horse-battery"},
    )
    assert response.status_code == 201
    payload = response.json()
    return payload["access_token"], payload["user"]["id"]


def test_auth_register_login_and_me() -> None:
    token, user_id = register_test_user()
    headers = {"Authorization": f"Bearer {token}"}

    me = client.get("/api/auth/me", headers=headers)
    login = client.post(
        "/api/auth/login",
        json={"email": "SHOPPER@example.com", "password": "correct-horse-battery"},
    )

    assert me.status_code == 200
    assert me.json()["id"] == user_id
    assert login.status_code == 200
    assert login.json()["user"]["email"] == "shopper@example.com"


def test_auth_rejects_duplicate_email_and_invalid_password() -> None:
    register_test_user()
    duplicate = client.post(
        "/api/auth/register",
        json={"email": "shopper@example.com", "password": "correct-horse-battery"},
    )
    invalid = client.post(
        "/api/auth/login",
        json={"email": "shopper@example.com", "password": "wrong-password"},
    )

    assert duplicate.status_code == 409
    assert invalid.status_code == 401


def test_private_endpoints_require_authentication() -> None:
    assert client.get("/api/wishlist").status_code == 401
    assert client.get("/api/alerts").status_code == 401


def test_user_can_add_list_and_remove_wishlist_items() -> None:
    token, _ = register_test_user()
    headers = {"Authorization": f"Bearer {token}"}

    added = client.post("/api/wishlist/watch-01", headers=headers)
    listed = client.get("/api/wishlist", headers=headers)
    removed = client.delete("/api/wishlist/watch-01", headers=headers)
    after_removal = client.get("/api/wishlist", headers=headers)

    assert added.status_code == 201
    assert listed.json()["items"][0]["product"]["id"] == "watch-01"
    assert removed.status_code == 204
    assert after_removal.json()["items"] == []


def test_price_alert_triggers_in_app_notification_when_target_is_met() -> None:
    token, _ = register_test_user()
    headers = {"Authorization": f"Bearer {token}"}

    created = client.post(
        "/api/alerts",
        headers=headers,
        json={"product_id": "watch-01", "target_price": "99999", "currency": "PKR"},
    )
    alerts = client.get("/api/alerts", headers=headers)
    notifications = client.get("/api/notifications", headers=headers)

    assert created.status_code == 201
    assert created.json()["is_active"] is False
    assert created.json()["triggered_at"] is not None
    assert alerts.json()[0]["id"] == created.json()["id"]
    assert len(notifications.json()) == 1
    assert "target was reached" in notifications.json()[0]["message"]


def test_price_alert_remains_active_when_target_is_not_met() -> None:
    token, _ = register_test_user()
    headers = {"Authorization": f"Bearer {token}"}

    created = client.post(
        "/api/alerts",
        headers=headers,
        json={"product_id": "watch-01", "target_price": "1", "currency": "PKR"},
    )

    assert created.status_code == 201
    assert created.json()["is_active"] is True
    assert created.json()["triggered_at"] is None



def test_non_admin_user_cannot_manage_catalog() -> None:
    token, _ = register_test_user()
    response = client.post(
        "/api/admin/products",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "id": "camera-01",
            "name": "Sample Camera",
            "brand": "LensCo",
            "category": "Cameras",
            "description": "A compact sample digital camera.",
            "offers": [{"id": "camera-offer", "store": "Camera Shop", "price": 1000}],
        },
    )

    assert response.status_code == 403


def test_admin_can_create_update_and_delete_products(monkeypatch) -> None:
    monkeypatch.setenv("PRICEPILOT_ADMIN_EMAIL", "admin@example.com")
    token, _ = register_test_user("admin@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    product = {
        "id": "camera-01",
        "name": "Sample Camera",
        "brand": "LensCo",
        "category": "Cameras",
        "description": "A compact sample digital camera.",
        "offers": [
            {
                "id": "camera-offer",
                "store": "Camera Shop",
                "price": 1000,
                "currency": "PKR",
                "stock_status": "In stock",
            }
        ],
    }

    created = client.post("/api/admin/products", headers=headers, json=product)
    updated_product = dict(product, description="An updated compact sample camera.")
    updated = client.put(
        "/api/admin/products/camera-01",
        headers=headers,
        json=updated_product,
    )
    deleted = client.delete("/api/admin/products/camera-01", headers=headers)

    assert created.status_code == 201
    assert updated.status_code == 200
    assert updated.json()["product"]["description"] == "An updated compact sample camera."
    assert deleted.status_code == 204
    assert client.get("/api/products/camera-01").status_code == 404


def test_admin_dashboard_is_served() -> None:
    response = client.get("/admin")

    assert response.status_code == 200
    assert "PricePilot Admin" in response.text



def test_product_summary_marks_fully_unavailable_products(monkeypatch) -> None:
    original = database.get_product_by_id("watch-01")
    assert original is not None
    unavailable = original.model_copy(
        update={
            "offers": [
                PriceOffer(
                    id="watch-oos-a",
                    store="Unavailable A",
                    price=100,
                    stock_status="Out of stock",
                ),
                PriceOffer(
                    id="watch-oos-b",
                    store="Unavailable B",
                    price=120,
                    stock_status="Out of stock",
                ),
            ]
        }
    )
    database.upsert_product(unavailable, replace_offers=True)

    response = client.get("/api/products/watch-01")

    assert response.status_code == 200
    assert response.json()["product"]["is_available"] is False


def test_price_history_records_price_changes() -> None:
    original = database.get_product_by_id("watch-01")
    assert original is not None
    first_offer = original.offers[0]
    changed_offer = first_offer.model_copy(update={"price": first_offer.price - Decimal("100")})
    updated = original.model_copy(
        update={
            "offers": [changed_offer, *original.offers[1:]],
        }
    )
    database.upsert_product(updated)

    response = client.get("/api/products/watch-01/price-history")
    matching = [point for point in response.json() if point["offer_id"] == first_offer.id]

    assert response.status_code == 200
    assert len(matching) == 2
    assert Decimal(matching[-1]["price"]) == changed_offer.price


def test_price_alert_triggers_after_a_later_price_update() -> None:
    token, _ = register_test_user()
    headers = {"Authorization": f"Bearer {token}"}
    created = client.post(
        "/api/alerts",
        headers=headers,
        json={"product_id": "watch-01", "target_price": "8000", "currency": "PKR"},
    )
    assert created.status_code == 201
    assert created.json()["is_active"] is True

    product = database.get_product_by_id("watch-01")
    assert product is not None
    best_offer = min(product.offers, key=lambda offer: offer.price)
    updated_best = best_offer.model_copy(update={"price": Decimal("7000")})
    updated = product.model_copy(
        update={
            "offers": [
                updated_best if offer.id == best_offer.id else offer
                for offer in product.offers
            ]
        }
    )
    database.upsert_product(updated)

    alerts = client.get("/api/alerts", headers=headers).json()
    notifications = client.get("/api/notifications", headers=headers).json()

    assert alerts[0]["is_active"] is False
    assert len(notifications) == 1


def test_security_headers_are_present() -> None:
    response = client.get("/api/health")

    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
