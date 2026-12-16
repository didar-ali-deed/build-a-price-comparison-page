"""HTTP API and web entry point for the price comparison demo."""

from decimal import Decimal
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app import __version__
from app.data import DATA_NOTICE
from app.database import initialize_database
from app.schemas import (
    CatalogResponse,
    ComparisonRequest,
    ComparisonResponse,
    HealthResponse,
    ProductDetailResponse,
    PriceHistoryPoint,
)
from app.services.comparison import (
    compare_products,
    get_categories,
    get_product,
    get_product_detail,
    get_price_history,
    list_products,
)

STATIC_DIR = Path(__file__).parent / "static"

# Initialize the local SQLite catalog before serving API requests.
initialize_database()

app = FastAPI(
    title="PricePilot API",
    summary="A typed API for searching products and comparing sample retailer offers.",
    description=(
        "Browse a small demo catalog, inspect offers, and compare prices. "
        "All bundled retailer names and prices are illustrative sample data, not live quotes."
    ),
    version=__version__,
    contact={"name": "PricePilot project"},
    license_info={"name": "MIT"},
)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
def home() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health", response_model=HealthResponse, tags=["System"])
def health_check() -> HealthResponse:
    return HealthResponse(status="ok", service="PricePilot API", version=__version__)


@app.get("/api/categories", response_model=list[str], tags=["Catalog"])
def categories() -> list[str]:
    return get_categories()


@app.get("/api/products", response_model=CatalogResponse, tags=["Catalog"])
def products(
    q: str | None = Query(
        default=None,
        max_length=100,
        description="Search name, brand, or category",
    ),
    category: str | None = Query(default=None, max_length=60),
    brand: str | None = Query(default=None, max_length=80),
    min_price: Decimal | None = Query(default=None, ge=0),
    max_price: Decimal | None = Query(default=None, ge=0),
    sort_by: Literal["price_asc", "price_desc", "name_asc"] = "price_asc",
    limit: int = Query(default=12, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> CatalogResponse:
    if min_price is not None and max_price is not None and min_price > max_price:
        raise HTTPException(status_code=422, detail="min_price cannot exceed max_price.")
    return list_products(
        query=q,
        category=category,
        brand=brand,
        min_price=min_price,
        max_price=max_price,
        sort_by=sort_by,
        limit=limit,
        offset=offset,
    )


@app.get(
    "/api/products/{product_id}",
    response_model=ProductDetailResponse,
    tags=["Catalog"],
)
def product_detail(product_id: str) -> ProductDetailResponse:
    product = get_product(product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found.")
    return get_product_detail(product)


@app.get(
    "/api/products/{product_id}/price-history",
    response_model=list[PriceHistoryPoint],
    tags=["Catalog"],
)
def product_price_history(product_id: str) -> list[PriceHistoryPoint]:
    if get_product(product_id) is None:
        raise HTTPException(status_code=404, detail="Product not found.")
    return [PriceHistoryPoint(**point) for point in get_price_history(product_id)]


@app.post("/api/compare", response_model=ComparisonResponse, tags=["Comparison"])
def compare(request: ComparisonRequest) -> ComparisonResponse:
    missing = [product_id for product_id in request.product_ids if get_product(product_id) is None]
    if missing:
        raise HTTPException(
            status_code=404,
            detail={"message": "One or more products were not found.", "product_ids": missing},
        )
    try:
        return compare_products(request.product_ids)
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@app.get("/api/data-notice", tags=["System"])
def data_notice() -> dict[str, str]:
    return {"notice": DATA_NOTICE}
