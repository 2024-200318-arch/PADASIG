const dialogs = document.querySelectorAll('.profile-dialog');
const settingsDialog = document.getElementById('settings-dialog');
document.querySelectorAll('[data-open]').forEach(button => button.addEventListener('click', () => {
  const active = [...dialogs].find(dialog => dialog.open);
  if (active) active.close();
  document.getElementById(button.dataset.open).showModal();
}));
document.querySelectorAll('[data-close]').forEach(button => button.addEventListener('click', () => button.closest('dialog').close()));
const editProfileDialog = document.getElementById('edit-dialog');
const addressForm = document.querySelector('[data-profile-address-form]');
if (editProfileDialog && addressForm) {
  editProfileDialog.addEventListener('close', () => addressForm.reset());
}
document.querySelectorAll('[data-back]').forEach(button => button.addEventListener('click', () => {
  button.closest('dialog').close();
  settingsDialog.showModal();
}));
const sizeRange = document.getElementById('text-size-range');
const sizeValue = document.getElementById('text-size-value');
const sizePreview = document.getElementById('size-preview');
const savedPosition = Number(sizeRange.value);
const sizePresets = [90, 100, 115, 130];
const sizeLabels = [...document.querySelectorAll('.size-labels span')];
const sizeTicks = [...document.querySelectorAll('.size-ticks span')];
function showSize(position) {
  const point = Number(position);
  const scale = point <= 100 ? 90 + point / 10 : point <= 200 ? 100 + (point - 100) * .15 : 115 + (point - 200) * .15;
  const rounded = scale.toFixed(2);
  sizeValue.value = rounded;
  sizeRange.setAttribute('aria-valuetext', `${rounded}%`);
  document.body.style.setProperty('--portal-font-size', `${rounded}%`);
  sizePreview.style.fontSize = `${18 * scale / 100}px`;
  const nearest = sizePresets.reduce((best, preset, index) => Math.abs(preset - scale) < Math.abs(sizePresets[best] - scale) ? index : best, 0);
  sizeLabels.forEach((label, index) => label.classList.toggle('selected', index === nearest));
  sizeTicks.forEach((tick, index) => tick.classList.toggle('selected', index === nearest));
}
sizeRange.addEventListener('input', () => {
  showSize(sizeRange.value);
});
showSize(savedPosition);
document.getElementById('size-dialog').addEventListener('close', () => {
  sizeRange.value = String(savedPosition);
  showSize(savedPosition);
});
const themeSwitch = document.getElementById('theme-switch');
themeSwitch.checked = localStorage.getItem('padasig-theme') === 'dark';
const themeState = document.getElementById('theme-state');
function updateThemeState() { themeState.textContent = themeSwitch.checked ? (document.documentElement.lang === 'en' ? 'On' : 'Bukas') : (document.documentElement.lang === 'en' ? 'Off' : 'Patay'); }
updateThemeState();
themeSwitch.addEventListener('change', () => {
  localStorage.setItem('padasig-theme', themeSwitch.checked ? 'dark' : 'light');
  document.body.classList.toggle('portal-dark', themeSwitch.checked);
  updateThemeState();
});
