/* Motor de temas compartidos (5 diseños + Claro/Oscuro + Color libre) y Logo Taki animado para la Isla */
(() => {
  'use strict';

  const demo = new URLSearchParams(location.search).get('demo') === '1';
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const ESTILOS = ['studio', 'apple', 'material3', 'doodles', 'astryx', 'liquid'];
  const SWATCHES = ['#2e8b57', '#1d74f5', '#7c4dff', '#e85d35', '#e5a000', '#e11d74'];

  const island = document.getElementById('island');
  if (!island) return;

  const state = {
    estilo: 'astryx',
    tema: 'dark',
    color: '#1d74f5',
    intensidad: 75,
    opacidad: 100,
    transparencia_modo: 'fondo',
    transicion_tarjetas: 'deslizar',
    transicion_texto: true,
  };

  // ==================== COLOR & TOKENS DINÁMICOS ====================
  function hexToHsl(hex) {
    const clean = /^#[0-9a-fA-F]{6}$/.test(hex || '') ? hex : '#1d74f5';
    const r = parseInt(clean.slice(1, 3), 16) / 255;
    const g = parseInt(clean.slice(3, 5), 16) / 255;
    const b = parseInt(clean.slice(5, 7), 16) / 255;
    const max = Math.max(r, g, b), min = Math.min(r, g, b);
    let h = 0, s = 0, l = (max + min) / 2;
    if (max !== min) {
      const d = max - min;
      s = l > 0.5 ? d / (2 - max - min) : d / (max + min);
      if (max === r) h = ((g - b) / d + (g < b ? 6 : 0)) / 6;
      else if (max === g) h = ((b - r) / d + 2) / 6;
      else h = ((r - g) / d + 4) / 6;
    }
    return [Math.round(h * 360), Math.round(s * 100), Math.round(l * 100)];
  }
  function hslToRgb(h, s, l) {
    s /= 100; l /= 100;
    const k = (n) => (n + h / 30) % 12;
    const a = s * Math.min(l, 1 - l);
    const f = (n) => l - a * Math.max(-1, Math.min(k(n) - 3, Math.min(9 - k(n), 1)));
    return [Math.round(f(0) * 255), Math.round(f(8) * 255), Math.round(f(4) * 255)];
  }
  const rgb = (c) => `rgb(${c[0]}, ${c[1]}, ${c[2]})`;
  const rgba = (c, a) => `rgba(${c[0]}, ${c[1]}, ${c[2]}, ${a})`;
  function parseRgb(str) {
    const s = String(str || '').trim();
    if (/^#[0-9a-fA-F]{6}$/.test(s)) {
      return [parseInt(s.slice(1, 3), 16), parseInt(s.slice(3, 5), 16), parseInt(s.slice(5, 7), 16), 1];
    }
    const m = s.match(/^rgba?\(\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)(?:\s*,\s*([\d.]+))?\s*\)$/i);
    if (m) return [Number(m[1]), Number(m[2]), Number(m[3]), m[4] !== undefined ? Number(m[4]) : 1];
    return null;
  }
  function withAlpha(colorStr, alpha) {
    const p = parseRgb(colorStr);
    if (!p) return colorStr;
    const a = Math.max(0.05, Math.min(1, alpha));
    return `rgba(${Math.round(p[0])}, ${Math.round(p[1])}, ${Math.round(p[2])}, ${a.toFixed(2)})`;
  }
  function contrastText(c) {
    const lin = c.map((v) => { const x = v / 255; return x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4; });
    return (0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]) > 0.34 ? '#0c0e0d' : '#ffffff';
  }

  function setVar(k, v) { island.style.setProperty(k, v); }

  function aplicarTokens() {
    const dark = state.tema !== 'light';
    const [h, baseS] = hexToHsl(state.color);
    const v = Math.max(0, Math.min(100, Number(state.intensidad) || 0)) / 100;
    const satSeed = Math.max(baseS, 20);
    const sPri = Math.round(Math.min(98, satSeed * (0.15 + v * 0.95)));

    island.dataset.style = state.estilo;
    island.dataset.theme = state.tema;
    island.dataset.cardFx = state.transicion_tarjetas;
    island.dataset.opacityMode = state.transparencia_modo;
    island.dataset.textTransition = String(state.transicion_texto !== false);
    window.TakiTextTransition?.setEnabled?.(state.transicion_texto !== false);
    document.documentElement.style.colorScheme = dark ? 'dark' : 'light';

    const acc = hslToRgb(h, sPri, dark ? Math.round(54 - v * 4) : Math.round(45 + v * 3));
    const acc2 = hslToRgb((h + 14) % 360, Math.min(100, sPri + 6), dark ? Math.round(67 - v * 3) : Math.round(56 + v * 2));
    const deep = hslToRgb((h + 348) % 360, sPri, 34);

    setVar('--it-accent', rgb(acc));
    setVar('--it-accent-2', rgb(acc2));
    setVar('--it-accent-deep', rgb(deep));
    setVar('--it-on-accent', contrastText(acc));
    setVar('--it-accent-soft', rgba(acc, dark ? (0.18 + v * 0.14).toFixed(2) : (0.11 + v * 0.10).toFixed(2)));
    setVar('--it-aura', rgba(acc, dark ? (0.14 + v * 0.18).toFixed(2) : (0.09 + v * 0.12).toFixed(2)));

    if (state.estilo === 'material3') {
      const sCont = Math.round(Math.min(95, satSeed * (0.12 + v * 0.88)));
      const sSec = Math.round(Math.min(72, satSeed * (0.08 + v * 0.56)));
      const sSurf = Math.round(Math.min(34, satSeed * (0.03 + v * 0.28)));
      const pri = hslToRgb(h, sPri, dark ? Math.round(74 - v * 12) : Math.round(42 + v * 4));
      const pCont = hslToRgb(h, sCont, dark ? Math.round(32 + v * 14) : Math.round(88 - v * 16));
      const sContC = hslToRgb(h, sSec, dark ? Math.round(24 + v * 6) : Math.round(89 - v * 9));
      const sLow = hslToRgb(h, sSurf, dark ? 11 : 95);
      const sHigh = hslToRgb(h, sSurf, dark ? 18 : 90);
      const onSurf = hslToRgb(h, Math.min(18, sSurf), dark ? 91 : 11);
      const onVar = hslToRgb(h, Math.min(22, sSurf), dark ? 74 : 30);
      const outVar = hslToRgb(h, Math.min(24, sSurf), dark ? 30 : 76);

      setVar('--it-surface', rgb(sLow));
      setVar('--it-surface-2', rgb(sHigh));
      setVar('--it-border', rgb(outVar));
      setVar('--it-ink', rgb(onSurf));
      setVar('--it-ink-2', rgb(onVar));
      setVar('--it-ink-3', rgb(onVar));
      setVar('--it-accent', rgb(pri));
      setVar('--it-accent-2', rgb(pri));
      setVar('--it-on-accent', contrastText(pri));
      setVar('--it-btn-bg', rgb(pri));
      setVar('--it-btn-ink', contrastText(pri));
      setVar('--it-msg-ai', rgb(sHigh));
      setVar('--it-msg-user', rgb(pCont));
      setVar('--it-msg-user-ink', contrastText(pCont));
      setVar('--md-primary', rgb(pri));
      setVar('--md-primary-container', rgb(pCont));
      setVar('--md-on-primary-container', contrastText(pCont));
      setVar('--md-secondary-container', rgb(sContC));
      setVar('--md-outline-var', rgb(outVar));
    } else if (state.estilo === 'doodles') {
      const tintS = Math.round(Math.min(96, satSeed * (0.16 + v * 0.90)));
      const tint = hslToRgb(h, tintS, dark ? Math.round(68 - v * 8) : Math.round(85 - v * 15));
      setVar('--it-surface', dark ? '#1e1e1b' : '#fbfaf6');
      setVar('--it-surface-2', dark ? '#272723' : '#ffffff');
      setVar('--it-border', dark ? 'rgba(234,230,216,0.72)' : '#23211d');
      setVar('--it-ink', dark ? '#f3f1e8' : '#1c1b18');
      setVar('--it-ink-2', dark ? '#bbb7aa' : '#58544b');
      setVar('--it-ink-3', dark ? '#8a8579' : '#837e73');
      setVar('--it-btn-bg', rgb(tint));
      setVar('--it-btn-ink', contrastText(tint));
      setVar('--it-msg-ai', dark ? '#171715' : '#ffffff');
      setVar('--it-msg-user', rgba(tint, dark ? 0.24 : 0.42));
      setVar('--it-msg-user-ink', dark ? '#f3f1e8' : '#1c1b18');
      setVar('--it-shadow', dark ? '4px 4px 0 rgba(0,0,0,0.48)' : '4px 4px 0 rgba(35,33,29,0.18)');
      setVar('--doodle-line', dark ? '#eae6d8' : '#23211d');
      setVar('--doodle-line-soft', dark ? 'rgba(234,230,216,0.34)' : 'rgba(35,33,29,0.28)');
      setVar('--doodle-tint', rgb(tint));
      setVar('--doodle-tint-ink', contrastText(tint));
      setVar('--doodle-wash', rgba(tint, dark ? (0.18 + v * 0.14).toFixed(2) : (0.30 + v * 0.24).toFixed(2)));
      setVar('--doodle-piece-fill', dark ? '#242420' : '#ffffff');
      setVar('--doodle-shadow', dark ? 'rgba(0,0,0,0.48)' : 'rgba(35,33,29,0.18)');
    } else if (state.estilo === 'apple') {
      const g1 = hslToRgb((h + 335) % 360, Math.min(100, sPri + 6), dark ? 68 : 54);
      const g3 = hslToRgb((h + 36) % 360, Math.min(100, sPri + 5), dark ? 66 : 52);
      const g4 = hslToRgb((h + 84) % 360, Math.min(96, sPri + 4), dark ? 64 : 52);
      setVar('--it-surface', dark ? 'rgba(22, 23, 28, 0.64)' : 'rgba(248, 250, 254, 0.70)');
      setVar('--it-surface-2', dark ? 'rgba(255, 255, 255, 0.11)' : 'rgba(255, 255, 255, 0.58)');
      setVar('--it-border', dark ? 'rgba(255, 255, 255, 0.24)' : 'rgba(255, 255, 255, 0.80)');
      setVar('--it-ink', dark ? '#f5f5f7' : '#141416');
      setVar('--it-ink-2', dark ? '#c4c4ca' : '#4a4a50');
      setVar('--it-ink-3', dark ? '#98989f' : '#74747a');
      setVar('--it-msg-ai', dark ? 'rgba(255, 255, 255, 0.12)' : 'rgba(255, 255, 255, 0.66)');
      setVar('--it-shadow', dark
        ? '0 8px 20px rgba(0, 0, 0, 0.30), inset 0 1px 0 rgba(255, 255, 255, 0.32), inset 0 -0.75px 0 rgba(255, 255, 255, 0.10)'
        : '0 6px 18px rgba(15, 23, 42, 0.13), 0 0 0 0.75px rgba(15, 23, 42, 0.10), inset 0 1.2px 0 rgba(255, 255, 255, 0.98), inset 0 -0.75px 0 rgba(255, 255, 255, 0.55)');
      setVar('--ap-g1', rgb(g1));
      setVar('--ap-g2', rgb(acc));
      setVar('--ap-g3', rgb(g3));
      setVar('--ap-g4', rgb(g4));
      setVar('--ap-chev-a', dark ? '#f5f5f7' : '#2c2c2e');
      setVar('--ap-chev-b', dark ? '#a1a1a6' : '#141416');
      setVar('--ap-sq-top', dark ? 'rgba(255,255,255,0.09)' : 'rgba(255,255,255,0.98)');
      setVar('--ap-sq-bot', dark ? 'rgba(255,255,255,0.03)' : 'rgba(242,243,247,0.92)');
      setVar('--ap-sq-edge-a', dark ? 'rgba(255,255,255,0.34)' : 'rgba(255,255,255,0.96)');
      setVar('--ap-sq-edge-b', dark ? 'rgba(255,255,255,0.06)' : 'rgba(0,0,0,0.08)');
      setVar('--it-btn-bg', rgb(acc));
      setVar('--it-btn-ink', contrastText(acc));
      setVar('--it-msg-user', rgb(acc));
      setVar('--it-msg-user-ink', contrastText(acc));
    } else if (state.estilo === 'liquid') {
      const g1 = hslToRgb((h + 320) % 360, Math.min(100, sPri + 10), dark ? 72 : 52);
      const g3 = hslToRgb((h + 44) % 360, Math.min(100, sPri + 8), dark ? 68 : 48);
      const g4 = hslToRgb((h + 150) % 360, Math.min(96, sPri + 6), dark ? 66 : 48);
      setVar('--it-surface', dark ? 'rgba(14, 18, 28, 0.42)' : 'rgba(244, 248, 255, 0.54)');
      setVar('--it-surface-2', dark ? 'rgba(255, 255, 255, 0.08)' : 'rgba(255, 255, 255, 0.34)');
      setVar('--it-border', dark ? 'rgba(255, 255, 255, 0.28)' : 'rgba(255, 255, 255, 0.85)');
      setVar('--it-ink', dark ? '#f7f9ff' : '#0f1420');
      setVar('--it-ink-2', dark ? '#cfd7e6' : '#334155');
      setVar('--it-ink-3', dark ? '#9aa6bd' : '#5b687c');
      setVar('--it-msg-ai', dark ? 'rgba(255, 255, 255, 0.10)' : 'rgba(255, 255, 255, 0.42)');
      setVar('--it-shadow', 'none');
      setVar('--ap-g1', rgb(g1));
      setVar('--ap-g2', rgb(acc));
      setVar('--ap-g3', rgb(g3));
      setVar('--ap-g4', rgb(g4));
      setVar('--it-btn-bg', rgb(acc));
      setVar('--it-btn-ink', contrastText(acc));
      setVar('--it-msg-user', rgba(acc, dark ? 0.52 : 0.72));
      setVar('--it-msg-user-ink', '#ffffff');
    } else if (state.estilo === 'studio') {
      setVar('--it-surface', dark ? '#121214' : '#efede7');
      setVar('--it-surface-2', dark ? '#1b1b1f' : '#e2e0d8');
      setVar('--it-border', dark ? '#2d2d33' : '#c6c3b9');
      setVar('--it-ink', dark ? '#efeee9' : '#111113');
      setVar('--it-ink-2', dark ? '#9e9d98' : '#52514d');
      setVar('--it-ink-3', dark ? '#6c6c72' : '#7f7d76');
      setVar('--it-btn-bg', rgb(acc));
      setVar('--it-btn-ink', contrastText(acc));
      setVar('--it-msg-ai', dark ? '#19191d' : '#e5e3db');
      setVar('--it-msg-user', rgb(acc));
      setVar('--it-msg-user-ink', contrastText(acc));
      setVar('--it-shadow', dark ? '0 5px 10px rgba(0,0,0,0.34)' : '0 4px 10px rgba(0,0,0,0.14)');
    } else {
      // Nebula
      setVar('--it-surface', dark ? '#1f1f22' : '#ffffff');
      setVar('--it-surface-2', dark ? '#28292c' : '#f1f4f7');
      setVar('--it-border', dark ? 'rgba(242,244,246,0.11)' : 'rgba(5,54,89,0.11)');
      setVar('--it-ink', dark ? '#dfe2e5' : '#0a1317');
      setVar('--it-ink-2', dark ? '#b0b5bb' : '#445564');
      setVar('--it-ink-3', dark ? '#6f747c' : '#7f8d9b');
      setVar('--it-btn-bg', dark ? '#ffffff' : '#0a1317');
      setVar('--it-btn-ink', dark ? '#0a1317' : '#ffffff');
      setVar('--it-msg-ai', dark ? '#27282c' : '#f1f4f7');
      setVar('--it-msg-user', rgb(acc));
      setVar('--it-msg-user-ink', contrastText(acc));
      setVar('--it-shadow', dark
        ? '0 5px 10px rgba(0,0,0,0.34), 0 1px 2px rgba(0,0,0,0.22)'
        : '0 4px 10px rgba(5,54,89,0.14), 0 1px 2px rgba(5,54,89,0.08)');
      setVar('--ax-chev-a', dark ? '#f3f6fa' : '#1b242c');
      setVar('--ax-chev-b', dark ? '#b9c4d2' : '#0a1317');
      setVar('--ax-chev-rim', dark ? 'rgba(255,255,255,0.42)' : 'rgba(255,255,255,0.24)');
    }

    // Transparencia configurable para todos los estilos visuales (Studio, Frost, Tonal, Boceto, Nebula, Prisma)
    const opPct = Math.max(35, Math.min(100, Number(state.opacidad) || 100));
    const op = opPct / 100;
    const rawSurf = island.style.getPropertyValue('--it-surface').trim();
    const rawSurf2 = island.style.getPropertyValue('--it-surface-2').trim();
    const parsedSurf = parseRgb(rawSurf);
    const parsedSurf2 = parseRgb(rawSurf2);
    if (parsedSurf) {
      setVar('--it-surface-solid', `rgb(${Math.round(parsedSurf[0])}, ${Math.round(parsedSurf[1])}, ${Math.round(parsedSurf[2])})`);
      if (opPct < 100) {
        const surfA = (state.estilo === 'apple' || state.estilo === 'liquid') ? Math.max(0.24, parsedSurf[3] * op) : op;
        const expA = Math.min(0.96, surfA + 0.08);
        setVar('--it-surface', withAlpha(rawSurf, surfA));
        setVar('--it-surface-exp', withAlpha(rawSurf, expA));
      } else {
        // Al leer/configurar, 100% debe ser opaco incluso en temas de cristal.
        // El fondo recogido conserva su alfa y las opacidades menores elegidas
        // por el usuario siguen calculándose en la rama anterior.
        const expA = (state.estilo === 'apple' || state.estilo === 'liquid')
          ? 1
          : parsedSurf[3];
        setVar('--it-surface-exp', withAlpha(rawSurf, expA));
      }
    }
    if (parsedSurf2 && opPct < 100) {
      const cardA = Math.max(0.10, parsedSurf2[3] * Math.min(1, op + 0.10));
      setVar('--it-surface-2', withAlpha(rawSurf2, cardA));
    }
    const isTranslucent = opPct < 100 || state.estilo === 'apple' || state.estilo === 'liquid';
    island.dataset.translucent = String(isTranslucent);
    island.dataset.lowOpacity = String(opPct <= 68);
    if (!dark && opPct <= 68) {
      setVar('--it-ink', '#0f1014');
      setVar('--it-ink-2', '#22232b');
    }
    setVar('--it-whole-opacity', (opPct < 100 ? Math.max(0.32, op) : 0.78).toFixed(2));

    if (window.TakiLiquidGlass) {
      if (state.estilo === 'liquid') {
        window.TakiLiquidGlass.activate(island, { mode: 'island', tema: state.tema, color: state.color });
      } else {
        window.TakiLiquidGlass.deactivate();
      }
    }

    renderEmblem();
    syncCompactAvatar();
    syncControlsUI();
  }

  // ==================== EMBLEMA ESTRELLA CROMO + ÓRBITA ELÁSTICA (UNIFICADO) ====================
  const avatarSlot = document.querySelector('#avatar-button .avatar');
  let voiceEnv = [];
  let voiceFps = 25;
  let voiceStart = 0;
  let isState = 'reposo';
  let starEngine = null;

  // Conservamos animSt para compatibilidad con motionAPI / bindTactileSprings sin errores
  const animSt = {
    spread: 0, leftX: 0, rightX: 0, leftY: 0, rightY: 0,
    leftRot: 0, rightRot: 0, leftScale: 1, rightScale: 1,
    centerScaleX: 1, centerScaleY: 1, emblemRot: 0, emblemScale: 1,
    ringAdd: 0, cometAdd: 0, ringScale: 0, auraBoost: 0, burst: 0,
  };

  function nivelVoz() {
    if (isState !== 'hablando' || !voiceEnv.length) return 0;
    const elapsed = (performance.now() - voiceStart) / 1000;
    if (elapsed < 0) return 0;
    const i = Math.floor(elapsed * voiceFps);
    return (i >= 0 && i < voiceEnv.length) ? voiceEnv[i] : 0;
  }

  function ensureStarEngine() {
    if (starEngine || !window.TakiStarEngine) return starEngine;
    starEngine = new window.TakiStarEngine({
      getTelemetry: () => {
        isState = island.dataset.state || 'reposo';
        const audio = window.TakiAudio || null;
        // Si suena música en el equipo y el asistente está en reposo, la estrella baila al ritmo real!
        const effectiveState = (isState === 'reposo' && audio && audio.playing) ? 'musica' : isState;
        return {
          state: effectiveState,
          voice: nivelVoz(),
          audio,
        };
      },
    });
    const optsFull = { mini: false, style: state.estilo, theme: state.tema };
    const optsMini = { mini: true,  style: state.estilo, theme: state.tema };
    if (avatarSlot) starEngine.add(avatarSlot, 'is-main', optsFull);
    const compactSlot = document.getElementById('compact-avatar');
    if (compactSlot) starEngine.add(compactSlot, 'is-cm', optsMini);
    const notchSlot = document.getElementById('notch-avatar');
    if (notchSlot) starEngine.add(notchSlot, 'is-nb', optsMini);
    const shelfSlot = document.getElementById('notch-shelf-avatar');
    if (shelfSlot) starEngine.add(shelfSlot, 'is-ns', optsMini);
    return starEngine;
  }

  function renderEmblem() {
    const eng = ensureStarEngine();
    if (eng) eng.setAppearance(state.estilo, state.tema, `${state.color}:${state.intensidad}`);
  }

  function syncCompactAvatar() {
    const eng = ensureStarEngine();
    if (eng) eng.setAppearance(state.estilo, state.tema, `${state.color}:${state.intensidad}`);
  }

  // Configurar GSAP para monitores de alta tasa (hasta 144 Hz) con aceleración GPU
  if (window.gsap) {
    window.gsap.config({ force3D: true });
    window.gsap.ticker.fps(144);
    window.gsap.ticker.lagSmoothing(0);
  }

  function dispararOnda() {
    if (starEngine) {
      starEngine.triggerEcho(0.64);
      starEngine.triggerGlint(0.68);
    }
  }

  function programarIdleIsla() {
    // Los destellos y giros elásticos ocasionales en reposo los gestiona TakiStarEngine de forma nativa.
  }

  // ==================== BOTÓN RÁPIDO "ESCRITORIO" + CONTROLES EN PESTAÑA DISEÑO ====================
  function mountHandoffButton() {
    const head = island.querySelector('.island-head');
    const voiceBtn = document.getElementById('voice-button');
    if (!head || !voiceBtn || document.getElementById('desktop-handoff-btn')) return;
    const btn = document.createElement('button');
    btn.id = 'desktop-handoff-btn';
    btn.type = 'button';
    btn.className = 'icon-button handoff-button';
    btn.title = 'Pasar el mando al Escritorio';
    btn.setAttribute('aria-label', 'Pasar el mando al Escritorio');
    btn.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/></svg>';
    btn.addEventListener('click', async () => {
      if (demo) return;
      try {
        await fetch('/escritorio', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ vista: 'escritorio' }),
        });
      } catch {}
    });
    head.insertBefore(btn, voiceBtn);
  }

  // ==================== MORPH FLUIDO DE TINTA (GSAP + FILTRO SVG COMPARTIDO) ====================
  const morphTimelines = new WeakMap();
  let inkFilterMounted = false;
  function ensureInkFilter() {
    if (inkFilterMounted || document.getElementById('omk-liquid-ink')) {
      inkFilterMounted = true;
      return;
    }
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('aria-hidden', 'true');
    svg.setAttribute('focusable', 'false');
    svg.className.baseVal = 'omk-ink-defs';
    svg.innerHTML = `<defs><filter id="omk-liquid-ink" x="-60%" y="-60%" width="220%" height="220%" color-interpolation-filters="sRGB"><feComponentTransfer><feFuncA type="linear" slope="15" intercept="-6.4"/></feComponentTransfer></filter></defs>`;
    document.body.append(svg);
    inkFilterMounted = true;
  }

  function morphText(el, nextText, opts = {}) {
    if (!el) return;
    const target = String(nextText ?? '');
    if (window.TakiTextTransition?.transitionText) {
      const ms = opts.duration && opts.duration < 10 ? Math.round(opts.duration * 1000) : (Number(opts.duration) || 235);
      window.TakiTextTransition.transitionText(el, target, { duration: ms });
      return;
    }
    el.textContent = target;
  }

  function initEmptyStateMorph() {
    const phrases = [
      'Menos pendientes, más tiempo para ti.',
      'Tu voz, tu música y tu agenda.',
      'Clima, equipo y recordatorios al instante.',
      'Pídelo hablando o escríbelo aquí.',
    ];
    let idx = 0;
    setInterval(() => {
      if (reducedMotion || document.hidden || !island.classList.contains('expanded')) return;
      if ((island.dataset.tab || 'chat') !== 'chat') return;
      const target = document.querySelector('#messages .empty-state p');
      if (!target || !target.offsetParent) return;
      idx = (idx + 1) % phrases.length;
      morphText(target, phrases[idx], { duration: 0.66, align: 'center', blur: 10 });
    }, 3400);
  }

  let activeFlipStage = null;
  let activeFlipTl = null;
  let hiddenLiveEls = [];
  function restoreHiddenLive() {
    for (const el of hiddenLiveEls) {
      if (el) el.style.visibility = '';
    }
    hiddenLiveEls = [];
  }
  function clearFlipGhost() {
    if (activeFlipTl) { activeFlipTl.kill(); activeFlipTl = null; }
    if (activeFlipStage) { activeFlipStage.remove(); activeFlipStage = null; }
    restoreHiddenLive();
  }
  function cloneWithSafeSvgIds(node, prefix) {
    const clone = node.cloneNode(true);
    clone.removeAttribute('id');
    const idMap = new Map();
    clone.querySelectorAll('[id]').forEach((n) => {
      const old = n.id;
      if (n.closest('svg')) {
        const nextId = prefix + old;
        idMap.set(old, nextId);
        n.id = nextId;
      } else {
        n.removeAttribute('id');
      }
    });
    if (idMap.size) {
      clone.querySelectorAll('[fill],[stroke],[filter],[clip-path]').forEach((shape) => {
        for (const attr of ['fill', 'stroke', 'filter', 'clip-path']) {
          const val = shape.getAttribute(attr);
          if (!val || !val.includes('url(#')) continue;
          let updated = val;
          for (const [oldId, nextId] of idMap) updated = updated.replaceAll(`url(#${oldId})`, `url(#${nextId})`);
          shape.setAttribute(attr, updated);
        }
      });
    }
    return clone;
  }
  function snapshotCompactCard(cardName, prefix) {
    const src = cardName === 'reloj' ? island.querySelector('.island-head') : document.getElementById('compact-deck');
    if (!src || src.hidden) return null;
    const cardEl = document.createElement('div');
    cardEl.className = 'omk-deck-card';
    cardEl.setAttribute('aria-hidden', 'true');
    const clone = cloneWithSafeSvgIds(src, prefix);
    clone.hidden = false;
    clone.style.visibility = 'visible';
    clone.style.margin = '0';
    clone.style.width = '100%';
    clone.style.height = '100%';
    clone.style.transform = 'none';
    clone.style.opacity = '1';
    cardEl.append(clone);
    return cardEl;
  }
  function captureCardGhost(prevCard, _nextCard) {
    if (reducedMotion || !window.gsap || state.transicion_tarjetas !== 'tarjetas_3d') return null;
    clearFlipGhost();
    const outCard = snapshotCompactCard(prevCard, 'omkfa-');
    if (!outCard) return null;
    const nav = document.getElementById('compact-navigation');
    const rootRect = island.getBoundingClientRect();
    const navRect = nav && !nav.hidden ? nav.getBoundingClientRect() : null;
    const stageH = navRect ? Math.max(120, Math.round(navRect.top - rootRect.top)) : Math.max(120, Math.round(rootRect.height - 24));
    return { outCard, stageH };
  }

  // ==================== COREOGRAFÍA GSAP DE ALTA VELOCIDAD (144 FPS) ====================
  let activeExpandTl = null;
  let expandWaitTimer = null;
  let expandResizeHandler = null;
  function cancelExpandAnim() {
    if (expandWaitTimer) { clearTimeout(expandWaitTimer); expandWaitTimer = null; }
    if (expandResizeHandler) { window.removeEventListener('resize', expandResizeHandler); expandResizeHandler = null; }
    if (activeExpandTl) { activeExpandTl.kill(); activeExpandTl = null; }
    island.style.clipPath = '';
    island.style.transform = '';
    island.style.opacity = '';
    const ws = document.getElementById('workspace');
    if (ws) { ws.style.opacity = ''; ws.style.transform = ''; }
    const head = island.querySelector('.island-head');
    if (head) { head.style.opacity = ''; }
  }

  const motionAPI = {
    morphText,
    captureCardGhost,
    animateExpand(isOpen, onCollapseDone) {
      clearFlipGhost();
      cancelExpandAnim();
      if (reducedMotion || !window.gsap) {
        if (!isOpen && typeof onCollapseDone === 'function') onCollapseDone();
        return;
      }
      const gsap = window.gsap;
      const ws = document.getElementById('workspace');
      const head = island.querySelector('.island-head');
      const isPan = island.dataset.vista === 'panorama';
      const isNotch = island.dataset.vista === 'notch';
      const notchBarW = island.classList.contains('has-notch-lyric') ? 348 : 268;
      const cW = isNotch ? notchBarW : (isPan ? 396 : 304);
      const cH = isNotch ? 38 : (isPan ? 174 : 56);
      const cR = isNotch ? 18 : (isPan ? 26 : 29);
      const fullW = Math.max(cW, island.offsetWidth || 600);
      const fullH = Math.max(cH + 40, island.offsetHeight || 571);
      const side = Math.max(0, Math.round((fullW - cW) / 2));
      const bot = Math.max(0, Math.round(fullH - cH));
      const fullR = isPan ? 26 : 28;
      const roundCss = (r) => isNotch ? `0px 0px ${r}px ${r}px` : `${r}px`;

      if (isOpen) {
        dispararOnda();
        // El lienzo Qt ya está a ancho completo (600 px), así que inset(..., side) mide exactamente la cápsula compacta.
        island.style.clipPath = `inset(0px ${side}px ${bot}px ${side}px round ${roundCss(cR)})`;
        island.style.transformOrigin = '50% 0%';
        if (ws) {
          ws.style.opacity = '0';
          ws.style.transform = 'translateY(-8px)';
        }
        if (head) {
          head.style.opacity = '0';
          head.style.transform = 'scale(0.96)';
        }

        const driver = { t: 0 };
        const applyClip = () => {
          const inv = 1 - driver.t;
          const s = (side * inv).toFixed(1);
          const b = (bot * inv).toFixed(1);
          const r = (fullR + (cR - fullR) * inv).toFixed(1);
          island.style.clipPath = `inset(0px ${s}px ${b}px ${s}px round ${roundCss(r)})`;
        };
        applyClip();

        const tl = gsap.timeline({
          onComplete() {
            if (activeExpandTl === tl) activeExpandTl = null;
            island.style.clipPath = '';
            island.style.transform = '';
            island.style.transformOrigin = '';
            if (ws) { ws.style.opacity = ''; ws.style.transform = ''; }
            if (head) { head.style.opacity = ''; head.style.transform = ''; }
          },
        });
        activeExpandTl = tl;
        tl.to(driver, { t: 1, duration: 0.34, ease: 'expo.out', onUpdate: applyClip }, 0);
        tl.fromTo(island, { scale: 0.97 }, { scale: 1, duration: 0.34, ease: 'back.out(1.2)' }, 0);
        if (head) {
          tl.to(head, { opacity: 1, scale: 1, duration: 0.22, ease: 'power3.out' }, 0.08);
        }
        if (ws) {
          tl.to(ws, { opacity: 1, y: 0, duration: 0.24, ease: 'power3.out' }, 0.11);
        }
      } else {
        if (typeof onCollapseDone !== 'function') return;
        // Contraer suavemente hacia la silueta exacta de la cápsula ANTES de encoger el recorte de Qt
        island.style.transformOrigin = '50% 0%';
        const driver = { t: 0 };
        const applyClip = () => {
          const s = (side * driver.t).toFixed(1);
          const b = (bot * driver.t).toFixed(1);
          const r = (fullR + (cR - fullR) * driver.t).toFixed(1);
          island.style.clipPath = `inset(0px ${s}px ${b}px ${s}px round ${roundCss(r)})`;
        };
        applyClip();

        const tl = gsap.timeline({
          onComplete() {
            if (activeExpandTl === tl) activeExpandTl = null;
            island.style.clipPath = '';
            island.style.transform = '';
            island.style.transformOrigin = '';
            if (ws) { ws.style.opacity = ''; ws.style.transform = ''; }
            if (head) { head.style.opacity = ''; head.style.transform = ''; }
            onCollapseDone();
          },
        });
        activeExpandTl = tl;
        if (head) {
          tl.to(head, { opacity: 0, scale: 0.97, duration: 0.11, ease: 'power2.in' }, 0);
        }
        if (ws) {
          tl.to(ws, { opacity: 0, y: -10, duration: 0.12, ease: 'power2.in' }, 0);
        }
        tl.to(driver, { t: 1, duration: 0.25, ease: 'expo.inOut', onUpdate: applyClip }, 0);
        tl.to(island, { scale: 0.985, duration: 0.25, ease: 'power3.inOut' }, 0);
      }
    },
    animateNotchShelf(isOpen, onCloseDone) {
      clearFlipGhost();
      cancelExpandAnim();
      if (reducedMotion || !window.gsap) {
        if (!isOpen && typeof onCloseDone === 'function') onCloseDone();
        return;
      }
      const gsap = window.gsap;
      const shelf = document.getElementById('notch-shelf');
      const body = shelf ? shelf.querySelector('.notch-shelf-body') : null;
      const head = shelf ? shelf.querySelector('.notch-shelf-head') : null;
      const fullW = Math.max(300, island.offsetWidth || 548);
      const fullH = Math.max(80, island.offsetHeight || 190);
      const barW = island.classList.contains('has-notch-lyric') ? 348 : 268;
      const side = Math.max(0, Math.round((fullW - barW) / 2));
      const bot = Math.max(0, Math.round(fullH - 38));

      if (isOpen) {
        dispararOnda();
        island.style.transformOrigin = '50% 0%';
        const driver = { t: 0 };
        const applyClip = () => {
          const inv = 1 - driver.t;
          const s = (side * inv).toFixed(1);
          const b = (bot * inv).toFixed(1);
          const r = (24 - 6 * inv).toFixed(1);
          island.style.clipPath = `inset(0px ${s}px ${b}px ${s}px round 0px 0px ${r}px ${r}px)`;
        };
        applyClip();
        if (head) head.style.opacity = '0';
        if (body) { body.style.opacity = '0'; body.style.transform = 'translateY(-8px)'; }

        const tl = gsap.timeline({
          onComplete() {
            if (activeExpandTl === tl) activeExpandTl = null;
            island.style.clipPath = '';
            island.style.transform = '';
            island.style.transformOrigin = '';
            if (head) head.style.opacity = '';
            if (body) { body.style.opacity = ''; body.style.transform = ''; }
          },
        });
        activeExpandTl = tl;
        tl.to(driver, { t: 1, duration: 0.34, ease: 'expo.out', onUpdate: applyClip }, 0);
        tl.fromTo(island, { scaleY: 0.92, scaleX: 0.96 }, { scaleY: 1, scaleX: 1, duration: 0.36, ease: 'back.out(1.35)' }, 0);
        if (head) tl.to(head, { opacity: 1, duration: 0.20, ease: 'power2.out' }, 0.06);
        if (body) tl.to(body, { opacity: 1, y: 0, duration: 0.24, ease: 'power3.out' }, 0.09);
      } else {
        if (typeof onCloseDone !== 'function') return;
        island.style.transformOrigin = '50% 0%';
        const driver = { t: 0 };
        const applyClip = () => {
          const s = (side * driver.t).toFixed(1);
          const b = (bot * driver.t).toFixed(1);
          const r = (24 - 6 * driver.t).toFixed(1);
          island.style.clipPath = `inset(0px ${s}px ${b}px ${s}px round 0px 0px ${r}px ${r}px)`;
        };
        applyClip();

        const tl = gsap.timeline({
          onComplete() {
            if (activeExpandTl === tl) activeExpandTl = null;
            island.style.clipPath = '';
            island.style.transform = '';
            island.style.transformOrigin = '';
            if (head) head.style.opacity = '';
            if (body) { body.style.opacity = ''; body.style.transform = ''; }
            onCloseDone();
          },
        });
        activeExpandTl = tl;
        if (body) tl.to(body, { opacity: 0, y: -8, duration: 0.11, ease: 'power2.in' }, 0);
        if (head) tl.to(head, { opacity: 0, duration: 0.11, ease: 'power2.in' }, 0);
        tl.to(driver, { t: 1, duration: 0.24, ease: 'expo.inOut', onUpdate: applyClip }, 0);
      }
    },
    animateCollapseLand() {
      if (reducedMotion || !window.gsap) return;
      window.gsap.fromTo(
        island,
        { scale: 0.965, y: -2, transformOrigin: '50% 0%' },
        { scale: 1, y: 0, duration: 0.22, ease: 'back.out(2.1)', overwrite: 'auto', clearProps: 'transform,transformOrigin' }
      );
    },
    animateTab(tabName) {
      if (reducedMotion || !window.gsap) return;
      const gsap = window.gsap;
      const panel = document.getElementById(`${tabName}-panel`);
      if (!panel) return;
      gsap.fromTo(panel, { opacity: 0, y: 6 }, { opacity: 1, y: 0, duration: 0.16, ease: 'power3.out', overwrite: 'auto', clearProps: 'transform,opacity' });
      const items = panel.querySelectorAll('.weather-card, .weather-sun, .wx-bento-card, .calendar, .dj-card, .is-theme-box, .reminder, .message');
      if (items.length) {
        gsap.fromTo(
          Array.from(items).slice(-8),
          { opacity: 0, y: 5, scale: 0.99 },
          { opacity: 1, y: 0, scale: 1, duration: 0.18, stagger: 0.018, ease: 'power2.out', overwrite: 'auto', clearProps: 'transform,opacity' }
        );
      }
    },
    animateCard(cardName, direction, flipInfo = null) {
      if (reducedMotion || !window.gsap) { clearFlipGhost(); return; }
      const gsap = window.gsap;
      const dir = direction === 0 ? 1 : Math.sign(direction);
      const target = cardName === 'reloj' ? island.querySelector('.island-head') : document.getElementById('compact-deck');

      if (state.transicion_tarjetas === 'tarjetas_3d' && flipInfo?.outCard && target) {
        const inCard = snapshotCompactCard(cardName, 'omkfb-');
        if (inCard) {
          const isGlass = island.dataset.translucent === 'true';
          const stage = document.createElement('div');
          stage.className = isGlass ? 'omk-deck-stage is-glass' : 'omk-deck-stage';
          stage.setAttribute('aria-hidden', 'true');
          stage.style.height = `${flipInfo.stageH}px`;

          const outCard = flipInfo.outCard;
          // Ocultar la capa viva durante los ~380ms del giro para cero parpadeos ni dobles logos
          const headEl = island.querySelector('.island-head');
          const deckEl = document.getElementById('compact-deck');
          hiddenLiveEls = [headEl, deckEl].filter(Boolean);
          hiddenLiveEls.forEach((el) => { el.style.visibility = 'hidden'; });

          // En avance: outCard arriba (z=2) se levanta e inclina en 3D; inCard abajo (z=1) sube desde la pila.
          // En retroceso: inCard arriba (z=2) cae en 3D desde arriba; outCard abajo (z=1) se acomoda en la pila.
          const topCard = dir >= 0 ? outCard : inCard;
          const bottomCard = dir >= 0 ? inCard : outCard;
          topCard.classList.add('is-top');
          bottomCard.classList.add('is-bottom');
          topCard.style.zIndex = '2';
          bottomCard.style.zIndex = '1';
          topCard.style.transformOrigin = '50% 50%';
          bottomCard.style.transformOrigin = '50% 100%';

          // Sombra de profundidad en modo sólido (en cristal transparente evitamos oscurecer el vidrio)
          const shade = document.createElement('div');
          shade.className = 'omk-deck-shade';
          if (!isGlass) bottomCard.append(shade);

          stage.append(bottomCard, topCard);
          island.append(stage);
          activeFlipStage = stage;

          // Un solo progreso acoplado (0 -> 1) que sincroniza ambas cartas cuadro por cuadro
          const driver = { p: 0 };
          const applyFrame = () => {
            const p = driver.p;
            if (dir >= 0) {
              const exitY = -114 * p;
              const rot = 20 * p;
              topCard.style.transform = `translate3d(0, ${exitY.toFixed(2)}%, 0) rotateX(${rot.toFixed(2)}deg)`;
              const entry = Math.min(1, p / 0.78);
              const eEase = entry * entry * (3 - 2 * entry);
              const by = 12 * (1 - eEase);
              const bs = 0.945 + 0.055 * eEase;
              bottomCard.style.transform = `translate3d(0, ${by.toFixed(2)}px, 0) scale(${bs.toFixed(4)})`;
              if (isGlass) {
                // En cristal transparente: la carta saliente se desvanece al subir sin flashear opaco
                // y la entrante aparece limpia sobre la misma transparencia exacta de la isla.
                const topOp = p < 0.12 ? 1 : Math.max(0, 1 - (p - 0.12) / 0.76);
                const botOp = Math.min(1, Math.max(0, (p - 0.10) / 0.65));
                topCard.style.opacity = topOp.toFixed(3);
                bottomCard.style.opacity = botOp.toFixed(3);
              } else {
                shade.style.opacity = (0.28 * (1 - eEase)).toFixed(3);
              }
            } else {
              const u = 1 - p;
              const dropY = -114 * u;
              const rot = 20 * u;
              topCard.style.transform = `translate3d(0, ${dropY.toFixed(2)}%, 0) rotateX(${rot.toFixed(2)}deg)`;
              const tuck = Math.min(1, p / 0.82);
              const tEase = tuck * tuck * (3 - 2 * tuck);
              const by = 12 * tEase;
              const bs = 1 - 0.055 * tEase;
              bottomCard.style.transform = `translate3d(0, ${by.toFixed(2)}px, 0) scale(${bs.toFixed(4)})`;
              if (isGlass) {
                const topOp = Math.min(1, Math.max(0, (p - 0.06) / 0.68));
                const botOp = Math.max(0, 1 - p / 0.68);
                topCard.style.opacity = topOp.toFixed(3);
                bottomCard.style.opacity = botOp.toFixed(3);
              } else {
                shade.style.opacity = (0.28 * tEase).toFixed(3);
              }
            }
          };

          applyFrame();
          const tl = gsap.to(driver, {
            p: 1,
            duration: 0.38,
            ease: 'power3.inOut',
            onUpdate: applyFrame,
            onComplete() {
              restoreHiddenLive();
              if (activeFlipStage === stage) activeFlipStage = null;
              stage.remove();
              if (activeFlipTl === tl) activeFlipTl = null;
            },
          });
          activeFlipTl = tl;

          const activeDot = island.querySelector('#compact-navigation button.active');
          if (activeDot) {
            gsap.fromTo(activeDot, { scale: 0.84 }, { scale: 1, duration: 0.18, ease: 'back.out(2)', overwrite: 'auto', clearProps: 'transform' });
          }
          return;
        }
      }

      clearFlipGhost();
      if (target) {
        gsap.fromTo(
          target,
          { opacity: 0.35, x: dir * 18, scale: 0.985 },
          { opacity: 1, x: 0, scale: 1, duration: 0.19, ease: 'power3.out', overwrite: 'auto', clearProps: 'transform,opacity' }
        );
      }
      if (cardName === 'reloj') {
        const av = island.querySelector('#avatar-button .avatar');
        const clk = document.getElementById('clock-face');
        if (av) gsap.fromTo(av, { scale: 0.9, rotation: -6 * dir }, { scale: 1, rotation: 0, duration: 0.24, ease: 'back.out(1.6)', overwrite: 'auto', clearProps: 'transform' });
        if (clk && !clk.hidden) gsap.fromTo(clk, { opacity: 0, y: 4 }, { opacity: 1, y: 0, duration: 0.17, delay: 0.02, ease: 'power3.out', overwrite: 'auto', clearProps: 'transform,opacity' });
      } else if (cardName === 'musica') {
        const sym = island.querySelector('#compact-music .compact-music-symbol');
        const info = island.querySelector('#compact-music .compact-music-info');
        const bars = island.querySelectorAll('#compact-music .compact-music-bars i');
        if (sym) gsap.fromTo(sym, { scale: 0.72, rotation: -12 }, { scale: 1, rotation: 0, duration: 0.26, ease: 'back.out(2)', overwrite: 'auto', clearProps: 'transform' });
        if (info) gsap.fromTo(info, { opacity: 0, x: 7 }, { opacity: 1, x: 0, duration: 0.17, delay: 0.02, ease: 'power3.out', overwrite: 'auto', clearProps: 'transform,opacity' });
        if (bars.length) gsap.fromTo(bars, { scaleY: 0.25, opacity: 0 }, { scaleY: 1, opacity: 0.85, duration: 0.2, stagger: 0.01, ease: 'power3.out', overwrite: 'auto', clearProps: 'transform' });
      } else if (cardName === 'clima') {
        const card = island.querySelector('#compact-weather .weather-card, #compact-weather .compact-empty');
        const hrs = island.querySelectorAll('#compact-weather .weather-hour');
        if (card) gsap.fromTo(card, { opacity: 0, y: 6 }, { opacity: 1, y: 0, duration: 0.18, ease: 'power3.out', overwrite: 'auto', clearProps: 'transform,opacity' });
        if (hrs.length) gsap.fromTo(hrs, { opacity: 0, y: 5 }, { opacity: 1, y: 0, duration: 0.16, stagger: 0.015, delay: 0.02, ease: 'power2.out', overwrite: 'auto', clearProps: 'transform,opacity' });
      } else if (cardName === 'agenda') {
        const cal = island.querySelector('#compact-calendar');
        const items = island.querySelectorAll('#compact-agenda-list p');
        if (cal) gsap.fromTo(cal, { opacity: 0, y: 5 }, { opacity: 1, y: 0, duration: 0.17, ease: 'power3.out', overwrite: 'auto', clearProps: 'transform,opacity' });
        if (items.length) gsap.fromTo(items, { opacity: 0, x: 5 }, { opacity: 1, x: 0, duration: 0.15, stagger: 0.02, delay: 0.02, ease: 'power2.out', overwrite: 'auto', clearProps: 'transform,opacity' });
      }
      const activeDot = island.querySelector('#compact-navigation button.active');
      if (activeDot) {
        gsap.fromTo(activeDot, { scale: 0.82 }, { scale: 1, duration: 0.19, ease: 'back.out(2.2)', overwrite: 'auto', clearProps: 'transform' });
      }
    },
    animateMessage(node) {
      if (reducedMotion || !window.gsap || !node) return;
      window.gsap.fromTo(
        node,
        { opacity: 0, y: 8, scale: 0.97 },
        { opacity: 1, y: 0, scale: 1, duration: 0.19, ease: 'back.out(1.35)', overwrite: 'auto', clearProps: 'transform,opacity' }
      );
    },
    animateStyleChange() {
      if (reducedMotion || !window.gsap) return;
      const gsap = window.gsap;
      const av = island.querySelector('#avatar-button .avatar');
      dispararOnda();
      if (av) {
        gsap.fromTo(av, { scale: 0.78, rotation: -10 }, { scale: 1, rotation: 0, duration: 0.3, ease: 'back.out(1.75)', overwrite: 'auto', clearProps: 'transform' });
      }
      gsap.fromTo(island, { scale: 0.99 }, { scale: 1, duration: 0.2, ease: 'power3.out', overwrite: 'auto', clearProps: 'transform' });
    },
    onStateChange(nextState) {
      if (reducedMotion || !window.gsap) return;
      const gsap = window.gsap;
      if (nextState === 'escuchando') {
        dispararOnda();
        gsap.to(animSt, { spread: 9, centerScaleY: 1.12, auraBoost: 0.26, burst: 0.85, duration: 0.22, ease: 'back.out(1.8)', overwrite: 'auto' });
        gsap.to(animSt, { spread: 2, centerScaleY: 1.03, auraBoost: 0.14, burst: 0.25, duration: 0.38, delay: 0.22, ease: 'power2.out' });
      } else if (nextState === 'pensando' || nextState === 'ejecutando') {
        gsap.to(animSt, { ringAdd: animSt.ringAdd + 90, cometAdd: animSt.cometAdd + 180, auraBoost: 0.22, duration: 0.32, ease: 'power2.inOut', overwrite: 'auto' });
      } else if (nextState === 'hablando') {
        dispararOnda();
        gsap.to(animSt, { auraBoost: 0.28, burst: 0.7, duration: 0.18, ease: 'power2.out', overwrite: 'auto' });
      } else if (nextState === 'permiso' || nextState === 'error') {
        gsap.fromTo(island, { x: -4 }, { x: 0, duration: 0.26, ease: 'elastic.out(1.2, 0.35)', overwrite: 'auto', clearProps: 'transform' });
      } else {
        gsap.to(animSt, { spread: 0, centerScaleY: 1, auraBoost: 0, burst: 0, emblemScale: 1, duration: 0.28, ease: 'power3.out', overwrite: 'auto' });
      }
    },
  };
  window.TakiMotion = motionAPI;

  function bindTactileSprings() {
    if (reducedMotion || !window.gsap) return;
    const gsap = window.gsap;
    const sel = '.voice-button, .handoff-button, #compact-voice, #compact-expand, .send-button, .is-style-grid button, .is-sw, .cm-ctrl';
    island.addEventListener('pointerdown', (ev) => {
      const btn = ev.target.closest(sel);
      if (!btn || btn.disabled) return;
      gsap.to(btn, { scale: 0.9, duration: 0.06, ease: 'power2.out', overwrite: 'auto' });
    });
    const release = (ev) => {
      const btn = ev.target.closest(sel);
      if (!btn) return;
      gsap.to(btn, { scale: 1, duration: 0.24, ease: 'back.out(2.2)', overwrite: 'auto', clearProps: 'transform' });
    };
    island.addEventListener('pointerup', release);
    island.addEventListener('pointerleave', release, true);
    const avBtn = document.getElementById('avatar-button');
    if (avBtn) {
      avBtn.addEventListener('pointerenter', () => {
        if (reducedMotion || !window.gsap) return;
        gsap.to(animSt, { emblemScale: 1.07, spread: 5, auraBoost: 0.18, duration: 0.12, ease: 'back.out(1.8)', overwrite: 'auto' });
      });
      avBtn.addEventListener('pointerleave', () => {
        if (reducedMotion || !window.gsap) return;
        gsap.to(animSt, { emblemScale: 1, spread: 0, auraBoost: 0, duration: 0.18, ease: 'power3.out', overwrite: 'auto' });
      });
      avBtn.addEventListener('click', () => {
        if (starEngine) starEngine.triggerSpin(1.18);
        else dispararOnda();
        gsap.fromTo(animSt, { emblemScale: 0.9 }, { emblemScale: 1, duration: 0.2, ease: 'back.out(2.1)', overwrite: 'auto' });
      });
    }
  }

  let prevObservedState = island.dataset.state || 'reposo';
  new MutationObserver(() => {
    const cur = island.dataset.state || 'reposo';
    if (cur !== prevObservedState) {
      prevObservedState = cur;
      motionAPI.onStateChange(cur);
    }
  }).observe(island, { attributes: true, attributeFilter: ['data-state'] });

  let uiBox = null;
  async function guardarApariencia(parcial) {
    const cambioEstilo = parcial.estilo && parcial.estilo !== state.estilo;
    Object.assign(state, parcial);
    aplicarTokens();
    if (cambioEstilo) motionAPI.animateStyleChange();
    if (demo) return;
    try {
      await fetch('/apariencia', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(parcial),
      });
    } catch {}
  }

  function syncControlsUI() {
    if (!uiBox) return;
    uiBox.querySelectorAll('[data-is-style]').forEach((b) => {
      b.setAttribute('aria-pressed', String(b.dataset.isStyle === state.estilo));
    });
    uiBox.querySelectorAll('[data-is-theme]').forEach((b) => {
      b.setAttribute('aria-pressed', String(b.dataset.isTheme === state.tema));
    });
    uiBox.querySelectorAll('[data-is-fx]').forEach((b) => {
      b.setAttribute('aria-pressed', String(b.dataset.isFx === state.transicion_tarjetas));
    });
    uiBox.querySelectorAll('[data-is-opmode]').forEach((b) => {
      b.setAttribute('aria-pressed', String(b.dataset.isOpmode === state.transparencia_modo));
    });
    uiBox.querySelectorAll('[data-is-textfx]').forEach((b) => {
      b.setAttribute('aria-pressed', String((b.dataset.isTextfx === 'true') === (state.transicion_texto !== false)));
    });
    uiBox.querySelectorAll('.is-sw').forEach((b) => {
      b.setAttribute('aria-pressed', String((b.dataset.hex || '').toLowerCase() === state.color.toLowerCase()));
    });
    const pick = uiBox.querySelector('#is-color-picker');
    const dot = uiBox.querySelector('#is-picker-dot');
    const vib = uiBox.querySelector('#is-vib-range');
    const vibLbl = uiBox.querySelector('#is-vib-lbl');
    const opRng = uiBox.querySelector('#is-op-range');
    const opLbl = uiBox.querySelector('#is-op-lbl');
    if (pick) pick.value = state.color;
    if (dot) dot.style.background = state.color;
    if (vib) vib.value = String(state.intensidad);
    if (vibLbl) vibLbl.textContent = `${state.intensidad}%`;
    if (opRng) opRng.value = String(state.opacidad);
    if (opLbl) opLbl.textContent = `${state.opacidad}%`;
  }

  function mountThemeControls() {
    const panel = document.getElementById('appearance-panel');
    const form = document.getElementById('appearance-form');
    if (panel && form && !document.getElementById('island-style-controls')) {
      const oldHead = panel.querySelector('.section-heading');
      if (oldHead) oldHead.hidden = true;

      const apBar = document.createElement('div');
      apBar.id = 'island-appearance-bar';
      apBar.className = 'is-settings-bar';
      apBar.innerHTML = `
        <div class="is-subtabs is-subtabs-2" role="tablist" aria-label="Categorías de diseño">
          <button type="button" role="tab" data-ap-sub="estilo" aria-selected="true">Estilo</button>
          <button type="button" role="tab" data-ap-sub="vista" aria-selected="false">Vista y reloj</button>
        </div>
      `;

      const box = document.createElement('div');
      box.id = 'island-style-controls';
      box.className = 'is-theme-stack';
      const labels = { studio: 'Hoshi', apple: 'Sora', material3: 'Iro', doodles: 'Washi', astryx: 'Suisei', liquid: 'Kagami' };
      box.innerHTML = `
        <div class="is-theme-box">
          <div class="is-theme-head">
            <span class="is-theme-title">Estilo visual</span>
            <div class="is-mode-seg" role="group" aria-label="Tema">
              <button type="button" data-is-theme="dark" aria-pressed="true">Oscuro</button>
              <button type="button" data-is-theme="light" aria-pressed="false">Claro</button>
            </div>
          </div>
          <div class="is-style-grid" role="group" aria-label="Estilo visual">
            ${ESTILOS.map((k) => `<button type="button" data-is-style="${k}" aria-pressed="false">${labels[k]}</button>`).join('')}
          </div>
        </div>
        <div class="is-theme-box is-theme-box-compact">
          <div class="is-color-row">
            <span>Color de acento</span>
            <div class="is-swatches">
              ${SWATCHES.map((hex) => `<button type="button" class="is-sw" data-hex="${hex}" style="background:${hex}" aria-label="Color ${hex}"></button>`).join('')}
              <label class="is-picker" title="Color personalizado">
                <span id="is-picker-dot" style="background:${state.color}"></span>
                <input id="is-color-picker" type="color" value="${state.color}" aria-label="Elegir color"/>
              </label>
            </div>
          </div>
        </div>
        <details class="is-disclosure">
          <summary><span>Transparencia y efectos</span><small>Intensidad, opacidad, tarjetas</small></summary>
          <div class="is-disclosure-body">
            <label class="is-vib-row">
              <div><span>Intensidad del color</span><strong id="is-vib-lbl">75%</strong></div>
              <input id="is-vib-range" type="range" min="0" max="100" step="5" value="75"/>
            </label>
            <label class="is-vib-row">
              <div><span>Opacidad de la isla</span><strong id="is-op-lbl">100%</strong></div>
              <input id="is-op-range" type="range" min="35" max="100" step="5" value="100"/>
            </label>
            <div class="is-fx-row">
              <span>Transparencia en</span>
              <div class="is-mode-seg" role="group" aria-label="Alcance de transparencia">
                <button type="button" data-is-opmode="fondo" aria-pressed="true">Solo fondo</button>
                <button type="button" data-is-opmode="todo" aria-pressed="false">Todo</button>
              </div>
            </div>
            <div class="is-fx-row">
              <span>Transición de tarjetas</span>
              <div class="is-mode-seg" role="group" aria-label="Transición de tarjetas en Panorama">
                <button type="button" data-is-fx="deslizar" aria-pressed="true">Deslizar</button>
                <button type="button" data-is-fx="tarjetas_3d" aria-pressed="false">Baraja 3D</button>
              </div>
            </div>
            <div class="is-fx-row">
              <span>Transiciones de texto</span>
              <div class="is-mode-seg" role="group" aria-label="Transiciones de texto en navegación">
                <button type="button" data-is-textfx="true" aria-pressed="true">Activado</button>
                <button type="button" data-is-textfx="false" aria-pressed="false">Desactivado</button>
              </div>
            </div>
          </div>
        </details>
      `;
      panel.insertBefore(apBar, form);
      panel.insertBefore(box, form);
      uiBox = box;

      function applyApSub(sub, animate = false) {
        let activeBtn = null;
        apBar.querySelectorAll('[data-ap-sub]').forEach((b) => {
          const on = b.dataset.apSub === sub;
          b.setAttribute('aria-selected', String(on));
          if (on) activeBtn = b;
        });
        box.hidden = sub !== 'estilo';
        form.hidden = sub !== 'vista';
        const subBar = apBar.querySelector('.is-subtabs');
        if (subBar && activeBtn) window.TakiTextTransition?.syncTabIndicator?.(subBar, activeBtn, { variant: 'pill', immediate: !animate });
        if (animate && (island.dataset.tab || '') === 'appearance') {
          const subEl = document.getElementById('workspace-section-sub');
          if (subEl) window.TakiTextTransition?.transitionText?.(subEl, sub === 'vista' ? 'Vista y reloj' : 'Estilo visual', { mode: 'whole' });
        }
        if (animate && !reducedMotion && window.gsap) {
          const el = sub === 'estilo' ? box : form;
          window.gsap.fromTo(el, { opacity: 0, y: 5 }, { opacity: 1, y: 0, duration: 0.14, ease: 'power3.out', overwrite: 'auto', clearProps: 'transform,opacity' });
        }
      }
      apBar.querySelectorAll('[data-ap-sub]').forEach((b) => {
        b.addEventListener('click', () => applyApSub(b.dataset.apSub, true));
      });
      applyApSub('estilo', false);

      box.querySelectorAll('[data-is-style]').forEach((b) => {
        b.addEventListener('click', () => guardarApariencia({ estilo: b.dataset.isStyle }));
      });
      box.querySelectorAll('[data-is-theme]').forEach((b) => {
        b.addEventListener('click', () => guardarApariencia({ tema: b.dataset.isTheme }));
      });
      box.querySelectorAll('[data-is-fx]').forEach((b) => {
        b.addEventListener('click', () => guardarApariencia({ transicion_tarjetas: b.dataset.isFx }));
      });
      box.querySelectorAll('[data-is-opmode]').forEach((b) => {
        b.addEventListener('click', () => guardarApariencia({ transparencia_modo: b.dataset.isOpmode }));
      });
      box.querySelectorAll('[data-is-textfx]').forEach((b) => {
        b.addEventListener('click', () => guardarApariencia({ transicion_texto: b.dataset.isTextfx === 'true' }));
      });
      box.querySelectorAll('.is-sw').forEach((b) => {
        b.addEventListener('click', () => guardarApariencia({ color: b.dataset.hex }));
      });
      const pick = box.querySelector('#is-color-picker');
      pick.addEventListener('input', () => { state.color = pick.value.toLowerCase(); aplicarTokens(); });
      pick.addEventListener('change', () => guardarApariencia({ color: pick.value.toLowerCase() }));
      const vib = box.querySelector('#is-vib-range');
      vib.addEventListener('input', () => { state.intensidad = parseInt(vib.value, 10) || 0; aplicarTokens(); });
      vib.addEventListener('change', () => guardarApariencia({ intensidad: parseInt(vib.value, 10) || 0 }));
      const opRng = box.querySelector('#is-op-range');
      opRng.addEventListener('input', () => { state.opacidad = Math.max(35, Math.min(100, parseInt(opRng.value, 10) || 100)); aplicarTokens(); });
      opRng.addEventListener('change', () => guardarApariencia({ opacidad: Math.max(35, Math.min(100, parseInt(opRng.value, 10) || 100)) }));
      syncControlsUI();
    }

    // 2) Pestaña Ajustes (#permissions-panel): 5 categorías limpias (General · Micro · Voz · Perfil · Permisos)
    const settingsPanel = document.getElementById('permissions-panel');
    const permInner = document.getElementById('permissions-inner');
    if (settingsPanel && permInner && !document.getElementById('island-settings-bar')) {
      const topBar = document.createElement('div');
      topBar.id = 'island-settings-bar';
      topBar.className = 'is-settings-bar';
      topBar.innerHTML = `
        <div class="is-subtabs is-subtabs-5" role="tablist" aria-label="Categorías de ajustes">
          <button type="button" role="tab" data-is-sub="general" aria-selected="true">General</button>
          <button type="button" role="tab" data-is-sub="mic" aria-selected="false">Micro</button>
          <button type="button" role="tab" data-is-sub="voz" aria-selected="false">Voz</button>
          <button type="button" role="tab" data-is-sub="perfil" aria-selected="false">Perfil</button>
          <button type="button" role="tab" data-is-sub="permisos" aria-selected="false">Permisos</button>
        </div>
      `;
      settingsPanel.insertBefore(topBar, permInner);

      let activeSub = 'general';
      function applySubTab(sub, animate = false) {
        activeSub = sub;
        let activeBtn = null;
        topBar.querySelectorAll('[data-is-sub]').forEach((b) => {
          const on = b.dataset.isSub === sub;
          b.setAttribute('aria-selected', String(on));
          if (on) activeBtn = b;
        });
        const subBar = topBar.querySelector('.is-subtabs');
        if (subBar && activeBtn) window.TakiTextTransition?.syncTabIndicator?.(subBar, activeBtn, { variant: 'pill', immediate: !animate });
        if (animate && (island.dataset.tab || '') === 'permissions') {
          const subNames = { general: 'General', mic: 'Micrófono', voz: 'Voz', perfil: 'Perfil', permisos: 'Permisos' };
          const subEl = document.getElementById('workspace-section-sub');
          if (subEl && subNames[sub]) window.TakiTextTransition?.transitionText?.(subEl, subNames[sub], { mode: 'whole' });
        }
        permInner.hidden = sub !== 'permisos';
        const esc = settingsPanel.querySelector('taki-escritorio');
        const perf = settingsPanel.querySelector('taki-perfil');
        const voz = settingsPanel.querySelector('taki-voz-preferencias');
        if (esc) {
          const showEsc = sub === 'general' || sub === 'mic';
          esc.hidden = !showEsc;
          if (showEsc) esc.setAttribute('data-section', sub);
        }
        if (perf) perf.hidden = sub !== 'perfil';
        if (voz) {
          voz.hidden = sub !== 'voz';
          if (sub === 'voz') {
            const det = voz.shadowRoot?.querySelector('details');
            if (det && !det.open) det.open = true;
          }
        }
        if (animate && !reducedMotion && window.gsap) {
          const el = sub === 'permisos' ? permInner : (sub === 'general' || sub === 'mic') ? esc : sub === 'perfil' ? perf : voz;
          if (el) {
            window.gsap.fromTo(el, { opacity: 0, y: 5 }, { opacity: 1, y: 0, duration: 0.14, ease: 'power3.out', overwrite: 'auto', clearProps: 'transform,opacity' });
          }
        }
      }
      topBar.querySelectorAll('[data-is-sub]').forEach((b) => {
        b.addEventListener('click', () => applySubTab(b.dataset.isSub, true));
      });
      new MutationObserver(() => applySubTab(activeSub, false)).observe(settingsPanel, { childList: true });
      applySubTab('general', false);
    }
  }

  // ==================== MENÚ DESPLEGABLE EN DOM (SIN POPUPS NEGROS EN QT/XWAYLAND) ====================
  function initCustomSelectMenu() {
    let menu = null;
    let activeSelect = null;
    let openedAt = 0;

    function closeMenu(refocus = false) {
      if (!menu) return;
      const prev = activeSelect;
      menu.remove();
      menu = null;
      activeSelect = null;
      if (refocus && prev && typeof prev.focus === 'function') prev.focus();
    }

    function openMenu(sel) {
      if (activeSelect === sel && menu) {
        closeMenu(false);
        return;
      }
      closeMenu(false);
      activeSelect = sel;
      openedAt = performance.now();

      const el = document.createElement('div');
      el.id = 'is-select-menu';
      el.setAttribute('role', 'listbox');
      el.dataset.theme = state.tema;
      el.style.setProperty('--ism-accent', getComputedStyle(island).getPropertyValue('--it-accent').trim() || state.color);
      el.style.setProperty('--ism-on-accent', getComputedStyle(island).getPropertyValue('--it-on-accent').trim() || '#ffffff');

      const addOption = (opt) => {
        const b = document.createElement('button');
        b.type = 'button';
        b.className = 'ism-opt';
        b.setAttribute('role', 'option');
        b.setAttribute('aria-selected', String(opt.value === sel.value));
        b.disabled = !!opt.disabled;
        const lbl = document.createElement('span');
        lbl.textContent = opt.textContent || opt.label || '';
        b.append(lbl);
        if (opt.value === sel.value) {
          const chk = document.createElement('span');
          chk.textContent = '✓';
          chk.setAttribute('aria-hidden', 'true');
          b.append(chk);
        }
        b.addEventListener('click', (ev) => {
          ev.stopPropagation();
          if (sel.value !== opt.value) {
            sel.value = opt.value;
            sel.dispatchEvent(new Event('input', { bubbles: true }));
            sel.dispatchEvent(new Event('change', { bubbles: true }));
          }
          closeMenu(true);
        });
        el.append(b);
      };

      for (const child of sel.children) {
        if (child.tagName === 'OPTGROUP') {
          const g = document.createElement('div');
          g.className = 'ism-group';
          g.textContent = child.label || '';
          el.append(g);
          for (const opt of child.children) {
            if (opt.tagName === 'OPTION') addOption(opt);
          }
        } else if (child.tagName === 'OPTION') {
          addOption(child);
        }
      }

      document.body.append(el);
      menu = el;

      const rect = sel.getBoundingClientRect();
      const islandRect = island.getBoundingClientRect();
      const vw = window.innerWidth;
      const vh = window.innerHeight;
      const visBottom = Math.min(vh, Math.max(rect.bottom + 8, islandRect.bottom));
      const visTop = Math.max(0, islandRect.top);
      const width = Math.min(Math.max(rect.width, 168), vw - 24);
      const left = Math.max(12, Math.min(rect.left, vw - width - 12));
      const neededH = Math.min(220, el.scrollHeight + 4);
      const spaceBelow = Math.max(0, visBottom - rect.bottom - 8);
      const spaceAbove = Math.max(0, rect.top - visTop - 8);
      const openUp = spaceBelow < neededH && spaceAbove > spaceBelow;
      const maxH = Math.max(96, Math.min(220, openUp ? spaceAbove : Math.max(spaceBelow, vh - rect.bottom - 10)));

      el.style.width = `${Math.round(width)}px`;
      el.style.left = `${Math.round(left)}px`;
      el.style.maxHeight = `${Math.round(maxH)}px`;
      if (openUp) {
        const h = Math.min(el.scrollHeight + 2, maxH);
        el.style.top = `${Math.max(visTop + 6, Math.round(rect.top - h - 4))}px`;
      } else {
        el.style.top = `${Math.round(rect.bottom + 4)}px`;
      }

      const selectedBtn = el.querySelector('[aria-selected="true"]');
      if (selectedBtn && typeof selectedBtn.scrollIntoView === 'function') {
        selectedBtn.scrollIntoView({ block: 'nearest' });
      }
      if (!reducedMotion && window.gsap) {
        window.gsap.fromTo(el, { opacity: 0, y: openUp ? 5 : -5, scale: 0.98 }, { opacity: 1, y: 0, scale: 1, duration: 0.13, ease: 'power3.out', clearProps: 'transform,opacity' });
      }
    }

    document.addEventListener('mousedown', (ev) => {
      if (menu && ev.composedPath().includes(menu)) return;
      const sel = ev.composedPath().find((n) => n && n.tagName === 'SELECT');
      if (sel) {
        if (sel.disabled) return;
        ev.preventDefault();
        ev.stopPropagation();
        sel.focus();
        openMenu(sel);
        return;
      }
      if (menu) closeMenu(false);
    }, true);

    document.addEventListener('keydown', (ev) => {
      if (menu) {
        if (ev.key === 'Escape') {
          ev.preventDefault();
          ev.stopPropagation();
          closeMenu(true);
        }
        return;
      }
      const sel = ev.composedPath().find((n) => n && n.tagName === 'SELECT');
      if (sel && !sel.disabled && ['Enter', ' ', 'ArrowDown', 'ArrowUp'].includes(ev.key)) {
        ev.preventDefault();
        openMenu(sel);
      }
    }, true);

    window.addEventListener('blur', () => closeMenu(false));
    window.addEventListener('resize', () => closeMenu(false));
    document.addEventListener('scroll', (ev) => {
      if (menu && performance.now() - openedAt > 140 && !ev.composedPath().includes(menu)) closeMenu(false);
    }, true);
  }

  // ==================== SINCRONIZACIÓN INICIAL + SSE EN VIVO ====================
  function aplicarDesdeServidor(ap) {
    if (!ap || typeof ap !== 'object') return;
    let changed = false;
    if (ESTILOS.includes(ap.estilo) && ap.estilo !== state.estilo) { state.estilo = ap.estilo; changed = true; }
    if ((ap.tema === 'dark' || ap.tema === 'light') && ap.tema !== state.tema) { state.tema = ap.tema; changed = true; }
    if (/^#[0-9a-fA-F]{6}$/.test(ap.color || '') && ap.color.toLowerCase() !== state.color) { state.color = ap.color.toLowerCase(); changed = true; }
    if (typeof ap.intensidad === 'number' && ap.intensidad !== state.intensidad) { state.intensidad = Math.max(0, Math.min(100, Math.round(ap.intensidad))); changed = true; }
    if (typeof ap.opacidad === 'number' && ap.opacidad !== state.opacidad) { state.opacidad = Math.max(35, Math.min(100, Math.round(ap.opacidad))); changed = true; }
    if ((ap.transparencia_modo === 'fondo' || ap.transparencia_modo === 'todo') && ap.transparencia_modo !== state.transparencia_modo) { state.transparencia_modo = ap.transparencia_modo; changed = true; }
    if ((ap.transicion_tarjetas === 'deslizar' || ap.transicion_tarjetas === 'tarjetas_3d') && ap.transicion_tarjetas !== state.transicion_tarjetas) { state.transicion_tarjetas = ap.transicion_tarjetas; changed = true; }
    if (typeof ap.transicion_texto === 'boolean' && ap.transicion_texto !== state.transicion_texto) { state.transicion_texto = ap.transicion_texto; changed = true; }
    if (changed) aplicarTokens();
  }

  async function init() {
    mountHandoffButton();
    mountThemeControls();
    bindTactileSprings();
    initCustomSelectMenu();
    initEmptyStateMorph();
    aplicarTokens();
    programarIdleIsla(2000);
    if (!reducedMotion && window.gsap) {
      window.gsap.fromTo(island, { opacity: 0, y: -8, scale: 0.97 }, { opacity: 1, y: 0, scale: 1, duration: 0.24, ease: 'power3.out', clearProps: 'transform,opacity' });
    }

    if (!demo) {
      try {
        const r = await fetch('/apariencia', { cache: 'no-store' });
        if (r.ok) aplicarDesdeServidor(await r.json());
      } catch {}

      try {
        const es = new EventSource('/events');
        es.onmessage = (ev) => {
          try {
            const d = JSON.parse(ev.data);
            if (d.apariencia) aplicarDesdeServidor(d.apariencia);
            if (Array.isArray(d.envelope) && d.envelope.length) {
              voiceEnv = d.envelope;
              voiceFps = d.fps || 25;
              voiceStart = performance.now() + 45;
            } else if (d.estado && d.estado !== 'hablando') {
              voiceEnv = [];
            }
          } catch {}
        };
      } catch {}
    } else {
      const p = new URLSearchParams(location.search);
      aplicarDesdeServidor({
        estilo: p.get('style') || 'astryx',
        tema: p.get('theme') || 'dark',
        color: p.get('color') || '#1d74f5',
        intensidad: p.get('vib') ? parseInt(p.get('vib'), 10) : 80,
      });
    }
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
