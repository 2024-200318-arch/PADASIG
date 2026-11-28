(() => {
  const THEME_KEY = 'padasig-osca-theme';
  const LANGUAGE_KEY = 'padasig-osca-language';
  const root = document.documentElement;

  const safeRead = (key) => {
    try { return localStorage.getItem(key); } catch (_) { return null; }
  };
  const safeWrite = (key, value) => {
    try { localStorage.setItem(key, value); } catch (_) { /* Preferences remain session-local. */ }
  };
  const systemDark = window.matchMedia?.('(prefers-color-scheme: dark)').matches;
  const initialTheme = safeRead(THEME_KEY) || (systemDark ? 'dark' : 'light');
  const initialLanguage = safeRead(LANGUAGE_KEY) === 'fil' ? 'fil' : 'en';
  root.dataset.oscaLoginTheme = initialTheme;
  root.style.colorScheme = initialTheme;
  root.lang = initialLanguage === 'fil' ? 'fil' : 'en';

  const copy = {
    en: {
      title: 'OSCA staff sign in', subtitle: 'Use your staff account.', username: 'Username', password: 'Password',
      usernamePlaceholder: 'Enter your username', passwordPlaceholder: 'Enter your password', submit: 'Log in', loading: 'Signing in…',
      help: 'Forgot your password? Contact your administrator.', seniorPrefix: 'Senior citizen?', seniorLink: 'Go to senior login',
      caption: 'Authorized staff access only.', showPassword: 'Show password', hidePassword: 'Hide password',
      lightMode: 'Switch to light mode', darkMode: 'Switch to dark mode', documentTitle: 'OSCA Staff Login | PADASIG'
    },
    fil: {
      title: 'Pag-log in ng OSCA staff', subtitle: 'Gamitin ang inyong staff account.', username: 'Username', password: 'Password',
      usernamePlaceholder: 'Ilagay ang inyong username', passwordPlaceholder: 'Ilagay ang inyong password', submit: 'Mag-log in', loading: 'Nagla-log in…',
      help: 'Nakalimutan ang password? Makipag-ugnayan sa inyong administrator.', seniorPrefix: 'Senior citizen?', seniorLink: 'Pumunta sa senior login',
      caption: 'Para lamang sa awtorisadong staff.', showPassword: 'Ipakita ang password', hidePassword: 'Itago ang password',
      lightMode: 'Lumipat sa light mode', darkMode: 'Lumipat sa dark mode', documentTitle: 'Pag-log in ng OSCA Staff | PADASIG'
    }
  };

  const onReady = () => {
    const themeButton = document.querySelector('[data-theme-toggle]');
    const trigger = document.querySelector('[data-language-trigger]');
    const menu = document.querySelector('[data-language-menu]');
    const options = [...document.querySelectorAll('[data-language-option]')];
    const languageName = document.querySelector('[data-language-name]');
    const currentFlag = document.querySelector('[data-current-flag]');
    const passwordButton = document.querySelector('[data-login-password]');
    const passwordInput = document.getElementById('id_password');
    const form = document.querySelector('[data-login-form]');
    const submitButton = document.querySelector('[data-login-submit]');
    const submitLabel = document.querySelector('[data-submit-label]');
    let language = initialLanguage;

    const updateThemeLabel = () => {
      if (!themeButton) return;
      const isDark = root.dataset.oscaLoginTheme === 'dark';
      themeButton.setAttribute('aria-label', copy[language][isDark ? 'lightMode' : 'darkMode']);
    };

    const applyLanguage = (nextLanguage, persist = true) => {
      language = nextLanguage === 'fil' ? 'fil' : 'en';
      root.lang = language === 'fil' ? 'fil' : 'en';
      document.title = copy[language].documentTitle;
      document.querySelectorAll('[data-i18n]').forEach((element) => {
        const value = copy[language][element.dataset.i18n];
        if (value) element.textContent = value;
      });
      document.querySelectorAll('[data-i18n-placeholder]').forEach((element) => {
        const value = copy[language][element.dataset.i18nPlaceholder];
        if (value) element.placeholder = value;
      });
      options.forEach((option) => option.setAttribute('aria-checked', String(option.dataset.languageOption === language)));
      if (languageName) languageName.textContent = language === 'fil' ? 'Filipino' : 'English';
      const selectedFlag = options.find((option) => option.dataset.languageOption === language)?.querySelector('.flag-icon');
      if (currentFlag && selectedFlag) currentFlag.innerHTML = selectedFlag.outerHTML;
      if (passwordButton && passwordInput) {
        passwordButton.setAttribute('aria-label', copy[language][passwordInput.type === 'password' ? 'showPassword' : 'hidePassword']);
      }
      updateThemeLabel();
      if (persist) safeWrite(LANGUAGE_KEY, language);
    };

    const closeMenu = (restoreFocus = false) => {
      if (!menu || !trigger) return;
      menu.hidden = true;
      trigger.setAttribute('aria-expanded', 'false');
      if (restoreFocus) trigger.focus();
    };
    const openMenu = (focusIndex = 0) => {
      if (!menu || !trigger) return;
      menu.hidden = false;
      trigger.setAttribute('aria-expanded', 'true');
      options[focusIndex]?.focus();
    };

    themeButton?.addEventListener('click', () => {
      const nextTheme = root.dataset.oscaLoginTheme === 'dark' ? 'light' : 'dark';
      root.dataset.oscaLoginTheme = nextTheme;
      root.style.colorScheme = nextTheme;
      safeWrite(THEME_KEY, nextTheme);
      updateThemeLabel();
    });

    trigger?.addEventListener('click', () => {
      if (menu.hidden) openMenu(Math.max(0, options.findIndex((option) => option.dataset.languageOption === language)));
      else closeMenu();
    });
    trigger?.addEventListener('keydown', (event) => {
      if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
        event.preventDefault();
        openMenu(event.key === 'ArrowDown' ? 0 : options.length - 1);
      }
    });
    options.forEach((option, index) => {
      option.addEventListener('click', () => { applyLanguage(option.dataset.languageOption); closeMenu(true); });
      option.addEventListener('keydown', (event) => {
        if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
          event.preventDefault();
          const direction = event.key === 'ArrowDown' ? 1 : -1;
          options[(index + direction + options.length) % options.length].focus();
        } else if (event.key === 'Home' || event.key === 'End') {
          event.preventDefault();
          options[event.key === 'Home' ? 0 : options.length - 1].focus();
        } else if (event.key === 'Escape') {
          event.preventDefault(); closeMenu(true);
        } else if (event.key === 'Tab') {
          closeMenu();
        }
      });
    });
    document.addEventListener('click', (event) => {
      if (!event.target.closest('.language-picker')) closeMenu();
    });
    document.addEventListener('keydown', (event) => {
      if (event.key === 'Escape' && menu && !menu.hidden) { event.preventDefault(); closeMenu(true); }
    });

    passwordButton?.addEventListener('click', () => {
      const showing = passwordInput.type === 'text';
      passwordInput.type = showing ? 'password' : 'text';
      passwordButton.setAttribute('aria-pressed', String(!showing));
      passwordButton.setAttribute('aria-label', copy[language][showing ? 'showPassword' : 'hidePassword']);
    });

    form?.addEventListener('submit', () => {
      if (!form.checkValidity()) return;
      submitButton.disabled = true;
      submitButton.classList.add('is-loading');
      submitLabel.textContent = copy[language].loading;
    });

    applyLanguage(language, false);
  };

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', onReady, { once: true });
  else onReady();
})();
