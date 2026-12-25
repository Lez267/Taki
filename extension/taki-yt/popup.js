(() => {
  'use strict';
  const api = typeof browser !== 'undefined' ? browser : chrome;
  const enabledEl = document.getElementById('enabled');
  const skippedEl = document.getElementById('skipped');
  const statusEl = document.getElementById('status');
  const btn = document.getElementById('skip-now');

  function apply(items) {
    if (!items) return;
    enabledEl.checked = items.enabled !== false;
    skippedEl.textContent = String(Number(items.skipped) || 0);
  }

  try {
    const res = api.storage?.local?.get({ enabled: true, skipped: 0 }, apply);
    if (res && typeof res.then === 'function') res.then(apply).catch(() => {});
  } catch {}

  enabledEl.addEventListener('change', () => {
    api.storage?.local?.set({ enabled: enabledEl.checked });
    statusEl.textContent = enabledEl.checked ? 'Auto-salto activado.' : 'Auto-salto en pausa.';
  });

  btn.addEventListener('click', () => {
    const send = (tabs) => {
      const tab = Array.isArray(tabs) ? tabs[0] : null;
      if (!tab || !tab.id) { statusEl.textContent = 'Abre una pestaña de YouTube.'; return; }
      try {
        const res = api.tabs.sendMessage(tab.id, { type: 'TAKI_SKIP_NOW' }, (r) => {
          statusEl.textContent = r && r.ok ? 'Anuncio saltado.' : 'No hay botón Saltar visible ahora.';
        });
        if (res && typeof res.then === 'function') {
          res.then((r) => { statusEl.textContent = r && r.ok ? 'Anuncio saltado.' : 'No hay botón Saltar visible ahora.'; })
             .catch(() => { statusEl.textContent = 'Abre una pestaña de YouTube.'; });
        }
      } catch {
        statusEl.textContent = 'Abre una pestaña de YouTube.';
      }
    };
    const q = api.tabs.query({ active: true, currentWindow: true }, send);
    if (q && typeof q.then === 'function') q.then(send).catch(() => {});
  });
})();
