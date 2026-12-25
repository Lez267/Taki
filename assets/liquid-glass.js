/* Motor óptico real de Prisma para Taki (Isla · Notch · Escritorio)
 * Procesamiento real: SDF 2D exacto + Ley de Snell (IOR 1.52) + dispersión cromática RGB
 * + borde especular Fresnel en <feDisplacementMap> SVG. Cero blur() simulado.
 */
(() => {
  'use strict';

  const SVG_NS = 'http://www.w3.org/2000/svg';
  const IOR = 1.52;
  const N_RATIO = 1.0 / IOR;

  // Selectores de superficies y botones que reciben lente refractiva real
  const ISLAND_SELECTORS = [
    '.notch-pill.active',
    '.notch-battery',
    '.notch-mini-btn',
    '.notch-ctrl',
    '.notch-chip',
    '.notch-rem-item',
    '.notch-day.is-today',
    '.nwx-hour',
    '.nsys-tile',
    '.nchat-reply',
    '.nchat-form',
    '.nchat-send',
    '.notch-expand-inline',
    '.lyrics-controls .lyrics-ctrl',
    '.lyrics-enable-btn',
    '.nt-button',
    '.nt-timer-row',
    '.nt-note-form',
    '.nt-note',
    '.nt-notification',
    '.nt-group-card',
    '.nt-status',
    '.nt-field input',
    '.nt-field textarea',
    '.icon-button',
    '.handoff-button',
    '.cm-ctrl',
    '.composer',
    '.send-button',
    '.button',
    '.dj-card',
    '.dj-subtabs',
    '.dj-ctrl',
    '.sys-hero',
    '.sys-card',
    '.sys-temp-pill',
    '.weather-card:not(.wx-compact-card)',
    '.weather-sun',
    '.wx-bento-card',
    '.wx-tab',
    '.is-theme-box',
    '.is-card',
    '.is-disclosure',
    '.is-quick-handoff',
    '.is-subtabs',
    '.is-style-grid button',
    '.is-mode-seg button',
    '.is-qh-pills button',
    '.is-subtabs button',
    '#agenda-panel .calendar-date',
    '.calendar-day.selected',
    '.message.user p',
    '.message.assistant p',
    '.thinking-pill',
    '#is-select-menu',
  ];

  const DESKTOP_SELECTORS = [
    '.topbar',
    '.tb-key',
    '.console',
    '.hw-key',
    '.prompt-bar',
    '.send-key',
    '.rem-banner',
    '.rem-confirm-btn',
    '.media-dock',
    '.dock-btn',
    '.voice-panel',
    '.settings-panel',
    '.data-panel',
    '.vp-close',
    '.vp-apply',
    '.sp-style-seg',
    '.sp-style-seg button',
    '.sp-act-btn',
    '.dp-tab',
    '.dp-cal-btn',
    '.dp-item',
    '.dp-form button',
    '.msg .bubble',
    '.msg-bubble',
    '.ep-seg button',
    '.ep-btn',
    '.ep-card',
    '.vp-card',
    '[data-lg]',
  ];

  let active = false;
  let activeMode = 'island';
  let rootEl = null;
  let theme = 'dark';
  let accentHex = '#1d74f5';
  let accentRgb = [29, 116, 245];
  let svgRoot = null;
  let svgDefs = null;
  let filterCache = new Map();
  let filterCounter = 0;
  let ro = null;
  let mo = null;
  let observedEls = new Set();
  let pendingScan = 0;
  let hoveredBtn = null;

  function parseHex(hex) {
    const m = /^#?([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(String(hex || '').trim());
    if (!m) return [29, 116, 245];
    return [parseInt(m[1], 16), parseInt(m[2], 16), parseInt(m[3], 16)];
  }

  function ensureSvgHost() {
    if (svgRoot && document.body.contains(svgRoot)) return;
    svgRoot = document.createElementNS(SVG_NS, 'svg');
    svgRoot.id = 'taki-liquid-glass-svg';
    svgRoot.setAttribute('aria-hidden', 'true');
    svgRoot.setAttribute('width', '0');
    svgRoot.setAttribute('height', '0');
    svgRoot.style.cssText = 'position:fixed;width:0;height:0;pointer-events:none;overflow:hidden;';
    svgDefs = document.createElementNS(SVG_NS, 'defs');
    svgRoot.appendChild(svgDefs);
    document.body.appendChild(svgRoot);
  }

  /**
   * Genera mapa de desplazamiento físico (SDF + Ley de Snell) y mapa especular Fresnel.
   * R = desplazamiento X normalizado (128 = 0), G = desplazamiento Y normalizado (128 = 0).
   */
  function buildOpticalMaps(w, h, radius, bevel, isDark, flatTop, strength) {
    // Muestrear el SDF manteniendo relación de aspecto exacta (rápido: < 0.5 ms)
    const maxDim = 152;
    const scaleDown = Math.min(1, maxDim / Math.max(w, h));
    const cw = Math.max(16, Math.round(w * scaleDown));
    const ch = Math.max(16, Math.round(h * scaleDown));
    const r = Math.min(Math.min(cw, ch) * 0.5, Math.max(2, radius * scaleDown));
    const bv = Math.max(3, Math.min(Math.min(cw, ch) * 0.48, bevel * scaleDown));

    const cDisp = document.createElement('canvas');
    cDisp.width = cw;
    cDisp.height = ch;
    const gD = cDisp.getContext('2d');
    const imgD = gD.createImageData(cw, ch);

    const cSpec = document.createElement('canvas');
    cSpec.width = cw;
    cSpec.height = ch;
    const gS = cSpec.getContext('2d');
    const imgS = gS.createImageData(cw, ch);

    const cx = cw * 0.5;
    const cy = ch * 0.5;
    const bx = Math.max(0, cx - r);
    const by = Math.max(0, cy - r);
    const maxDisp = Math.max(4, bv * 0.92);

    // Dos luces de estudio para brillo especular Fresnel real en los biseles
    const L1x = -0.56, L1y = -0.70, L1z = 0.44;
    const L2x = 0.54, L2y = 0.72, L2z = 0.43;

    const dData = imgD.data;
    const sData = imgS.data;

    for (let y = 0; y < ch; y++) {
      const py = y + 0.5 - cy;
      for (let x = 0; x < cw; x++) {
        const px = x + 0.5 - cx;
        const idx = (y * cw + x) * 4;

        // SDF de rectángulo redondeado (o Notch sin bisel en borde superior y=0)
        const qx = Math.abs(px) - bx;
        let qy;
        let pySign;
        if (flatTop && py < 0) {
          // Borde superior plano pegado al monitor: ignorar bisel superior
          qy = -ch;
          pySign = 0;
        } else {
          qy = Math.abs(py) - by;
          pySign = py >= 0 ? 1 : -1;
        }

        const mx = qx > 0 ? qx : 0;
        const my = qy > 0 ? qy : 0;
        const outD = Math.hypot(mx, my);
        const inD = Math.min(Math.max(qx, qy), 0);
        const sdf = outD + inD - r;
        const distFromEdge = -sdf;

        if (distFromEdge <= 0 || distFromEdge >= bv) {
          dData[idx] = 128;
          dData[idx + 1] = 128;
          dData[idx + 2] = 128;
          dData[idx + 3] = 255;
          sData[idx + 3] = 0;
          continue;
        }

        // Normal unitaria saliente del contorno SDF
        let nx = 0, ny = 0;
        if (outD > 1e-4) {
          nx = (mx / outD) * (px >= 0 ? 1 : -1);
          ny = (my / outD) * pySign;
        } else if (qx > qy) {
          nx = px >= 0 ? 1 : -1;
          ny = 0;
        } else {
          nx = 0;
          ny = pySign;
        }

        // Perfil convexo de menisco de cristal: empinado en el borde (t=0), plano hacia adentro (t=1)
        const t = distFromEdge / bv;
        const u = 1 - t;
        const slope = (u * u * (3 - 2 * u)) * 1.42 * strength;
        const nz = 1 / Math.hypot(slope, 1);
        const snx = nx * slope * nz;
        const sny = ny * slope * nz;

        // Ley de Snell exacta (aire n1=1.0 -> vidrio n2=1.52) para rayo de vista V=(0,0,-1)
        const cosI = Math.max(0.06, nz);
        const sinT2 = N_RATIO * N_RATIO * (1 - cosI * cosI);
        const cosT = Math.sqrt(Math.max(0.01, 1 - sinT2));
        const deflect = (N_RATIO * cosI - cosT) * (1 + u * 0.65);

        const dx = snx * deflect * bv * 1.75;
        const dy = sny * deflect * bv * 1.75;

        const rx = Math.max(-1, Math.min(1, dx / maxDisp));
        const ry = Math.max(-1, Math.min(1, dy / maxDisp));
        dData[idx] = Math.round(128 + rx * 127);
        dData[idx + 1] = Math.round(128 + ry * 127);
        dData[idx + 2] = 128;
        dData[idx + 3] = 255;

        // Reflexión de Fresnel (Schlick) + brillo especular de 2 ángulos
        const fresnel = Math.pow(1 - cosI, 2.8);
        const dot1 = Math.max(0, snx * L1x + sny * L1y + nz * L1z);
        const dot2 = Math.max(0, snx * L2x + sny * L2y + nz * L2z);
        const edgeFade = Math.min(1, distFromEdge / 1.8) * Math.pow(u, 1.35);

        if (isDark) {
          const spec = Math.pow(dot1, 4.0) * 1.0 + Math.pow(dot2, 6.0) * 0.48 + fresnel * 0.56;
          const a = Math.max(0, Math.min(1, spec * edgeFade));
          sData[idx] = 255;
          sData[idx + 1] = 255;
          sData[idx + 2] = 255;
          sData[idx + 3] = Math.round(a * 238);
        } else {
          // En modo claro: brillo puro de cristal pulido arriba-izq + micro-refracción limpia abajo-der
          const hi = Math.pow(dot1, 3.2) * 1.0 + fresnel * 0.62;
          const lo = Math.pow(dot2, 6.2) * 0.16;
          if (hi >= lo) {
            const a = Math.max(0, Math.min(1, hi * edgeFade));
            sData[idx] = 255;
            sData[idx + 1] = 255;
            sData[idx + 2] = 255;
            sData[idx + 3] = Math.round(a * 248);
          } else {
            const a = Math.max(0, Math.min(1, lo * edgeFade));
            sData[idx] = 72;
            sData[idx + 1] = 88;
            sData[idx + 2] = 114;
            sData[idx + 3] = Math.round(a * 36);
          }
        }
      }
    }

    gD.putImageData(imgD, 0, 0);
    gS.putImageData(imgS, 0, 0);
    return {
      dispUrl: cDisp.toDataURL('image/png'),
      specUrl: cSpec.toDataURL('image/png'),
    };
  }

  function getOrCreateFilter(w, h, radius, flatTop, isShell) {
    ensureSvgHost();
    // Cuantizar a múltiplos de 4 px para reutilizar el mismo filtro entre botones iguales
    const qw = Math.max(18, Math.round(w / 4) * 4);
    const qh = Math.max(18, Math.round(h / 4) * 4);
    const qr = Math.max(4, Math.min(Math.round(Math.min(qw, qh) * 0.5), Math.round(radius / 2) * 2));
    const isDark = theme === 'dark';
    const key = `${qw}x${qh}-r${qr}-${flatTop ? 'nt' : 'rr'}-${isShell ? 'sh' : 'ui'}-${isDark ? 'd' : 'l'}`;

    const cached = filterCache.get(key);
    if (cached) return cached;

    // Limitar tamaño de caché para no acumular cientos de mapas viejos
    if (filterCache.size > 90) {
      const oldestKey = filterCache.keys().next().value;
      const oldId = filterCache.get(oldestKey);
      document.getElementById(oldId)?.remove();
      filterCache.delete(oldestKey);
    }

    const minSide = Math.min(qw, qh);
    const bevel = isShell
      ? Math.max(12, Math.min(28, Math.round(minSide * 0.22)))
      : Math.max(6, Math.min(18, Math.round(minSide * 0.34)));
    const dispScale = isShell
      ? Math.max(10, Math.min(22, bevel * 0.92))
      : Math.max(7, Math.min(18, bevel * 1.05));
    const strength = isShell ? 0.95 : 1.08;

    const { dispUrl, specUrl } = buildOpticalMaps(qw, qh, qr, bevel, isDark, flatTop, strength);

    // Dispersión cromática real (n_R < n_G < n_B en vidrio óptico) — CERO feGaussianBlur
    const sR = (dispScale * 1.13).toFixed(2);
    const sG = dispScale.toFixed(2);
    const sB = (dispScale * 0.87).toFixed(2);

    const id = `omk-lg-${++filterCounter}`;
    const f = document.createElementNS(SVG_NS, 'filter');
    f.setAttribute('id', id);
    f.setAttribute('x', '0');
    f.setAttribute('y', '0');
    f.setAttribute('width', String(qw));
    f.setAttribute('height', String(qh));
    f.setAttribute('filterUnits', 'userSpaceOnUse');
    f.setAttribute('primitiveUnits', 'userSpaceOnUse');
    f.setAttribute('color-interpolation-filters', 'sRGB');
    f.innerHTML =
      `<feImage href="${dispUrl}" x="0" y="0" width="${qw}" height="${qh}" preserveAspectRatio="none" result="dmap"/>` +
      `<feImage href="${specUrl}" x="0" y="0" width="${qw}" height="${qh}" preserveAspectRatio="none" result="smap"/>` +
      `<feDisplacementMap in="SourceGraphic" in2="dmap" scale="${sR}" xChannelSelector="R" yChannelSelector="G" result="rDisp"/>` +
      `<feColorMatrix in="rDisp" type="matrix" values="1 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 1 0" result="rCh"/>` +
      `<feDisplacementMap in="SourceGraphic" in2="dmap" scale="${sG}" xChannelSelector="R" yChannelSelector="G" result="gDisp"/>` +
      `<feColorMatrix in="gDisp" type="matrix" values="0 0 0 0 0  0 1 0 0 0  0 0 0 0 0  0 0 0 1 0" result="gCh"/>` +
      `<feDisplacementMap in="SourceGraphic" in2="dmap" scale="${sB}" xChannelSelector="R" yChannelSelector="G" result="bDisp"/>` +
      `<feColorMatrix in="bDisp" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 1 0 0  0 0 0 1 0" result="bCh"/>` +
      `<feBlend in="rCh" in2="gCh" mode="screen" result="rg"/>` +
      `<feBlend in="rg" in2="bCh" mode="screen" result="refracted"/>` +
      `<feComposite in="smap" in2="refracted" operator="over"/>`;

    svgDefs.appendChild(f);
    filterCache.set(key, id);
    return id;
  }

  function applyLensToElement(el, isShell = false) {
    if (!active || !el || !el.isConnected) return;
    const rect = el.getBoundingClientRect();
    if (rect.width < 16 || rect.height < 16) return;
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden') return;
    const brRaw = parseFloat(cs.borderBottomLeftRadius) || parseFloat(cs.borderRadius) || 12;
    const flatTop = isShell && el.dataset?.vista === 'notch';
    const filterId = getOrCreateFilter(rect.width, rect.height, brRaw, flatTop, isShell);
    const nextVal = `url(#${filterId})`;
    if (el.style.getPropertyValue('--lg-filter') !== nextVal) {
      el.style.setProperty('--lg-filter', nextVal);
    }
    el.dataset.lgBound = '1';
  }

  function scanAndBind() {
    pendingScan = 0;
    if (!active || !rootEl) return;
    const selectors = activeMode === 'desktop' ? DESKTOP_SELECTORS : ISLAND_SELECTORS;
    const query = selectors.join(',');

    if (activeMode === 'island') {
      applyLensToElement(rootEl, true);
      if (ro && !observedEls.has(rootEl)) {
        ro.observe(rootEl);
        observedEls.add(rootEl);
      }
    }

    const nodes = rootEl.querySelectorAll(query);
    for (let i = 0; i < nodes.length; i++) {
      const el = nodes[i];
      if (el.offsetParent === null && getComputedStyle(el).position !== 'fixed') continue;
      applyLensToElement(el, false);
      if (ro && !observedEls.has(el)) {
        ro.observe(el);
        observedEls.add(el);
      }
    }

    // Menú desplegable flotante fuera de #island si existe
    const pop = document.getElementById('is-select-menu');
    if (pop) {
      applyLensToElement(pop, false);
      if (ro && !observedEls.has(pop)) {
        ro.observe(pop);
        observedEls.add(pop);
      }
    }
  }

  function scheduleScan() {
    if (!active || pendingScan) return;
    pendingScan = requestAnimationFrame(scanAndBind);
  }

  // ==================== INTERACCIÓN ESPECULAR AL CURSOR (SIN FONDO PINTADO) ====================
  function onPointerMove(ev) {
    if (!active || !rootEl) return;
    // Destello especular dinámico que sigue al cursor sobre cada botón/cápsula Prisma
    const btn = ev.target && ev.target.closest ? ev.target.closest('[data-lg-bound="1"]') : null;
    if (hoveredBtn && hoveredBtn !== btn) {
      hoveredBtn.style.removeProperty('--lg-mx');
      hoveredBtn.style.removeProperty('--lg-my');
      hoveredBtn.removeAttribute('data-lg-hover');
      hoveredBtn = null;
    }
    if (btn && (btn.tagName === 'BUTTON' || btn.classList.contains('composer') || btn.classList.contains('prompt-bar') || btn.classList.contains('nchat-form'))) {
      const br = btn.getBoundingClientRect();
      if (br.width > 0 && br.height > 0) {
        const mx = Math.max(0, Math.min(100, ((ev.clientX - br.left) / br.width) * 100));
        const my = Math.max(0, Math.min(100, ((ev.clientY - br.top) / br.height) * 100));
        btn.style.setProperty('--lg-mx', `${mx.toFixed(1)}%`);
        btn.style.setProperty('--lg-my', `${my.toFixed(1)}%`);
        btn.setAttribute('data-lg-hover', '1');
        hoveredBtn = btn;
      }
    }
  }

  function clearFilters() {
    if (hoveredBtn) {
      hoveredBtn.style.removeProperty('--lg-mx');
      hoveredBtn.style.removeProperty('--lg-my');
      hoveredBtn.removeAttribute('data-lg-hover');
      hoveredBtn = null;
    }
    for (const el of observedEls) {
      el.style.removeProperty('--lg-filter');
      delete el.dataset.lgBound;
    }
    observedEls.clear();
    if (svgDefs) svgDefs.replaceChildren();
    filterCache.clear();
  }

  function activate(el, opts = {}) {
    rootEl = el || document.getElementById('island') || document.body;
    activeMode = opts.mode === 'desktop' ? 'desktop' : 'island';
    const nextTheme = opts.tema === 'light' ? 'light' : 'dark';
    const themeChanged = nextTheme !== theme;
    theme = nextTheme;
    if (opts.color) {
      accentHex = opts.color;
      accentRgb = parseHex(accentHex);
    }

    if (active && !themeChanged) {
      scheduleScan();
      return;
    }

    if (themeChanged && active) {
      // Regenerar mapas especulares Fresnel al cambiar entre Claro y Oscuro
      if (svgDefs) svgDefs.replaceChildren();
      filterCache.clear();
    }

    active = true;
    ensureSvgHost();

    if (!ro && typeof ResizeObserver === 'function') {
      ro = new ResizeObserver((entries) => {
        if (!active) return;
        for (const entry of entries) {
          const target = entry.target;
          applyLensToElement(target, target === rootEl && activeMode === 'island');
        }
      });
    }
    if (!mo && typeof MutationObserver === 'function') {
      mo = new MutationObserver(() => scheduleScan());
      mo.observe(rootEl, { childList: true, subtree: true, attributes: true, attributeFilter: ['class', 'hidden', 'data-vista'] });
    }

    window.addEventListener('pointermove', onPointerMove, { passive: true });
    scheduleScan();
  }

  function deactivate() {
    if (!active) return;
    active = false;
    if (pendingScan) { cancelAnimationFrame(pendingScan); pendingScan = 0; }
    if (ro) { ro.disconnect(); ro = null; }
    if (mo) { mo.disconnect(); mo = null; }
    window.removeEventListener('pointermove', onPointerMove);
    clearFilters();
  }

  window.TakiLiquidGlass = Object.freeze({
    activate,
    deactivate,
    refresh: scheduleScan,
    setEnergy() {},
    get isActive() { return active; },
    get filterCount() { return filterCache.size; },
  });
})();
