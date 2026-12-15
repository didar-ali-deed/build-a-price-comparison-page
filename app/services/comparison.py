"""Search, sort, and compare operations for the product catalog."""

from decimal import Decimal

from app.data import DATA_NOTICE, PRODUCTS
from app.schemas import (
    CatalogResponse,
    ComparisonItem,
    ComparisonResponse,
    Product,
    ProductDetailResponse,
    ProductSummary,
)


def _summary(product: Product) -> ProductSummary:
    lowest_price = min(offer.price for offer in product.offers)
    return ProductSummary(
        id=product.id,
        name=product.name,
        brand=product.brand,
        category=product.category,
        description=product.description,
        lowest_price=lowest_price,
        offer_count=len(product.offers),
    )


def get_categories() -> list[str]:
    return sorted({product.category for product in PRODUCTS.values()})


def list_products(
    query: str | None = None,
    category: str | None = None,
    sort_by: str = "price_asc",
    limit: int = 50,
) -> CatalogResponse:
    products = list(PRODUCTS.values())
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

    if sort_by == "price_desc":
        products.sort(key=lambda product: _summary(product).lowest_price, reverse=True)
    elif sort_by == "name_asc":
        products.sort(key=lambda product: product.name.casefold())
    else:
        products.sort(key=lambda product: _summary(product).lowest_price)

    items = [_summary(product) for product in products[:limit]]
    return CatalogResponse(
        items=items,
        total=len(products),
        categories=get_categories(),
        data_notice=DATA_NOTICE,
    )


def get_product(product_id: str) -> Product | None:
    return PRODUCTS.get(product_id)


def get_product_detail(product: Product) -> ProductDetailResponse:
    offers = sorted(product.offers, key=lambda offer: offer.price)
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
        product = PRODUCTS[product_id]
        offers = sorted(product.offers, key=lambda offer: offer.price)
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
