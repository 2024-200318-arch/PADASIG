(() => {
  const key = 'padasig-osca-theme';
  const root = document.documentElement;

  const readPreference = () => {
    try { return localStorage.getItem(key); } catch (_) { return null; }
  };
  const storePreference = (value) => {
    try { localStorage.setItem(key, value); } catch (_) { /* Keep the active session theme. */ }
  };
  const applyTheme = (theme, persist = false) => {
    const next = theme === 'dark' ? 'dark' : 'light';
    root.dataset.oscaTheme = next;
    root.style.colorScheme = next;
    if (persist) storePreference(next);
    document.querySelectorAll('[data-theme-toggle]').forEach((button) => {
      const willUseLight = next === 'dark';
      button.setAttribute('aria-label', willUseLight ? 'Switch to light mode' : 'Switch to dark mode');
      button.setAttribute('aria-pressed', String(next === 'dark'));
      const label = button.querySelector('[data-theme-label]');
      if (label) label.textContent = willUseLight ? 'Light mode' : 'Dark mode';
    });
    document.dispatchEvent(new CustomEvent('osca:themechange', { detail: { theme: next } }));
  };

  const initialize = () => {
    applyTheme(root.dataset.oscaTheme || 'light');
    document.querySelectorAll('[data-theme-toggle]').forEach((button) => {
      button.addEventListener('click', () => {
        applyTheme(root.dataset.oscaTheme === 'dark' ? 'light' : 'dark', true);
      });
    });
    const systemPreference = window.matchMedia?.('(prefers-color-scheme: dark)');
    systemPreference?.addEventListener('change', (event) => {
      if (!readPreference()) applyTheme(event.matches ? 'dark' : 'light');
    });
  };

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', initialize, { once: true });
  else initialize();
})();
