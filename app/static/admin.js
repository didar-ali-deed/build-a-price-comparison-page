"use strict";

const token = sessionStorage.getItem("pricepilot_access_token") || "";
const status = document.getElementById("adminStatus");
const list = document.getElementById("adminProducts");
const form = document.getElementById("productForm");

function escapeHTML(value) {
  return String(value).replace(/[&<>"']/g, function (character) {
    return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[character];
  });
}

async function api(url, options) {
  const response = await fetch(url, Object.assign({
    headers: Object.assign({"Authorization":"Bearer " + token}, options && options.headers || {})
  }, options || {}));
  if (response.status === 204) return {};
  const payload = await response.json().catch(function () { return {}; });
  if (!response.ok) throw new Error(typeof payload.detail === "string" ? payload.detail : "Request failed.");
  return payload;
}

async function loadProducts() {
  const payload = await api("/api/products?limit=100");
  list.innerHTML = payload.items.map(function (product) {
    return '<article class="admin-product"><div><strong>' + escapeHTML(product.name) +
      '</strong><small>' + escapeHTML(product.brand) + " · " + escapeHTML(product.category) +
      " · " + escapeHTML(product.id) + '</small></div><strong>' +
      Number(product.lowest_price).toLocaleString("en-PK") +
      '</strong><button type="button" data-delete="' + escapeHTML(product.id) +
      '">Delete</button></article>';
  }).join("") || '<p class="account-empty">No products in the catalog.</p>';
}

async function initialize() {
  if (!token) {
    status.textContent = "Sign in with an administrator account on the storefront first.";
    form.hidden = true;
    return;
  }
  try {
    const user = await api("/api/auth/me");
    if (!user.is_admin) {
      status.textContent = "This account does not have administrator permissions.";
      form.hidden = true;
      return;
    }
    status.textContent = "Administrator access confirmed.";
    await loadProducts();
  } catch (error) {
    status.textContent = error.message;
    form.hidden = true;
  }
}

form.addEventListener("submit", async function (event) {
  event.preventDefault();
  const values = Object.fromEntries(new FormData(form).entries());
  const product = {
    id: values.id,
    name: values.name,
    brand: values.brand,
    category: values.category,
    description: values.description,
    offers: [{
      id: values.offer_id,
      store: values.store,
      price: values.price,
      currency: "PKR",
      stock_status: values.stock_status,
      product_url: values.product_url || null
    }]
  };
  try {
    await api("/api/admin/products", {
      method: "POST",
      headers: {"Content-Type":"application/json"},
      body: JSON.stringify(product)
    });
    form.reset();
    status.textContent = "Product added successfully.";
    await loadProducts();
  } catch (error) {
    status.textContent = error.message;
  }
});

list.addEventListener("click", async function (event) {
  const button = event.target.closest("[data-delete]");
  if (!button) return;
  if (!window.confirm("Delete this product and its offer history?")) return;
  try {
    await api("/api/admin/products/" + encodeURIComponent(button.dataset.delete), {
      method: "DELETE"
    });
    status.textContent = "Product deleted.";
    await loadProducts();
  } catch (error) {
    status.textContent = error.message;
  }
});

document.getElementById("refreshProducts").addEventListener("click", loadProducts);
initialize();
