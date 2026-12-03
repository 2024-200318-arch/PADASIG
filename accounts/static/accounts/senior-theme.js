(() => {
  const key = 'padasig-theme';
  const legacyLoginKey = 'padasig-osca-theme';
  const root = document.documentElement;

  const readPreference = () => {
    try { return localStorage.getItem(key) || localStorage.getItem(legacyLoginKey); }
    catch (_) { return null; }
  };
  const storePreference = (value) => {
    try { localStorage.setItem(key, value); }
    catch (_) { /* Keep the active session theme. */ }
  };
  const updateControls = (theme) => {
    document.querySelectorAll('[data-senior-theme-toggle]').forEach((control) => {
      const isDark = theme === 'dark';
      if (control.matches('input[type="checkbox"]')) control.checked = isDark;
      else {
        control.setAttribute('aria-pressed', String(isDark));
        const label = isDark ? control.dataset.lightLabel : control.dataset.darkLabel;
        if (label) control.setAttribute('aria-label', label);
      }
    });
    const state = document.getElementById('theme-state');
    if (state) state.textContent = theme === 'dark'
      ? (root.lang === 'en' ? 'On' : 'Bukas')
      : (root.lang === 'en' ? 'Off' : 'Patay');
  };
  const applyTheme = (theme, persist = false) => {
    const next = theme === 'dark' ? 'dark' : 'light';
    root.dataset.seniorTheme = next;
    root.style.colorScheme = next;
    document.body?.classList.toggle('portal-dark', next === 'dark');
    if (persist) storePreference(next);
    updateControls(next);
    document.dispatchEvent(new CustomEvent('senior:themechange', { detail: { theme: next } }));
  };
  const initialize = () => {
    applyTheme(root.dataset.seniorTheme || 'light');
    document.querySelectorAll('[data-senior-theme-toggle]').forEach((control) => {
      if (control.matches('input[type="checkbox"]')) {
        control.addEventListener('change', () => applyTheme(control.checked ? 'dark' : 'light', true));
      } else {
        control.addEventListener('click', () => applyTheme(root.dataset.seniorTheme === 'dark' ? 'light' : 'dark', true));
      }
    });
    const systemPreference = window.matchMedia?.('(prefers-color-scheme: dark)');
    systemPreference?.addEventListener('change', (event) => {
      if (!readPreference()) applyTheme(event.matches ? 'dark' : 'light');
    });
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', initialize, { once: true });
  else initialize();
})();
