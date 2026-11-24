(() => {
  const csrfToken = () => document.cookie.split('; ').find(row => row.startsWith('csrftoken='))?.split('=')[1] || '';

  document.querySelectorAll('[data-avatar-manager]').forEach(manager => {
    const trigger = manager.querySelector('.avatar-trigger');
    const popover = manager.querySelector('.avatar-popover');
    const uploadButton = manager.querySelector('[data-avatar-upload]');
    const cameraButton = manager.querySelector('[data-avatar-camera]');
    const fileInput = manager.querySelector('[data-avatar-file]');
    const dialog = manager.querySelector('.avatar-preview-dialog');
    const preview = manager.querySelector('[data-avatar-preview]');
    const video = manager.querySelector('[data-avatar-video]');
    const canvas = manager.querySelector('[data-avatar-canvas]');
    const error = manager.querySelector('[data-avatar-camera-error]');
    const capture = manager.querySelector('[data-avatar-capture]');
    const save = manager.querySelector('[data-avatar-save]');
    const cancelButtons = manager.querySelectorAll('[data-avatar-cancel]');
    const originalTriggerContent = trigger.innerHTML;
    manager._originalTriggerContent = originalTriggerContent;
    let stream = null;
    let objectUrl = '';

    const closePopover = () => { popover.hidden = true; trigger.setAttribute('aria-expanded', 'false'); };
    const stopCamera = () => { stream?.getTracks().forEach(track => track.stop()); stream = null; video.srcObject = null; };
    const clearObjectUrl = () => { if (objectUrl) URL.revokeObjectURL(objectUrl); objectUrl = ''; };
    const closeDialog = (clearSelection = false) => {
      stopCamera();
      clearObjectUrl();
      if (clearSelection) fileInput.value = '';
      if (dialog.open) dialog.close();
      trigger.focus();
    };
    const showPreview = file => {
      clearObjectUrl();
      objectUrl = URL.createObjectURL(file);
      preview.src = objectUrl;
      preview.hidden = false;
      video.hidden = true;
      error.hidden = true;
      capture.hidden = true;
      save.disabled = false;
      dialog.showModal();
    };
    const assignFile = file => {
      const transfer = new DataTransfer();
      transfer.items.add(file);
      fileInput.files = transfer.files;
    };
    const submitStandalone = async () => {
      const file = fileInput.files[0];
      if (!file) return;
      save.disabled = true;
      const formData = new FormData();
      formData.append('profile_picture', file);
      formData.append('destination', manager.dataset.destination || 'profile');
      try {
        const response = await fetch('/portal/profile/photo/', { method: 'POST', headers: { 'X-CSRFToken': csrfToken() }, body: formData });
        if (!response.ok) throw new Error('upload');
        window.location.assign(response.url);
      } catch (_) {
        error.textContent = document.documentElement.lang === 'en' ? 'The picture could not be saved. Please try again.' : 'Hindi na-save ang larawan. Subukan muli.';
        error.hidden = false;
        save.disabled = false;
      }
    };

    trigger.addEventListener('click', () => {
      const opening = popover.hidden;
      document.querySelectorAll('.avatar-popover:not([hidden])').forEach(other => { if (other !== popover) other.hidden = true; });
      popover.hidden = !opening;
      trigger.setAttribute('aria-expanded', String(opening));
      if (opening) popover.querySelector('button')?.focus();
    });
    uploadButton.addEventListener('click', () => { closePopover(); fileInput.click(); });
    fileInput.addEventListener('change', () => { if (fileInput.files[0]) showPreview(fileInput.files[0]); });
    cameraButton.addEventListener('click', async () => {
      closePopover();
      preview.hidden = true;
      video.hidden = false;
      capture.hidden = false;
      capture.disabled = true;
      save.disabled = true;
      error.hidden = true;
      dialog.showModal();
      try {
        if (!navigator.mediaDevices?.getUserMedia) throw new Error('unavailable');
        stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'user' }, audio: false });
        video.srcObject = stream;
        await video.play();
        capture.disabled = false;
      } catch (_) {
        video.hidden = true;
        capture.hidden = true;
        error.textContent = document.documentElement.lang === 'en' ? 'Camera access was denied or is unavailable. You can upload a photo instead.' : 'Hindi pinayagan o hindi available ang camera. Maaari kayong mag-upload na lamang.';
        error.hidden = false;
      }
    });
    capture.addEventListener('click', () => {
      canvas.width = video.videoWidth;
      canvas.height = video.videoHeight;
      canvas.getContext('2d').drawImage(video, 0, 0);
      canvas.toBlob(blob => {
        if (!blob) return;
        const file = new File([blob], `camera-${Date.now()}.jpg`, { type: 'image/jpeg' });
        assignFile(file);
        stopCamera();
        showPreview(file);
      }, 'image/jpeg', .9);
    });
    save.addEventListener('click', () => {
      if (!fileInput.files[0]) return;
      if (manager.dataset.mode === 'onboarding') {
        const skip = document.querySelector('[data-skip-photo]');
        if (skip) skip.value = '0';
        const status = document.querySelector('[data-skip-status]');
        if (status) status.hidden = true;
        const file = fileInput.files[0];
        closeDialog(false);
        const displayUrl = URL.createObjectURL(file);
        trigger.innerHTML = `<img src="${displayUrl}" alt=""><span class="avatar-camera-overlay" aria-hidden="true"><i data-lucide="camera"></i></span>`;
        window.lucide?.createIcons();
      } else {
        submitStandalone();
      }
    });
    cancelButtons.forEach(button => button.addEventListener('click', () => closeDialog(true)));
    dialog.addEventListener('cancel', event => { event.preventDefault(); closeDialog(true); });
    document.addEventListener('pointerdown', event => { if (!manager.contains(event.target) && !dialog.contains(event.target)) closePopover(); });
    manager.addEventListener('keydown', event => {
      if (event.key === 'Escape' && !popover.hidden) { closePopover(); trigger.focus(); }
    });
  });

  const skipButton = document.querySelector('[data-avatar-skip]');
  if (skipButton) skipButton.addEventListener('click', () => {
    const input = document.querySelector('[data-avatar-file]');
    if (input) input.value = '';
    const trigger = document.querySelector('[data-avatar-manager][data-mode="onboarding"] .avatar-trigger');
    const manager = trigger?.closest('[data-avatar-manager]');
    if (trigger && manager?._originalTriggerContent) {
      trigger.innerHTML = manager._originalTriggerContent;
      window.lucide?.createIcons();
    }
    document.querySelector('[data-skip-photo]').value = '1';
    document.querySelector('[data-skip-status]').hidden = false;
  });
})();
