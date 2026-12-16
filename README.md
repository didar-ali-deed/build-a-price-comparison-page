# PricePilot — FastAPI Price Comparison

PricePilot is a small, full-stack product price comparison demo. It turns the original static pricing-card concept into a searchable product catalog with a typed FastAPI backend, sample retailer offers, side-by-side comparisons, API documentation, and automated tests.

> **Important data note:** Product names, retailer names, stock labels, and prices bundled with this repository are illustrative sample data in PKR. They are not live prices, verified listings, or retailer endorsements. The application does not scrape retailer websites or make purchase requests.

## Features

- Responsive browser interface with product search, category filters, and sorting.
- Product detail endpoint showing purchasable offers first, ordered by price, with unavailable offers clearly listed last.
- SQLite-backed product, retailer-offer, user, wishlist, price-alert, and notification storage, automatically initialized and seeded on first run.
- User registration and login with PBKDF2 password hashing and signed, expiring bearer tokens.
- Authenticated wishlists and target-price alerts with in-app notifications when an available offer meets the target.
- Browser sign-in and registration, session-scoped access tokens, saved-product actions, alert creation, and account notification management.
- Role-protected catalog administration for creating, updating, and deleting products, plus an admin dashboard.
- Historical price observations recorded when a retailer offer's price changes, available at /api/products/{product_id}/price-history.
- Comparison calculations exclude out-of-stock offers and return HTTP 409 when a product has no purchasable offers.
- Optional retailer product links are restricted to HTTP/HTTPS URLs and open safely in a new tab.
- Compare two to four selected products in one request.
- Lowest offer, highest offer, and per-product price spread calculations.
- Pydantic request and response validation with useful HTTP errors.
- Interactive OpenAPI documentation at /docs and alternative documentation at /redoc.
- Pytest API contract tests, Ruff linting, GitHub Actions CI, and a Docker image.

## Technology

- **Backend:** Python 3.10+, FastAPI, Pydantic, SQLite (Python standard library)
- **ASGI server:** Uvicorn
- **Frontend:** HTML, CSS, and vanilla JavaScript
- **Testing and quality:** pytest, HTTPX, Ruff, GitHub Actions
- **Container:** Docker

## Project structure

~~~text
.
├── app/
│   ├── main.py                 # FastAPI app and HTTP routes
│   ├── database.py             # SQLite persistence and price history
│   ├── schemas.py              # Pydantic request/response models
│   ├── data.py                 # Clearly labelled demo product catalog
│   ├── services/
│   │   └── comparison.py       # Search, sorting, and comparison logic
│   └── static/
│       ├── index.html          # Browser application
│       ├── styles.css
│       └── app.js
├── tests/
│   └── test_api.py
├── .github/workflows/ci.yml
├── Dockerfile
├── requirements.txt
├── requirements-dev.txt
└── pyproject.toml
~~~

## Run locally

### 1. Create an environment

**Windows PowerShell**

~~~powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
~~~

**macOS / Linux**

~~~bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
~~~

### 2. Start the server

From the repository root:

~~~bash
uvicorn app.main:app --reload
~~~

Open the application at http://127.0.0.1:8000.

- Interactive API docs: http://127.0.0.1:8000/docs
- ReDoc: http://127.0.0.1:8000/redoc
- Health check: http://127.0.0.1:8000/api/health

## API reference

| Method | Endpoint | Purpose |
|---|---|---|
| GET | /api/health | Service health and version |
| GET | /api/categories | Available product categories |
| GET | /api/products | Search, filter, sort, and list products |
| GET | /api/products/{product_id} | Product details and sorted offers |
| GET | /api/products/{product_id}/price-history | Historical retailer price observations |
| POST | /api/auth/register, /api/auth/login | Register and authenticate |
| GET/POST/DELETE | /api/wishlist | Manage saved products |
| GET/POST/DELETE | /api/alerts | Manage target-price alerts |
| GET | /api/notifications | Read in-app notifications |
| POST/PUT/DELETE | /api/admin/products | Admin catalog management |
| POST | /api/compare | Compare between two and four products |
| GET | /api/data-notice | Explain the bundled sample data |

### List and search products

~~~http
GET /api/products?q=wireless&category=Audio&brand=SonicWave&min_price=5000&max_price=15000&sort_by=price_asc&limit=12&offset=0
~~~

Supported filters include q, category, brand, min_price, and max_price. Pagination uses limit and offset. Supported sort values are price_asc, price_desc, and name_asc.

### Compare products

~~~bash
curl -X POST http://127.0.0.1:8000/api/compare \
  -H "Content-Type: application/json" \
  -d '{"product_ids":["headphones-01","watch-01"]}'
~~~

The response includes each product's offers sorted from cheapest to most expensive, the best offer, the price spread, and aggregate low/high totals. The aggregate values add each product's own offer independently; they do not represent a single-store checkout basket.

## Run tests and lint

~~~bash
ruff check app tests
pytest
~~~

The test suite covers health checks and security headers, catalog search and filtering, pagination, price history, stock-aware comparisons, authentication, wishlist ownership, price-alert triggering, admin permissions, and homepage delivery.

## Run with Docker

Copy `.env.example` to `.env`, set a strong `PRICEPILOT_SECRET_KEY`, and configure `PRICEPILOT_ADMIN_EMAIL` before registering the administrator account.

~~~bash
docker compose up --build -d
~~~

The Compose configuration persists SQLite data in a named volume and runs the container as a non-root user. To build manually:

~~~bash
docker build -t pricepilot .
docker run --rm -p 8000:8000 -e PRICEPILOT_SECRET_KEY="$PRICEPILOT_SECRET_KEY" -v pricepilot-data:/app/data pricepilot
~~~

Then visit http://localhost:8000.

## Data and production scope

The bundled catalog remains illustrative sample data, but it is now persisted in a local SQLite database at data/pricepilot.sqlite3. The database is created and seeded automatically on first startup. Set PRICEPILOT_DB_PATH to choose another SQLite file. Set PRICEPILOT_SECRET_KEY to a long, random secret before deploying; the built-in fallback is for local development only. Set PRICEPILOT_ADMIN_EMAIL before registering the administrator account; only that account receives admin privileges. Price-history rows are recorded when an offer is first inserted or its price/currency changes. Price alerts are evaluated when stored offer prices are inserted or updated and create in-app notifications; email delivery is not configured. The application still does not fetch live retailer prices, so it is **not a live shopping comparison service**.

For production, configure a strong PRICEPILOT_SECRET_KEY and PRICEPILOT_ADMIN_EMAIL, persist the /app/data volume, terminate TLS at a trusted reverse proxy, and back up the SQLite database. The app sets baseline browser security headers and uses SQLite WAL mode. A larger multi-instance deployment should migrate to PostgreSQL and add distributed rate limiting and centralized monitoring. A production extension could also add scheduled ingestion from retailer-approved APIs or feeds, source attribution and price timestamps, and currency conversion. Any real retailer integration should follow that provider's terms and published API limits. Until those integrations exist, the UI and API explicitly identify the catalog as sample data.

## License and attribution

This repository is an educational project fork. Review the original source's license and attribution requirements before redistributing the original assets or assigning a license to the combined project.
