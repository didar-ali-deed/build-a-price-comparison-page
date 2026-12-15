"""Small, transparent demo catalog used by the sample application."""

from app.schemas import PriceOffer, Product


DATA_NOTICE = (
    "Demo catalog: prices, retailer names, availability, and offers are illustrative sample data. "
    "They are not live quotes and are not verified retailer listings."
)

PRODUCTS: dict[str, Product] = {
    "headphones-01": Product(
        id="headphones-01",
        name="Wireless Noise-Cancelling Headphones",
        brand="SonicWave",
        category="Audio",
        description=(
            "Over-ear wireless headphones with active noise cancellation "
            "and long battery life."
        ),
        offers=[
            PriceOffer(id="hp-a", store="Tech Avenue", price=12999, stock_status="In stock"),
            PriceOffer(id="hp-b", store="Gadget House", price=13450, stock_status="Limited stock"),
            PriceOffer(id="hp-c", store="Digital Depot", price=12499, stock_status="In stock"),
        ],
    ),
    "watch-01": Product(
        id="watch-01",
        name="Everyday Smart Watch",
        brand="PulseFit",
        category="Wearables",
        description=(
            "A lightweight smartwatch with activity tracking, notifications, "
            "and a bright display."
        ),
        offers=[
            PriceOffer(id="sw-a", store="Tech Avenue", price=8999),
            PriceOffer(id="sw-b", store="Gadget House", price=9499),
            PriceOffer(id="sw-c", store="Smart Bazaar", price=8750),
        ],
    ),
    "keyboard-01": Product(
        id="keyboard-01",
        name="Compact Mechanical Keyboard",
        brand="KeyCraft",
        category="Accessories",
        description=(
            "A compact mechanical keyboard with tactile switches "
            "and a detachable USB-C cable."
        ),
        offers=[
            PriceOffer(id="kb-a", store="Digital Depot", price=7499),
            PriceOffer(id="kb-b", store="Smart Bazaar", price=7199),
            PriceOffer(id="kb-c", store="Gadget House", price=7799),
        ],
    ),
    "charger-01": Product(
        id="charger-01",
        name="USB-C 65W Fast Charger",
        brand="VoltCore",
        category="Accessories",
        description=(
            "A compact 65W USB-C power adapter for phones, tablets, "
            "and compatible laptops."
        ),
        offers=[
            PriceOffer(id="ch-a", store="Tech Avenue", price=3299),
            PriceOffer(id="ch-b", store="Digital Depot", price=3499),
            PriceOffer(id="ch-c", store="Smart Bazaar", price=3150),
        ],
    ),
    "ssd-01": Product(
        id="ssd-01",
        name="1TB Portable SSD",
        brand="DataPeak",
        category="Storage",
        description=(
            "A pocket-sized solid-state drive for fast everyday file transfers "
            "and backups."
        ),
        offers=[
            PriceOffer(id="ssd-a", store="Gadget House", price=21999),
            PriceOffer(id="ssd-b", store="Digital Depot", price=21450),
            PriceOffer(id="ssd-c", store="Tech Avenue", price=22499),
        ],
    ),
    "speaker-01": Product(
        id="speaker-01",
        name="Portable Bluetooth Speaker",
        brand="SonicWave",
        category="Audio",
        description=(
            "A portable Bluetooth speaker designed for travel, desk setups, "
            "and outdoor listening."
        ),
        offers=[
            PriceOffer(id="sp-a", store="Smart Bazaar", price=6999),
            PriceOffer(id="sp-b", store="Tech Avenue", price=7299),
            PriceOffer(id="sp-c", store="Gadget House", price=6750),
        ],
    ),
    "mouse-01": Product(
        id="mouse-01",
        name="Ergonomic Wireless Mouse",
        brand="KeyCraft",
        category="Accessories",
        description=(
            "A comfortable wireless mouse with adjustable sensitivity "
            "and quiet-click buttons."
        ),
        offers=[
            PriceOffer(id="ms-a", store="Digital Depot", price=2499),
            PriceOffer(id="ms-b", store="Smart Bazaar", price=2299),
            PriceOffer(id="ms-c", store="Tech Avenue", price=2599),
        ],
    ),
    "powerbank-01": Product(
        id="powerbank-01",
        name="20,000mAh USB-C Power Bank",
        brand="VoltCore",
        category="Power",
        description=(
            "A high-capacity power bank with USB-C output "
            "for compatible mobile devices."
        ),
        offers=[
            PriceOffer(id="pb-a", store="Gadget House", price=5999),
            PriceOffer(id="pb-b", store="Tech Avenue", price=6250),
            PriceOffer(id="pb-c", store="Smart Bazaar", price=5799),
        ],
    ),
}
