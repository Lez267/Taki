/**
 * Transición original de texto por grafemas e indicador coordinado de navegación.
 * Implementación propia nativa (Web Animations API + Intl.Segmenter), sin dependencias externas.
 */
((root) => {
  'use strict';

  const COMPLEX_SCRIPT_RE = /[\u0590-\u06FF\u0750-\u077F\u08A0-\u08FF\u0900-\u0D7F\u0E00-\u0E7F\u200D]/;
  const MAX_MORPH_GRAPHEMES = 26;
  const EASE_OUT = 'cubic-bezier(0.22, 1, 0.36, 1)';
  const EASE_EXIT = 'cubic-bezier(0.4, 0, 1, 1)';

  let graphemeSegmenter = null;
  function segmentGraphemes(text, locale = 'es') {
    const str = String(text ?? '');
    if (!str) return [];
    if (typeof Intl !== 'undefined' && typeof Intl.Segmenter === 'function') {
      if (!graphemeSegmenter || graphemeSegmenter._locale !== locale) {
        graphemeSegmenter = new Intl.Segmenter(locale, { granularity: 'grapheme' });
        graphemeSegmenter._locale = locale;
      }
      const out = [];
      for (const seg of graphemeSegmenter.segment(str)) {
        out.push(seg.segment);
      }
      return out;
    }
    return Array.from(str);
  }

  const isSpace = (ch) => /^\s+$/.test(ch);

  /**
   * Asocia grafemas compartidos de forma estrictamente monótona (LCS exacta):
   * - Distingue mayúsculas, minúsculas y acentos para evitar cambios bruscos de glifo.
   * - Nunca cruza caracteres repetidos entre sí.
   */
  function matchGraphemes(prevGlyphs, nextGlyphs) {
    const n = prevGlyphs.length;
    const m = nextGlyphs.length;
    const pKeys = prevGlyphs.map((g) => (isSpace(g) ? null : g));
    const nKeys = nextGlyphs.map((g) => (isSpace(g) ? null : g));

    const dp = Array.from({ length: n + 1 }, () => new Uint16Array(m + 1));
    for (let i = n - 1; i >= 0; i--) {
      const pk = pKeys[i];
      for (let j = m - 1; j >= 0; j--) {
        if (pk !== null && pk === nKeys[j]) {
          dp[i][j] = dp[i + 1][j + 1] + 1;
        } else {
          dp[i][j] = dp[i + 1][j] >= dp[i][j + 1] ? dp[i + 1][j] : dp[i][j + 1];
        }
      }
    }

    const usedPrev = new Uint8Array(n);
    const usedNext = new Uint8Array(m);
    const shared = [];

    let i = 0;
    let j = 0;
    while (i < n && j < m) {
      if (pKeys[i] !== null && pKeys[i] === nKeys[j] && dp[i][j] === dp[i + 1][j + 1] + 1) {
        shared.push({ from: i, to: j, char: nextGlyphs[j] });
        usedPrev[i] = 1;
        usedNext[j] = 1;
        i++;
        j++;
      } else if (dp[i + 1][j] >= dp[i][j + 1]) {
        i++;
      } else {
        j++;
      }
    }

    const exiting = [];
    for (let pi = 0; pi < n; pi++) {
      if (!usedPrev[pi] && pKeys[pi] !== null) {
        exiting.push({ from: pi, char: prevGlyphs[pi] });
      }
    }
    const entering = [];
    for (let nj = 0; nj < m; nj++) {
      if (!usedNext[nj] && nKeys[nj] !== null) {
        entering.push({ to: nj, char: nextGlyphs[nj] });
      }
    }

    return { shared, exiting, entering };
  }

  function shouldUseWholeText(prevText, nextText, prevGlyphs, nextGlyphs) {
    if (!prevGlyphs.length || !nextGlyphs.length) return true;
    if (prevGlyphs.length > MAX_MORPH_GRAPHEMES || nextGlyphs.length > MAX_MORPH_GRAPHEMES) return true;
    if (prevText.includes('\n') || nextText.includes('\n')) return true;
    if (COMPLEX_SCRIPT_RE.test(prevText) || COMPLEX_SCRIPT_RE.test(nextText)) return true;
    const prevWords = prevText.trim().split(/\s+/).length;
    const nextWords = nextText.trim().split(/\s+/).length;
    if (prevWords > 2 || nextWords > 2) return true;
    return false;
  }

  const pureExports = {
    segmentGraphemes,
    matchGraphemes,
    shouldUseWholeText,
  };

  if (typeof module !== 'undefined' && module.exports) {
    module.exports = pureExports;
    return;
  }

  // ==================== MOTOR DOM NATIVO ====================
  let enabled = true;
  const reducedMQ = typeof matchMedia === 'function' ? matchMedia('(prefers-reduced-motion: reduce)') : { matches: false };
  const activeStates = new Map();
  const indicatorObservers = new Map();

  function isReducedMotion() {
    return !!reducedMQ.matches;
  }

  function setEnabled(flag) {
    enabled = flag !== false;
    if (!enabled) cancelAll();
  }

  function isEnabled() {
    return enabled;
  }

  function cancelElement(el, commitText = null) {
    const st = activeStates.get(el);
    if (!st) {
      if (commitText !== null && el) el.textContent = commitText;
      return;
    }
    if (st.timer) {
      clearTimeout(st.timer);
      st.timer = 0;
    }
    for (const anim of st.anims) {
      try { anim.cancel(); } catch {}
    }
    st.anims.length = 0;
    st.liveGlyphs = null;
    st.running = false;
    if (commitText !== null) {
      st.text = commitText;
      el.textContent = commitText;
    }
  }

  function cancelAll() {
    for (const [el, st] of activeStates.entries()) {
      if (st.running) cancelElement(el, st.text);
    }
  }

  function buildProbe(text, glyphs) {
    const probe = document.createElement('span');
    probe.className = 'otx-measure';
    probe.setAttribute('aria-hidden', 'true');
    // Usar un único nodo de texto preserva el kerning exacto de la fuente nativa
    probe.textContent = text;
    return { probe, glyphs };
  }

  function readProbe(probe, glyphs) {
    const origin = probe.getBoundingClientRect();
    const tn = probe.firstChild;
    const boxes = new Array(glyphs.length);
    if (tn && typeof document.createRange === 'function') {
      const range = document.createRange();
      let offset = 0;
      for (let i = 0; i < glyphs.length; i++) {
        const len = glyphs[i].length;
        range.setStart(tn, offset);
        range.setEnd(tn, offset + len);
        const r = range.getBoundingClientRect();
        boxes[i] = {
          left: r.left - origin.left,
          top: 0,
          width: r.width,
          height: origin.height,
        };
        offset += len;
      }
    } else {
      let x = 0;
      const step = glyphs.length ? origin.width / glyphs.length : 0;
      for (let i = 0; i < glyphs.length; i++) {
        boxes[i] = { left: x, top: 0, width: step, height: origin.height };
        x += step;
      }
    }
    return { boxes, width: origin.width, height: origin.height };
  }

  function captureRunningBoxes(el, st) {
    if (!st.running || !st.liveGlyphs || !st.stage || !st.stage.isConnected) return null;
    const origin = st.stage.getBoundingClientRect();
    const captured = new Array(st.liveGlyphs.length);
    for (let i = 0; i < st.liveGlyphs.length; i++) {
      const node = st.liveGlyphs[i];
      if (!node || !node.isConnected) {
        captured[i] = null;
        continue;
      }
      const r = node.getBoundingClientRect();
      const op = parseFloat(getComputedStyle(node).opacity);
      captured[i] = {
        left: r.left - origin.left,
        top: r.top - origin.top,
        width: r.width,
        height: r.height,
        opacity: Number.isFinite(op) ? op : 1,
      };
    }
    return captured;
  }

  function runWholeTextFade(el, st, prevText, nextText, duration, reduced) {
    const stage = document.createElement('span');
    stage.className = 'otx-stage otx-whole';
    stage.setAttribute('aria-hidden', 'true');

    const sr = document.createElement('span');
    sr.className = 'otx-sr-only';
    sr.textContent = nextText;

    const baseAnchor = document.createElement('span');
    baseAnchor.className = 'otx-baseline';
    baseAnchor.textContent = '\u200B';

    const outEl = document.createElement('span');
    outEl.className = 'otx-whole-layer is-exit';
    outEl.textContent = prevText;

    const inEl = document.createElement('span');
    inEl.className = 'otx-whole-layer is-enter';
    inEl.textContent = nextText;

    const align = getComputedStyle(el).textAlign;
    const isEnd = align === 'right' || align === 'end';
    const isCenter = align === 'center';
    for (const layer of [outEl, inEl]) {
      if (isEnd) layer.style.insetInlineEnd = '0';
      else if (isCenter) { layer.style.left = '50%'; layer.style.transform = 'translateX(-50%)'; }
      else layer.style.insetInlineStart = '0';
    }

    stage.append(baseAnchor, outEl, inEl);
    el.replaceChildren(sr, stage);

    const w0 = outEl.getBoundingClientRect().width;
    const w1 = inEl.getBoundingClientRect().width;
    stage.style.width = `${isEnd || isCenter ? Math.max(w0, w1) : w1}px`;

    const anims = [];
    if (typeof outEl.animate === 'function') {
      const d = reduced ? 90 : duration;
      const baseTx = isCenter ? 'translateX(-50%) ' : '';
      const aOut = outEl.animate(
        reduced
          ? [{ opacity: 1 }, { opacity: 0 }]
          : [
              { opacity: 1, transform: `${baseTx}translate3d(0, 0, 0)` },
              { opacity: 0, transform: `${baseTx}translate3d(0, -3px, 0)` },
            ],
        { duration: Math.round(d * 0.5), easing: EASE_EXIT, fill: 'both' }
      );
      const aIn = inEl.animate(
        reduced
          ? [{ opacity: 0 }, { opacity: 1 }]
          : [
              { opacity: 0, transform: `${baseTx}translate3d(0, 3px, 0)` },
              { opacity: 1, transform: `${baseTx}translate3d(0, 0, 0)` },
            ],
        { duration: Math.round(d * 0.78), delay: reduced ? 0 : Math.round(d * 0.22), easing: EASE_OUT, fill: 'both' }
      );
      anims.push(aOut, aIn);
    }

    st.anims = anims;
    st.stage = stage;
    st.liveGlyphs = null;
    st.running = true;
    st.text = nextText;
    st.glyphs = segmentGraphemes(nextText);

    const settleMs = (reduced ? 95 : duration + 35);
    st.timer = setTimeout(() => {
      if (activeStates.get(el) === st && st.text === nextText) {
        cancelElement(el, nextText);
      }
    }, settleMs);
  }

  /**
   * Transforma el texto de `el` hacia `nextText`.
   * - Primera aparición: estable, sin animación innecesaria.
   * - Si el texto no cambia: no repite el efecto.
   * - Si llega otro cambio a mitad de transición: interrumpe y continúa desde el estado visual actual.
   */
  function transitionText(el, nextText, opts = {}) {
    if (!el) return;
    const target = String(nextText ?? '');
    let st = activeStates.get(el);

    // Primera aparición estable
    if (!st) {
      const initial = target;
      el.textContent = initial;
      activeStates.set(el, {
        text: initial,
        glyphs: segmentGraphemes(initial),
        anims: [],
        timer: 0,
        stage: null,
        liveGlyphs: null,
        running: false,
      });
      return;
    }

    if (st.text === target && !st.running) return;
    if (st.text === target && st.running) return;

    const prevText = st.text;
    const prevGlyphs = st.glyphs || segmentGraphemes(prevText);
    const nextGlyphs = segmentGraphemes(target);
    const duration = Math.max(140, Math.min(360, Number(opts.duration) || 235));
    const reduced = isReducedMotion();

    // Capturar posiciones visuales vivas antes de cancelar una animación en curso
    const liveCaptured = st.running ? captureRunningBoxes(el, st) : null;
    cancelElement(el, null);

    // Sin animación si está desactivado, el elemento está oculto o vacío
    const rect = el.getBoundingClientRect ? el.getBoundingClientRect() : { width: 0, height: 0 };
    const hidden = !el.isConnected || (rect.width === 0 && rect.height === 0);
    if (!enabled || hidden || !prevText || !target) {
      st.text = target;
      st.glyphs = nextGlyphs;
      el.textContent = target;
      return;
    }

    if (reduced) {
      runWholeTextFade(el, st, prevText, target, 90, true);
      return;
    }

    const wholeFallback = opts.mode === 'whole' || shouldUseWholeText(prevText, target, prevGlyphs, nextGlyphs);
    const matched = wholeFallback ? null : matchGraphemes(prevGlyphs, nextGlyphs);
    const sharedNonSpace = matched ? matched.shared.filter((p) => p.char.trim().length > 0).length : 0;
    const minNeeded = Math.min(prevGlyphs.length, nextGlyphs.length) <= 4 ? 1 : 2;
    if (wholeFallback || !matched || sharedNonSpace < minNeeded || typeof el.animate !== 'function') {
      runWholeTextFade(el, st, prevText, target, Math.min(duration, 210), false);
      return;
    }

    // Medición agrupada en un único ciclo de layout (preservando kerning nativo)
    let prevMeasure;
    let nextMeasure;
    const nextProbeData = buildProbe(target, nextGlyphs);
    if (liveCaptured) {
      el.append(nextProbeData.probe);
      nextMeasure = readProbe(nextProbeData.probe, nextGlyphs);
      nextProbeData.probe.remove();
      prevMeasure = { boxes: liveCaptured, width: rect.width, height: nextMeasure.height };
    } else {
      const prevProbeData = buildProbe(prevText, prevGlyphs);
      el.append(prevProbeData.probe, nextProbeData.probe);
      prevMeasure = readProbe(prevProbeData.probe, prevGlyphs);
      nextMeasure = readProbe(nextProbeData.probe, nextGlyphs);
      prevProbeData.probe.remove();
      nextProbeData.probe.remove();
    }

    const align = getComputedStyle(el).textAlign;
    const stageW = align === 'center' || align === 'right' || align === 'end'
      ? Math.max(prevMeasure.width, nextMeasure.width, 1)
      : Math.max(nextMeasure.width, 1);
    const alignDeltaPrev = align === 'center' ? (stageW - prevMeasure.width) / 2 : align === 'right' || align === 'end' ? (stageW - prevMeasure.width) : 0;
    const alignDeltaNext = align === 'center' ? (stageW - nextMeasure.width) / 2 : align === 'right' || align === 'end' ? (stageW - nextMeasure.width) : 0;

    const sr = document.createElement('span');
    sr.className = 'otx-sr-only';
    sr.textContent = target;

    const stage = document.createElement('span');
    stage.className = 'otx-stage';
    stage.setAttribute('aria-hidden', 'true');
    stage.style.width = `${stageW}px`;
    const baseAnchor = document.createElement('span');
    baseAnchor.className = 'otx-baseline';
    baseAnchor.textContent = '\u200B';
    stage.append(baseAnchor);

    const animSpecs = [];
    const liveGlyphs = new Array(nextGlyphs.length).fill(null);

    // 1) Caracteres que salen: se retiran rápido y limpio antes de que entren los nuevos
    for (const item of matched.exiting) {
      const box = prevMeasure.boxes[item.from];
      if (!box) continue;
      const x0 = liveCaptured ? box.left : box.left + alignDeltaPrev;
      const startOp = liveCaptured && Number.isFinite(box.opacity) ? box.opacity : 1;
      const node = document.createElement('span');
      node.className = 'otx-glyph is-exit';
      node.textContent = item.char;
      node.style.left = `${x0.toFixed(2)}px`;
      node.style.top = '0px';
      stage.append(node);
      animSpecs.push([
        node,
        [
          { opacity: startOp, transform: 'translate3d(0, 0, 0) scale(1)' },
          { opacity: 0, transform: 'translate3d(0, -2px, 0) scale(0.88)' },
        ],
        { duration: Math.round(duration * 0.46), easing: EASE_EXIT, fill: 'both' },
      ]);
    }

    // 2) Caracteres compartidos: se deslizan en línea recta horizontal sobre exactamente la misma línea base
    for (const item of matched.shared) {
      const fromBox = prevMeasure.boxes[item.from];
      const toBox = nextMeasure.boxes[item.to];
      if (!toBox) continue;
      const x1 = toBox.left + alignDeltaNext;
      const x0 = fromBox ? (liveCaptured ? fromBox.left : fromBox.left + alignDeltaPrev) : x1;
      const startOp = liveCaptured && fromBox && Number.isFinite(fromBox.opacity) ? fromBox.opacity : 1;
      const dx = x0 - x1;
      const node = document.createElement('span');
      node.className = 'otx-glyph is-shared';
      node.textContent = item.char;
      node.style.left = `${x1.toFixed(2)}px`;
      node.style.top = '0px';
      stage.append(node);
      liveGlyphs[item.to] = node;
      if (Math.abs(dx) > 0.25 || startOp < 0.99) {
        animSpecs.push([
          node,
          [
            { opacity: startOp, transform: `translate3d(${dx.toFixed(2)}px, 0, 0)` },
            { opacity: 1, transform: 'translate3d(0, 0, 0)' },
          ],
          { duration, easing: EASE_OUT, fill: 'both' },
        ]);
      }
    }

    // 3) Caracteres nuevos: entran cuando los salientes ya despejaron (sin encimarse)
    const enterDelay = Math.round(duration * 0.26);
    const enterDur = Math.round(duration * 0.74);
    for (const item of matched.entering) {
      const toBox = nextMeasure.boxes[item.to];
      if (!toBox) continue;
      const x1 = toBox.left + alignDeltaNext;
      const node = document.createElement('span');
      node.className = 'otx-glyph is-enter';
      node.textContent = item.char;
      node.style.left = `${x1.toFixed(2)}px`;
      node.style.top = '0px';
      stage.append(node);
      liveGlyphs[item.to] = node;
      animSpecs.push([
        node,
        [
          { opacity: 0, transform: 'translate3d(0, 2px, 0) scale(0.95)' },
          { opacity: 1, transform: 'translate3d(0, 0, 0) scale(1)' },
        ],
        { duration: enterDur, delay: enterDelay, easing: EASE_OUT, fill: 'both' },
      ]);
    }

    // Montar en el DOM vivo ANTES de arrancar las animaciones Web Animations
    el.replaceChildren(sr, stage);
    const anims = animSpecs.map(([node, frames, timing]) => node.animate(frames, timing));

    st.anims = anims;
    st.stage = stage;
    st.liveGlyphs = liveGlyphs;
    st.running = true;
    st.text = target;
    st.glyphs = nextGlyphs;

    st.timer = setTimeout(() => {
      if (activeStates.get(el) === st && st.text === target) {
        cancelElement(el, target);
      }
    }, duration + 48);
  }

  /**
   * Indicador deslizante coordinado para barras de pestañas sin bloquear clics ni foco.
   */
  function syncTabIndicator(container, activeBtn, opts = {}) {
    if (!container) return;
    let ind = container.querySelector(':scope > .otx-tab-indicator');
    if (!activeBtn || !activeBtn.offsetParent) {
      if (ind) {
        ind._otxBtn = null;
        ind.style.opacity = '0';
      }
      return;
    }
    const firstPaint = !ind;
    if (!ind) {
      ind = document.createElement('span');
      ind.className = `otx-tab-indicator ${opts.variant || 'pill'}`;
      ind.setAttribute('aria-hidden', 'true');
      container.classList.add('has-otx-indicator');
      container.prepend(ind);
      if (typeof ResizeObserver === 'function' && !indicatorObservers.has(container)) {
        const ro = new ResizeObserver(() => {
          const cur = ind._otxBtn && ind._otxBtn.isConnected ? ind._otxBtn : null;
          if (cur) syncTabIndicator(container, cur, { ...opts, immediate: true });
        });
        ro.observe(container);
        indicatorObservers.set(container, ro);
      }
    }
    ind._otxBtn = activeBtn;
    const left = activeBtn.offsetLeft;
    const width = activeBtn.offsetWidth;
    const top = opts.variant === 'underline' ? (activeBtn.offsetTop + activeBtn.offsetHeight - 2) : activeBtn.offsetTop;
    const height = opts.variant === 'underline' ? 2 : activeBtn.offsetHeight;
    const instant = firstPaint || !!opts.immediate || !enabled || isReducedMotion();
    ind.classList.toggle('is-instant', instant);
    ind.style.opacity = '1';
    ind.style.width = `${width}px`;
    ind.style.height = `${height}px`;
    ind.style.transform = `translate3d(${left}px, ${top}px, 0)`;
    if (instant) {
      void ind.offsetWidth;
      ind.classList.remove('is-instant');
    }
  }

  function disposeAll() {
    cancelAll();
    activeStates.clear();
    for (const ro of indicatorObservers.values()) {
      try { ro.disconnect(); } catch {}
    }
    indicatorObservers.clear();
  }

  if (typeof window !== 'undefined') {
    window.addEventListener('beforeunload', disposeAll);
  }

  root.TakiTextTransition = Object.freeze({
    ...pureExports,
    transitionText,
    syncTabIndicator,
    setEnabled,
    isEnabled,
    cancelElement,
    cancelAll,
    disposeAll,
  });
})(globalThis);
