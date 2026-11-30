(() => {
  const key = 'padasig-osca-theme';
  let saved = null;
  try { saved = localStorage.getItem(key); } catch (_) { /* Use the system preference. */ }
  const theme = saved === 'light' || saved === 'dark'
    ? saved
    : (window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
  document.documentElement.dataset.oscaTheme = theme;
  document.documentElement.style.colorScheme = theme;
})();
