"""HTTP API and web entry point for the price comparison demo."""

from decimal import Decimal
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app import __version__
from app.data import DATA_NOTICE
from app import database
from app.database import initialize_database
from app.security import create_access_token, hash_password, verify_access_token, verify_password
from app.schemas import (
    CatalogResponse,
    ComparisonRequest,
    ComparisonResponse,
    HealthResponse,
    ProductDetailResponse,
    Product as ProductInput,
    PriceHistoryPoint,
    RegisterRequest,
    LoginRequest,
    AuthResponse,
    UserPublic,
    WishlistResponse,
    PriceAlertCreate,
    PriceAlertResponse,
    NotificationResponse,
)
from app.services.comparison import (
    compare_products,
    get_categories,
    get_product,
    get_product_detail,
    get_price_history,
    list_products,
    get_wishlist,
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


@app.middleware("http")
async def add_security_headers(request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    return response


bearer_scheme = HTTPBearer(auto_error=False)


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    user_id = verify_access_token(credentials.credentials)
    user = database.get_user_by_id(user_id) if user_id is not None else None
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


@app.post(
    "/api/auth/register",
    response_model=AuthResponse,
    status_code=201,
    tags=["Authentication"],
)
def register(request: RegisterRequest) -> AuthResponse:
    salt, password_hash = hash_password(request.password)
    user = database.create_user(request.email, password_hash, salt)
    if user is None:
        raise HTTPException(status_code=409, detail="An account with this email already exists.")
    return AuthResponse(
        access_token=create_access_token(user["id"]),
        user=UserPublic(**user),
    )


@app.post("/api/auth/login", response_model=AuthResponse, tags=["Authentication"])
def login(request: LoginRequest) -> AuthResponse:
    user = database.get_user_by_email(request.email)
    if user is None or not verify_password(
        request.password,
        user["password_salt"],
        user["password_hash"],
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return AuthResponse(
        access_token=create_access_token(user["id"]),
        user=UserPublic(**user),
    )


@app.get("/api/auth/me", response_model=UserPublic, tags=["Authentication"])
def who_am_i(user: dict = Depends(current_user)) -> UserPublic:
    return UserPublic(**user)


def current_admin(user: dict = Depends(current_user)) -> dict:
    if not user.get("is_admin"):
        raise HTTPException(status_code=403, detail="Administrator access is required.")
    return user


@app.get("/admin", include_in_schema=False)
def admin_page() -> FileResponse:
    return FileResponse(STATIC_DIR / "admin.html")


@app.post(
    "/api/admin/products",
    response_model=ProductDetailResponse,
    status_code=201,
    tags=["Administration"],
)
def admin_create_product(
    product: ProductInput,
    user: dict = Depends(current_admin),
) -> ProductDetailResponse:
    if get_product(product.id) is not None:
        raise HTTPException(status_code=409, detail="A product with this ID already exists.")
    database.upsert_product(product)
    return get_product_detail(product)


@app.put(
    "/api/admin/products/{product_id}",
    response_model=ProductDetailResponse,
    tags=["Administration"],
)
def admin_update_product(
    product_id: str,
    product: ProductInput,
    user: dict = Depends(current_admin),
) -> ProductDetailResponse:
    if product.id != product_id:
        raise HTTPException(status_code=422, detail="The URL and product IDs must match.")
    if get_product(product_id) is None:
        raise HTTPException(status_code=404, detail="Product not found.")
    database.upsert_product(product)
    updated = get_product(product_id)
    return get_product_detail(updated)


@app.delete("/api/admin/products/{product_id}", status_code=204, tags=["Administration"])
def admin_delete_product(
    product_id: str,
    user: dict = Depends(current_admin),
) -> None:
    if not database.delete_product(product_id):
        raise HTTPException(status_code=404, detail="Product not found.")


@app.get("/api/wishlist", response_model=WishlistResponse, tags=["Wishlist"])
def read_wishlist(user: dict = Depends(current_user)) -> WishlistResponse:
    return WishlistResponse(items=get_wishlist(user["id"]))


@app.post("/api/wishlist/{product_id}", status_code=201, tags=["Wishlist"])
def save_wishlist_product(
    product_id: str,
    user: dict = Depends(current_user),
) -> dict[str, bool]:
    if get_product(product_id) is None:
        raise HTTPException(status_code=404, detail="Product not found.")
    created = database.add_wishlist_item(user["id"], product_id)
    return {"saved": True, "created": created}


@app.delete("/api/wishlist/{product_id}", status_code=204, tags=["Wishlist"])
def remove_wishlist_product(product_id: str, user: dict = Depends(current_user)) -> None:
    if not database.remove_wishlist_item(user["id"], product_id):
        raise HTTPException(status_code=404, detail="Wishlist item not found.")


@app.post("/api/alerts", response_model=PriceAlertResponse, status_code=201, tags=["Price alerts"])
def create_alert(
    request: PriceAlertCreate,
    user: dict = Depends(current_user),
) -> PriceAlertResponse:
    product = get_product(request.product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found.")
    alert = database.create_price_alert(
        user["id"],
        request.product_id,
        str(request.target_price),
        request.currency,
    )
    return PriceAlertResponse(**alert, product_name=product.name)


@app.get("/api/alerts", response_model=list[PriceAlertResponse], tags=["Price alerts"])
def read_alerts(user: dict = Depends(current_user)) -> list[PriceAlertResponse]:
    return [PriceAlertResponse(**alert) for alert in database.get_price_alerts(user["id"])]


@app.delete("/api/alerts/{alert_id}", status_code=204, tags=["Price alerts"])
def remove_alert(alert_id: int, user: dict = Depends(current_user)) -> None:
    if not database.delete_price_alert(user["id"], alert_id):
        raise HTTPException(status_code=404, detail="Price alert not found.")


@app.get("/api/notifications", response_model=list[NotificationResponse], tags=["Notifications"])
def read_notifications(user: dict = Depends(current_user)) -> list[NotificationResponse]:
    return [
        NotificationResponse(**notification)
        for notification in database.get_user_notifications(user["id"])
    ]


@app.post(
    "/api/notifications/{notification_id}/read",
    response_model=dict[str, bool],
    tags=["Notifications"],
)
def read_notification(
    notification_id: int,
    user: dict = Depends(current_user),
) -> dict[str, bool]:
    if not database.mark_notification_read(user["id"], notification_id):
        raise HTTPException(status_code=404, detail="Unread notification not found.")
    return {"read": True}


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
