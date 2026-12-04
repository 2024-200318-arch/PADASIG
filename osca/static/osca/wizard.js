(() => {
  'use strict';
  const form = document.querySelector('#wizard-form');
  if (!form) return;
  const state = JSON.parse(document.querySelector('#wizard-initial').textContent);
  const $ = (s, root = document) => root.querySelector(s);
  let step = 1, reached = 1, generation = 0, dirty = false, saving = null, bypass = false, leaveAction = null, reviewToken = '', smsPage = 1, smsSearchTimer = null;
  let stepStates = state.step_states || {};
  const status = $('#save-status'), errors = $('#wizard-errors'), dialog = $('#leave-dialog');
  const benefitBox = $('[data-benefit-combobox]'), benefitSelect = form.elements.benefit;
  const benefitSearch = $('#id_benefit_search'), benefitNewName = $('#id_benefit_new_name');
  function changed(event) {
    if (event && event.target.closest('#publish-controls')) return;
    generation++; dirty = true; reviewToken = ''; status.textContent = 'Unsaved changes';
    if ($('#publish-controls')) $('#publish-controls').hidden = true;
  }
  function normalizeBenefitName(value) { return value.replace(/\s+/g, ' ').trim(); }
  function initializeBenefitCombobox() {
    if (!benefitBox || !benefitSelect || !benefitSearch) return null;
    const list = $('.benefit-combobox-options', benefitBox), source = $('.benefit-select-source', benefitBox);
    const toggle = $('.benefit-combobox-toggle', benefitBox), canAdd = benefitBox.dataset.canAdd === 'true';
    let items = [], active = -1;
    const sourceOptions = () => [...benefitSelect.options].map(option => ({
      kind: 'existing', value: option.value, label: option.textContent.trim(),
      selected: option.selected,
    }));
    const syncInput = () => {
      const selected = benefitSelect.selectedOptions[0];
      benefitSearch.value = selected ? selected.textContent.trim() : 'General announcement (no program)';
    };
    const close = () => {
      benefitBox.classList.remove('is-open'); list.hidden = true; active = -1;
      benefitSearch.setAttribute('aria-expanded', 'false'); benefitSearch.removeAttribute('aria-activedescendant');
    };
    const choose = item => {
      if (item.kind === 'add') {
        benefitSelect.value = ''; benefitNewName.value = item.label;
        benefitSearch.value = item.label;
      } else {
        benefitSelect.value = item.value; benefitNewName.value = '';
        benefitSearch.value = item.label;
      }
      close(); benefitSelect.dispatchEvent(new Event('change', {bubbles:true})); benefitSearch.focus();
    };
    const setActive = index => {
      active = Math.max(0, Math.min(index, items.length - 1));
      list.querySelectorAll('[role=option]').forEach((option, i) => option.classList.toggle('is-active', i === active));
      const option = list.querySelectorAll('[role=option]')[active];
      if (option) { benefitSearch.setAttribute('aria-activedescendant', option.id); option.scrollIntoView({block:'nearest'}); }
    };
    const render = (showAll = false) => {
      const query = showAll ? '' : normalizeBenefitName(benefitSearch.value), folded = query.toLocaleLowerCase();
      const options = sourceOptions();
      const exact = options.some(option => option.label.toLocaleLowerCase() === folded);
      items = options.filter(option => !folded || option.label.toLocaleLowerCase().includes(folded));
      if (canAdd && query && !exact) items.push({kind:'add', value:'', label:query});
      list.replaceChildren(); active = -1;
      if (!items.length) {
        const empty = document.createElement('p'); empty.className = 'benefit-combobox-empty'; empty.textContent = 'No matching benefit programs.'; list.append(empty);
      }
      items.forEach((item, index) => {
        const option = document.createElement('button'); option.type = 'button'; option.id = `benefit-option-${index}`;
        option.className = `benefit-combobox-option${item.kind === 'add' ? ' is-add' : ''}`; option.setAttribute('role', 'option');
        option.setAttribute('aria-selected', String(item.kind === 'existing' && item.value === benefitSelect.value));
        option.textContent = item.kind === 'add' ? `Add “${item.label}” as a new benefit program` : item.label;
        option.addEventListener('mousedown', event => event.preventDefault()); option.addEventListener('click', () => choose(item));
        list.append(option);
      });
      benefitBox.classList.add('is-open'); list.hidden = false; benefitSearch.setAttribute('aria-expanded', 'true');
    };
    benefitSearch.addEventListener('focus', () => { benefitSearch.select(); render(true); });
    benefitSearch.addEventListener('input', () => { benefitNewName.value = ''; render(); clearFieldError(benefitSearch); });
    benefitSearch.addEventListener('keydown', event => {
      if (event.key === 'Escape') { close(); return; }
      if (!['ArrowDown','ArrowUp','Home','End','Enter'].includes(event.key)) return;
      event.preventDefault();
      if (list.hidden) render();
      if (event.key === 'ArrowDown') setActive(active + 1);
      else if (event.key === 'ArrowUp') setActive(active < 0 ? items.length - 1 : active - 1);
      else if (event.key === 'Home') setActive(0);
      else if (event.key === 'End') setActive(items.length - 1);
      else if (event.key === 'Enter' && active >= 0) choose(items[active]);
    });
    toggle.addEventListener('click', () => { if (list.hidden) { benefitSearch.focus(); render(true); } else close(); });
    document.addEventListener('click', event => { if (!benefitBox.contains(event.target)) close(); });
    source.classList.add('is-enhanced'); syncInput();
    return {
      sync(result) {
        benefitNewName.value = '';
        if (result) {
          let option = [...benefitSelect.options].find(item => item.value === String(result.id));
          if (!option) { option = new Option(result.name, result.id); benefitSelect.add(option); }
          option.textContent = result.name; benefitSelect.value = String(result.id);
        } else benefitSelect.value = '';
        syncInput(); close();
      },
    };
  }
  const benefitCombobox = initializeBenefitCombobox();
  const gsmBasic = new Set('@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !"#¤%&\'()*+,-./0123456789:;<=>?¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà');
  const gsmExtended = new Set('^{}\\[~]|€');
  function messageMetrics(message) {
    const characters = [...message];
    const gsm = characters.every(character => gsmBasic.has(character) || gsmExtended.has(character));
    const units = gsm ? characters.reduce((count, character) => count + (gsmExtended.has(character) ? 2 : 1), 0) : characters.length;
    const single = gsm ? 160 : 70, multipart = gsm ? 153 : 67;
    return {characters: characters.length, segments: units === 0 ? 0 : units <= single ? 1 : Math.ceil(units / multipart), encoding: gsm ? 'GSM-7' : 'Unicode'};
  }
  function updateSMSMetrics() {
    const metrics = messageMetrics($('#id_sms_message').value);
    $('#sms-character-count').textContent = metrics.characters;
    $('#sms-segment-count').textContent = metrics.segments;
    $('#sms-encoding').textContent = metrics.encoding;
    const valid = Number($('#sms-valid').textContent) || 0;
    $('#sms-total-segments').textContent = String(valid * metrics.segments);
    return metrics;
  }
  function applySMS(payload, updateMessage = false) {
    if (!payload) return;
    state.sms = payload;
    if (updateMessage) {
      $('#id_sms_enabled').checked = Boolean(payload.enabled);
      $('#id_sms_message').value = payload.message || '';
    }
    const summary = payload.summary || {};
    $('#sms-total').textContent = summary.total || 0;
    $('#sms-valid').textContent = summary.valid || 0;
    $('#sms-invalid').textContent = summary.invalid || 0;
    const live = payload.mode === 'live';
    $('#sms-mode-badge').textContent = payload.mode_label || (live ? 'Live Mode' : 'Simulation Mode');
    $('#sms-mode-notice').innerHTML = live
      ? '<strong>Live mode is available.</strong> Messages are queued only after publication and a separate SMS confirmation.'
      : '<strong>No messages will be sent.</strong> Simulation records are kept separate from live delivery analytics.';
    $('#sms-provider').textContent = live ? `${payload.provider || 'TextBee'} · live` : `${payload.provider || 'TextBee'} · disabled`;
    $('#sms-dispatch-schedule').textContent = live ? 'After publication confirmation' : 'Simulation record on publication';
    $('#sms-preview-mode').textContent = live ? 'Live Mode · Preview only' : 'Simulation Mode · Nothing will be sent';
    if ($('#sms-live-confirm-row')) {
      $('#sms-live-confirm-row').hidden = !(live && payload.enabled);
      if (!(live && payload.enabled)) $('#sms-live-confirm').checked = false;
    }
    updateSMSMetrics();
  }
  function renderRecipients(result) {
    const body = $('#sms-recipient-rows'); body.replaceChildren();
    result.rows.forEach(recipient => {
      const row = document.createElement('tr');
      for (const value of [recipient.senior_id, recipient.full_name, recipient.contact_number]) {
        const cell = document.createElement('td'); cell.textContent = value; row.append(cell);
      }
      const statusCell = document.createElement('td'), statusText = document.createElement('span');
      statusText.className = `sms-recipient-status ${recipient.status}`; statusText.textContent = recipient.status_label;
      statusCell.append(statusText); row.append(statusCell); body.append(row);
    });
    $('#sms-recipient-empty').hidden = result.rows.length !== 0;
    $('#sms-recipient-count').textContent = `${result.total} recipient${result.total === 1 ? '' : 's'}`;
    $('#sms-page-status').textContent = `Page ${result.page} of ${Math.max(1, result.pages)}`;
    $('#sms-page-previous').disabled = result.page <= 1;
    $('#sms-page-next').disabled = result.page >= result.pages;
    smsPage = result.page;
  }
  async function loadRecipients(page = 1) {
    if (!state.sms?.recipients_url) { renderRecipients({rows: [], total: 0, page: 1, pages: 1}); return; }
    const url = new URL(state.sms.recipients_url, location.origin);
    url.searchParams.set('q', $('#sms-recipient-search').value.trim()); url.searchParams.set('page', page);
    try {
      const response = await fetch(url, {headers: {'Accept': 'application/json'}, credentials: 'same-origin'});
      if (!response.ok) throw new Error();
      renderRecipients(await response.json());
    } catch (_) {
      fail({errors: {sms_recipients: ['Unable to load the recipient list. Your saved batch is unchanged.']}});
    }
  }
  function prepareSMS() {
    if (!$('#id_sms_message').value.trim() && state.sms?.default_message) {
      $('#id_sms_message').value = state.sms.default_message; changed(); updateSMSMetrics();
    }
    loadRecipients(1);
  }
  function clearFieldError(field) {
    const wrapper = field?.closest('.wizard-field');
    if (!wrapper) return;
    wrapper.classList.remove('is-invalid', 'shake-invalid');
    field.removeAttribute('aria-invalid');
    const message = $('.field-error[data-error]', wrapper);
    if (message) { message.textContent = ''; message.hidden = true; field.removeAttribute('aria-describedby'); }
  }
  function payoutErrors(strict) {
    const names = ['payout_date', 'payout_start_time', 'payout_end_time', 'venue', 'amount'];
    const values = Object.fromEntries(names.map(name => [name, form.elements[name].value.trim()]));
    const result = {}, hasPayout = names.some(name => values[name] !== '');
    if (values.amount !== '' && (!Number.isFinite(Number(values.amount)) || Number(values.amount) < 0)) result.amount = ['Enter a valid non-negative amount.'];
    if (values.payout_start_time && !values.payout_end_time) result.payout_end_time = ['Please enter the payout end time.'];
    else if (values.payout_end_time && !values.payout_start_time) result.payout_start_time = ['Please enter the payout start time.'];
    else if (values.payout_start_time && values.payout_end_time && values.payout_end_time <= values.payout_start_time) result.payout_end_time = ['Payout end time must be later than the start time.'];
    if (strict && hasPayout) {
      const required = {payout_date: 'Please select the payout date.', payout_start_time: 'Please enter the payout start time.', payout_end_time: 'Please enter the payout end time.', venue: 'Please enter the payout venue.'};
      Object.entries(required).forEach(([name, message]) => { if (!values[name] && !result[name]) result[name] = [message]; });
    }
    return result;
  }
  function fail(data, statusMessage = 'Changes not saved', animate = false) {
    errors.replaceChildren(); errors.hidden = false;
    document.querySelectorAll('.wizard-field').forEach(wrapper => clearFieldError($('input,select,textarea', wrapper)));
    let firstInvalid = null;
    Object.entries(data.errors || {__all__: ['Unable to save. Please try again.']}).forEach(([field, messages]) => {
      const p = document.createElement('p'); p.textContent = (field === '__all__' ? '' : field.replaceAll('_', ' ') + ': ') + messages.join(' '); errors.append(p);
      const inline = [...document.querySelectorAll('.field-error[data-error]')]
        .find(message => message.dataset.error === field);
      if (inline) {
        const wrapper = inline.closest('.wizard-field'), control = $('input,select,textarea', wrapper);
        inline.textContent = messages.join(' '); inline.hidden = false; wrapper.classList.add('is-invalid');
        control.setAttribute('aria-invalid', 'true'); control.setAttribute('aria-describedby', inline.id);
        if (animate) { wrapper.classList.remove('shake-invalid'); void wrapper.offsetWidth; wrapper.classList.add('shake-invalid'); }
        firstInvalid ||= control;
      }
    });
    if (data.report_url) { const a = document.createElement('a'); a.href = data.report_url; a.textContent = 'Download validation error report'; a.target = '_blank'; errors.append(a); }
    status.textContent = statusMessage;
    if (firstInvalid) {
      const invalidStep = firstInvalid.closest('[data-step]');
      if (invalidStep && invalidStep.hidden) showStep(Number(invalidStep.dataset.step), false);
      firstInvalid.scrollIntoView({block: 'center', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth'});
      firstInvalid.focus({preventScroll: true});
    }
    else errors.focus();
  }
  function showStep(target, focusHeading = true) {
    step = target; reached = Math.max(reached, step);
    document.querySelectorAll('[data-step]').forEach(el => el.hidden = Number(el.dataset.step) !== step);
    document.querySelectorAll('[data-step-indicator]').forEach(el => {
      const n = Number(el.dataset.stepIndicator), savedState = stepStates[String(n)] || 'pending';
      el.classList.toggle('active', n === step); el.classList.toggle('complete', n !== step && savedState === 'completed'); el.classList.toggle('skipped', n !== step && savedState === 'skipped');
      $('button', el).disabled = n > reached; $('button', el).setAttribute('aria-current', n === step ? 'step' : 'false');
      $('.step-state', el).textContent = n === step ? 'In progress' : savedState === 'completed' ? 'Completed' : savedState === 'skipped' ? 'Optional' : 'Pending';
    });
    $('#wizard-back').disabled = step === 1; $('#wizard-next').hidden = step === 6;
    $('#wizard-next').textContent = step === 5 ? 'Next: Validation' : 'Next';
    $('#wizard-skip').hidden = ![2,3,4].includes(step) || Boolean(form.elements.benefit.value);
    if (focusHeading) $(`[data-step="${step}"] h2`).focus();
    if (step === 5) prepareSMS();
  }
  function request(url, data) {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest(); xhr.open('POST', url); xhr.setRequestHeader('Accept', 'application/json');
      xhr.upload.onprogress = e => { const p = $('#upload-progress'); p.hidden = !e.lengthComputable; if (e.lengthComputable) p.value = e.loaded / e.total * 100; };
      xhr.onload = () => { $('#upload-progress').hidden = true; try { const result = JSON.parse(xhr.responseText); xhr.status >= 200 && xhr.status < 300 ? resolve(result) : reject(result); } catch (_) { reject({errors: {__all__: ['Your session may have expired. Keep this page open and sign in again in another tab.']}}); } };
      xhr.onerror = () => { $('#upload-progress').hidden = true; reject({errors: {__all__: ['Connection failed. Your unsaved changes remain on this page.']}}); };
      xhr.send(data);
    });
  }
  function imagePreview(box, url) { const img = $('.upload-preview', box); if (img.dataset.blob) URL.revokeObjectURL(img.dataset.blob); delete img.dataset.blob; img.hidden = !url; if (url) img.src = url; else img.removeAttribute('src'); }
  function storedFile(box, file) {
    box.savedFile = file || null;
    if ($('input[type=file]', box).files.length || box.dataset.removed === 'true') return;
    $('.upload-state', box).textContent = file ? `Saved: ${file.name || 'Reference image'}` : 'No file selected';
    $('.remove-upload', box).hidden = !file;
    const isImage = box.closest('.requirement-row') || box.dataset.upload === 'photo';
    imagePreview(box, file && isImage ? file.url : '');
  }
  function wireUpload(box) {
    const input = $('input[type=file]', box), zone = $('.drop-zone', box);
    input.addEventListener('change', () => {
      const file = input.files[0]; box.dataset.removed = 'false';
      const clear = $('input[type=hidden]', box); if (clear) clear.value = '';
      const valid = !file || (file.size <= Number(input.dataset.limit) && input.accept.split(',').some(ext => file.name.toLowerCase().endsWith(ext)));
      input.setCustomValidity(valid ? '' : 'Choose a supported file within the stated size limit.');
      $('.field-error', box).textContent = input.validationMessage;
      $('.upload-state', box).textContent = file ? `Selected: ${file.name}` : 'No file selected';
      $('.remove-upload', box).hidden = !file && !box.savedFile;
      imagePreview(box, '');
      if (valid && file && /\.(png|jpe?g|webp)$/i.test(file.name)) { const url = URL.createObjectURL(file); imagePreview(box, url); $('.upload-preview', box).dataset.blob = url; }
      if (!file) storedFile(box, box.savedFile);
    });
    for (const event of ['dragenter', 'dragover']) zone.addEventListener(event, e => { e.preventDefault(); zone.classList.add('dragging'); });
    for (const event of ['dragleave', 'drop']) zone.addEventListener(event, e => { e.preventDefault(); zone.classList.remove('dragging'); });
    zone.addEventListener('drop', e => { if (e.dataTransfer.files.length !== 1) return; input.files = e.dataTransfer.files; input.dispatchEvent(new Event('change', {bubbles: true})); });
    $('.remove-upload', box).addEventListener('click', () => { input.value = ''; input.setCustomValidity(''); box.dataset.removed = 'true'; const clear = $('input[type=hidden]', box); if (clear) clear.value = 'on'; imagePreview(box, ''); $('.upload-state', box).textContent = 'File removed; save to apply'; $('.field-error', box).textContent = ''; $('.remove-upload', box).hidden = true; changed(); });
  }
  function addRow(data) {
    const row = $('#requirement-template').content.firstElementChild.cloneNode(true);
    row.dataset.key = data.key || crypto.randomUUID().replaceAll('-', ''); row.dataset.audience = data.audience; row.referenceId = data.reference_id || null;
    $('.requirement-text', row).value = data.text || '';
    const input = $('input[type=file]', row); input.name = 'reference_' + row.dataset.key; input.id = input.name;
    $('.upload > label', row).htmlFor = input.id;
    wireUpload($('.upload', row)); storedFile($('.upload', row), data.url ? {url: data.url} : null);
    row.addEventListener('click', e => {
      const remove = e.target.closest('[data-remove-row]'), move = e.target.closest('[data-move]');
      if (remove) { imagePreview($('.upload', row), ''); row.remove(); changed(); }
      if (move) { const other = Number(move.dataset.move) < 0 ? row.previousElementSibling : row.nextElementSibling; if (other) { Number(move.dataset.move) < 0 ? other.before(row) : other.after(row); changed(); move.focus(); } }
    });
    $(`[data-requirements="${data.audience}"]`).append(row); return row;
  }
  document.querySelectorAll('[data-upload]').forEach(box => { wireUpload(box); storedFile(box, state.files[box.dataset.upload]); });
  state.requirements.forEach(addRow);
  applySMS(state.sms, true);
  $('#id_sms_message').addEventListener('input', updateSMSMetrics);
  $('#sms-default').addEventListener('click', () => { $('#id_sms_message').value = state.sms.default_message || ''; changed(); updateSMSMetrics(); $('#id_sms_message').focus(); });
  $('#sms-recipient-search').addEventListener('input', () => { clearTimeout(smsSearchTimer); smsSearchTimer = setTimeout(() => loadRecipients(1), 250); });
  $('#sms-page-previous').addEventListener('click', () => loadRecipients(Math.max(1, smsPage - 1)));
  $('#sms-page-next').addEventListener('click', () => loadRecipients(smsPage + 1));
  const smsPreviewDialog = $('#sms-preview-dialog');
  $('#sms-preview').addEventListener('click', () => { $('#sms-preview-text').textContent = $('#id_sms_message').value.trim() || 'Your SMS message will appear here.'; smsPreviewDialog.showModal(); });
  $('#sms-preview-close').addEventListener('click', () => smsPreviewDialog.close());
  $('#sms-preview-done').addEventListener('click', () => smsPreviewDialog.close());
  smsPreviewDialog.addEventListener('click', event => { if (event.target === smsPreviewDialog) smsPreviewDialog.close(); });
  document.querySelectorAll('[data-add]').forEach(button => button.addEventListener('click', () => { $('.requirement-text', addRow({audience: button.dataset.add})).focus(); changed(); }));
  form.addEventListener('input', event => { clearFieldError(event.target); if (event.target !== benefitSearch) changed(event); });
  form.addEventListener('change', event => { clearFieldError(event.target); changed(event); });
  form.addEventListener('submit', e => e.preventDefault());
  const rows = () => [...document.querySelectorAll('.requirement-row')].map(row => ({key: row.dataset.key, audience: row.dataset.audience, text: $('.requirement-text', row).value, reference_id: row.referenceId, remove_image: $('.upload', row).dataset.removed === 'true'}));
  async function save(action = 'save', explicit = false) {
    if (saving) { if (!await saving) return false; return save(action, explicit); }
    if ([...form.querySelectorAll('input[type=file]')].some(input => !input.validity.valid)) { fail({errors: {files: ['Fix the highlighted file errors before saving.']}}); return false; }
    const localPayoutErrors = payoutErrors(action === 'validate' || (action === 'next' && step === 2));
    if (Object.keys(localPayoutErrors).length) { fail({errors: localPayoutErrors}, 'Changes not saved', explicit); return false; }
    const snapshot = generation, uploads = [...form.querySelectorAll('input[type=file]')].map(input => [input, input.files[0]]);
    const data = new FormData(form); data.set('requirements', JSON.stringify(rows())); data.set('action', action); data.set('step', String(step)); data.set('version', state.version); data.set('creation_token', state.creation_token);
    status.textContent = 'Saving...'; errors.hidden = true;
    saving = (async () => {
      try {
        const result = await request(state.save_url, data); Object.assign(state, result); stepStates = result.step_states || stepStates; history.replaceState(null, '', result.edit_url);
        if (snapshot === generation) benefitCombobox?.sync(result.benefit);
        uploads.forEach(([input, file]) => { if (file && input.files[0] === file) input.value = ''; });
        result.requirements.forEach(data => { const row = [...document.querySelectorAll('.requirement-row')].find(r => r.dataset.key === data.key); if (row) { row.referenceId = data.reference_id; const box = $('.upload', row); if (snapshot === generation) box.dataset.removed = 'false'; storedFile(box, data.url ? {url: data.url} : null); } });
        document.querySelectorAll('[data-upload]').forEach(box => { if (snapshot === generation) { box.dataset.removed = 'false'; $('input[type=hidden]', box).value = ''; } storedFile(box, result.files[box.dataset.upload]); });
        if (!form.elements.publish_date.value) form.elements.publish_date.value = result.publish_date;
        dirty = snapshot !== generation; status.textContent = dirty ? 'Unsaved changes' : 'All changes saved';
        applySMS(result.sms, !dirty);
        if (step >= 5) loadRecipients(1);
        if (result.beneficiary_count !== null && result.beneficiary_count !== undefined) $('#beneficiary-status').textContent = `${result.beneficiary_count} registered beneficiaries validated. No inclusion records are changed until publication.`;
        if (result.review_html && !dirty) { $('#review-content').innerHTML = result.review_html; reviewToken = result.review_token; if ($('#publish-controls')) { $('#publish-controls').hidden = !result.valid; $('#publish-confirm').checked = false; $('#sms-live-confirm').checked = false; applySMS(result.sms); } }
        return !dirty;
      } catch (error) { fail(error, 'Changes not saved', explicit); return false; }
      finally { saving = null; }
    })();
    return saving;
  }
  let navigating = false;
  async function navigate(target) {
    if (navigating || target < 1 || target > 6) return;
    if (target < step) {
      showStep(target);
      return;
    }
    navigating = true;
    try { const action = target === 6 ? 'validate' : 'next'; if (!await save(action, true)) return; showStep(target); }
    finally { navigating = false; }
  }
  document.querySelectorAll('[data-step-target]').forEach(button => button.addEventListener('click', () => navigate(Number(button.dataset.stepTarget))));
  $('#wizard-next').onclick = () => navigate(step + 1); $('#wizard-skip').onclick = () => navigate(step + 1); $('#wizard-back').onclick = () => navigate(step - 1);
  $('#wizard-save').onclick = () => save(step === 6 ? 'validate' : 'save', true);
  form.elements.benefit.addEventListener('change', () => showStep(step));
  setInterval(() => { if (dirty && !saving && !dialog.open && !navigating && form.elements.title.value.trim()) save(); }, 30000);
  function tryLeave(action) { if (!dirty && !saving) { bypass = true; action(); return; } leaveAction = action; if (!dialog.open) dialog.showModal(); }
  $('#wizard-cancel').onclick = () => tryLeave(() => location.assign(state.exit_url));
  $('#leave-close').onclick = () => dialog.close();
  dialog.addEventListener('cancel', event => { event.preventDefault(); dialog.close(); });
  $('#discard-exit').onclick = async () => { if (saving) await saving; bypass = true; dirty = false; dialog.close(); leaveAction(); };
  $('#save-exit').onclick = async () => { if (await save('save', true)) { bypass = true; dialog.close(); leaveAction(); } };
  document.addEventListener('click', e => {
    const link = e.target.closest('a[href]'); if (!link || bypass || link.target === '_blank' || link.hasAttribute('download') || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    if (new URL(link.href).origin !== location.origin || link.getAttribute('href').startsWith('#')) return;
    if (dirty || saving) { e.preventDefault(); tryLeave(() => location.assign(link.href)); }
  });
  document.addEventListener('submit', e => { if (e.target !== form && !bypass && (dirty || saving)) { e.preventDefault(); const target = e.target, submitter = e.submitter; tryLeave(() => target.requestSubmit(submitter)); } });
  window.addEventListener('beforeunload', e => { if (!bypass && (dirty || saving)) { e.preventDefault(); e.returnValue = ''; } });
  if ($('#publish-button')) $('#publish-button').onclick = async () => {
    const liveSMS = state.sms?.mode === 'live' && state.sms?.enabled;
    if (dirty || saving || !reviewToken || !$('#publish-confirm').checked || (liveSMS && !$('#sms-live-confirm').checked)) { fail({errors: {__all__: [liveSMS ? 'Validate the saved announcement and check both publication and live SMS confirmations.' : 'Validate the saved announcement and check the publication confirmation.']}}, 'Publication not started'); return; }
    const button = $('#publish-button'), label = button.textContent; button.disabled = true; button.setAttribute('aria-busy', 'true'); button.textContent = 'Publishing...'; status.textContent = 'Publishing announcement...';
    const data = new FormData(); data.set('csrfmiddlewaretoken', form.elements.csrfmiddlewaretoken.value); data.set('review_token', reviewToken); data.set('confirm', 'yes'); if (liveSMS) data.set('sms_confirm', 'yes');
    try { const result = await request(state.publish_url, data); bypass = true; location.assign(result.url); }
    catch (error) { fail(error, 'Publication failed; draft remains saved'); button.disabled = false; button.removeAttribute('aria-busy'); button.textContent = label; }
  };
  showStep(1, false);
})();
