(() => {
  const params = new URLSearchParams(location.search);
  const sort = document.querySelector('[data-sort]');
  sort.value = params.get('o') || '-1';
  sort.addEventListener('change', () => {
    params.set('o', sort.value); params.delete('p');
    location.search = params.toString();
  });
  document.querySelector('[data-insight]').addEventListener('change', event => {
    params.set('insight', event.target.value);
    location.search = params.toString();
  });
  const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
  document.querySelectorAll('.osca-ring').forEach(ring => {
    const end = String(100 - Math.max(0, Math.min(100, Number(ring.dataset.percent))));
    ring.style.strokeDashoffset = end;
    if (!reduced) ring.animate([{strokeDashoffset: '100'}, {strokeDashoffset: end}], {duration: 950, easing: 'ease-out'});
  });
})();
