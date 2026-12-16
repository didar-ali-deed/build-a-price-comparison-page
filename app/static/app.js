"use strict";

const state = {
  query: "",
  category: "All",
  brand: "",
  minPrice: "",
  maxPrice: "",
  page: 0,
  pageSize: 12,
  total: 0,
  sortBy: "price_asc",
  products: [],
  productCache: new Map(),
  selected: new Set(),
  detailCache: new Map(),
  toastTimer: null,
  catalogController: null
};

const elements = {
  search: document.getElementById("searchInput"),
  sort: document.getElementById("sortSelect"),
  categories: document.getElementById("categoryFilters"),
  brand: document.getElementById("brandSelect"),
  minPrice: document.getElementById("minPriceInput"),
  maxPrice: document.getElementById("maxPriceInput"),
  pagination: document.getElementById("pagination"),
  grid: document.getElementById("productGrid"),
  count: document.getElementById("resultsCount"),
  status: document.getElementById("catalogStatus"),
  empty: document.getElementById("emptyState"),
  tray: document.getElementById("compareTray"),
  selectedCount: document.getElementById("selectedCount"),
  selectedProducts: document.getElementById("selectedProducts"),
  compareButton: document.getElementById("compareButton"),
  comparison: document.getElementById("comparisonSection"),
  comparisonSummary: document.getElementById("comparisonSummary"),
  comparisonResults: document.getElementById("comparisonResults"),
  comparisonNotice: document.getElementById("comparisonNotice"),
  dataNotice: document.getElementById("dataNotice"),
  toast: document.getElementById("toast")
};

function escapeHTML(value) {
  return String(value).replace(/[&<>"']/g, function (character) {
    const entities = {
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#39;"
    };
    return entities[character];
  });
}

function formatPrice(value) {
  return "PKR " + Number(value).toLocaleString("en-PK", {
    maximumFractionDigits: 0
  });
}

function safeExternalUrl(value) {
  if (!value) return null;
  try {
    const url = new URL(value, window.location.origin);
    return ["http:", "https:"].includes(url.protocol) ? url.href : null;
  } catch (error) {
    return null;
  }
}

function iconForCategory(category) {
  const icons = {
    Audio: "♫",
    Wearables: "◷",
    Accessories: "⌘",
    Storage: "▤",
    Power: "ϟ"
  };
  return icons[category] || "◇";
}

async function requestJSON(url, options) {
  const response = await fetch(url, options);
  const payload = await response.json().catch(function () {
    return {};
  });
  if (!response.ok) {
    const detail = payload.detail;
    const message = typeof detail === "string" ? detail : "The request could not be completed.";
    throw new Error(message);
  }
  return payload;
}

function showToast(message) {
  elements.toast.textContent = message;
  elements.toast.classList.add("visible");
  window.clearTimeout(state.toastTimer);
  state.toastTimer = window.setTimeout(function () {
    elements.toast.classList.remove("visible");
  }, 2800);
}

function renderCategories(categories) {
  const all = ["All"].concat(categories);
  elements.categories.innerHTML = all.map(function (category) {
    const active = state.category === category ? " active" : "";
    return '<button class="filter-chip' + active + '" type="button" data-category="' +
      escapeHTML(category) + '" aria-pressed="' + (state.category === category) + '">' +
      escapeHTML(category) + "</button>";
  }).join("");
}

function renderBrands(brands) {
  const options = ['<option value="">All brands</option>'].concat(
    brands.map(function (brand) {
      return '<option value="' + escapeHTML(brand) + '">' + escapeHTML(brand) + "</option>";
    })
  );
  elements.brand.innerHTML = options.join("");
  elements.brand.value = state.brand;
}

