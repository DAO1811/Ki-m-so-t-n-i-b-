/* Return form: keep OK + broken + lost = rented, fill the lost fee, and show
   what goes back to the customer (or what they still owe) before saving. */
(() => {
  const form = document.getElementById('rental-return');
  if (!form) return;
  const held = Number(form.dataset.held || 0);
  const rentDue = Number(form.dataset.rentDue || 0);
  const lostField = form.querySelector('[name=lost_amount]');
  let lostTouched = false;
  lostField.addEventListener('input', () => { lostTouched = true; });
  const money = (text) => {
    let raw = String(text || '').trim().toLowerCase().replace(/\s/g, '');
    if (!raw) return 0;
    let factor = 1;
    if (raw.endsWith('k')) { factor = 1000; raw = raw.slice(0, -1); }
    else if (raw.endsWith('tr')) { factor = 1000000; raw = raw.slice(0, -2); }
    const value = factor > 1 ? parseFloat(raw.replace(',', '.')) : parseInt(raw.replace(/[.,]/g, ''), 10);
    return Number.isFinite(value) ? Math.round(value * factor) : 0;
  };
  const vnd = (n) => `${Math.round(n).toLocaleString('vi-VN')} đ`;
  const refresh = (event) => {
    let lostValue = 0;
    form.querySelectorAll('[data-line]').forEach((row) => {
      const qty = Number(row.dataset.qty);
      const ok = row.querySelector('[data-ok]');
      const damaged = row.querySelector('[data-damaged]');
      const lost = row.querySelector('[data-lost]');
      if (event && (event.target === damaged || event.target === lost)) {
        ok.value = Math.max(qty - Number(damaged.value || 0) - Number(lost.value || 0), 0);
      }
      lostValue += Number(lost.value || 0) * Number(row.dataset.security || 0);
      const bad = Number(ok.value || 0) + Number(damaged.value || 0) + Number(lost.value || 0) !== qty;
      row.classList.toggle('is-wrong', bad);
    });
    if (!lostTouched) lostField.value = lostValue ? String(lostValue) : '';
    const fees = ['late_amount', 'damage_amount', 'lost_amount', 'other_amount']
      .reduce((sum, name) => sum + money(form.querySelector(`[name=${name}]`).value), 0);
    const balance = held - fees - rentDue;
    form.querySelector('[data-fees]').textContent = vnd(fees);
    form.querySelector('[data-result-label]').textContent = balance >= 0 ? 'Hoàn lại cho khách' : 'Khách trả thêm';
    form.querySelector('[data-result-amount]').textContent = vnd(Math.abs(balance));
    form.querySelector('[data-result]').classList.toggle('is-owed', balance < 0);
    form.querySelector('[data-owe]').hidden = balance >= 0;
  };
  form.addEventListener('input', refresh);
  refresh();
})();
