(() => {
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
  document.addEventListener('scroll', closeActionMenus, true);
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
  const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
  document.querySelectorAll('.progress-ring').forEach(ring => {
    const end = String(100 - Math.max(0, Math.min(100, Number(ring.dataset.percent))));
    ring.style.strokeDashoffset = end;
    if (!reduced && ring.animate) ring.animate([{strokeDashoffset: '100'}, {strokeDashoffset: end}], {duration: 950, easing: 'ease-out'});
  });
})();
