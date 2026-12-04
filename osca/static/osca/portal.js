(() => {
  const languageKey = 'padasig-osca-language';
  const root = document.documentElement;
  const safeRead = key => { try { return localStorage.getItem(key); } catch (_) { return null; } };
  const safeWrite = (key, value) => { try { localStorage.setItem(key, value); } catch (_) { /* Keep the active session preference. */ } };
  let portalLanguage = 'en';
  const themeLabels = {
    en: { light: 'Switch to light mode', dark: 'Switch to dark mode' },
    fil: { light: 'Lumipat sa light mode', dark: 'Lumipat sa dark mode' },
  };
  const applyLocalizedCopy = language => {
    document.querySelectorAll('[data-copy-en][data-copy-fil]').forEach(element => {
      element.textContent = language === 'fil' ? element.dataset.copyFil : element.dataset.copyEn;
    });
    document.querySelectorAll('[data-placeholder-en][data-placeholder-fil]').forEach(input => {
      input.placeholder = language === 'fil' ? input.dataset.placeholderFil : input.dataset.placeholderEn;
    });
    document.querySelectorAll('[data-record-count]').forEach(element => {
      const count = Number(element.dataset.recordCount);
      element.textContent = language === 'fil'
        ? `${count} anunsyo`
        : `${count} announcement${count === 1 ? '' : 's'}`;
    });
    document.querySelectorAll('[data-reader-count]').forEach(element => {
      const count = Number(element.dataset.readerCount);
      element.textContent = language === 'fil'
        ? `${count} mambabasa`
        : `${count} reader${count === 1 ? '' : 's'}`;
    });
    document.querySelectorAll('[data-account-count]').forEach(element => {
      const count = Number(element.dataset.accountCount);
      element.textContent = language === 'fil'
        ? `${count} account`
        : `${count} account${count === 1 ? '' : 's'}`;
    });
    document.querySelectorAll('[data-aria-en][data-aria-fil]').forEach(element => {
      element.setAttribute('aria-label', language === 'fil' ? element.dataset.ariaFil : element.dataset.ariaEn);
    });
    document.querySelectorAll('[data-search-clear]').forEach(button => {
      button.setAttribute('aria-label', language === 'fil' ? 'I-clear ang paghahanap' : 'Clear search');
    });
  };
  const updatePortalThemeLabel = () => {
    const action = root.dataset.oscaTheme === 'dark' ? 'light' : 'dark';
    document.querySelectorAll('[data-theme-toggle]').forEach(button => {
      button.setAttribute('aria-label', themeLabels[portalLanguage][action]);
    });
  };
  document.querySelectorAll('[data-language-picker]').forEach(picker => {
    const trigger = picker.querySelector('[data-language-trigger]');
    const menu = picker.querySelector('[data-language-menu]');
    const options = [...picker.querySelectorAll('[data-language-option]')];
    const languageName = picker.querySelector('[data-language-name]');
    const currentFlag = picker.querySelector('[data-current-flag]');
    const closeMenu = (restoreFocus = false) => {
      menu.hidden = true;
      trigger.setAttribute('aria-expanded', 'false');
      if (restoreFocus) trigger.focus();
    };
    const openMenu = index => {
      menu.hidden = false;
      trigger.setAttribute('aria-expanded', 'true');
      options[index]?.focus();
    };
    const applyLanguage = (language, persist = true) => {
      portalLanguage = language === 'fil' ? 'fil' : 'en';
      root.lang = portalLanguage === 'fil' ? 'fil' : 'en';
      options.forEach(option => option.setAttribute(
        'aria-checked', String(option.dataset.languageOption === portalLanguage)
      ));
      languageName.textContent = portalLanguage === 'fil' ? 'Filipino' : 'English';
      trigger.setAttribute(
        'aria-label',
        portalLanguage === 'fil' ? 'Wika: Filipino' : 'Language: English'
      );
      const selectedFlag = options.find(option => option.dataset.languageOption === portalLanguage)?.querySelector('.portal-flag-icon');
      if (selectedFlag) currentFlag.innerHTML = selectedFlag.outerHTML;
      updatePortalThemeLabel();
      applyLocalizedCopy(portalLanguage);
      if (persist) safeWrite(languageKey, portalLanguage);
      document.dispatchEvent(new CustomEvent('osca:languagechange', { detail: { language: portalLanguage } }));
    };
    trigger.addEventListener('click', () => {
      if (menu.hidden) openMenu(Math.max(0, options.findIndex(option => option.dataset.languageOption === portalLanguage)));
      else closeMenu();
    });
    trigger.addEventListener('keydown', event => {
      if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
        event.preventDefault();
        openMenu(event.key === 'ArrowDown' ? 0 : options.length - 1);
      }
    });
    options.forEach((option, index) => {
      option.addEventListener('click', () => {
        applyLanguage(option.dataset.languageOption);
        closeMenu(true);
      });
      option.addEventListener('keydown', event => {
        if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
          event.preventDefault();
          const direction = event.key === 'ArrowDown' ? 1 : -1;
          options[(index + direction + options.length) % options.length].focus();
        } else if (event.key === 'Home' || event.key === 'End') {
          event.preventDefault();
          options[event.key === 'Home' ? 0 : options.length - 1].focus();
        } else if (event.key === 'Escape') {
          event.preventDefault();
          closeMenu(true);
        } else if (event.key === 'Tab') {
          closeMenu();
        }
      });
    });
    document.addEventListener('click', event => {
      if (!picker.contains(event.target)) closeMenu();
    });
    document.addEventListener('keydown', event => {
      if (event.key === 'Escape' && !menu.hidden) {
        event.preventDefault();
        closeMenu(true);
      }
    });
    applyLanguage(portalLanguage, false);
  });
  document.addEventListener('osca:themechange', updatePortalThemeLabel);
  applyLocalizedCopy(portalLanguage);

  document.querySelectorAll('[data-password]').forEach(button => {
    button.addEventListener('click', () => {
      const input = document.getElementById(button.dataset.password);
      const show = input.type === 'password';
      input.type = show ? 'text' : 'password';
      button.setAttribute('aria-pressed', String(show));
      button.setAttribute('aria-label', show ? 'Hide password' : 'Show password');
    });
  });
  const toggle = document.querySelector('[data-nav-toggle]');
  const closeNav = () => {
    document.body.classList.remove('nav-open');
    toggle?.setAttribute('aria-expanded', 'false');
  };
  toggle?.addEventListener('click', () => {
    const open = document.body.classList.toggle('nav-open');
    toggle.setAttribute('aria-expanded', String(open));
  });
  document.addEventListener('focusin', event => {
    const sidebar = document.getElementById('staff-sidebar');
    if (document.body.classList.contains('nav-open')
        && !sidebar?.contains(event.target) && !toggle?.contains(event.target)) {
      closeNav();
    }
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape') {
      if (document.body.classList.contains('nav-open')) { closeNav(); toggle.focus(); }
      document.querySelectorAll('details[open]').forEach(details => {
        details.open = false; details.querySelector('summary').focus();
      });
    }
  });
  document.addEventListener('click', event => {
    document.querySelectorAll('.settings[open],.row-actions[open]').forEach(details => {
      if (!details.contains(event.target)) details.open = false;
    });
  });
  const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const loginLoader = document.querySelector('[data-admin-login-loader]');
  if (loginLoader) {
    const logoFill = loginLoader.querySelector('.admin-loading-logo-fill');
    let destinationReady = document.readyState === 'complete';
    let holdComplete = reducedMotion;
    let dismissed = false;

    const dismissWhenReady = () => {
      if (dismissed || !destinationReady || !holdComplete) return;
      dismissed = true;
      loginLoader.classList.add('is-fading');
      const remove = event => {
        if (event && event.propertyName !== 'opacity') return;
        loginLoader.remove();
      };
      loginLoader.addEventListener('transitionend', remove);
      setTimeout(remove, reducedMotion ? 0 : 250);
    };

    const markDestinationReady = () => {
      destinationReady = true;
      dismissWhenReady();
    };

    if (destinationReady) requestAnimationFrame(markDestinationReady);
    else window.addEventListener('load', markDestinationReady, { once:true });

    if (reducedMotion || !logoFill) {
      loginLoader.classList.add('is-filled');
      dismissWhenReady();
    } else {
      const finishFill = event => {
        if (event.animationName !== 'admin-logo-fill') return;
        loginLoader.classList.add('is-filled');
        loginLoader.classList.remove('is-animating');
        setTimeout(() => {
          holdComplete = true;
          dismissWhenReady();
        }, 150);
      };
      logoFill.addEventListener('animationend', finishFill, { once:true });

      // Paint the explicit 0% state before starting each login's fill.
      loginLoader.classList.remove('is-animating', 'is-filled', 'is-fading');
      requestAnimationFrame(() => requestAnimationFrame(() => {
        loginLoader.classList.add('is-animating');
      }));
    }
  }

  const logoutDialog = document.querySelector('[data-logout-dialog]');
  const logoutTrigger = document.querySelector('[data-logout-open]');
  const logoutCancel = document.querySelector('[data-logout-cancel]');
  const logoutForm = document.getElementById('sidebar-logout-form');
  if (logoutDialog && logoutTrigger && logoutCancel && logoutForm) {
    const focusable = () => [...logoutDialog.querySelectorAll('button:not(:disabled),a[href],input:not(:disabled)')];
    const closeLogout = (restoreFocus = true) => {
      if (logoutDialog.open) logoutDialog.close();
      if (restoreFocus) logoutTrigger.focus();
    };
    logoutTrigger.addEventListener('click', () => {
      if (logoutDialog.open) return;
      logoutDialog.showModal();
      requestAnimationFrame(() => logoutCancel.focus());
    });
    logoutCancel.addEventListener('click', () => closeLogout());
    logoutDialog.addEventListener('cancel', event => { event.preventDefault(); closeLogout(); });
    logoutDialog.addEventListener('keydown', event => {
      if (event.key !== 'Tab') return;
      const controls = focusable();
      if (!controls.length) return;
      const first = controls[0], last = controls[controls.length - 1];
      if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
      else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
    });
    logoutForm.addEventListener('submit', () => closeLogout(false));
  }

  const bindInsightPosters = (scope = document) => {
    scope.querySelectorAll('[data-insight-poster]').forEach(image => {
      if (image.dataset.insightPosterBound) return;
      image.dataset.insightPosterBound = 'true';
      const frame = image.closest('[data-insight-poster-frame]');
      const reveal = () => {
        frame?.classList.remove('is-loading');
        frame?.classList.remove('is-failed');
        frame?.classList.add('is-ready');
      };
      const showFallback = () => {
        frame?.classList.remove('is-loading', 'is-ready');
        frame?.classList.add('is-failed');
      };
      frame?.classList.add('is-loading');
      image.addEventListener('load', reveal, { once: true });
      image.addEventListener('error', showFallback, { once: true });
      if (image.complete) {
        if (image.naturalWidth) reveal();
        else showFallback();
      }
    });
  };
  const preloadInsightPoster = fragment => new Promise(resolve => {
    const source = fragment.querySelector('[data-insight-poster]')?.src;
    if (!source) { resolve(); return; }
    const preloader = new Image();
    let settled = false;
    const finish = () => {
      if (settled) return;
      settled = true;
      clearTimeout(timeout);
      resolve();
    };
    const timeout = setTimeout(finish, 2500);
    preloader.addEventListener('load', finish, { once: true });
    preloader.addEventListener('error', finish, { once: true });
    preloader.src = source;
  });

  let insightAnimationFrame = 0;
  const insightValues = scope => {
    const offsets = {};
    const percents = {};
    scope?.querySelectorAll('[data-insight-ring]').forEach(ring => {
      const displayedOffset = Number(getComputedStyle(ring).strokeDashoffset);
      offsets[ring.dataset.insightRing] = Number.isFinite(displayedOffset)
        ? displayedOffset
        : Number(ring.dataset.offset);
    });
    scope?.querySelectorAll('[data-insight-percent]').forEach(value => {
      const displayedPercent = Number(value.dataset.displayedPercent);
      percents[value.dataset.insightPercent] = Number.isFinite(displayedPercent)
        ? displayedPercent
        : Number(value.dataset.percent);
    });
    return { offsets, percents };
  };
  const formatInsightPercent = value => `${new Intl.NumberFormat(root.lang || 'en', {
    maximumFractionDigits: 1,
  }).format(value)}%`;
  const animateInsightContent = (scope, previous = { offsets: {}, percents: {} }) => {
    bindInsightPosters(scope);
    cancelAnimationFrame(insightAnimationFrame);
    const rings = [...scope.querySelectorAll('[data-insight-ring]')];
    rings.forEach((ring, index) => {
      const end = Number(ring.dataset.offset);
      const start = Number.isFinite(previous.offsets[ring.dataset.insightRing])
        ? previous.offsets[ring.dataset.insightRing]
        : 100;
      ring.style.strokeDashoffset = String(end);
      if (!reducedMotion && ring.animate && start !== end) {
        ring.animate(
          [{ strokeDashoffset: String(start) }, { strokeDashoffset: String(end) }],
          { duration: 1500, delay: index * 180, easing: 'cubic-bezier(0.22, 1, 0.36, 1)' },
        );
      }
    });
    const counters = [...scope.querySelectorAll('[data-insight-percent]')];
    if (reducedMotion) return;
    const startedAt = performance.now();
    const duration = 1500;
    const tick = now => {
      const progress = Math.min(1, (now - startedAt) / duration);
      const eased = 1 - Math.pow(1 - progress, 4);
      counters.forEach((counter, index) => {
        const end = Number(counter.dataset.percent);
        const previousValue = previous.percents[counter.dataset.insightPercent];
        const start = Number.isFinite(previousValue) ? previousValue : 0;
        const delayed = Math.max(0, Math.min(1, (progress * duration - index * 70) / (duration - index * 70)));
        const delayedEased = 1 - Math.pow(1 - delayed, 4);
        const displayed = start + ((end - start) * delayedEased);
        counter.dataset.displayedPercent = String(displayed);
        counter.textContent = formatInsightPercent(displayed);
      });
      if (progress < 1) insightAnimationFrame = requestAnimationFrame(tick);
      else counters.forEach(counter => {
        counter.dataset.displayedPercent = counter.dataset.percent;
        counter.textContent = formatInsightPercent(Number(counter.dataset.percent));
      });
    };
    insightAnimationFrame = requestAnimationFrame(tick);
  };

  const insightForm = document.querySelector('[data-insight-form]');
  const insightSelect = insightForm?.querySelector('[data-insight-select]');
  const insightRegion = document.querySelector('[data-insight-content]');
  const insightCard = insightForm?.closest('.dashboard-insights');
  const insightStatus = insightCard?.querySelector('[data-insight-status]');
  const insightError = insightForm?.querySelector('[data-insight-error]');
  let insightRequest = null;
  let insightRequestId = 0;

  const setInsightBusy = busy => {
    insightCard?.setAttribute('aria-busy', String(busy));
    insightCard?.classList.toggle('is-updating', busy);
  };
  const loadSelectedInsight = async () => {
    if (!insightForm || !insightSelect || !insightRegion || !window.fetch) {
      insightForm?.requestSubmit();
      return;
    }
    insightRequest?.abort();
    insightRequest = new AbortController();
    const requestId = ++insightRequestId;
    const previous = insightValues(insightRegion);
    const endpoint = new URL(insightForm.dataset.insightEndpoint, window.location.href);
    endpoint.searchParams.set('insight', insightSelect.value);
    setInsightBusy(true);
    insightError.hidden = true;
    insightStatus.textContent = 'Updating announcement insights…';
    try {
      const response = await fetch(endpoint, {
        headers: { 'X-Requested-With': 'XMLHttpRequest', Accept: 'application/json' },
        credentials: 'same-origin',
        signal: insightRequest.signal,
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.error || 'Insights could not be updated.');
      if (requestId !== insightRequestId) return;
      const fragment = document.createRange().createContextualFragment(payload.html);
      await preloadInsightPoster(fragment);
      if (requestId !== insightRequestId) return;
      insightRegion.replaceChildren(fragment);
      insightSelect.title = payload.selected_label;
      const pageUrl = new URL(window.location.href);
      if (insightSelect.value) pageUrl.searchParams.set('insight', insightSelect.value);
      else pageUrl.searchParams.delete('insight');
      history.replaceState(history.state, '', pageUrl);
      animateInsightContent(insightRegion, previous);
      insightStatus.textContent = `Insights updated for ${payload.selected_label}.`;
    } catch (error) {
      if (error.name === 'AbortError') return;
      insightError.hidden = false;
      insightStatus.textContent = error.message || 'Insights could not be updated.';
    } finally {
      if (requestId === insightRequestId) setInsightBusy(false);
    }
  };
  insightSelect?.addEventListener('change', loadSelectedInsight);

  const beginInitialInsightAnimation = () => {
    if (!insightRegion) return;
    animateInsightContent(insightRegion);
  };
  if (insightCard && 'IntersectionObserver' in window && !reducedMotion) {
    const observer = new IntersectionObserver(entries => {
      if (!entries.some(entry => entry.isIntersecting)) return;
      observer.disconnect();
      beginInitialInsightAnimation();
    }, { rootMargin: '80px 0px' });
    observer.observe(insightCard);
  } else beginInitialInsightAnimation();
  window.addEventListener('pageshow', event => {
    insightRequest?.abort();
    setInsightBusy(false);
    if (event.persisted) animateInsightContent(insightRegion || document);
    else bindInsightPosters(insightRegion || document);
  });

  document.querySelectorAll('[data-auto-submit]').forEach(control => {
    if (control.matches('[data-insight-select]')) return;
    control.addEventListener('change', () => control.form?.requestSubmit());
  });
  document.querySelectorAll('[data-debounced-search]').forEach(form => {
    const input = form.querySelector('input[type="search"]');
    const clear = form.querySelector('[data-search-clear]');
    if (!input) return;
    let timer = 0;
    const syncClear = () => {
      if (clear) clear.hidden = input.value.length === 0;
    };
    input.addEventListener('input', () => {
      syncClear();
      window.clearTimeout(timer);
      timer = window.setTimeout(() => form.requestSubmit(), 400);
    });
    form.addEventListener('submit', () => window.clearTimeout(timer));
    clear?.addEventListener('click', () => {
      window.clearTimeout(timer);
      input.value = '';
      syncClear();
      form.requestSubmit();
    });
    syncClear();
  });
  document.querySelectorAll('[data-read-poster]').forEach(image => {
    const frame = image.closest('[data-read-poster-frame]');
    const fail = () => frame?.classList.add('is-failed');
    image.addEventListener('error', fail, { once: true });
    if (image.complete && !image.naturalWidth) fail();
  });
  const closeActionMenus = () => document.querySelectorAll('.row-actions[open]').forEach(details => {
    details.open = false;
  });
  document.querySelectorAll('.row-actions').forEach(details => {
    details.addEventListener('toggle', () => {
      if (!details.open) return;
      document.querySelectorAll('.row-actions[open]').forEach(other => {
        if (other !== details) other.open = false;
      });
      const summary = details.querySelector('summary');
      const menu = details.querySelector('.row-actions-menu');
      const rect = summary.getBoundingClientRect();
      const margin = 12;
      const width = menu.offsetWidth;
      let top = rect.bottom + 4;
      let left = Math.min(window.innerWidth - width - margin, rect.right - width);
      left = Math.max(margin, left);
      if (top + menu.offsetHeight > window.innerHeight - margin) {
        top = Math.max(margin, rect.top - menu.offsetHeight - 4);
      }
      menu.style.left = `${left}px`;
      menu.style.top = `${top}px`;
    });
  });
  window.addEventListener('resize', closeActionMenus);
  document.addEventListener('scroll', closeActionMenus, { capture: true, passive: true });
  const removeDialog = document.getElementById('remove-announcement-dialog');
  const removeForm = document.getElementById('remove-announcement-form');
  const removeSubmit = document.getElementById('remove-dialog-submit');
  const bulkRegion = document.querySelector('[data-bulk-removal]');
  const bulkToolbar = bulkRegion?.querySelector('.bulk-removal-toolbar');
  const bulkHeading = bulkRegion?.querySelector('[data-bulk-heading]');
  const bulkCounter = bulkRegion?.querySelector('[data-selected-counter]');
  const bulkButtonCount = bulkRegion?.querySelector('[data-bulk-button-count]');
  const bulkConfirm = bulkRegion?.querySelector('[data-bulk-confirm]');
  const selectAll = bulkRegion?.querySelector('[data-select-all]');
  const rowCheckboxes = [...(bulkRegion?.querySelectorAll('[data-announcement-select]') || [])];
  let removalTrigger = null;

  const selectedAnnouncements = () => rowCheckboxes.filter(box => box.checked).map(box => ({
    id: box.value,
    version: box.dataset.version,
    title: box.dataset.title,
  }));

  const syncBulkSelection = () => {
    const selected = selectedAnnouncements();
    const count = selected.length;
    rowCheckboxes.forEach(box => {
      box.closest('[data-announcement-row]')?.classList.toggle('is-selected', box.checked);
    });
    if (selectAll) {
      selectAll.checked = rowCheckboxes.length > 0 && count === rowCheckboxes.length;
      selectAll.indeterminate = count > 0 && count < rowCheckboxes.length;
    }
    if (bulkCounter) bulkCounter.textContent = `${count} selected`;
    if (bulkButtonCount) bulkButtonCount.textContent = `(${count})`;
    if (bulkConfirm) bulkConfirm.disabled = count === 0;
  };

  const exitBulkMode = ({ restoreFocus = true } = {}) => {
    if (!bulkRegion) return;
    bulkRegion.classList.remove('is-removal-mode');
    bulkToolbar?.setAttribute('aria-hidden', 'true');
    rowCheckboxes.forEach(box => { box.checked = false; });
    if (selectAll) {
      selectAll.checked = false;
      selectAll.indeterminate = false;
    }
    syncBulkSelection();
    if (restoreFocus && removalTrigger?.isConnected) removalTrigger.focus();
  };

  const enterBulkMode = button => {
    if (!bulkRegion) return;
    removalTrigger = button;
    closeActionMenus();
    rowCheckboxes.forEach(box => { box.checked = box.value === button.dataset.id; });
    bulkRegion.classList.add('is-removal-mode');
    bulkToolbar?.setAttribute('aria-hidden', 'false');
    syncBulkSelection();
    bulkHeading?.focus();
  };

  const openRemoveDialog = (items, action, bulk = false) => {
    if (!removeDialog || !removeForm || !items.length) return;
    removeForm.action = action;
    removeForm.querySelectorAll('[data-generated-removal-field]').forEach(field => field.remove());
    document.getElementById('remove-announcement-version').value = bulk ? '' : items[0].version;
    document.getElementById('remove-dialog-title').textContent = items.length === 1
      ? 'Remove announcement?'
      : `Remove ${items.length} announcements?`;
    document.getElementById('remove-dialog-count').textContent = items.length === 1
      ? 'The following announcement will be removed:'
      : `${items.length} announcements are selected for removal:`;
    const list = document.getElementById('remove-dialog-list');
    list.replaceChildren(...items.map(item => {
      const entry = document.createElement('li');
      entry.textContent = item.title;
      return entry;
    }));
    document.getElementById('remove-dialog-message').textContent = items.length === 1
      ? 'This post will no longer appear in the OSCA or senior portals. Its associated records and audit history will be preserved.'
      : 'These posts will no longer appear in the OSCA or senior portals. Their associated records and audit history will be preserved.';
    if (bulk) {
      items.forEach(item => {
        [['announcement_id', item.id], ['announcement_version', item.version]].forEach(([name, value]) => {
          const field = document.createElement('input');
          field.type = 'hidden';
          field.name = name;
          field.value = value;
          field.dataset.generatedRemovalField = '';
          removeForm.append(field);
        });
      });
    }
    if (removeSubmit) {
      removeSubmit.disabled = false;
      removeSubmit.removeAttribute('aria-busy');
      removeSubmit.textContent = items.length === 1 ? 'Remove Post' : 'Remove Posts';
    }
    removeDialog.showModal();
  };

  document.querySelectorAll('[data-remove-announcement]').forEach(button => {
    button.addEventListener('click', () => {
      if (bulkRegion?.contains(button)) {
        enterBulkMode(button);
        return;
      }
      removalTrigger = button;
      button.closest('details')?.removeAttribute('open');
      openRemoveDialog([{
        id: button.dataset.id || '',
        version: button.dataset.version,
        title: button.dataset.title,
      }], button.dataset.url);
    });
  });
  rowCheckboxes.forEach(box => box.addEventListener('change', syncBulkSelection));
  selectAll?.addEventListener('change', () => {
    rowCheckboxes.forEach(box => { box.checked = selectAll.checked; });
    syncBulkSelection();
  });
  bulkRegion?.querySelector('[data-bulk-cancel]')?.addEventListener('click', () => exitBulkMode());
  bulkConfirm?.addEventListener('click', event => {
    removalTrigger = event.currentTarget;
    openRemoveDialog(selectedAnnouncements(), bulkRegion.dataset.bulkUrl, true);
  });
  removeForm?.addEventListener('submit', () => {
    if (!removeSubmit || removeSubmit.disabled) return;
    removeSubmit.disabled = true;
    removeSubmit.setAttribute('aria-busy', 'true');
    removeSubmit.textContent = 'Removing…';
  });
  removeDialog?.addEventListener('click', event => {
    if (event.target === removeDialog) removeDialog.close();
  });
  document.querySelectorAll('.progress-ring').forEach(ring => {
    const end = String(100 - Math.max(0, Math.min(100, Number(ring.dataset.percent))));
    ring.style.strokeDashoffset = end;
    if (!reducedMotion && ring.animate) ring.animate([{strokeDashoffset: '100'}, {strokeDashoffset: end}], {duration: 950, easing: 'ease-out'});
  });
})();