function renderPagination() {
  const pages = Math.ceil(state.total / state.pageSize);
  if (pages <= 1) {
    elements.pagination.innerHTML = "";
    return;
  }
  elements.pagination.innerHTML =
    '<button type="button" data-page="' + Math.max(0, state.page - 1) +
    '"' + (state.page === 0 ? " disabled" : "") + '>← Previous</button>' +
    '<span>Page ' + (state.page + 1) + " of " + pages + "</span>" +
    '<button type="button" data-page="' + Math.min(pages - 1, state.page + 1) +
    '"' + (state.page >= pages - 1 ? " disabled" : "") + '>Next →</button>';
}

function renderProducts(products) {
  elements.grid.innerHTML = products.map(function (product) {
    const selected = state.selected.has(product.id);
    const icon = iconForCategory(product.category);
    return [
      '<article class="product-card" data-product-id="' + escapeHTML(product.id) + '">',
      '<div class="product-visual">',
      '<span class="product-category">' + escapeHTML(product.category) + "</span>",
      '<span class="product-selected' + (selected ? " active" : "") + '" aria-hidden="true">' +
        (selected ? "✓" : "+") + "</span>",
      '<span class="product-visual-icon" aria-hidden="true">' + icon + "</span>",
      "</div>",
      '<div class="product-brand">' + escapeHTML(product.brand) + "</div>",
      '<h3 class="product-name">' + escapeHTML(product.name) + "</h3>",
      '<p class="product-description">' + escapeHTML(product.description) + "</p>",
      '<div class="product-price-block"><div><div class="price-caption">LOWEST SAMPLE PRICE</div>',
      '<div class="product-price">' + formatPrice(product.lowest_price) + "</div></div>",
      '<span class="offer-count">' + product.offer_count + " stores</span></div>",
      '<div class="card-actions">',
      '<button class="card-button" type="button" data-action="offers" data-id="' +
        escapeHTML(product.id) + '">View offers</button>',
      '<button class="card-button primary' + (selected ? " selected" : "") +
        '" type="button" data-action="select" data-id="' + escapeHTML(product.id) + '">' +
        (selected ? "✓ Added" : "+ Compare") + "</button>",
      "</div>",
      '<div class="offer-list" data-offer-list="' + escapeHTML(product.id) + '" hidden></div>',
      "</article>"
    ].join("");
  }).join("");

  elements.count.textContent = String(state.total);
  renderPagination();
  elements.empty.hidden = products.length !== 0;
  elements.grid.hidden = products.length === 0;
}

function updateTray() {
  const selectedProducts = Array.from(state.selected).map(function (id) {
    return state.productCache.get(id) || state.products.find(function (product) {
      return product.id === id;
    });
  }).filter(Boolean);

  elements.tray.hidden = selectedProducts.length === 0;
  elements.selectedCount.textContent = selectedProducts.length + " product" +
    (selectedProducts.length === 1 ? "" : "s") + " selected";
  elements.selectedProducts.innerHTML = selectedProducts.map(function (product) {
    return '<span class="selected-chip">' + escapeHTML(product.name) +
      '<button type="button" data-remove="' + escapeHTML(product.id) +
      '" aria-label="Remove ' + escapeHTML(product.name) + '">×</button></span>';
  }).join("");
  elements.compareButton.disabled = selectedProducts.length < 2;
  elements.compareButton.textContent = selectedProducts.length > 4 ?
    "Maximum 4 products" : "Compare now →";
}

