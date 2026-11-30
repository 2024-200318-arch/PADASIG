(() => {
  const secret = document.querySelector('[data-one-time-secret]');
  if (secret) {
    window.addEventListener('pagehide', () => {
      secret.value = '';
      secret.removeAttribute('value');
    });
  }

  document.querySelectorAll('[data-message-dismiss]').forEach(button => {
    button.addEventListener('click', () => button.closest('[data-message-banner]')?.remove());
  });

  const form = document.querySelector('[data-account-form]');
  if (!form) return;

  const wizard = form.hasAttribute('data-registration');
  const serverDirty = form.dataset.dirty === 'true';
  const initialSnapshot = new URLSearchParams(new FormData(form)).toString();
  let leaving = false;
  let current = 1;
  let reached = 1;
  let pending;
  const steps = [...form.querySelectorAll('[data-registration-step]')];
  const leaveDialog = document.querySelector('#account-leave');
  const submitButton = document.querySelector('#account-submit');

  const isDirty = () => serverDirty || new URLSearchParams(new FormData(form)).toString() !== initialSnapshot;

  function validStep(number) {
    for (const field of steps[number - 1].querySelectorAll('input,select,textarea')) {
      if (!field.checkValidity()) {
        field.reportValidity();
        return false;
      }
    }
    return true;
  }

  function show(number) {
    current = number;
    reached = Math.max(reached, number);
    steps.forEach((section, index) => {
      section.hidden = index + 1 !== number;
    });
    document.querySelectorAll('[data-registration-indicator]').forEach(item => {
      const itemNumber = Number(item.dataset.registrationIndicator);
      item.classList.toggle('active', itemNumber === number);
      item.classList.toggle('complete', itemNumber < number);
      const button = item.querySelector('button');
      button.disabled = itemNumber > reached;
      button.setAttribute('aria-current', itemNumber === number ? 'step' : 'false');
      item.querySelector('.step-state').textContent = itemNumber === number ? 'In progress' : itemNumber < number ? 'Completed' : 'Pending';
    });
    document.querySelector('#registration-back').disabled = number === 1;
    document.querySelector('#registration-next').hidden = number === 5;
    submitButton.hidden = number !== 5;
    if (number === 5) {
      const summary = document.querySelector('#registration-summary');
      summary.replaceChildren();
      for (const field of form.querySelectorAll('input:not([type=hidden]):not([type=checkbox]),textarea,select')) {
        const item = document.createElement('div');
        const term = document.createElement('dt');
        const description = document.createElement('dd');
        term.textContent = form.querySelector(`label[for="${field.id}"]`)?.firstElementChild?.textContent || field.name;
        description.textContent = field.value || 'Not provided';
        item.append(term, description);
        summary.append(item);
      }
    }
    steps[number - 1].querySelector('h2')?.focus();
  }

  if (wizard) {
    document.querySelector('#registration-next').addEventListener('click', () => {
      if (validStep(current)) show(current + 1);
    });
    document.querySelector('#registration-back').addEventListener('click', () => show(current - 1));
    document.querySelectorAll('[data-registration-target]').forEach(button => {
      button.addEventListener('click', () => {
        const number = Number(button.dataset.registrationTarget);
        if (number <= current || validStep(current)) show(number);
      });
    });
    form.noValidate = true;
    show(1);
    const error = form.querySelector('[aria-invalid="true"]');
    if (error) {
      const section = error.closest('[data-registration-step]');
      if (section) show(Number(section.dataset.registrationStep));
    }
  }

  const errorSummary = document.querySelector('[data-error-summary]');
  if (errorSummary) {
    const firstInvalid = form.querySelector('[aria-invalid="true"]');
    errorSummary.focus({ preventScroll: true });
    (firstInvalid?.closest('.senior-form-field') || errorSummary).scrollIntoView({ block: 'center' });
    errorSummary.querySelectorAll('a[href^="#"]').forEach(link => {
      link.addEventListener('click', event => {
        const target = document.querySelector(link.getAttribute('href'));
        if (!target) return;
        event.preventDefault();
        target.focus();
        target.scrollIntoView({ block: 'center' });
      });
    });
  }

  form.addEventListener('submit', event => {
    if (wizard) {
      for (let number = 1; number <= steps.length; number += 1) {
        const invalid = [...steps[number - 1].querySelectorAll('input,textarea,select')].some(field => !field.checkValidity());
        if (invalid) {
          event.preventDefault();
          show(number);
          validStep(number);
          return;
        }
      }
    }
    if (!form.checkValidity()) return;
    leaving = true;
    if (submitButton) {
      const language = (() => {
        try { return localStorage.getItem('padasig-osca-language'); } catch (_) { return 'en'; }
      })();
      submitButton.disabled = true;
      submitButton.setAttribute('aria-busy', 'true');
      const label = submitButton.querySelector('[data-submit-label]');
      if (label) label.textContent = language === 'fil' ? 'Sine-save...' : (form.dataset.savingLabel || 'Saving...');
    }
  });

  window.addEventListener('beforeunload', event => {
    if (isDirty() && !leaving) {
      event.preventDefault();
      event.returnValue = '';
    }
  });

  document.addEventListener('click', event => {
    const link = event.target.closest('a[href]');
    if (!link || !isDirty() || leaving || link.target === '_blank' || event.ctrlKey || event.metaKey) return;
    event.preventDefault();
    pending = () => location.assign(link.href);
    leaveDialog?.showModal();
  });

  document.addEventListener('submit', event => {
    if (event.target === form || !isDirty() || leaving) return;
    event.preventDefault();
    const target = event.target;
    const submitter = event.submitter;
    pending = () => target.requestSubmit(submitter);
    leaveDialog?.showModal();
  });

  document.querySelector('#account-stay')?.addEventListener('click', () => leaveDialog.close());
  document.querySelector('#account-discard')?.addEventListener('click', () => {
    leaving = true;
    leaveDialog.close();
    pending?.();
  });
})();

