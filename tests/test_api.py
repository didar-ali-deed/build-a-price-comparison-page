"""API contract tests for the sample catalog and comparison workflow."""

from decimal import Decimal

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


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
