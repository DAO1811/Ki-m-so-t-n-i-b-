/* Booking form: add lines, fill default prices, show totals (no library). */
(() => {
  const form = document.getElementById('rental-booking-form');
  if (!form) return;
  const defaults = JSON.parse(document.getElementById('rental-item-defaults').textContent || '{}');
  const total = form.querySelector('[name="lines-TOTAL_FORMS"]');
  const body = form.querySelector('[data-lines]');
  const template = form.querySelector('[data-empty-line]');
  const money = (text) => {
    let raw = String(text || '').trim().toLowerCase().replace(/\s/g, '');
    if (!raw) return null;
    let factor = 1;
    if (raw.endsWith('k')) { factor = 1000; raw = raw.slice(0, -1); }
    else if (raw.endsWith('tr')) { factor = 1000000; raw = raw.slice(0, -2); }
    const value = factor > 1 ? parseFloat(raw.replace(',', '.')) : parseInt(raw.replace(/[.,]/g, ''), 10);
    return Number.isFinite(value) ? Math.round(value * factor) : null;
  };
  const vnd = (n) => `${Math.round(n).toLocaleString('vi-VN')} đ`;
  const field = (row, name) => row.querySelector(`[name$="-${name}"]`);
  const refresh = () => {
    let rent = 0;
    let security = 0;
    body.querySelectorAll('[data-line]').forEach((row) => {
      const item = defaults[field(row, 'item').value];
      const price = field(row, 'unit_price');
      const deposit = field(row, 'unit_security');
      const thumb = row.querySelector('[data-thumb]');
      if (thumb) {
        const src = (item && item.photo) || '';
        if (src && thumb.getAttribute('src') !== src) thumb.src = src;
        thumb.hidden = !src;
      }
      if (item) {
        price.placeholder = vnd(item.price);
        deposit.placeholder = vnd(item.security);
      } else {
        price.placeholder = '';
        deposit.placeholder = '';
      }
      if (!item) return;
      const qty = parseInt(field(row, 'quantity').value || '1', 10) || 1;
      const p = money(price.value);
      const s = money(deposit.value);
      rent += qty * (p === null ? item.price : p);
      security += qty * (s === null ? item.security : s);
    });
    const percent = Number(window.RENTAL_DEPOSIT_PERCENT || 0);
    const deposit = Math.min(Math.ceil((rent * percent) / 100 / 1000) * 1000, rent);
    form.querySelector('[data-total-rent]').textContent = vnd(rent);
    form.querySelector('[data-total-security]').textContent = vnd(security);
    form.querySelector('[data-total-deposit]').textContent = vnd(deposit);
  };
  // Free sets for the chosen dates (washing days included), per line.
  let free = {};
  let asked = '';
  const showFree = () => {
    body.querySelectorAll('[data-line]').forEach((row) => {
      const cell = row.querySelector('[data-free]');
      const info = free[field(row, 'item').value];
      const qty = parseInt(field(row, 'quantity').value || '1', 10) || 1;
      if (!cell) return;
      if (!info) { cell.textContent = '–'; cell.className = 'rental-free'; return; }
      cell.textContent = `${info.free}/${info.usable} bộ`;
      cell.className = `rental-free ${qty > info.free ? 'is-bad' : 'is-good'}`;
      cell.title = qty > info.free ? 'Không đủ bộ trống những ngày này' : 'Đủ bộ';
    });
  };
  const loadFree = () => {
    const from = form.querySelector('[name=pickup_date]').value;
    const to = form.querySelector('[name=return_date]').value;
    const key = `${from}|${to}`;
    if (!from || !to || key === asked) { showFree(); return; }
    asked = key;
    const url = `${form.dataset.freeUrl}?from=${from}&to=${to}&exclude=${form.dataset.exclude || ''}`;
    fetch(url, { credentials: 'same-origin' })
      .then((r) => (r.ok ? r.json() : { items: {} }))
      .then((data) => { free = data.items || {}; showFree(); })
      .catch(() => {});
  };
  form.addEventListener('change', loadFree);
  form.addEventListener('input', showFree);
  loadFree();
  form.querySelector('[data-add-line]').addEventListener('click', () => {
    const index = Number(total.value);
    const html = template.innerHTML.replace(/__prefix__/g, String(index));
    body.insertAdjacentHTML('beforeend', html);
    total.value = String(index + 1);
    refresh();
  });
  form.addEventListener('input', refresh);
  form.addEventListener('change', refresh);
  refresh();
})();
