'use strict';
const $ = (id) => document.getElementById(id);
let token = sessionStorage.getItem('stockroom-token') || '';
let registering = false, editing = null, deleting = null, page = 1, pages = 0, loadVersion = 0;
let rows = [], currentView = 'inventory', imageUrls = [], toastTimer;
const currency = (v) => new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' }).format(Number(v));
const number = (v) => new Intl.NumberFormat('en-US').format(v);

async function api(path, options = {}) {
  const headers = new Headers(options.headers || {});
  if (token) headers.set('Authorization', `Bearer ${token}`);
  if (options.body && !(options.body instanceof FormData)) {
    headers.set('Content-Type', 'application/json');
    options.body = JSON.stringify(options.body);
  }
  let response;
  try { response = await fetch(`/api${path}`, { ...options, headers, cache: 'no-store' }); }
  catch (_) { throw new Error('Cannot reach Stockroom. Check your connection and try again.'); }
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    if (response.status === 401 && !path.startsWith('/auth/')) showAuth();
    throw new Error(data.error || `Request failed (${response.status}). Try again.`);
  }
  return response.status === 204 ? null : response.json();
}

function toast(message) {
  clearTimeout(toastTimer); $('toast').textContent = message; $('toast').hidden = false;
  toastTimer = setTimeout(() => { $('toast').hidden = true; }, 5000);
}

function clearImageUrls() { imageUrls.forEach(URL.revokeObjectURL); imageUrls = []; }
function showAuth() {
  token = ''; sessionStorage.removeItem('stockroom-token'); loadVersion++;
  clearImageUrls(); $('workspace').hidden = true; $('auth-view').hidden = false;
  $('product-dialog').close(); $('delete-dialog').close(); $('auth-password').value = '';
}

async function showWorkspace(user) {
  $('auth-view').hidden = true; $('workspace').hidden = false;
  $('user-name').textContent = user.name; $('avatar').textContent = user.name[0].toUpperCase();
  $('greeting').textContent = `Hello, ${user.name.split(' ')[0]}. Everything in its place.`;
  await switchView('inventory');
}

$('auth-switch').addEventListener('click', () => {
  registering = !registering;
  $('auth-title').textContent = registering ? 'Make yourself at home.' : 'Welcome back.';
  $('auth-subtitle').textContent = registering ? 'Create your own inventory workspace.' : 'Sign in to pick up where you left off.';
  $('auth-submit').textContent = registering ? 'Create account' : 'Sign in';
  $('switch-copy').textContent = registering ? 'Already have an account?' : 'New to Stockroom?';
  $('auth-switch').textContent = registering ? 'Sign in' : 'Create an account';
  $('name-wrap').hidden = !registering; $('auth-name').required = registering;
  $('password-hint').hidden = !registering;
  $('auth-password').minLength = registering ? 12 : 1;
  $('auth-password').autocomplete = registering ? 'new-password' : 'current-password';
  $('auth-error').textContent = '';
});

$('auth-form').addEventListener('submit', async (event) => {
  event.preventDefault(); $('auth-error').textContent = ''; $('auth-submit').disabled = true;
  const credentials = { email: $('auth-email').value, password: $('auth-password').value };
  try {
    if (registering) await api('/auth/register', { method: 'POST', body: { ...credentials, name: $('auth-name').value } });
    const result = await api('/auth/login', { method: 'POST', body: credentials });
    token = result.token; sessionStorage.setItem('stockroom-token', token);
    $('auth-password').value = '';
    await showWorkspace(result.user);
    if (registering) toast('Your workspace is ready. Add your first product.');
  } catch (error) { $('auth-error').textContent = error.message; }
  finally { $('auth-submit').disabled = false; }
});

$('logout').addEventListener('click', async () => {
  $('logout').disabled = true;
  try { await api('/auth/logout', { method: 'POST' }); showAuth(); }
  catch (error) { toast(error.message); }
  finally { $('logout').disabled = false; }
});

async function switchView(view) {
  currentView = view;
  document.querySelectorAll('[data-view]').forEach((item) => {
    item.classList.toggle('active', item.dataset.view === view);
    if (item.dataset.view === view) item.setAttribute('aria-current', 'page'); else item.removeAttribute('aria-current');
  });
  $('inventory-view').hidden = view !== 'inventory'; $('activity-view').hidden = view !== 'activity';
  $('add-product').hidden = view !== 'inventory';
  $('page-title').textContent = view === 'inventory' ? 'Your inventory' : 'Workspace activity';
  $('page-description').textContent = view === 'inventory' ? 'A clear view of what you have, and what you need.' : 'Every product change, in one place.';
  $('breadcrumb').textContent = `Workspace / ${view === 'inventory' ? 'Inventory' : 'Activity'}`;
  if (view === 'inventory') await refresh(); else await loadActivity();
}
document.querySelectorAll('[data-view]').forEach((item) => item.addEventListener('click', () => switchView(item.dataset.view)));

