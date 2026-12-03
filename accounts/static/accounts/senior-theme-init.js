(() => {
  const seniorKey = 'padasig-theme';
  const legacyLoginKey = 'padasig-osca-theme';
  let saved = null;
  try {
    saved = localStorage.getItem(seniorKey) || localStorage.getItem(legacyLoginKey);
  } catch (_) {
    /* Fall back to the operating-system preference. */
  }
  const theme = saved === 'light' || saved === 'dark'
    ? saved
    : (window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
  document.documentElement.dataset.seniorTheme = theme;
  document.documentElement.style.colorScheme = theme;
})();