(() => {
  const dialog = document.querySelector('#account-delete-dialog');
  if (!dialog) return;
  const form = dialog.querySelector('[data-account-delete-form]');
  const input = dialog.querySelector('[data-account-delete-input]');
  const submit = dialog.querySelector('[data-account-delete-submit]');
  const error = dialog.querySelector('[data-account-delete-error]');
  const title = dialog.querySelector('#account-delete-title');
  const warning = dialog.querySelector('#account-delete-warning');
  const name = dialog.querySelector('[data-account-delete-name]');
  const identity = dialog.querySelector('[data-account-delete-identity]');
  const label = dialog.querySelector('[data-account-delete-label]');
  const submitLabel = dialog.querySelector('[data-account-delete-submit-label]');
  let expected = '';
  let trigger = null;
  const language = () => { try { return localStorage.getItem('padasig-osca-language') === 'fil' ? 'fil' : 'en'; } catch (_) { return 'en'; } };
  const copy = {
    en: {
      seniorTitle: 'Delete senior account?', staffTitle: 'Delete administrator account?',
      seniorWarning: 'This action will permanently delete this senior account. The account will no longer be accessible. This action cannot be undone.',
      staffWarning: 'This action will permanently delete this administrator account and revoke its access to the system. This action cannot be undone.',
      seniorIdentity: value => `Senior ID: ${value}`, staffIdentity: fullName => fullName ? `Full name: ${fullName}` : 'Administrator account',
      prompt: value => `Enter ${value} to confirm deletion.`, mismatch: 'Enter the exact account identifier shown above.', deleting: 'Deleting...'
    },
    fil: {
      seniorTitle: 'I-delete ang account ng senior?', staffTitle: 'I-delete ang account ng administrator?',
      seniorWarning: 'Permanenteng ide-delete ang account ng senior na ito at hindi na ito maa-access. Hindi na ito maibabalik.',
      staffWarning: 'Permanenteng ide-delete ang account ng administrator na ito at aalisin ang access nito sa system. Hindi na ito maibabalik.',
      seniorIdentity: value => `Senior ID: ${value}`, staffIdentity: fullName => fullName ? `Buong pangalan: ${fullName}` : 'Account ng administrator',
      prompt: value => `Ilagay ang ${value} upang kumpirmahin ang pag-delete.`, mismatch: 'Ilagay ang eksaktong account identifier na nasa itaas.', deleting: 'Dine-delete...'
    }
  };
  const updateState = () => {
    const matches = input.value === expected;
    submit.disabled = !matches;
    error.textContent = input.value && !matches ? copy[language()].mismatch : '';
    input.setAttribute('aria-invalid', input.value && !matches ? 'true' : 'false');
  };
  const close = () => dialog.close();
  dialog.querySelector('[data-account-delete-close]').addEventListener('click', close);
  dialog.querySelector('[data-account-delete-cancel]').addEventListener('click', close);
  dialog.addEventListener('cancel', event => { event.preventDefault(); close(); });
  dialog.addEventListener('close', () => {
    form.reset(); submit.disabled = true; submit.removeAttribute('aria-busy');
    submitLabel.textContent = 'Delete permanently'; error.textContent = ''; trigger?.focus();
  });
  input.addEventListener('input', updateState);
  document.querySelectorAll('[data-account-delete-trigger]').forEach(button => {
    button.addEventListener('click', () => {
      trigger = button; expected = button.dataset.deleteConfirmation || '';
      const kind = button.dataset.deleteKind; const strings = copy[language()];
      const fullName = (button.dataset.deleteFullName || '').trim();
      form.action = button.dataset.deleteUrl;
      title.textContent = kind === 'senior' ? strings.seniorTitle : strings.staffTitle;
      warning.textContent = kind === 'senior' ? strings.seniorWarning : strings.staffWarning;
      name.textContent = button.dataset.deleteName || '';
      identity.textContent = kind === 'senior' ? strings.seniorIdentity(expected) : strings.staffIdentity(fullName);
      label.textContent = strings.prompt(expected);
      input.placeholder = kind === 'senior' ? 'Enter Senior ID' : 'Enter username';
      dialog.showModal(); input.focus();
    });
  });
  form.addEventListener('submit', event => {
    if (input.value !== expected) { event.preventDefault(); updateState(); input.focus(); return; }
    submit.disabled = true; submit.setAttribute('aria-busy', 'true'); submitLabel.textContent = copy[language()].deleting;
  });
})();
