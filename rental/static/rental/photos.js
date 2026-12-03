/* Photo picker of the rental designs: count and small previews before upload. */
(() => {
  document.querySelectorAll('[data-photo-picker]').forEach((box) => {
    const input = box.querySelector('input[type=file]');
    const status = box.querySelector('[data-picked]');
    const previews = box.parentElement.querySelector('[data-previews]');
    if (!input || !status) return;
    const first = status.textContent;
    let urls = [];
    input.addEventListener('change', () => {
      urls.forEach((url) => URL.revokeObjectURL(url));
      urls = [];
      const files = Array.from(input.files || []);
      status.textContent = files.length
        ? `Đã chọn ${files.length} ảnh: ${files.map((f) => f.name).join(', ')}`
        : first;
      box.classList.toggle('has-files', files.length > 0);
      if (!previews) return;
      previews.replaceChildren(...files.slice(0, 8).map((file) => {
        const img = document.createElement('img');
        const url = URL.createObjectURL(file);
        urls.push(url);
        img.src = url;
        img.alt = file.name;
        img.className = 'rental-thumb is-large';
        return img;
      }));
      previews.hidden = files.length === 0;
    });
  });
})();
