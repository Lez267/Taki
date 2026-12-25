/* Taki · Auto-clic en el botón oficial "Saltar" de YouTube (ventana, pantalla completa y 2.º plano). */
(() => {
  'use strict';

  const api = typeof browser !== 'undefined' ? browser : chrome;
  const SKIP_SELECTORS = [
    '.ytp-skip-ad-button',
    '.ytp-ad-skip-button-modern',
    '.ytp-ad-skip-button',
    'button.ytp-skip-ad-button',
    '.ytp-ad-skip-button-container button',
    '.ytp-skip-ad-button-slot button',
    '[id^="skip-button"] button',
    '#movie_player button[aria-label*="Saltar" i]',
    '#movie_player button[aria-label*="Skip" i]',
    '.ytp-ad-overlay-close-button',
  ];

  let enabled = true;
  let lastClickAt = 0;

  function loadState() {
    try {
      const res = api.storage?.local?.get({ enabled: true, skipped: 0 }, (items) => {
        if (items && typeof items.enabled === 'boolean') enabled = items.enabled;
      });
      if (res && typeof res.then === 'function') {
        res.then((items) => {
          if (items && typeof items.enabled === 'boolean') enabled = items.enabled;
        }).catch(() => {});
      }
    } catch {}
  }

  function incrementSkipped() {
    try {
      const done = (items) => {
        const next = (Number(items?.skipped) || 0) + 1;
        api.storage?.local?.set({ skipped: next });
      };
      const res = api.storage?.local?.get({ skipped: 0 }, done);
      if (res && typeof res.then === 'function') res.then(done).catch(() => {});
    } catch {}
  }

  function isVisible(el) {
    if (!el || el.disabled || el.getAttribute('aria-disabled') === 'true') return false;
    let cur = el;
    while (cur && cur !== document.body && cur !== document.documentElement) {
      const st = window.getComputedStyle(cur);
      if (st.display === 'none' || st.visibility === 'hidden' || Number(st.opacity) === 0) return false;
      cur = cur.parentElement;
    }
    const style = window.getComputedStyle(el);
    if (style.pointerEvents === 'none') return false;
    const rect = el.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return false;
    return true;
  }

  function findSkipButton() {
    for (const sel of SKIP_SELECTORS) {
      const el = document.querySelector(sel);
      if (isVisible(el)) return el;
    }
    return null;
  }

  function triggerRealClick(el) {
    try {
      const opts = { bubbles: true, cancelable: true, view: window };
      el.dispatchEvent(new PointerEvent('pointerdown', opts));
      el.dispatchEvent(new MouseEvent('mousedown', opts));
      el.dispatchEvent(new PointerEvent('pointerup', opts));
      el.dispatchEvent(new MouseEvent('mouseup', opts));
      el.click();
    } catch {
      try { el.click(); } catch {}
    }
    // También solicitar el clic en el mundo MAIN de la página (evita límites Xray en Firefox)
    try { window.dispatchEvent(new Event('taki-yt-skip')); } catch {}
  }

  function trySkip(force = false) {
    if (!enabled && !force) return false;
    const now = Date.now();
    if (!force && now - lastClickAt < 350) return false;
    const btn = findSkipButton();
    if (!btn) return false;
    lastClickAt = now;
    triggerRealClick(btn);
    incrementSkipped();
    return true;
  }

  // Escuchar cambios desde el popup
  try {
    api.storage?.onChanged?.addListener((changes, area) => {
      if (area === 'local' && changes.enabled) {
        enabled = !!changes.enabled.newValue;
        if (enabled) trySkip(false);
      }
    });
    api.runtime?.onMessage?.addListener((msg, _sender, sendResponse) => {
      if (msg && msg.type === 'TAKI_SKIP_NOW') {
        const ok = trySkip(true);
        sendResponse?.({ ok });
        return true;
      }
    });
  } catch {}

  loadState();

  const observer = new MutationObserver(() => {
    if (enabled) trySkip(false);
  });
  observer.observe(document.documentElement, { childList: true, subtree: true, attributes: true, attributeFilter: ['style', 'class', 'hidden'] });

  // Respaldo liviano para cuando YouTube habilita el botón tras la cuenta regresiva en segundo plano
  setInterval(() => {
    if (enabled) trySkip(false);
  }, 250);
})();
