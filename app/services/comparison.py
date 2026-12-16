"""Search, sort, and compare operations for the product catalog."""

from decimal import Decimal

from app.data import DATA_NOTICE
from app.database import get_product_by_id, get_products, get_product_price_history
from app.schemas import (
    CatalogResponse,
    ComparisonItem,
    ComparisonResponse,
    Product,
    ProductDetailResponse,
    ProductSummary,
)


def _available_offers(product: Product):
    """Return offers that can currently be purchased."""
    return [offer for offer in product.offers if offer.stock_status != "Out of stock"]


def _summary(product: Product) -> ProductSummary:
    available = _available_offers(product)
    # Keep an indicative price visible for unavailable products, but prefer
    # a purchasable offer whenever one exists.
    price_offers = available or product.offers
    lowest_price = min(offer.price for offer in price_offers)
    return ProductSummary(
        id=product.id,
        name=product.name,
        brand=product.brand,
        category=product.category,
        description=product.description,
        lowest_price=lowest_price,
        offer_count=len(product.offers),
        is_available=bool(available),
    )


def get_categories() -> list[str]:
    return sorted({product.category for product in get_products()})


def list_products(
    query: str | None = None,
    category: str | None = None,
    sort_by: str = "price_asc",
    limit: int = 12,
    offset: int = 0,
    brand: str | None = None,
    min_price: Decimal | None = None,
    max_price: Decimal | None = None,
) -> CatalogResponse:
    all_products = get_products()
    products = list(all_products)
    if query:
        needle = query.casefold().strip()
        products = [
            product
            for product in products
            if needle in product.name.casefold()
            or needle in product.brand.casefold()
            or needle in product.description.casefold()
            or needle in product.category.casefold()
        ]
    if category:
        products = [
            product for product in products if product.category.casefold() == category.casefold()
        ]
    if brand:
        products = [
            product for product in products if product.brand.casefold() == brand.casefold()
        ]
    if min_price is not None:
        products = [
            product for product in products if _summary(product).lowest_price >= min_price
        ]
    if max_price is not None:
        products = [
            product for product in products if _summary(product).lowest_price <= max_price
        ]

    if sort_by == "price_desc":
        products.sort(key=lambda product: _summary(product).lowest_price, reverse=True)
    elif sort_by == "name_asc":
        products.sort(key=lambda product: product.name.casefold())
    else:
        products.sort(key=lambda product: _summary(product).lowest_price)

    total = len(products)
    items = [_summary(product) for product in products[offset : offset + limit]]
    return CatalogResponse(
        items=items,
        total=total,
        categories=sorted({product.category for product in all_products}),
        brands=sorted({product.brand for product in all_products}, key=str.casefold),
        data_notice=DATA_NOTICE,
    )


def get_product(product_id: str) -> Product | None:
    return get_product_by_id(product_id)


def get_product_detail(product: Product) -> ProductDetailResponse:
    offers = sorted(
        product.offers,
        key=lambda offer: (offer.stock_status == "Out of stock", offer.price),
    )
    return ProductDetailResponse(
        product=_summary(product),
        offers=offers,
        data_notice=DATA_NOTICE,
    )


def compare_products(product_ids: list[str]) -> ComparisonResponse:
    items: list[ComparisonItem] = []
    total_lowest = Decimal("0")
    total_highest = Decimal("0")
    potential_savings = Decimal("0")

    for product_id in product_ids:
        product = get_product_by_id(product_id)
        if product is None:
            raise ValueError(f"Product {product_id} was not found.")
        offers = sorted(_available_offers(product), key=lambda offer: offer.price)
        if not offers:
            raise ValueError(f"No in-stock offers are available for {product.name}.")
        lowest = offers[0].price
        highest = offers[-1].price
        total_lowest += lowest
        total_highest += highest
        potential_savings += highest - lowest
        items.append(
            ComparisonItem(
                product=_summary(product),
                best_offer=offers[0],
                offers=offers,
                price_spread=highest - lowest,
            )
        )

    return ComparisonResponse(
        items=items,
        total_lowest_price=total_lowest,
        total_highest_price=total_highest,
        potential_savings=potential_savings,
        data_notice=DATA_NOTICE,
    )



def get_price_history(product_id: str) -> list[dict[str, str]]:
    """Return recorded retailer price observations for a product."""
    return get_product_price_history(product_id)



def get_wishlist(user_id: int) -> list[dict]:
    from app.database import get_wishlist_records

    items = []
    for record in get_wishlist_records(user_id):
        product = get_product_by_id(record["product_id"])
        if product is not None:
            items.append({"product": _summary(product), "saved_at": record["created_at"]})
    return items
