(() => {
  const key = 'padasig-osca-theme';
  let saved = null;
  try { saved = localStorage.getItem(key); } catch (_) { /* Use the system preference. */ }
  const theme = saved === 'light' || saved === 'dark'
    ? saved
    : (window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
  document.documentElement.dataset.oscaTheme = theme;
  document.documentElement.style.colorScheme = theme;
  document.documentElement.style.backgroundColor = theme === 'dark' ? '#07111f' : '#f6fafd';
})();