async function loadProducts() {
  if (state.catalogController) {
    state.catalogController.abort();
  }
  const controller = new AbortController();
  state.catalogController = controller;
  elements.status.textContent = "Loading products…";
  elements.status.hidden = false;
  const params = new URLSearchParams();
  if (state.query.trim()) params.set("q", state.query.trim());
  if (state.category !== "All") params.set("category", state.category);
  if (state.brand) params.set("brand", state.brand);
  if (state.minPrice !== "") params.set("min_price", state.minPrice);
  if (state.maxPrice !== "") params.set("max_price", state.maxPrice);
  params.set("sort_by", state.sortBy);
  params.set("limit", String(state.pageSize));
  params.set("offset", String(state.page * state.pageSize));

  try {
    const payload = await requestJSON("/api/products?" + params.toString(), {
      signal: controller.signal
    });
    if (controller.signal.aborted) return;
    state.products = payload.items;
    state.total = payload.total;
    renderBrands(payload.brands);
    payload.items.forEach(function (product) {
      state.productCache.set(product.id, product);
    });
    renderCategories(payload.categories);
    renderProducts(payload.items);
    elements.status.textContent = payload.total + " products found";
    elements.dataNotice.textContent = payload.data_notice;
    updateTray();
  } catch (error) {
    if (error.name === "AbortError") return;
    elements.status.textContent = "Could not load products. Please refresh and try again.";
    elements.grid.innerHTML = "";
    showToast(error.message);
  } finally {
    if (state.catalogController === controller) {
      state.catalogController = null;
    }
  }
}

async function toggleOffers(productId, button) {
  const list = document.querySelector('[data-offer-list="' + CSS.escape(productId) + '"]');
  if (!list) return;
  if (!list.hidden) {
    list.hidden = true;
    button.textContent = "View offers";
    return;
  }

  button.textContent = "Loading…";
  button.disabled = true;
  try {
    let detail = state.detailCache.get(productId);
    if (!detail) {
      detail = await requestJSON("/api/products/" + encodeURIComponent(productId));
      state.detailCache.set(productId, detail);
    }
    list.innerHTML = detail.offers.map(function (offer) {
      const externalUrl = safeExternalUrl(offer.product_url);
      const storeName = escapeHTML(offer.store);
      const storeMarkup = externalUrl
        ? '<a class="offer-store-link" href="' + escapeHTML(externalUrl) +
          '" target="_blank" rel="noopener noreferrer">' + storeName + ' ↗</a>'
        : storeName;
      return '<div class="offer-row"><span>' + storeMarkup +
        '<span class="stock-label">' + escapeHTML(offer.stock_status) + "</span></span>" +
        "<strong>" + formatPrice(offer.price) + "</strong></div>";
    }).join("");
    list.hidden = false;
    button.textContent = "Hide offers";
  } catch (error) {
    showToast(error.message);
    button.textContent = "View offers";
  } finally {
    button.disabled = false;
  }
}

function toggleSelection(productId) {
  if (state.selected.has(productId)) {
    state.selected.delete(productId);
  } else {
    if (state.selected.size >= 4) {
      showToast("You can compare up to four products at a time.");
      return;
    }
    state.selected.add(productId);
  }
  renderProducts(state.products);
  updateTray();
}

function renderComparison(payload) {
  elements.comparisonSummary.innerHTML = [
    '<div class="summary-tile"><span>Total at each product’s lowest offer</span><strong>' +
      formatPrice(payload.total_lowest_price) + "</strong></div>",
    '<div class="summary-tile"><span>Total at each product’s highest offer</span><strong>' +
      formatPrice(payload.total_highest_price) + "</strong></div>",
    '<div class="summary-tile"><span>Combined offer price spread</span><strong>' +
      formatPrice(payload.potential_savings) + "</strong></div>"
  ].join("");

  elements.comparisonResults.innerHTML = payload.items.map(function (item) {
    const offers = item.offers.map(function (offer, index) {
      return '<div class="comparison-offer' + (index === 0 ? " is-best" : "") + '">' +
        "<span>" + escapeHTML(offer.store) + (index === 0 ? " · Lowest" : "") + "</span>" +
        "<strong>" + formatPrice(offer.price) + "</strong></div>";
    }).join("");
    return [
      '<article class="comparison-card">',
      "<h3>" + escapeHTML(item.product.name) + "</h3>",
      '<div class="comparison-meta">' + escapeHTML(item.product.brand) + " · " +
        escapeHTML(item.product.category) + "</div>",
      '<div class="best-offer"><span>Best listed sample offer · ' +
        escapeHTML(item.best_offer.store) + "</span><strong>" +
        formatPrice(item.best_offer.price) + "</strong></div>",
      offers,
      '<div class="comparison-meta">Offer price spread: ' +
        formatPrice(item.price_spread) + "</div>",
      "</article>"
    ].join("");
  }).join("");

  elements.comparisonNotice.textContent = payload.data_notice +
    " The totals add each selected product’s lowest or highest listed offer independently; they do not represent a single-store checkout basket.";
  elements.comparison.hidden = false;
  elements.comparison.scrollIntoView({ behavior: "smooth", block: "start" });
}

