(() => {
  const secret=document.querySelector('[data-one-time-secret]');
  if(secret) window.addEventListener('pagehide',()=>{secret.value='';secret.removeAttribute('value');});
  const form=document.querySelector('[data-account-form]'); if(!form)return;
  const wizard=form.hasAttribute('data-registration'); let dirty=form.dataset.dirty==='true', leaving=false, current=1, reached=1, pending;
  const steps=[...form.querySelectorAll('[data-registration-step]')];
  function validStep(n){for(const field of steps[n-1].querySelectorAll('input,select,textarea')){if(!field.checkValidity()){field.reportValidity();return false;}}return true;}
  function show(n){current=n;reached=Math.max(reached,n);steps.forEach((section,i)=>section.hidden=i+1!==n);
    document.querySelectorAll('[data-registration-indicator]').forEach(li=>{const number=Number(li.dataset.registrationIndicator);li.classList.toggle('active',number===n);li.classList.toggle('complete',number<n);const button=li.querySelector('button');button.disabled=number>reached;button.setAttribute('aria-current',number===n?'step':'false');li.querySelector('.step-state').textContent=number===n?'In progress':number<n?'Completed':'Pending';});
    document.querySelector('#registration-back').disabled=n===1;document.querySelector('#registration-next').hidden=n===5;document.querySelector('#account-submit').hidden=n!==5;
    if(n===5){const summary=document.querySelector('#registration-summary');summary.replaceChildren();for(const field of form.querySelectorAll('input:not([type=hidden]):not([type=checkbox]),textarea,select')){const item=document.createElement('div'),dt=document.createElement('dt'),dd=document.createElement('dd');dt.textContent=form.querySelector(`label[for="${field.id}"]`)?.textContent||field.name;dd.textContent=field.value||'Not provided';item.append(dt,dd);summary.append(item);}}
    steps[n-1].querySelector('h2').focus();
  }
  form.addEventListener('input',()=>dirty=true);form.addEventListener('change',()=>dirty=true);
  if(wizard){document.querySelector('#registration-next').onclick=()=>{if(validStep(current))show(current+1);};document.querySelector('#registration-back').onclick=()=>show(current-1);document.querySelectorAll('[data-registration-target]').forEach(button=>button.onclick=()=>{const n=Number(button.dataset.registrationTarget);if(n<=current||validStep(current))show(n);});form.noValidate=true;show(1);const error=form.querySelector('.errorlist');if(error){const section=error.closest('[data-registration-step]');if(section)show(Number(section.dataset.registrationStep));}}
  form.addEventListener('submit',e=>{if(wizard){for(let n=1;n<=5;n++){const invalid=[...steps[n-1].querySelectorAll('input,textarea,select')].some(field=>!field.checkValidity());if(invalid){e.preventDefault();show(n);validStep(n);return;}}}if(form.checkValidity()){leaving=true;document.querySelector('#account-submit').disabled=true;document.querySelector('#account-submit').textContent='Saving...';}});
  window.addEventListener('beforeunload',e=>{if(dirty&&!leaving){e.preventDefault();e.returnValue='';}});
  const dialog=document.querySelector('#account-leave');
  document.addEventListener('click',e=>{const link=e.target.closest('a[href]');if(!link||!dirty||leaving||link.target==='_blank'||e.ctrlKey||e.metaKey)return;e.preventDefault();pending=()=>location.assign(link.href);dialog.showModal();});
  document.addEventListener('submit',e=>{if(e.target!==form&&dirty&&!leaving){e.preventDefault();const target=e.target,submitter=e.submitter;pending=()=>target.requestSubmit(submitter);dialog.showModal();}});
  document.querySelector('#account-stay').onclick=()=>dialog.close();document.querySelector('#account-discard').onclick=()=>{leaving=true;dialog.close();pending();};
})();
