(() => {
  const form = document.querySelector('[data-bulk-upload-form]');
  if (!form) return;
  const zone = form.querySelector('[data-bulk-drop-zone]');
  const input = form.querySelector('[data-bulk-file-input]');
  const fileName = form.querySelector('[data-bulk-file-name]');
  const submit = form.querySelector('[data-bulk-submit]');
  const update = () => {
    fileName.textContent = input.files?.[0]?.name || 'No file selected';
  };
  input.addEventListener('change', update);
  ['dragenter', 'dragover'].forEach(type => zone.addEventListener(type, event => {
    event.preventDefault();
    zone.classList.add('is-dragging');
  }));
  ['dragleave', 'drop'].forEach(type => zone.addEventListener(type, event => {
    event.preventDefault();
    zone.classList.remove('is-dragging');
  }));
  zone.addEventListener('drop', event => {
    const file = event.dataTransfer?.files?.[0];
    if (!file) return;
    const transfer = new DataTransfer();
    transfer.items.add(file);
    input.files = transfer.files;
    update();
  });
  form.addEventListener('submit', () => {
    submit.disabled = true;
    submit.setAttribute('aria-busy', 'true');
    submit.textContent = 'Validating CSV…';
  });
})();

(() => {
  const button = document.querySelector('[data-bulk-create]');
  if (!button) return;
  button.form?.addEventListener('submit', () => {
    button.disabled = true;
    button.setAttribute('aria-busy', 'true');
    button.textContent = 'Creating accounts…';
  });
})();