async function compareSelected() {
  const productIds = Array.from(state.selected);
  if (productIds.length < 2 || productIds.length > 4) return;
  elements.compareButton.disabled = true;
  elements.compareButton.textContent = "Comparing…";
  try {
    const payload = await requestJSON("/api/compare", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ product_ids: productIds })
    });
    renderComparison(payload);
  } catch (error) {
    showToast(error.message);
  } finally {
    elements.compareButton.disabled = productIds.length < 2;
    elements.compareButton.textContent = "Compare now →";
  }
}

let searchDebounce = null;
elements.search.addEventListener("input", function (event) {
  state.query = event.target.value;
  state.page = 0;
  window.clearTimeout(searchDebounce);
  searchDebounce = window.setTimeout(loadProducts, 220);
});

elements.sort.addEventListener("change", function (event) {
  state.sortBy = event.target.value;
  state.page = 0;
  loadProducts();
});

elements.categories.addEventListener("click", function (event) {
  const button = event.target.closest("[data-category]");
  if (!button) return;
  state.category = button.dataset.category;
  state.page = 0;
  loadProducts();
});

elements.grid.addEventListener("click", function (event) {
  const button = event.target.closest("button[data-action]");
  if (!button) return;
  const productId = button.dataset.id;
  if (button.dataset.action === "select") {
    toggleSelection(productId);
  } else if (button.dataset.action === "offers") {
    toggleOffers(productId, button);
  }
});

elements.selectedProducts.addEventListener("click", function (event) {
  const button = event.target.closest("[data-remove]");
  if (!button) return;
  state.selected.delete(button.dataset.remove);
  renderProducts(state.products);
  updateTray();
});

document.getElementById("clearSelection").addEventListener("click", function () {
  state.selected.clear();
  renderProducts(state.products);
  updateTray();
});

elements.brand.addEventListener("change", function (event) {
  state.brand = event.target.value;
  state.page = 0;
  loadProducts();
});

[ elements.minPrice, elements.maxPrice ].forEach(function (input) {
  input.addEventListener("change", function () {
    state.minPrice = elements.minPrice.value;
    state.maxPrice = elements.maxPrice.value;
    state.page = 0;
    loadProducts();
  });
});

elements.pagination.addEventListener("click", function (event) {
  const button = event.target.closest("button[data-page]");
  if (!button || button.disabled) return;
  state.page = Number(button.dataset.page);
  loadProducts();
});

elements.compareButton.addEventListener("click", compareSelected);

document.getElementById("closeComparison").addEventListener("click", function () {
  elements.comparison.hidden = true;
  document.getElementById("catalog").scrollIntoView({ behavior: "smooth" });
});

document.getElementById("resetFilters").addEventListener("click", function () {
  state.query = "";
  state.category = "All";
  state.brand = "";
  state.minPrice = "";
  state.maxPrice = "";
  state.page = 0;
  state.sortBy = "price_asc";
  elements.search.value = "";
  elements.brand.value = "";
  elements.minPrice.value = "";
  elements.maxPrice.value = "";
  elements.sort.value = state.sortBy;
  loadProducts();
});

document.addEventListener("keydown", function (event) {
  if (event.key === "/" && !["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName)) {
    event.preventDefault();
    elements.search.focus();
  }
});

loadProducts();