async function loadStats() {
  const data = await api('/dashboard');
  if (!token) return;
  $('stat-products').textContent = number(data.total_products); $('nav-count').textContent = number(data.total_products);
  $('stat-units').textContent = number(data.total_units); $('stat-value').textContent = currency(data.inventory_value);
  $('stat-attention').textContent = number(data.low_stock + data.out_of_stock);
  $('attention-detail').textContent = data.low_stock + data.out_of_stock ? `${data.low_stock} low stock, ${data.out_of_stock} out of stock` : 'No stock alerts';
  const selected = $('category-filter').value;
  $('category-filter').replaceChildren(new Option('All categories', ''));
  $('categories').replaceChildren();
  data.categories.forEach((category) => {
    $('category-filter').add(new Option(category, category));
    const option = document.createElement('option'); option.value = category; $('categories').append(option);
  });
  if (data.categories.includes(selected)) $('category-filter').value = selected;
}

async function refresh() {
  try { await loadStats(); await loadProducts(); }
  catch (error) { $('list-error').textContent = error.message; }
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

async function loadProducts() {
  const version = ++loadVersion;
  const params = new URLSearchParams({ page, q: $('search').value, category: $('category-filter').value, status: $('status-filter').value });
  $('list-error').textContent = ''; $('result-count').textContent = 'Loading products…';
  try {
    const data = await api(`/products?${params}`);
    if (version !== loadVersion || !token) return;
    if (page > 1 && !data.products.length) { page = Math.max(1, data.pages); return loadProducts(); }
    rows = data.products; pages = data.pages; clearImageUrls();
    $('products-body').replaceChildren();
    data.products.forEach((product) => {
      const tr = el('tr');
      const productCell = el('td'); const wrap = el('div', 'product-cell');
      const image = el('span', 'product-thumb', '▦'); image.setAttribute('aria-hidden', 'true');
      const info = el('div'); info.append(el('strong', '', product.name), el('small', '', product.sku));
      wrap.append(image, info); productCell.append(wrap);
      if (product.has_image) loadImage(product.id, image, version);
      const category = el('td'); category.append(el('span', 'category-tag', product.category));
      const stock = el('td'); stock.append(el('div', 'quantity', number(product.quantity)), el('div', 'stock-sub', `Reorder at ${product.reorder_level}`));
      const status = el('td'); status.append(el('span', `stock-badge ${product.stock_status}`, { healthy: 'In stock', low: 'Low stock', out: 'Out of stock' }[product.stock_status]));
      const actions = el('td'); const group = el('div', 'row-actions');
      const edit = el('button', '', 'Edit'); edit.setAttribute('aria-label', `Edit ${product.name}`); edit.addEventListener('click', () => openProduct(product));
      const remove = el('button', 'delete', 'Delete'); remove.setAttribute('aria-label', `Delete ${product.name}`); remove.addEventListener('click', () => openDelete(product));
      group.append(edit, remove); actions.append(group);
      tr.append(productCell, category, el('td', '', currency(product.price)), stock, status, actions);
      $('products-body').append(tr);
    });
    const filtered = Boolean($('search').value || $('category-filter').value || $('status-filter').value);
    $('empty-state').hidden = data.products.length !== 0;
    $('empty-title').textContent = filtered ? 'No products match your filters.' : 'Make room for your first product.';
    $('empty-copy').textContent = filtered ? 'Try another search or change the stock and category filters.' : 'Add a name, SKU, and stock level to get started.';
    $('empty-add').hidden = filtered;
    $('total-badge').textContent = number(data.total);
    $('result-count').textContent = data.total ? `Showing ${(page - 1) * 50 + 1}–${(page - 1) * 50 + rows.length} of ${number(data.total)} products` : '0 products';
    $('page-count').textContent = `Page ${page} of ${Math.max(1, pages)}`;
    $('prev-page').disabled = page <= 1; $('next-page').disabled = page >= pages;
  } catch (error) {
    if (version !== loadVersion) return;
    $('list-error').textContent = error.message; $('result-count').textContent = 'Could not load products';
  }
}

async function loadImage(id, placeholder, version) {
  try {
    const response = await fetch(`/api/products/${id}/image`, { headers: { Authorization: `Bearer ${token}` } });
    if (!response.ok || version !== loadVersion) return;
    const blob = await response.blob();
    if (version !== loadVersion) return;
    const url = URL.createObjectURL(blob); imageUrls.push(url);
    const image = el('img', 'product-thumb'); image.src = url; image.alt = ''; image.loading = 'lazy';
    placeholder.replaceWith(image);
  } catch (_) { /* Keep the product placeholder if image storage is unavailable. */ }
}

let searchTimer;
$('search').addEventListener('input', () => { clearTimeout(searchTimer); searchTimer = setTimeout(() => { page = 1; loadProducts(); }, 220); });
['category-filter', 'status-filter'].forEach((id) => $(id).addEventListener('change', () => { page = 1; loadProducts(); }));
$('prev-page').addEventListener('click', () => { if (page > 1) { page--; loadProducts(); } });
$('next-page').addEventListener('click', () => { if (page < pages) { page++; loadProducts(); } });

function openProduct(product = null) {
  editing = product;
  $('product-form').reset(); $('product-error').textContent = '';
  $('dialog-title').textContent = product ? 'Edit product' : 'Add a product';
  $('product-name').value = product?.name || ''; $('product-sku').value = product?.sku || '';
  $('product-category').value = product?.category || 'General'; $('product-price').value = product?.price || '0.00';
  $('product-quantity').value = product?.quantity ?? 0; $('product-reorder').value = product?.reorder_level ?? 5;
  $('product-description').value = product?.description || '';
  $('remove-image-wrap').hidden = !product?.has_image;
  $('product-dialog').showModal(); $('product-name').focus();
}
$('add-product').addEventListener('click', () => openProduct());
$('empty-add').addEventListener('click', () => openProduct());
['close-dialog', 'cancel-dialog'].forEach((id) => $(id).addEventListener('click', () => { if (!$('save-product').disabled) $('product-dialog').close(); }));
$('product-dialog').addEventListener('cancel', (event) => { if ($('save-product').disabled) event.preventDefault(); });
$('product-form').addEventListener('submit', async (event) => {
  event.preventDefault(); $('product-error').textContent = ''; $('save-product').disabled = true;
  $('save-product').textContent = 'Saving…';
  let saved = false;
  try {
    const values = { name: $('product-name').value, sku: $('product-sku').value,
      category: $('product-category').value, description: $('product-description').value,
      quantity: Number($('product-quantity').value), reorder_level: Number($('product-reorder').value), price: $('product-price').value };
    const data = await api(editing ? `/products/${editing.id}` : '/products', { method: editing ? 'PATCH' : 'POST', body: values });
    saved = true; editing = data.product; // A failed image upload can be retried without creating a duplicate product.
    const file = $('product-image').files[0];
    if (file) {
      const form = new FormData(); form.append('image', file);
      await api(`/products/${editing.id}/image`, { method: 'POST', body: form });
    } else if ($('remove-image').checked) await api(`/products/${editing.id}/image`, { method: 'DELETE' });
    $('product-dialog').close(); toast('Product saved.'); await refresh();
  } catch (error) {
    $('product-error').textContent = saved ? `Product details saved. Image change failed: ${error.message} You can retry Save product.` : error.message;
    if (saved) await refresh();
  } finally { $('save-product').disabled = false; $('save-product').textContent = 'Save product'; }
});

function openDelete(product) {
  deleting = product; $('delete-copy').textContent = `${product.name} (${product.sku}) will be permanently removed from your inventory.`;
  $('delete-error').textContent = ''; $('delete-dialog').showModal(); $('cancel-delete').focus();
}
$('cancel-delete').addEventListener('click', () => { if (!$('confirm-delete').disabled) $('delete-dialog').close(); });
$('delete-dialog').addEventListener('cancel', (event) => { if ($('confirm-delete').disabled) event.preventDefault(); });
$('confirm-delete').addEventListener('click', async () => {
  $('confirm-delete').disabled = true;
  try { await api(`/products/${deleting.id}`, { method: 'DELETE' }); $('delete-dialog').close(); toast('Product deleted.'); await refresh(); }
  catch (error) { $('delete-error').textContent = error.message; }
  finally { $('confirm-delete').disabled = false; }
});

async function loadActivity() {
  $('activity-list').replaceChildren(); $('activity-empty').hidden = true;
  try {
    const data = await api('/activity');
    if (!token || currentView !== 'activity') return;
    data.activity.forEach((item) => {
      const li = el('li'); const body = el('div');
      const time = el('time', '', new Date(item.created_at).toLocaleString()); time.dateTime = item.created_at;
      body.append(el('strong', '', item.message), time); li.append(el('span', 'activity-marker', '✓'), body);
      $('activity-list').append(li);
    });
    $('activity-empty').textContent = 'No changes yet. Add a product to start your activity history.';
    $('activity-empty').hidden = data.activity.length !== 0;
  } catch (error) { $('activity-empty').textContent = error.message; $('activity-empty').hidden = false; }
}

async function boot() {
  if (!token) return;
  try { const data = await api('/auth/me'); await showWorkspace(data.user); }
  catch (error) { showAuth(); $('auth-error').textContent = error.message; }
}
boot();
