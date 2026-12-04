(() => {
  const key = 'padasig-osca-theme';
  const root = document.documentElement;

  const readPreference = () => {
    try { return localStorage.getItem(key); } catch (_) { return null; }
  };
  const storePreference = (value) => {
    try { localStorage.setItem(key, value); } catch (_) { /* Keep the active session theme. */ }
  };
  const syncThemeLogos = (theme) => {
    document.querySelectorAll('[data-theme-logo]').forEach((logo) => {
      const source = theme === 'dark' ? logo.dataset.darkSrc : logo.dataset.lightSrc;
      if (!source) return;
      if (logo.dataset.logoTheme === theme && logo.getAttribute('src') === source) return;

      delete logo.dataset.logoTheme;
      const reveal = () => {
        if (logo.getAttribute('src') === source) logo.dataset.logoTheme = theme;
      };
      if (logo.getAttribute('src') !== source) {
        logo.addEventListener('load', reveal, { once: true });
        logo.setAttribute('src', source);
      }
      if (logo.complete) reveal();

      [logo.dataset.lightSrc, logo.dataset.darkSrc].forEach((candidate) => {
        if (candidate && candidate !== source) {
          const preload = new Image();
          preload.src = candidate;
        }
      });
    });
  };
  const applyTheme = (theme, persist = false) => {
    const next = theme === 'dark' ? 'dark' : 'light';
    root.dataset.oscaTheme = next;
    root.style.colorScheme = next;
    root.style.backgroundColor = next === 'dark' ? '#07111f' : '#f6fafd';
    syncThemeLogos(next);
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
