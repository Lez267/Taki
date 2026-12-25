/* Taki · Puente de Media Session en página para que Anterior/Siguiente funcionen en Firefox/Chrome con YouTube. */
(() => {
  'use strict';

  let lastPrevAt = 0;

  function isClickable(el) {
    if (!el || el.disabled) return false;
    if (el.getAttribute('aria-disabled') === 'true') return false;
    const style = window.getComputedStyle(el);
    if (style.display === 'none' || style.visibility === 'hidden' || Number(style.opacity) === 0) return false;
    return true;
  }

  function clickFirst(selectors) {
    for (const sel of selectors) {
      const el = document.querySelector(sel);
      if (isClickable(el)) {
        el.click();
        return true;
      }
    }
    return false;
  }

  function getVideo() {
    return document.querySelector('video.html5-main-video') || document.querySelector('video');
  }

  function dispatchShiftKey(key, code, keyCode) {
    const target = document.querySelector('#movie_player') || document.body;
    if (!target) return;
    target.dispatchEvent(new KeyboardEvent('keydown', {
      key,
      code,
      keyCode,
      which: keyCode,
      shiftKey: true,
      bubbles: true,
      cancelable: true,
    }));
  }

  function handleNext() {
    if (location.hostname === 'music.youtube.com') {
      if (clickFirst(['ytmusic-player-bar .next-button', 'tp-yt-paper-icon-button.next-button', 'button.next-button'])) return;
    }
    if (clickFirst(['a.ytp-next-button[href]', '.ytp-next-button'])) return;
    dispatchShiftKey('N', 'KeyN', 78);
  }

  function handlePrevious() {
    const now = Date.now();
    const doubleTap = now - lastPrevAt < 3500;
    lastPrevAt = now;

    if (location.hostname === 'music.youtube.com') {
      const v = getVideo();
      if (!doubleTap && v && Number.isFinite(v.currentTime) && v.currentTime > 4) {
        v.currentTime = 0;
        return;
      }
      if (clickFirst(['ytmusic-player-bar .previous-button', 'tp-yt-paper-icon-button.previous-button', 'button.previous-button'])) return;
    }

    const v = getVideo();
    if (!doubleTap && v && Number.isFinite(v.currentTime) && v.currentTime > 4) {
      v.currentTime = 0;
      return;
    }

    if (clickFirst(['a.ytp-prev-button[href]', '.ytp-prev-button'])) return;
    dispatchShiftKey('P', 'KeyP', 80);
    if (window.history.length > 1) {
      setTimeout(() => {
        const cur = getVideo();
        if (!cur || cur.currentTime < 1.5) window.history.back();
      }, 120);
    }
  }

  let origSetActionHandler = null;
  function patchMediaSession() {
    if (!('mediaSession' in navigator) || !navigator.mediaSession) return;
    const ms = navigator.mediaSession;
    if (!origSetActionHandler && typeof ms.setActionHandler === 'function') {
      origSetActionHandler = ms.setActionHandler.bind(ms);
      try {
        ms.setActionHandler = function patchedSetActionHandler(action, handler) {
          if (action === 'nexttrack' && !handler) return origSetActionHandler('nexttrack', handleNext);
          if (action === 'previoustrack' && !handler) return origSetActionHandler('previoustrack', handlePrevious);
          return origSetActionHandler(action, handler);
        };
      } catch {}
    }
  }

  function bindHandlers() {
    if (!('mediaSession' in navigator) || !navigator.mediaSession) return;
    patchMediaSession();
    const setFn = origSetActionHandler || navigator.mediaSession.setActionHandler.bind(navigator.mediaSession);
    try { setFn('nexttrack', handleNext); } catch {}
    try { setFn('previoustrack', handlePrevious); } catch {}
  }

  function clickSkipInMainWorld() {
    clickFirst([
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
    ]);
  }

  function syncPositionState() {
    if (!('mediaSession' in navigator) || !navigator.mediaSession || typeof navigator.mediaSession.setPositionState !== 'function') return;
    const v = getVideo();
    if (!v || !Number.isFinite(v.duration) || v.duration <= 0 || !Number.isFinite(v.currentTime)) return;
    try {
      navigator.mediaSession.setPositionState({
        duration: v.duration,
        playbackRate: Number.isFinite(v.playbackRate) && v.playbackRate > 0 ? v.playbackRate : 1,
        position: Math.max(0, Math.min(v.duration, v.currentTime)),
      });
    } catch {}
  }

  window.addEventListener('taki-yt-skip', clickSkipInMainWorld);

  bindHandlers();
  syncPositionState();
  window.addEventListener('yt-navigate-finish', () => setTimeout(() => { bindHandlers(); syncPositionState(); }, 250), true);
  for (const ev of ['seeked', 'seeking', 'play', 'pause', 'ratechange', 'loadedmetadata', 'durationchange']) {
    document.addEventListener(ev, syncPositionState, true);
  }
  document.addEventListener('play', bindHandlers, true);
  document.addEventListener('loadedmetadata', bindHandlers, true);
  setInterval(() => { bindHandlers(); syncPositionState(); }, 1500);
})();
