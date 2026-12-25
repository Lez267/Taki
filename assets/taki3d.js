import * as THREE from '/assets/three.module.min.js';
const gsap = window.gsap;
const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

// Reloj con tabular-nums
const clockEl = document.getElementById('clock');
function horaActual() { return new Date().toTimeString().slice(0, 5); }
function tickClock() { clockEl.textContent = horaActual(); }
tickClock();
setInterval(tickClock, 10000);

// Motor GSAP desbloqueado hasta 144 fps con aceleración 3D
if (window.gsap) {
  window.gsap.config({ force3D: true });
  window.gsap.ticker.fps(144);
  window.gsap.ticker.lagSmoothing(0);
}

// Ecualizador simétrico de 32 segmentos
const vuContainer = document.getElementById('vu-bars');
const stageHalo = document.getElementById('stage-halo');
const vuBars = [];
const vuLastH = new Int16Array(32);
for (let i = 0; i < 32; i++) {
  const seg = document.createElement('i');
  vuContainer.appendChild(seg);
  vuBars.push(seg);
}

// ==================== ESCENA 3D PRO (REFLEJOS DE ESTUDIO + ALUMINIO ANODIZADO) ====================
const pane = document.getElementById('stage-pane');
const scene = new THREE.Scene();

const camera = new THREE.PerspectiveCamera(34, 1, 0.1, 100);
camera.position.set(0, 0, 7.6);

let renderer;
try {
  renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: 'high-performance' });
} catch {
  // A missing GPU must not disable chat, settings or approvals.
  const fallback = document.createElement('div');
  fallback.className = 'webgl-fallback';
  fallback.setAttribute('role','img');fallback.setAttribute('aria-label','Taki · vista sin aceleración gráfica');
  fallback.style.cssText='position:absolute;inset:0;display:grid;place-items:center;color:var(--accent,#bfd2b9)';
  fallback.innerHTML='<svg viewBox="0 0 200 200" style="width:52%;max-width:290px" aria-hidden="true"><ellipse cx="100" cy="96" rx="76" ry="27" transform="rotate(-35 100 96)" fill="none" stroke="currentColor" stroke-width="6" opacity="0.72"/><polygon points="100,20 115,72 178,56 127,104 140,152 96,125 40,178 70,113 33,88 81,78" fill="currentColor"/></svg>';
  pane.dataset.renderer='fallback';
  renderer={domElement:fallback,setPixelRatio(){},setSize(){},render(){}};
}
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.18;
pane.appendChild(renderer.domElement);

// Mapa de reflejos de estudio procedural (da brillo metálico real a los biseles 3D sin archivos externos)
try {
  const envCanvas = document.createElement('canvas');
  envCanvas.width = 256;
  envCanvas.height = 128;
  const ectx = envCanvas.getContext('2d');
  const grad = ectx.createLinearGradient(0, 0, 0, 128);
  grad.addColorStop(0.0, '#ffffff');
  grad.addColorStop(0.28, '#c8ccd4');
  grad.addColorStop(0.50, '#2a2c32');
  grad.addColorStop(0.75, '#464952');
  grad.addColorStop(1.0, '#141518');
  ectx.fillStyle = grad;
  ectx.fillRect(0, 0, 256, 128);
  // Softboxes laterales de estudio
  ectx.fillStyle = 'rgba(255,255,255,0.92)';
  ectx.fillRect(28, 16, 46, 26);
  ectx.fillStyle = 'rgba(220,232,255,0.75)';
  ectx.fillRect(168, 22, 54, 24);
  ectx.fillStyle = 'rgba(255,244,230,0.55)';
  ectx.fillRect(92, 84, 72, 16);
  const envTex = new THREE.CanvasTexture(envCanvas);
  envTex.mapping = THREE.EquirectangularReflectionMapping;
  envTex.colorSpace = THREE.SRGBColorSpace;
  const pmrem = new THREE.PMREMGenerator(renderer);
  scene.environment = pmrem.fromEquirectangular(envTex).texture;
  envTex.dispose();
  pmrem.dispose();
} catch {}

function ajustarTamano() {
  const w = Math.max(1, pane.clientWidth);
  const h = Math.max(1, pane.clientHeight);
  camera.aspect = w / h;
  const fovRad = THREE.MathUtils.degToRad(camera.fov);
  const fitH = 2.74 / Math.tan(fovRad / 2);
  const fitW = fitH / Math.max(0.45, camera.aspect);
  camera.position.z = Math.max(fitH, fitW);
  camera.updateProjectionMatrix();
  renderer.setSize(w, h, false);
}
new ResizeObserver(ajustarTamano).observe(pane);
ajustarTamano();

// Iluminación de estudio industrial
const ambLight = new THREE.AmbientLight(0xfffaf2, 0.40);
scene.add(ambLight);

const keyLight = new THREE.DirectionalLight(0xfffaf2, 2.7);
keyLight.position.set(4.5, 5.8, 6.2);
scene.add(keyLight);

const fillLight = new THREE.DirectionalLight(0xd6d5d0, 0.95);
fillLight.position.set(-5.2, -2.6, 3.4);
scene.add(fillLight);

const rimLight = new THREE.PointLight(0xffffff, 2.6, 16);
rimLight.position.set(-3.4, 2.6, -3.2);
scene.add(rimLight);

const signalLight = new THREE.PointLight(0xff4d00, 0.0, 14);
signalLight.position.set(0, 0, 2.6);
scene.add(signalLight);

const matBody = new THREE.MeshStandardMaterial({
  color: 0xe6e5df, metalness: 0.85, roughness: 0.22, emissive: 0x09090a, emissiveIntensity: 0.14,
});
const matCenter = new THREE.MeshStandardMaterial({
  color: 0xf4f3ee, metalness: 0.78, roughness: 0.17, emissive: 0xff4d00, emissiveIntensity: 0.0,
});
const matEdge = new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.18 });

const extrudeOpts = { depth: 0.30, bevelEnabled: true, bevelThickness: 0.042, bevelSize: 0.030, bevelSegments: 4 };
function crearPieza(shape, mat) {
  const geo = new THREE.ExtrudeGeometry(shape, extrudeOpts);
  geo.translate(0, 0, -extrudeOpts.depth / 2);
  geo.computeVertexNormals();
  const g = new THREE.Group();
  g.add(new THREE.Mesh(geo, mat));
  g.add(new THREE.LineSegments(new THREE.EdgesGeometry(geo, 34), matEdge));
  return g;
}

const centerShape = new THREE.Shape();
centerShape.moveTo(-0.205, -1.36); centerShape.lineTo(0.205, -1.36);
centerShape.lineTo( 0.205,  1.36); centerShape.lineTo(-0.205, 1.36);
centerShape.closePath();

const leftShape = new THREE.Shape();
leftShape.moveTo(-1.42,  0.785); leftShape.lineTo(-0.32,  0.185);
leftShape.lineTo(-0.32, -0.185); leftShape.lineTo(-1.42, -0.785);
leftShape.lineTo(-1.42, -0.335); leftShape.lineTo(-0.79,  0.000);
leftShape.lineTo(-1.42,  0.335); leftShape.closePath();

const rightShape = new THREE.Shape();
rightShape.moveTo( 1.42,  0.785); rightShape.lineTo( 0.32,  0.185);
rightShape.lineTo( 0.32, -0.185); rightShape.lineTo( 1.42, -0.785);
rightShape.lineTo( 1.42, -0.335); rightShape.lineTo( 0.79,  0.000);
rightShape.lineTo( 1.42,  0.335); rightShape.closePath();

const emblemRoot = new THREE.Group();
scene.add(emblemRoot);
const centerBar = crearPieza(centerShape, matCenter);
const leftChev  = crearPieza(leftShape, matBody);
const rightChev = crearPieza(rightShape, matBody);
emblemRoot.add(centerBar, leftChev, rightChev);

const dialGroup = new THREE.Group();
scene.add(dialGroup);
const hairRingMat = new THREE.MeshBasicMaterial({ color: 0xefeee9, transparent: true, opacity: 0.13 });
dialGroup.add(new THREE.Mesh(new THREE.TorusGeometry(2.05, 0.005, 8, 128), hairRingMat));

const tickBars = [];
const tickMat = new THREE.MeshBasicMaterial({ color: 0xefeee9, transparent: true, opacity: 0.44 });
for (let i = 0; i < 48; i++) {
  const ang = (i / 48) * Math.PI * 2;
  const major = (i % 6 === 0);
  const bar = new THREE.Mesh(new THREE.BoxGeometry(major ? 0.015 : 0.008, major ? 0.13 : 0.055, 0.008), tickMat);
  bar.position.set(Math.cos(ang) * 2.15, Math.sin(ang) * 2.15, -0.2);
  bar.rotation.z = ang - Math.PI / 2;
  bar.userData = { base: major ? 1.0 : 0.55 };
  dialGroup.add(bar);
  tickBars.push(bar);
}

const pulseMat = new THREE.MeshBasicMaterial({ color: 0xff4d00, transparent: true, opacity: 0.0 });
const pulseRing = new THREE.Mesh(new THREE.TorusGeometry(1.9, 0.008, 8, 96), pulseMat);
dialGroup.add(pulseRing);

// ==================== TEMA (OSCURO/CLARO) + ESTILO (STUDIO / APPLE / MATERIAL 3 / DOODLES / ASTRYX) ====================
const params = new URLSearchParams(window.location.search);
const urlTheme = params.get('theme');
const urlStyle = params.get('style');
const ESTILOS_VALIDOS = new Set(['studio', 'apple', 'material3', 'doodles', 'astryx', 'liquid']);
let tema = (urlTheme === 'light' || urlTheme === 'dark') ? urlTheme : (localStorage.getItem('taki_theme') || 'dark');
const savedStyle = localStorage.getItem('taki_style') || 'studio';
let estilo = ESTILOS_VALIDOS.has(urlStyle) ? urlStyle : (ESTILOS_VALIDOS.has(savedStyle) ? savedStyle : 'studio');

const urlHex = params.get('m3hex');
let m3Hex = (urlHex && /^#[0-9a-fA-F]{6}$/.test(urlHex)) ? urlHex.toLowerCase() : (localStorage.getItem('taki_m3_hex') || '#1d74f5');
const urlVib = params.get('m3vib');
let m3Vib = urlVib !== null ? Math.max(0, Math.min(100, parseInt(urlVib, 10) || 75)) : Math.max(0, Math.min(100, parseInt(localStorage.getItem('taki_m3_vib') || '75', 10)));
let m3AccentRGB = { r: 0.25, g: 0.55, b: 1.0 };
let m3AccentHex = 0x1d74f5;

const iconTheme = document.getElementById('icon-theme');
const segStudio = document.getElementById('seg-studio');
const segApple = document.getElementById('seg-apple');
const segMaterial3 = document.getElementById('seg-material3');
const segDoodles = document.getElementById('seg-doodles');
const segAstryx = document.getElementById('seg-astryx');
const segLiquid = document.getElementById('seg-liquid');
const m3Picker = document.getElementById('m3-picker');
const m3PickerDot = document.getElementById('m3-picker-dot');
const m3VibEl = document.getElementById('m3-vib');
const m3VibLbl = document.getElementById('m3-vib-lbl');
const SUN_SVG = '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/>';
const MOON_SVG = '<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/>';

// Generador tonal dinámico Material Design 3 desde cualquier HEX + Intensidad (0–100%)
function hexToHsl(hex) {
  const r = parseInt(hex.slice(1, 3), 16) / 255;
  const g = parseInt(hex.slice(3, 5), 16) / 255;
  const b = parseInt(hex.slice(5, 7), 16) / 255;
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
function rgbStr(rgb) { return `rgb(${rgb[0]}, ${rgb[1]}, ${rgb[2]})`; }
function relLum(rgb) {
  const c = rgb.map((v) => { const x = v / 255; return x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4; });
  return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
}
function textoContraste(rgb) { return relLum(rgb) > 0.34 ? '#0c0e0d' : '#ffffff'; }

const M3_VAR_KEYS = [
  '--md-primary', '--md-on-primary', '--md-primary-container', '--md-on-primary-container',
  '--md-secondary-container', '--md-on-secondary-container',
  '--md-surface', '--md-surf-low', '--md-surf-cont', '--md-surf-high', '--md-surf-highest',
  '--md-on-surface', '--md-on-surface-var', '--md-outline', '--md-outline-var', '--fade-rgb',
  '--accent', '--accent-ink', '--accent-fill', '--accent-text', '--glow-rgb',
  '--doodle-tint', '--doodle-tint-ink', '--doodle-wash',
  '--ax-accent', '--ax-accent-2', '--ax-accent-deep', '--ax-on-accent', '--ax-accent-muted', '--ax-aura',
  '--ap-g1', '--ap-g2', '--ap-g3', '--ap-g4',
];

function aplicarTokensM3Dinamicos() {
  const root = document.documentElement;
  for (const k of M3_VAR_KEYS) root.style.removeProperty(k);

  const [h, baseS] = hexToHsl(m3Hex);
  const v = m3Vib / 100; // 0 = neutro, 0.75 = vivo equilibrado, 1.0 = máxima saturación
  const satSeed = Math.max(baseS, 20);
  const sPri = Math.round(Math.min(98, satSeed * (0.15 + v * 0.95)));

  if (estilo === 'astryx') {
    const accL = tema === 'dark' ? Math.round(52 - v * 4) : Math.round(45 + v * 2);
    const acc2L = tema === 'dark' ? Math.round(66 - v * 3) : Math.round(58 + v * 2);
    const deepL = tema === 'dark' ? 35 : 33;
    const accRgb = hslToRgb(h, sPri, accL);
    const acc2Rgb = hslToRgb((h + 12) % 360, Math.min(100, sPri + 6), acc2L);
    const deepRgb = hslToRgb((h + 350) % 360, sPri, deepL);
    const mutAlpha = tema === 'dark' ? (0.16 + v * 0.14).toFixed(2) : (0.10 + v * 0.10).toFixed(2);
    const auraAlpha = tema === 'dark' ? (0.12 + v * 0.18).toFixed(2) : (0.07 + v * 0.11).toFixed(2);

    root.style.setProperty('--ax-accent', rgbStr(accRgb));
    root.style.setProperty('--ax-accent-2', rgbStr(acc2Rgb));
    root.style.setProperty('--ax-accent-deep', rgbStr(deepRgb));
    root.style.setProperty('--ax-on-accent', textoContraste(accRgb));
    root.style.setProperty('--ax-accent-muted', `rgba(${accRgb[0]}, ${accRgb[1]}, ${accRgb[2]}, ${mutAlpha})`);
    root.style.setProperty('--ax-aura', `rgba(${accRgb[0]}, ${accRgb[1]}, ${accRgb[2]}, ${auraAlpha})`);
    root.style.setProperty('--accent', rgbStr(accRgb));
    root.style.setProperty('--accent-ink', textoContraste(accRgb));
    root.style.setProperty('--glow-rgb', `${accRgb[0]}, ${accRgb[1]}, ${accRgb[2]}`);

    m3AccentRGB = { r: accRgb[0] / 255, g: accRgb[1] / 255, b: accRgb[2] / 255 };
    m3AccentHex = (accRgb[0] << 16) | (accRgb[1] << 8) | accRgb[2];
    return;
  }

  if (estilo === 'doodles') {
    // Marcador pastel/vivo para Boceto en modo claro y oscuro
    const tintS = Math.round(Math.min(96, satSeed * (0.16 + v * 0.90)));
    const tintL = tema === 'dark' ? Math.round(68 - v * 8) : Math.round(85 - v * 15);
    const tintRgb = hslToRgb(h, tintS, tintL);
    const accL = tema === 'dark' ? Math.round(68 - v * 4) : Math.round(44 + v * 3);
    const accRgb = hslToRgb(h, sPri, accL);
    const washAlpha = tema === 'dark' ? (0.16 + v * 0.14).toFixed(2) : (0.28 + v * 0.24).toFixed(2);

    root.style.setProperty('--doodle-tint', rgbStr(tintRgb));
    root.style.setProperty('--doodle-tint-ink', textoContraste(tintRgb));
    root.style.setProperty('--doodle-wash', `rgba(${tintRgb[0]}, ${tintRgb[1]}, ${tintRgb[2]}, ${washAlpha})`);
    root.style.setProperty('--accent', rgbStr(accRgb));
    root.style.setProperty('--accent-ink', textoContraste(accRgb));
    root.style.setProperty('--glow-rgb', `${tintRgb[0]}, ${tintRgb[1]}, ${tintRgb[2]}`);

    m3AccentRGB = { r: accRgb[0] / 255, g: accRgb[1] / 255, b: accRgb[2] / 255 };
    m3AccentHex = (accRgb[0] << 16) | (accRgb[1] << 8) | accRgb[2];
    return;
  }

  if (estilo !== 'material3') {
    // Aplicar color de acento personalizado + intensidad a Studio y Apple también
    const accL = tema === 'dark' ? Math.round(62 - v * 6) : Math.round(45 + v * 3);
    const accRgb = hslToRgb(h, sPri, accL);
    const fillL = tema === 'dark' ? Math.round(48 + v * 4) : Math.round(43 + v * 3);
    const fillRgb = hslToRgb(h, sPri, fillL);
    const txtRgb = hslToRgb(h, sPri, tema === 'dark' ? 68 : 40);

    const acc2Rgb = hslToRgb((h + 16) % 360, Math.min(100, sPri + 8), tema === 'dark' ? Math.round(74 - v * 4) : Math.round(56 + v * 3));
    root.style.setProperty('--accent', rgbStr(accRgb));
    root.style.setProperty('--accent-ink', textoContraste(accRgb));
    root.style.setProperty('--accent-fill', rgbStr(fillRgb));
    root.style.setProperty('--accent-text', rgbStr(txtRgb));
    root.style.setProperty('--ax-accent-2', rgbStr(acc2Rgb));
    root.style.setProperty('--glow-rgb', `${accRgb[0]}, ${accRgb[1]}, ${accRgb[2]}`);

    if (estilo === 'apple' || estilo === 'liquid') {
      // Espectro armónico continuo alrededor del color elegido
      const g1 = hslToRgb((h + 335) % 360, Math.min(100, sPri + 6), tema === 'dark' ? 68 : 54);
      const g2 = accRgb;
      const g3 = hslToRgb((h + 36) % 360, Math.min(100, sPri + 5), tema === 'dark' ? 66 : 52);
      const g4 = hslToRgb((h + 84) % 360, Math.min(96, sPri + 4), tema === 'dark' ? 64 : 52);
      root.style.setProperty('--ap-g1', rgbStr(g1));
      root.style.setProperty('--ap-g2', rgbStr(g2));
      root.style.setProperty('--ap-g3', rgbStr(g3));
      root.style.setProperty('--ap-g4', rgbStr(g4));
    }

    m3AccentRGB = { r: accRgb[0] / 255, g: accRgb[1] / 255, b: accRgb[2] / 255 };
    m3AccentHex = (accRgb[0] << 16) | (accRgb[1] << 8) | accRgb[2];
    if (window.TakiLiquidGlass) {
      if (estilo === 'liquid') window.TakiLiquidGlass.activate(document.body, { mode: 'desktop', tema, color: m3Hex });
      else window.TakiLiquidGlass.deactivate();
    }
    return;
  }

  const sCont = Math.round(Math.min(95, satSeed * (0.12 + v * 0.88)));
  const sSec  = Math.round(Math.min(72, satSeed * (0.08 + v * 0.56)));
  const sSurf = Math.round(Math.min(34, satSeed * (0.03 + v * 0.28)));

  let pri, pCont, sContRgb, surf, sLow, sMid, sHigh, sHi2, onSurf, onVar, out, outVar;
  if (tema === 'dark') {
    pri      = hslToRgb(h, sPri,  Math.round(74 - v * 12));
    pCont    = hslToRgb(h, sCont, Math.round(32 + v * 14));
    sContRgb = hslToRgb(h, sSec,  Math.round(24 + v * 6));
    surf     = hslToRgb(h, sSurf, 7);
    sLow     = hslToRgb(h, sSurf, 11);
    sMid     = hslToRgb(h, sSurf, 14);
    sHigh    = hslToRgb(h, sSurf, 18);
    sHi2     = hslToRgb(h, sSurf, 23);
    onSurf   = hslToRgb(h, Math.min(18, sSurf), 91);
    onVar    = hslToRgb(h, Math.min(22, sSurf), 74);
    out      = hslToRgb(h, Math.min(20, sSurf), 56);
    outVar   = hslToRgb(h, Math.min(24, sSurf), 30);
  } else {
    pri      = hslToRgb(h, sPri,  Math.round(42 + v * 4));
    pCont    = hslToRgb(h, sCont, Math.round(88 - v * 16));
    sContRgb = hslToRgb(h, sSec,  Math.round(89 - v * 9));
    surf     = hslToRgb(h, sSurf, 98);
    sLow     = hslToRgb(h, sSurf, 95);
    sMid     = hslToRgb(h, sSurf, 93);
    sHigh    = hslToRgb(h, sSurf, 90);
    sHi2     = hslToRgb(h, sSurf, 87);
    onSurf   = hslToRgb(h, Math.min(20, sSurf), 11);
    onVar    = hslToRgb(h, Math.min(22, sSurf), 30);
    out      = hslToRgb(h, Math.min(20, sSurf), 47);
    outVar   = hslToRgb(h, Math.min(22, sSurf), 76);
  }

  root.style.setProperty('--md-primary', rgbStr(pri));
  root.style.setProperty('--md-on-primary', textoContraste(pri));
  root.style.setProperty('--md-primary-container', rgbStr(pCont));
  root.style.setProperty('--md-on-primary-container', textoContraste(pCont));
  root.style.setProperty('--md-secondary-container', rgbStr(sContRgb));
  root.style.setProperty('--md-on-secondary-container', textoContraste(sContRgb));
  root.style.setProperty('--md-surface', rgbStr(surf));
  root.style.setProperty('--md-surf-low', rgbStr(sLow));
  root.style.setProperty('--md-surf-cont', rgbStr(sMid));
  root.style.setProperty('--md-surf-high', rgbStr(sHigh));
  root.style.setProperty('--md-surf-highest', rgbStr(sHi2));
  root.style.setProperty('--md-on-surface', rgbStr(onSurf));
  root.style.setProperty('--md-on-surface-var', rgbStr(onVar));
  root.style.setProperty('--md-outline', rgbStr(out));
  root.style.setProperty('--md-outline-var', rgbStr(outVar));
  root.style.setProperty('--fade-rgb', `${sLow[0]}, ${sLow[1]}, ${sLow[2]}`);
  root.style.setProperty('--glow-rgb', `${pri[0]}, ${pri[1]}, ${pri[2]}`);

  m3AccentRGB = { r: pri[0] / 255, g: pri[1] / 255, b: pri[2] / 255 };
  m3AccentHex = (pri[0] << 16) | (pri[1] << 8) | pri[2];
}

function colorAcentoHex() { return m3AccentHex; }
function colorAcentoRGB() { return m3AccentRGB; }

function sincronizarMateriales3D(animar = true) {
  const dur = (animar && !reducedMotion) ? 0.30 : 0;
  const accentHex = colorAcentoHex();
  signalLight.color.setHex(accentHex);
  matCenter.emissive.setHex(accentHex);

  if (tema === 'light') {
    const bodyC = estilo === 'material3'
      ? { r: 0.11, g: 0.14, b: 0.12 }
      : estilo === 'apple' ? { r: 0.11, g: 0.11, b: 0.12 } : { r: 0.08, g: 0.08, b: 0.09 };
    const ctrC = estilo === 'material3'
      ? { r: 0.09, g: 0.12, b: 0.10 }
      : estilo === 'apple' ? { r: 0.08, g: 0.08, b: 0.09 } : { r: 0.06, g: 0.06, b: 0.07 };
    gsap.to(matBody.color, { ...bodyC, duration: dur, overwrite: 'auto' });
    gsap.to(matCenter.color, { ...ctrC, duration: dur, overwrite: 'auto' });
    gsap.to(hairRingMat.color, { r: 0.12, g: 0.15, b: 0.13, duration: dur, overwrite: 'auto' });
    gsap.to(tickMat.color, { r: 0.16, g: 0.19, b: 0.17, duration: dur, overwrite: 'auto' });
    hairRingMat.opacity = 0.22;
    tickMat.opacity = 0.52;
    matBody.metalness = estilo === 'apple' ? 0.55 : 0.42;
    matBody.roughness = estilo === 'apple' ? 0.24 : 0.28;
    matCenter.metalness = estilo === 'apple' ? 0.50 : 0.38;
    matCenter.roughness = 0.22;
    matEdge.color.setHex(0x111113); matEdge.opacity = 0.14;
  } else {
    const bodyC = estilo === 'material3'
      ? { r: 0.87, g: 0.91, b: 0.88 }
      : estilo === 'apple' ? { r: 0.91, g: 0.92, b: 0.95 } : { r: 0.90, g: 0.89, b: 0.87 };
    const ctrC = estilo === 'material3'
      ? { r: 0.93, g: 0.97, b: 0.94 }
      : estilo === 'apple' ? { r: 0.97, g: 0.98, b: 1.0 }  : { r: 0.96, g: 0.95, b: 0.93 };
    gsap.to(matBody.color, { ...bodyC, duration: dur, overwrite: 'auto' });
    gsap.to(matCenter.color, { ...ctrC, duration: dur, overwrite: 'auto' });
    gsap.to(hairRingMat.color, { r: 0.90, g: 0.94, b: 0.91, duration: dur, overwrite: 'auto' });
    gsap.to(tickMat.color, { r: 0.90, g: 0.94, b: 0.91, duration: dur, overwrite: 'auto' });
    hairRingMat.opacity = 0.13;
    tickMat.opacity = 0.44;
    matBody.metalness = estilo === 'apple' ? 0.90 : 0.85;
    matBody.roughness = estilo === 'apple' ? 0.18 : 0.22;
    matCenter.metalness = estilo === 'apple' ? 0.84 : 0.78;
    matCenter.roughness = 0.16;
    matEdge.color.setHex(0xffffff); matEdge.opacity = 0.18;
  }
}

let _aplicandoAparienciaRemota = false;
let _syncAparienciaTimer = null;
let transicionTexto = localStorage.getItem('taki_text_fx') !== '0';
const chkTextTransition = document.getElementById('chk-text-transition');

function aplicarTransicionTexto(activo, animar = true) {
  transicionTexto = Boolean(activo);
  localStorage.setItem('taki_text_fx', transicionTexto ? '1' : '0');
  if (chkTextTransition) chkTextTransition.checked = transicionTexto;
  window.TakiTextTransition?.setEnabled?.(transicionTexto);
  if (animar) {
    sincronizarAparienciaServidor();
    if (typeof mostrarGuardado === 'function') mostrarGuardado();
  }
}

if (chkTextTransition) {
  chkTextTransition.checked = transicionTexto;
  chkTextTransition.addEventListener('change', () => aplicarTransicionTexto(chkTextTransition.checked, true));
}
window.TakiTextTransition?.setEnabled?.(transicionTexto);

function sincronizarAparienciaServidor() {
  if (_aplicandoAparienciaRemota) return;
  if (_syncAparienciaTimer) clearTimeout(_syncAparienciaTimer);
  _syncAparienciaTimer = setTimeout(() => {
    _syncAparienciaTimer = null;
    fetch('/apariencia', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        estilo,
        tema,
        color: m3Hex,
        intensidad: m3Vib,
        transicion_texto: transicionTexto,
      }),
    }).catch(() => {});
  }, 110);
}

function aplicarAparienciaRemota(ap, respetarUrl = false) {
  if (!ap || typeof ap !== 'object') return;
  _aplicandoAparienciaRemota = true;
  try {
    if ((!respetarUrl || !urlTheme) && (ap.tema === 'light' || ap.tema === 'dark') && ap.tema !== tema) {
      aplicarTema(ap.tema, false);
    }
    if ((!respetarUrl || urlVib === null) && typeof ap.intensidad === 'number' && ap.intensidad !== m3Vib) {
      aplicarIntensidadM3(ap.intensidad, false);
    }
    if ((!respetarUrl || !urlHex) && typeof ap.color === 'string' && /^#[0-9a-fA-F]{6}$/.test(ap.color) && ap.color.toLowerCase() !== m3Hex) {
      window.aplicarColorM3(ap.color, false);
    }
    if ((!respetarUrl || !urlStyle) && ESTILOS_VALIDOS.has(ap.estilo) && ap.estilo !== estilo) {
      window.aplicarEstilo(ap.estilo, false);
    }
    if (typeof ap.transicion_texto === 'boolean' && ap.transicion_texto !== transicionTexto) {
      aplicarTransicionTexto(ap.transicion_texto, false);
    }
  } finally {
    _aplicandoAparienciaRemota = false;
  }
}

function aplicarTema(t, animar = true) {
  tema = t;
  document.documentElement.setAttribute('data-theme', t);
  localStorage.setItem('taki_theme', t);
  iconTheme.innerHTML = t === 'dark' ? SUN_SVG : MOON_SVG;
  aplicarTokensM3Dinamicos();
  sincronizarMateriales3D(animar);
  if (typeof window.__syncTakiStar === 'function') window.__syncTakiStar();
  if (animar) sincronizarAparienciaServidor();
}

window.aplicarEstilo = function(e, animar = true) {
  estilo = ESTILOS_VALIDOS.has(e) ? e : 'studio';
  document.documentElement.setAttribute('data-style', estilo);
  localStorage.setItem('taki_style', estilo);
  segStudio.setAttribute('aria-pressed', String(estilo === 'studio'));
  segApple.setAttribute('aria-pressed', String(estilo === 'apple'));
  segMaterial3.setAttribute('aria-pressed', String(estilo === 'material3'));
  if (segDoodles) segDoodles.setAttribute('aria-pressed', String(estilo === 'doodles'));
  if (segAstryx) segAstryx.setAttribute('aria-pressed', String(estilo === 'astryx'));
  if (segLiquid) segLiquid.setAttribute('aria-pressed', String(estilo === 'liquid'));
  if (window.TakiLiquidGlass && estilo !== 'liquid') window.TakiLiquidGlass.deactivate();
  aplicarTokensM3Dinamicos();
  sincronizarMateriales3D(animar);
  if (typeof window.__syncTakiStar === 'function') window.__syncTakiStar();
  if (window.__axReady) {
    if (estilo === 'astryx') { axDispararOnda(true); axDispararDestello(); programarAxIdle(1600); }
    else axCancelarGesto();
  }
  requestAnimationFrame(ajustarTamano);
  if (animar) {
    sincronizarAparienciaServidor();
    if (typeof mostrarGuardado === 'function') mostrarGuardado();
  }
};

window.aplicarColorM3 = function(hex, animar = true) {
  if (!/^#[0-9a-fA-F]{6}$/.test(hex)) return;
  m3Hex = hex.toLowerCase();
  localStorage.setItem('taki_m3_hex', m3Hex);
  m3Picker.value = m3Hex;
  m3PickerDot.style.background = m3Hex;
  document.querySelectorAll('.m3-swatch').forEach((b) => {
    b.setAttribute('aria-pressed', String((b.dataset.hex || '').toLowerCase() === m3Hex));
  });
  aplicarTokensM3Dinamicos();
  sincronizarMateriales3D(animar);
  if (typeof window.__syncTakiStar === 'function') window.__syncTakiStar();
  if (animar) {
    sincronizarAparienciaServidor();
    if (typeof mostrarGuardado === 'function') mostrarGuardado();
  }
};

function aplicarIntensidadM3(val, animar = true) {
  m3Vib = Math.max(0, Math.min(100, parseInt(val, 10) || 0));
  localStorage.setItem('taki_m3_vib', String(m3Vib));
  m3VibEl.value = String(m3Vib);
  m3VibLbl.textContent = m3Vib + '%';
  aplicarTokensM3Dinamicos();
  sincronizarMateriales3D(animar);
  if (typeof window.__syncTakiStar === 'function') window.__syncTakiStar();
  if (animar) {
    sincronizarAparienciaServidor();
    if (typeof mostrarGuardado === 'function') mostrarGuardado();
  }
}

m3Picker.addEventListener('input', () => window.aplicarColorM3(m3Picker.value, false));
m3Picker.addEventListener('change', () => window.aplicarColorM3(m3Picker.value, true));
m3VibEl.addEventListener('input', () => aplicarIntensidadM3(m3VibEl.value, false));
m3VibEl.addEventListener('change', () => aplicarIntensidadM3(m3VibEl.value, true));

aplicarTema(tema, false);
aplicarIntensidadM3(m3Vib, false);
window.aplicarColorM3(m3Hex, false);
window.aplicarEstilo(estilo, false);
window.toggleTema = () => aplicarTema(tema === 'dark' ? 'light' : 'dark', true);

fetch('/apariencia')
  .then((r) => (r.ok ? r.json() : null))
  .then((ap) => { if (ap && typeof ap === 'object') aplicarAparienciaRemota(ap, true); })
  .catch(() => {});

const btnIslandHandoff = document.getElementById('btn-island-handoff');
if (btnIslandHandoff) {
  fetch('/escritorio')
    .then((r) => (r.ok ? r.json() : null))
    .then((cfg) => {
      if (cfg && typeof cfg.vista === 'string') btnIslandHandoff.hidden = false;
    })
    .catch(() => {});
}
window.pasarMandoAIsla = async function() {
  try {
    await fetch('/escritorio', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ vista: 'isla' }),
    });
  } catch {}
};

// ==================== COREOGRAFÍA GSAP + 6 GESTOS AMBIENTALES EN REPOSO ====================
let estado = 'esperando';
let isDragging = false, lastX = 0, lastY = 0;

const motionState = { spreadBase: 0, signalEnergy: 0, spinBoost: 0, dialScale: 1 };
const idleState = {
  spread: 0, rotY: 0, rotX: 0, chevY: 0, chevZ: 0,
  barRotY: 0, barScaleY: 0, dialScale: 0, dialZ: 0,
  sweepPos: -10, sweepAmp: 0, meterPulse: 0,
};
let activeIdleTl = null;
let idleTimer = null;
let lastIdleIdx = -1;

const introTl = gsap.timeline({ defaults: { ease: 'power4.out' } });
if (!reducedMotion) {
  introTl
    .from(centerBar.scale, { y: 0.12, duration: 0.48, ease: 'expo.out' }, 0.04)
    .from(leftChev.position, { x: -0.34, z: -0.25, duration: 0.52, ease: 'power4.out' }, 0.06)
    .from(rightChev.position, { x: 0.34, z: -0.25, duration: 0.52, ease: 'power4.out' }, 0.06)
    .from(dialGroup.scale, { x: 0.94, y: 0.94, duration: 0.52, ease: 'expo.out' }, 0.05);
}

function emitirPulsoAnillo(esAcento = false) {
  const hex = esAcento ? colorAcentoHex() : (tema === 'light' ? 0x111113 : 0xefeee9);
  pulseMat.color.setHex(hex);
  gsap.fromTo(pulseRing.scale, { x: 0.94, y: 0.94 }, { x: 1.34, y: 1.34, duration: 0.85, ease: 'power3.out', overwrite: 'auto' });
  gsap.fromTo(pulseMat, { opacity: esAcento ? 0.50 : 0.22 }, { opacity: 0, duration: 0.85, ease: 'power2.out', overwrite: 'auto' });
}

function cancelarIdle(inmediato = false) {
  if (activeIdleTl) {
    activeIdleTl.kill();
    activeIdleTl = null;
  }
  const dur = (inmediato || reducedMotion) ? 0.01 : 0.30;
  gsap.to(idleState, {
    spread: 0, rotY: 0, rotX: 0, chevY: 0, chevZ: 0,
    barRotY: 0, barScaleY: 0, dialScale: 0, sweepAmp: 0, meterPulse: 0,
    duration: dur, ease: 'power3.out', overwrite: 'auto',
  });
}

const IDLE_GESTURES = [
  () => {
    const tl = gsap.timeline();
    tl.to(idleState, { spread: 0.22, chevZ: 0.14, dialScale: 0.035, meterPulse: 0.45, duration: 0.72, ease: 'power3.inOut' })
      .add(() => emitirPulsoAnillo(false), 0.55)
      .to(idleState, { spread: 0, chevZ: 0, dialScale: 0, meterPulse: 0, duration: 0.68, ease: 'expo.out' }, '+=0.18');
    return tl;
  },
  () => {
    const tl = gsap.timeline();
    tl.to(idleState, { rotY: Math.PI * 2, duration: 1.45, ease: 'power3.inOut' }, 0)
      .to(idleState, { spread: 0.16, chevZ: 0.10, duration: 0.55, ease: 'power2.out' }, 0.15)
      .to(idleState, { spread: 0, chevZ: 0, duration: 0.55, ease: 'expo.out' }, 0.82)
      .add(() => emitirPulsoAnillo(false), 1.05)
      .set(idleState, { rotY: 0 });
    return tl;
  },
  () => {
    const tl = gsap.timeline();
    tl.set(idleState, { sweepPos: 0, sweepAmp: 0 })
      .to(idleState, { sweepAmp: 1.55, meterPulse: 0.55, duration: 0.22, ease: 'power2.out' }, 0)
      .to(idleState, { sweepPos: 48, dialZ: '+=0.7854', duration: 1.35, ease: 'power2.inOut' }, 0.05)
      .to(idleState, { barScaleY: 0.08, duration: 0.28, ease: 'power2.out', yoyo: true, repeat: 1 }, 0.45)
      .to(idleState, { sweepAmp: 0, meterPulse: 0, duration: 0.35, ease: 'power2.out' }, 1.2);
    return tl;
  },
  () => {
    const tl = gsap.timeline();
    const dir = Math.random() < 0.5 ? 1 : -1;
    tl.to(idleState, { rotY: -0.44 * dir, rotX: 0.09, chevZ: 0.07, duration: 0.62, ease: 'power3.out' })
      .to(idleState, { rotY: 0.38 * dir, rotX: -0.07, chevZ: 0.10, spread: 0.06, duration: 0.85, ease: 'power3.inOut' }, '+=0.38')
      .to(idleState, { rotY: 0, rotX: 0, chevZ: 0, spread: 0, duration: 0.68, ease: 'power3.out' }, '+=0.32');
    return tl;
  },
  () => {
    const tl = gsap.timeline();
    tl.to(idleState, { chevY: 0.19, spread: 0.09, duration: 0.42, ease: 'power3.out' }, 0)
      .to(idleState, { barRotY: Math.PI, duration: 0.62, ease: 'power3.inOut' }, 0.16)
      .to(idleState, { chevY: 0, spread: 0, duration: 0.46, ease: 'expo.out' }, 0.72)
      .add(() => emitirPulsoAnillo(false), 0.78)
      .set(idleState, { barRotY: 0 });
    return tl;
  },
  () => {
    const tl = gsap.timeline();
    tl.to(idleState, { spread: 0.10, barScaleY: 0.10, meterPulse: 0.55, duration: 0.16, ease: 'power2.out' })
      .to(idleState, { spread: 0, barScaleY: 0, meterPulse: 0.15, duration: 0.22, ease: 'power3.out' })
      .to(idleState, { spread: 0.16, barScaleY: 0.14, meterPulse: 0.85, duration: 0.18, ease: 'power2.out' }, '+=0.06')
      .add(() => emitirPulsoAnillo(false))
      .to(idleState, { spread: 0, barScaleY: 0, meterPulse: 0, duration: 0.48, ease: 'expo.out' });
    return tl;
  },
];

function programarIdle(demoraMs = null) {
  clearTimeout(idleTimer);
  if (reducedMotion) return;
  const espera = demoraMs ?? (6500 + Math.random() * 6500);
  idleTimer = setTimeout(() => {
    if (document.hidden || estado !== 'esperando' || isDragging || introTl.isActive()) {
      programarIdle(4500);
      return;
    }
    let idx = Math.floor(Math.random() * IDLE_GESTURES.length);
    if (idx === lastIdleIdx) idx = (idx + 1) % IDLE_GESTURES.length;
    lastIdleIdx = idx;
    activeIdleTl = IDLE_GESTURES[idx]();
    activeIdleTl.eventCallback('onComplete', () => {
      activeIdleTl = null;
      programarIdle();
    });
  }, espera);
}
programarIdle(4200);
document.addEventListener('visibilitychange', () => {
  if (document.hidden) cancelarIdle(true);
  else if (estado === 'esperando') programarIdle(4000);
});

function transicionarEstadoGSAP(nuevoEstado) {
  if (nuevoEstado !== 'esperando') {
    cancelarIdle(false);
    if (window.__axReady) {
      axCancelarGesto();
      if (estilo === 'astryx' && (nuevoEstado === 'escuchando' || nuevoEstado === 'hablando')) {
        axDispararOnda(true);
        axDispararDestello();
      }
    }
  } else {
    programarIdle(6000 + Math.random() * 4000);
    if (window.__axReady && estilo === 'astryx') programarAxIdle(2600 + Math.random() * 2000);
  }

  const baseTick = tema === 'light' ? { r: 0.14, g: 0.14, b: 0.16 } : { r: 0.94, g: 0.94, b: 0.95 };
  const accentRGB = colorAcentoRGB();
  const opts = { duration: reducedMotion ? 0.01 : 0.42, ease: 'power3.out', overwrite: 'auto' };
  if (nuevoEstado === 'esperando') {
    gsap.to(motionState, { ...opts, spreadBase: 0, signalEnergy: 0, spinBoost: 0, dialScale: 1.0 });
    gsap.to(tickMat.color, { ...opts, ...baseTick });
  } else if (nuevoEstado === 'escuchando') {
    gsap.to(motionState, { ...opts, duration: 0.32, spreadBase: 0.15, signalEnergy: 0.45, spinBoost: 0.12, dialScale: 1.03 });
    gsap.to(tickMat.color, { ...opts, ...accentRGB });
  } else if (nuevoEstado === 'pensando') {
    gsap.to(motionState, { ...opts, spreadBase: 0.11, signalEnergy: 0.22, spinBoost: 1.25, dialScale: 0.97 });
    gsap.to(tickMat.color, { ...opts, r: 0.95, g: 0.62, b: 0.04 });
  } else if (nuevoEstado === 'hablando') {
    gsap.to(motionState, { ...opts, duration: 0.25, spreadBase: 0.04, signalEnergy: 0.55, spinBoost: 0.04, dialScale: 1.02 });
    gsap.to(tickMat.color, { ...opts, ...accentRGB });
  } else if (nuevoEstado === 'pantalla') {
    gsap.to(motionState, { ...opts, spreadBase: 0.20, signalEnergy: 0.20, spinBoost: 0, dialScale: 1.04 });
    gsap.to(tickMat.color, { ...opts, ...baseTick });
  } else if (nuevoEstado === 'error') {
    gsap.to(motionState, { ...opts, duration: 0.28, spreadBase: -0.04, signalEnergy: 0.65, spinBoost: 0, dialScale: 0.98 });
  }
}

// ==================== INTERACCIÓN 3D + LOOP ====================
let pointerX = 0, pointerY = 0;
let targetRotY = 0, currentRotY = 0;
let targetRotX = 0, currentRotX = 0;

let voiceEnvelope = [];
let voiceFps = 25;
let voiceStartTime = 0;

pane.addEventListener('pointerdown', (e) => {
  isDragging = true;
  lastX = e.clientX;
  lastY = e.clientY;
  cancelarIdle(false);
});
window.addEventListener('pointerup', () => {
  if (isDragging) {
    isDragging = false;
    if (estado === 'esperando') programarIdle(7000);
  }
});
window.addEventListener('pointermove', (e) => {
  const r = pane.getBoundingClientRect();
  pointerX = Math.max(-1, Math.min(1, ((e.clientX - r.left) / Math.max(1, r.width)) * 2 - 1));
  pointerY = Math.max(-1, Math.min(1, -((e.clientY - r.top) / Math.max(1, r.height)) * 2 + 1));
  if (isDragging) {
    targetRotY += (e.clientX - lastX) * 0.011;
    targetRotX = Math.max(-0.9, Math.min(0.9, targetRotX + (e.clientY - lastY) * 0.008));
    lastX = e.clientX; lastY = e.clientY;
  }
});

pane.addEventListener('dblclick', () => {
  if (reducedMotion) return;
  cancelarIdle(false);
  gsap.fromTo(motionState, { spreadBase: 0.32 }, { spreadBase: 0, duration: 0.7, ease: 'power3.out', overwrite: 'auto' });
  emitirPulsoAnillo(true);
});

function lerp(a, b, t) { return a + (b - a) * t; }
function nivelVozActual() {
  if (estado !== 'hablando' || voiceEnvelope.length === 0) return 0;
  const elapsed = (performance.now() - voiceStartTime) / 1000;
  if (elapsed < 0) return 0;
  const idx = Math.floor(elapsed * voiceFps);
  return (idx >= 0 && idx < voiceEnvelope.length) ? voiceEnvelope[idx] : 0;
}

// ==================== EMBLEMA IMPERFECT DOODLES (ANIMADO A MANO) ====================
const dlTicksEl = document.getElementById('dl-ticks');
const dlDialEl = document.getElementById('dl-dial');
const dlBlobEl = document.getElementById('dl-blob-g');
const dlSparksEl = document.getElementById('dl-sparks');
const dlEmblemEl = document.getElementById('dl-emblem');
const dlLeftEl = document.getElementById('dl-left');
const dlCenterEl = document.getElementById('dl-center');
const dlRightEl = document.getElementById('dl-right');
const dlTurbEl = document.getElementById('doodle-turb');
const dlTickNodes = [];
const DOODLE_SEEDS = [2, 5, 9];
let dlLastBoil = 0;
let dlSeedIdx = 0;
let dlCurSpread = 0;
let dlCurScaleY = 1;
let dlCurTilt = 0;

if (dlTicksEl) {
  const NS = 'http://www.w3.org/2000/svg';
  for (let i = 0; i < 24; i++) {
    // Variación humana determinista: ninguna rayita es idéntica a otra
    const jitterAng = Math.sin(i * 4.7 + 1.3) * 0.032;
    const ang = (i / 24) * Math.PI * 2 + jitterAng;
    const major = (i % 4 === 0);
    const rIn = 138 + Math.cos(i * 3.1) * 2.4;
    const len = (major ? 14.5 : 8.5) + Math.sin(i * 2.9) * 2.1;
    const rOut = rIn + len;
    const bend = Math.sin(i * 5.3) * 1.4;
    const cos = Math.cos(ang), sin = Math.sin(ang);
    const x1 = (cos * rIn).toFixed(1), y1 = (sin * rIn).toFixed(1);
    const xm = (cos * (rIn + len * 0.5) - sin * bend).toFixed(1);
    const ym = (sin * (rIn + len * 0.5) + cos * bend).toFixed(1);
    const x2 = (cos * rOut).toFixed(1), y2 = (sin * rOut).toFixed(1);

    const p = document.createElementNS(NS, 'path');
    p.setAttribute('d', `M ${x1} ${y1} Q ${xm} ${ym}, ${x2} ${y2}`);
    p.setAttribute('stroke', 'var(--doodle-line)');
    p.setAttribute('stroke-width', (major ? 2.2 : 1.55).toFixed(2));
    p.setAttribute('stroke-linecap', 'round');
    p.setAttribute('opacity', major ? '0.62' : '0.34');
    dlTicksEl.appendChild(p);
    dlTickNodes.push({ el: p, major, baseOp: major ? 0.62 : 0.34 });
  }
}

// ==================== EMBLEMA META ASTRYX (ESCULTÓRICO + 10 COREOGRAFÍAS + PARTÍCULAS) ====================
const axAuraEl = document.getElementById('ax-aura-g');
const axRipple1El = document.getElementById('ax-ripple-1');
const axRipple2El = document.getElementById('ax-ripple-2');
const axParticlesEl = document.getElementById('ax-particles');
const axRingOuterEl = document.getElementById('ax-ring-outer');
const axRingCometEl = document.getElementById('ax-ring-comet');
const axRingInnerEl = document.getElementById('ax-ring-inner');
const axEmblemEl = document.getElementById('ax-emblem');
const axLeftEl = document.getElementById('ax-left');
const axCenterEl = document.getElementById('ax-center');
const axRightEl = document.getElementById('ax-right');
const axGlintEl = document.getElementById('ax-glint');
let axCurSpread = 0;
let axCurScaleY = 1;
let axCurTilt = 0;
let axLastVoiceRipple = 0;
let axLastRadarRipple = 0;
let axLastGlint = 0;
let axTl = null;
let axIdleTimer = null;
let axLastGesto = -1;

const axAnim = {
  spread: 0, leftX: 0, rightX: 0, leftY: 0, rightY: 0,
  leftRot: 0, rightRot: 0, leftScale: 1, rightScale: 1,
  centerScaleX: 1, centerScaleY: 1, centerRot: 0,
  emblemX: 0, emblemY: 0, emblemRot: 0, emblemScale: 1,
  ringOuterAdd: 0, ringCometAdd: 0, ringInnerAdd: 0,
  ringScale: 0, auraBoost: 0, particleBurst: 0,
};

// 8 partículas luminosas alrededor del emblema Astryx
const axPartNodes = [];
if (axParticlesEl) {
  const NS = 'http://www.w3.org/2000/svg';
  for (let i = 0; i < 8; i++) {
    const c = document.createElementNS(NS, 'circle');
    const baseR = 104 + (i % 4) * 14 + Math.sin(i * 2.1) * 5;
    const baseAng = (i / 8) * Math.PI * 2 + 0.35;
    const rad = 1.8 + (i % 3) * 0.75;
    c.setAttribute('r', rad.toFixed(2));
    c.setAttribute('fill', i % 2 === 0 ? 'var(--ax-accent-2)' : '#ffffff');
    c.setAttribute('opacity', '0.28');
    axParticlesEl.appendChild(c);
    axPartNodes.push({
      el: c,
      baseR,
      baseAng,
      speed: (i % 2 === 0 ? 0.16 : -0.12) * (0.8 + (i % 3) * 0.25),
      phase: i * 1.15,
    });
  }
}

const axRip1 = { s: 0.88, op: 0 };
const axRip2 = { s: 0.88, op: 0 };
function axDispararOnda(doble = false) {
  if (reducedMotion || estilo !== 'astryx' || !axRipple1El) return;
  gsap.killTweensOf(axRip1);
  axRip1.s = 0.86; axRip1.op = 0.78;
  gsap.to(axRip1, {
    s: 1.32, op: 0, duration: 1.05, ease: 'power2.out',
    onUpdate: () => {
      axRipple1El.setAttribute('transform', `translate(180 180) scale(${axRip1.s.toFixed(3)})`);
      axRipple1El.setAttribute('opacity', axRip1.op.toFixed(3));
    },
  });
  if (doble && axRipple2El) {
    gsap.killTweensOf(axRip2);
    axRip2.s = 0.86; axRip2.op = 0;
    gsap.to(axRip2, {
      s: 1.38, op: 0, delay: 0.15, duration: 1.15, ease: 'power2.out',
      onStart: () => { axRip2.op = 0.56; },
      onUpdate: () => {
        axRipple2El.setAttribute('transform', `translate(180 180) scale(${axRip2.s.toFixed(3)})`);
        axRipple2El.setAttribute('opacity', axRip2.op.toFixed(3));
      },
    });
  }
}

const axGlintSt = { y: -155, op: 0 };
function axDispararDestello() {
  if (reducedMotion || estilo !== 'astryx' || !axGlintEl) return;
  gsap.killTweensOf(axGlintSt);
  axGlintSt.y = -155; axGlintSt.op = 0.9;
  gsap.to(axGlintSt, {
    y: 145, duration: 0.72, ease: 'power2.inOut',
    onUpdate: () => {
      axGlintEl.setAttribute('y', axGlintSt.y.toFixed(1));
      axGlintEl.setAttribute('opacity', axGlintSt.op.toFixed(2));
    },
    onComplete: () => { axGlintEl.setAttribute('opacity', '0'); },
  });
}

function axCancelarGesto() {
  clearTimeout(axIdleTimer);
  if (axTl) { axTl.kill(); axTl = null; }
  gsap.to(axAnim, {
    spread: 0, leftX: 0, rightX: 0, leftY: 0, rightY: 0,
    leftRot: 0, rightRot: 0, leftScale: 1, rightScale: 1,
    centerScaleX: 1, centerScaleY: 1, centerRot: 0,
    emblemX: 0, emblemY: 0, emblemRot: 0, emblemScale: 1,
    ringScale: 0, auraBoost: 0, particleBurst: 0,
    duration: 0.35, ease: 'power2.out', overwrite: 'auto',
  });
}

function axEjecutarGesto(forzado = -1) {
  if (reducedMotion || document.hidden || estilo !== 'astryx') return;
  if (axTl) { axTl.kill(); axTl = null; }

  let idx = forzado;
  if (idx < 0 || idx > 9) {
    do { idx = Math.floor(Math.random() * 10); } while (idx === axLastGesto);
  }
  axLastGesto = idx;

  const tl = gsap.timeline({
    onComplete: () => {
      axTl = null;
      if (estado === 'esperando' && estilo === 'astryx') programarAxIdle();
    },
  });
  axTl = tl;

  switch (idx) {
    case 0: // 1. Floración orbital + doble onda + destello
      tl.call(() => { axDispararOnda(true); axDispararDestello(); })
        .to(axAnim, { spread: 18, centerScaleY: 1.14, ringScale: 0.09, auraBoost: 0.28, particleBurst: 1, duration: 0.65, ease: 'power3.out' })
        .to(axAnim, { ringCometAdd: axAnim.ringCometAdd + 220, duration: 1.1, ease: 'power2.inOut' }, 0)
        .to(axAnim, { spread: 0, centerScaleY: 1, ringScale: 0, auraBoost: 0, particleBurst: 0, duration: 0.85, ease: 'elastic.out(1, 0.55)' });
      break;
    case 1: // 2. Saludo / aplauso elástico de chevrones
      tl.to(axAnim, { spread: -10, leftRot: 7, rightRot: -7, centerScaleY: 0.92, duration: 0.28, ease: 'power2.in' })
        .call(() => { axDispararOnda(true); axDispararDestello(); })
        .to(axAnim, { spread: 20, leftRot: -10, rightRot: 10, centerScaleY: 1.16, auraBoost: 0.32, particleBurst: 1, duration: 0.45, ease: 'back.out(2.2)' })
        .to(axAnim, { spread: 0, leftRot: 0, rightRot: 0, centerScaleY: 1, auraBoost: 0, particleBurst: 0, duration: 0.8, ease: 'elastic.out(1, 0.5)' });
      break;
    case 2: // 3. Cascada armónica (izq -> centro -> der)
      tl.to(axAnim, { leftScale: 1.14, leftX: -9, duration: 0.24, ease: 'power2.out' })
        .to(axAnim, { leftScale: 1, leftX: 0, duration: 0.36, ease: 'power2.inOut' })
        .call(() => axDispararDestello(), null, 0.14)
        .to(axAnim, { centerScaleY: 1.18, auraBoost: 0.24, duration: 0.24, ease: 'power2.out' }, 0.14)
        .to(axAnim, { centerScaleY: 1, auraBoost: 0, duration: 0.36, ease: 'power2.inOut' }, 0.38)
        .to(axAnim, { rightScale: 1.14, rightX: 9, duration: 0.24, ease: 'power2.out' }, 0.28)
        .to(axAnim, { rightScale: 1, rightX: 0, duration: 0.38, ease: 'power2.inOut' }, 0.52)
        .to(idleState, { meterPulse: 0.85, duration: 0.26, yoyo: true, repeat: 1, ease: 'sine.inOut' }, 0.12);
      break;
    case 3: // 4. Giro cuántico opuesto + impulso orbital
      tl.to(axAnim, { leftY: -14, rightY: 14, leftRot: -14, rightRot: 14, ringOuterAdd: axAnim.ringOuterAdd + 140, ringInnerAdd: axAnim.ringInnerAdd - 110, duration: 0.65, ease: 'power2.inOut' })
        .to(axAnim, { leftY: 12, rightY: -12, leftRot: 12, rightRot: -12, auraBoost: 0.2, duration: 0.7, ease: 'sine.inOut' })
        .to(axAnim, { leftY: 0, rightY: 0, leftRot: 0, rightRot: 0, auraBoost: 0, duration: 0.6, ease: 'power3.out' });
      break;
    case 4: // 5. Latido doble + doble onda expansiva
      tl.call(() => axDispararOnda(false))
        .to(axAnim, { emblemScale: 1.09, centerScaleY: 1.12, auraBoost: 0.30, duration: 0.18, ease: 'power2.out' })
        .to(axAnim, { emblemScale: 1.0, centerScaleY: 1.0, auraBoost: 0.08, duration: 0.20, ease: 'power2.in' })
        .call(() => { axDispararOnda(true); axDispararDestello(); })
        .to(axAnim, { emblemScale: 1.12, spread: 11, auraBoost: 0.36, particleBurst: 0.8, duration: 0.20, ease: 'power2.out' })
        .to(axAnim, { emblemScale: 1.0, spread: 0, auraBoost: 0, particleBurst: 0, duration: 0.62, ease: 'elastic.out(1, 0.55)' });
      break;
    case 5: // 6. Látigo de cometa 360° + destello
      tl.call(() => axDispararDestello())
        .to(axAnim, { ringCometAdd: axAnim.ringCometAdd + 360, ringOuterAdd: axAnim.ringOuterAdd + 180, ringScale: 0.07, emblemRot: 5, duration: 1.05, ease: 'power3.inOut' })
        .to(axAnim, { ringScale: 0, emblemRot: 0, duration: 0.55, ease: 'power2.out' });
      break;
    case 6: // 7. Constelación viva (partículas brillan y se expanden)
      tl.call(() => axDispararOnda(false))
        .to(axAnim, { particleBurst: 1.25, auraBoost: 0.26, ringScale: 0.08, emblemY: -8, duration: 0.85, ease: 'sine.inOut' })
        .to(axAnim, { particleBurst: 0, auraBoost: 0, ringScale: 0, emblemY: 0, duration: 0.95, ease: 'sine.inOut' });
      break;
    case 7: // 8. Respiración portal profunda
      tl.to(axAnim, { emblemScale: 1.06, spread: 13, ringScale: 0.10, auraBoost: 0.28, emblemY: -9, duration: 1.15, ease: 'sine.inOut' })
        .call(() => axDispararDestello())
        .to(axAnim, { emblemScale: 1, spread: 0, ringScale: 0, auraBoost: 0, emblemY: 0, duration: 1.25, ease: 'sine.inOut' });
      break;
    case 8: // 9. Pirueta 3D de la cápsula central + destello
      tl.to(axAnim, { centerScaleX: 0.08, spread: 12, duration: 0.24, ease: 'power2.in' })
        .call(() => { axDispararOnda(true); axDispararDestello(); })
        .to(axAnim, { centerScaleX: 1.08, centerScaleY: 1.1, auraBoost: 0.34, particleBurst: 0.9, duration: 0.28, ease: 'power2.out' })
        .to(axAnim, { centerScaleX: 1, centerScaleY: 1, spread: 0, auraBoost: 0, particleBurst: 0, duration: 0.72, ease: 'elastic.out(1, 0.5)' });
      break;
    default: // 10. Onda Lissajous / balanceo orbital
      tl.to(axAnim, { emblemX: 9, emblemY: -7, emblemRot: 6, leftRot: -6, rightRot: 6, ringCometAdd: axAnim.ringCometAdd + 180, duration: 0.65, ease: 'sine.inOut' })
        .to(axAnim, { emblemX: -9, emblemY: 6, emblemRot: -6, leftRot: 6, rightRot: -6, auraBoost: 0.2, duration: 0.75, ease: 'sine.inOut' })
        .to(axAnim, { emblemX: 0, emblemY: 0, emblemRot: 0, leftRot: 0, rightRot: 0, auraBoost: 0, duration: 0.65, ease: 'power2.out' });
      break;
  }
}

function programarAxIdle(delayMs) {
  clearTimeout(axIdleTimer);
  if (reducedMotion || estilo !== 'astryx' || estado !== 'esperando') return;
  const ms = typeof delayMs === 'number' ? delayMs : (3600 + Math.random() * 2800);
  axIdleTimer = setTimeout(() => {
    if (estilo === 'astryx' && estado === 'esperando' && !document.hidden) {
      axEjecutarGesto();
    }
  }, ms);
}

// Al hacer clic en el emblema Astryx: dispara una animación instantánea + doble onda
let axDownPos = null;
pane.addEventListener('pointerdown', (e) => {
  if (estilo === 'astryx') axDownPos = { x: e.clientX, y: e.clientY };
});
pane.addEventListener('pointerup', (e) => {
  if (estilo === 'astryx' && axDownPos) {
    const dist = Math.hypot(e.clientX - axDownPos.x, e.clientY - axDownPos.y);
    axDownPos = null;
    if (dist < 10) {
      axDispararOnda(true);
      axEjecutarGesto();
    }
  }
});

// Arrancar coreografías Astryx si ya está activo al cargar
window.__axReady = true;
if (estilo === 'astryx') {
  axDispararOnda(false);
  axDispararDestello();
  programarAxIdle(1800);
}

// ==================== EMBLEMAS FROST & MATERIAL 3 (EXPRESSIVE) ====================
const apAuraEl = document.getElementById('ap-aura-g');
const apDiscEl = document.getElementById('ap-glass-disc');
const apPrismRingEl = document.getElementById('ap-prism-ring');
const apPrismGradEl = document.getElementById('ap-prism-grad');
const apEmblemEl = document.getElementById('ap-emblem');
const apLeftEl = document.getElementById('ap-left');
const apCenterEl = document.getElementById('ap-center');
const apRightEl = document.getElementById('ap-right');
let apCurSpread = 0, apCurScaleY = 1, apCurTilt = 0;
const apPress = { s: 1, glow: 0 };

// Respuesta elástica de resorte Frost al tocar el squircle
let apDownPos = null;
pane.addEventListener('pointerdown', (e) => {
  if (estilo === 'apple') {
    apDownPos = { x: e.clientX, y: e.clientY };
    if (!reducedMotion) gsap.to(apPress, { s: 0.96, glow: 0.35, duration: 0.14, ease: 'power2.out', overwrite: 'auto' });
  }
});
pane.addEventListener('pointerup', () => {
  if (estilo === 'apple' && apDownPos) {
    apDownPos = null;
    if (!reducedMotion) {
      gsap.to(apPress, { s: 1, glow: 0, duration: 0.65, ease: 'elastic.out(1, 0.55)', overwrite: 'auto' });
    }
  }
});

const m3OrbitEl = document.getElementById('m3-orbit');
const m3ScallopG = document.getElementById('m3-scallop-g');
const m3ScallopPath = document.getElementById('m3-scallop-path');
const m3EmblemEl = document.getElementById('m3-emblem');
const m3LeftEl = document.getElementById('m3-left');
const m3CenterEl = document.getElementById('m3-center');
const m3RightEl = document.getElementById('m3-right');
let m3CurSpread = 0, m3CurScaleY = 1, m3CurTilt = 0;

// Generar forma festoneada exacta de 12 pétalos (Tonal)
if (m3ScallopPath) {
  const N = 12, STEPS = 120, R0 = 120, AMP = 8.5;
  let d = '';
  for (let i = 0; i < STEPS; i++) {
    const a = (i / STEPS) * Math.PI * 2;
    const r = R0 + AMP * Math.cos(N * a);
    const x = (Math.cos(a) * r).toFixed(2);
    const y = (Math.sin(a) * r).toFixed(2);
    d += (i === 0 ? `M ${x} ${y}` : ` L ${x} ${y}`);
  }
  m3ScallopPath.setAttribute('d', d + ' Z');
}

const clock = new THREE.Clock();

// ==================== ESTRELLA CROMO + ÓRBITA ELÁSTICA UNIFICADA (6 ESTILOS) ====================
const takiStageEl = document.getElementById('taki-stage');
const deskAudio = { playing: false, live: false, bass: 0, mid: 0, high: 0, beat: 0 };
let takiStarEngine = null;

function initTakiStarDesktop() {
  if (!takiStageEl || !window.TakiStarEngine || takiStarEngine) return;
  takiStarEngine = new window.TakiStarEngine({
    getTelemetry: () => ({
      state: (estado === 'esperando' && deskAudio.playing) ? 'musica' : estado,
      voice: nivelVozActual(),
      audio: deskAudio,
    }),
  });
  takiStarEngine.add(takiStageEl, 'dk-main', { mini: false, style: estilo, theme: tema, colorKey: `${m3Hex}:${m3Vib}` });
  window.__takiStarActive = true;
  window.__syncTakiStar = () => {
    if (takiStarEngine) takiStarEngine.setAppearance(estilo, tema, `${m3Hex}:${m3Vib}`);
  };
  takiStageEl.addEventListener('click', () => {
    if (takiStarEngine) takiStarEngine.triggerSpin(1.18);
  });

  // Sondeo ligero de música y espectro real del equipo para Música Estelar ★ en Escritorio 3D
  let specBusy = false;
  let specId = null;
  const pollSpectrum = async () => {
    if (specBusy || document.hidden || !deskAudio.playing) return;
    specBusy = true;
    try {
      const r = await fetch('/musica/espectro', { cache: 'no-store' });
      if (r.ok) {
        const d = await r.json();
        if (d && d.activo && Array.isArray(d.bandas) && d.bandas.length === 12) {
          let b = 0, m = 0, h = 0;
          for (let i = 0; i < 12; i++) {
            const v = Math.max(0, Math.min(1, Number(d.bandas[i]) || 0));
            if (i < 4) b += v; else if (i < 8) m += v; else h += v;
          }
          deskAudio.live = true;
          deskAudio.bass = b / 4;
          deskAudio.mid  = m / 4;
          deskAudio.high = h / 4;
          deskAudio.beat = Math.max(0, Math.min(1, Number(d.beat) || 0));
        } else {
          deskAudio.live = false;
        }
      }
    } catch {} finally { specBusy = false; }
  };
  const pollMusic = async () => {
    if (document.hidden) return;
    try {
      const r = await fetch('/musica', { cache: 'no-store' });
      if (r.ok) {
        const d = await r.json();
        const p = d && d.pista && d.pista.estado === 'Playing';
        deskAudio.playing = Boolean(p);
        if (deskAudio.playing && !specId) {
          pollSpectrum();
          specId = setInterval(pollSpectrum, 45);
        } else if (!deskAudio.playing && specId) {
          clearInterval(specId);
          specId = null;
          deskAudio.live = false;
        }
      }
    } catch {}
  };
  pollMusic();
  setInterval(pollMusic, 3000);
}
initTakiStarDesktop();

function animate() {
  requestAnimationFrame(animate);
  const dt = Math.min(clock.getDelta(), 0.05);
  const t = clock.elapsedTime;
  const voz = nivelVozActual();

  // Ecualizador simétrico centrado (crece desde el centro hacia afuera) + halo reactivo
  const level = estado === 'hablando'
    ? Math.min(1, voz * 1.18)
    : estado === 'escuchando'
      ? 0.25 + Math.abs(Math.sin(t * 5.2)) * 0.42
      : estado === 'pensando'
        ? 0.18 + Math.abs(Math.sin(t * 3.5)) * 0.22
        : (deskAudio.playing && deskAudio.live)
          ? Math.min(1, deskAudio.beat * 1.1)
          : idleState.meterPulse * 0.48;
  const mid = (vuBars.length - 1) / 2;
  for (let i = 0; i < vuBars.length; i++) {
    const distNorm = Math.abs(i - mid) / mid; // 0 en el centro, 1 en los extremos
    const envShape = Math.max(0, 1 - distNorm * 0.92);
    const wave = level * envShape * (0.72 + 0.28 * Math.sin(t * 14 - distNorm * 5.5));
    const lit = wave > 0.09;
    vuBars[i].classList.toggle('lit', lit);
    const hPx = Math.max(3, Math.min(22, lit ? 4 + Math.round(wave * 18) : 3));
    if (vuLastH[i] !== hPx) {
      vuLastH[i] = hPx;
      vuBars[i].style.height = hPx + 'px';
    }
  }
  if (stageHalo) {
    const baseOp = tema === 'light' ? 0.13 : 0.22;
    stageHalo.style.opacity = String(Math.min(0.75, baseOp + level * 0.42));
    const haloScale = 1.0 + level * 0.09;
    stageHalo.style.transform = `scale(${haloScale.toFixed(3)})`;
  }
  if (window.__takiStarActive) return;

  // Modo Boceto: animar el logo dibujado a mano sincronizado con voz/estado
  if (estilo === 'doodles') {
    if (dlEmblemEl) {
      const targetSp = (motionState.spreadBase + idleState.spread) * 44
        + (estado === 'hablando' ? voz * 22 : (reducedMotion ? 0 : Math.sin(t * 1.5) * 1.8));
      dlCurSpread = lerp(dlCurSpread, targetSp, dt * 18);
      dlCurScaleY = lerp(dlCurScaleY, 1 + idleState.barScaleY * 0.6 + voz * 0.15, dt * 18);
      const targetTilt = (estado === 'pensando' ? Math.sin(t * 3.1) * 4.2 : 0)
        + pointerX * 3.5 + idleState.rotY * 14;
      dlCurTilt = lerp(dlCurTilt, targetTilt, dt * 9);

      const floatY = (reducedMotion ? 0 : Math.sin(t * 1.4) * 3.4) - voz * 3.2;
      const offX = pointerX * 6;
      const offY = pointerY * 4.5 + floatY;
      dlEmblemEl.setAttribute('transform', `translate(${(180 + offX).toFixed(1)} ${(180 + offY).toFixed(1)}) rotate(${dlCurTilt.toFixed(2)})`);

      const chevTilt = (voz * 4.8 + idleState.chevY * 18);
      dlLeftEl.setAttribute('transform', `translate(${(-dlCurSpread).toFixed(1)} ${(idleState.chevY * 22).toFixed(1)}) rotate(${(-chevTilt).toFixed(2)})`);
      dlRightEl.setAttribute('transform', `translate(${dlCurSpread.toFixed(1)} ${(-idleState.chevY * 22).toFixed(1)}) rotate(${chevTilt.toFixed(2)})`);
      dlCenterEl.setAttribute('transform', `scale(1 ${dlCurScaleY.toFixed(3)}) rotate(${(idleState.barRotY * 10).toFixed(2)})`);

      const blobScale = 0.96 + level * 0.16 + (reducedMotion ? 0 : Math.sin(t * 1.1) * 0.025);
      const blobRot = reducedMotion ? -4 : -4 + Math.sin(t * 0.65) * 4.5;
      dlBlobEl.setAttribute('transform', `translate(180 180) rotate(${blobRot.toFixed(2)}) scale(${blobScale.toFixed(3)})`);

      const dialDeg = reducedMotion ? 0 : (t * (estado === 'pensando' ? -24 : 2.2) + idleState.dialZ * 57.3);
      const dialSc = 1 + idleState.dialScale * 0.5 + voz * 0.045;
      dlDialEl.setAttribute('transform', `translate(180 180) rotate(${dialDeg.toFixed(2)}) scale(${dialSc.toFixed(3)})`);

      const sparkOp = estado === 'hablando'
        ? Math.min(0.95, 0.28 + voz * 0.85)
        : estado === 'escuchando'
          ? 0.42 + Math.abs(Math.sin(t * 5)) * 0.35
          : estado === 'pensando'
            ? 0.30 + Math.abs(Math.sin(t * 3.5)) * 0.28
            : Math.min(0.75, 0.14 + idleState.meterPulse * 0.55);
      const sparkSc = 0.92 + level * 0.14;
      dlSparksEl.setAttribute('opacity', sparkOp.toFixed(2));
      dlSparksEl.setAttribute('transform', `translate(${(180 + offX * 0.6).toFixed(1)} ${(180 + offY * 0.6).toFixed(1)}) scale(${sparkSc.toFixed(3)})`);

      // Efecto sutil de "line boil" artesanal (como animación cuadro a cuadro en cuaderno)
      if (!reducedMotion && !document.hidden && dlTurbEl) {
        const boilMs = (estado === 'hablando' || estado === 'pensando') ? 140 : 280;
        const now = performance.now();
        if (now - dlLastBoil >= boilMs) {
          dlLastBoil = now;
          dlSeedIdx = (dlSeedIdx + 1) % DOODLE_SEEDS.length;
          dlTurbEl.setAttribute('seed', String(DOODLE_SEEDS[dlSeedIdx]));
        }
      }
      for (let i = 0; i < dlTickNodes.length; i++) {
        const tn = dlTickNodes[i];
        let op = tn.baseOp;
        if (estado === 'hablando') op = Math.min(1, tn.baseOp + voz * (0.45 + 0.35 * Math.sin(t * 14 + i * 0.9)));
        else if (estado === 'escuchando') op = Math.min(1, tn.baseOp + Math.abs(Math.sin(t * 5 + i * 0.6)) * 0.35);
        else if (idleState.sweepAmp > 0.01) {
          const idx48 = i * 2;
          const dist = Math.min(Math.abs(idx48 - idleState.sweepPos), 48 - Math.abs(idx48 - idleState.sweepPos));
          op = Math.min(1, tn.baseOp + Math.max(0, 1 - dist / 6) * 0.5);
        }
        tn.el.setAttribute('opacity', op.toFixed(2));
      }
    }
    return;
  }

  // Modo Nebula: emblema escultórico + 10 coreografías + cometa + partículas + ondas reactivas
  if (estilo === 'astryx') {
    if (axEmblemEl) {
      const nowMs = performance.now();
      // Ondas automáticas en picos de voz, radar al escuchar y destello al pensar
      if (estado === 'hablando' && voz > 0.45 && nowMs - axLastVoiceRipple > 340) {
        axLastVoiceRipple = nowMs;
        axDispararOnda(voz > 0.78);
      } else if (estado === 'escuchando' && nowMs - axLastRadarRipple > 1250) {
        axLastRadarRipple = nowMs;
        axDispararOnda(false);
      } else if (estado === 'pensando' && nowMs - axLastGlint > 1400) {
        axLastGlint = nowMs;
        axDispararDestello();
      }

      const listenPull = estado === 'escuchando' ? -4.5 : 0;
      const thinkWave = estado === 'pensando' ? Math.sin(t * 4.2) * 5.5 : 0;
      const targetSp = (motionState.spreadBase + idleState.spread) * 42 + axAnim.spread + listenPull + thinkWave
        + (estado === 'hablando' ? voz * 22 : (reducedMotion ? 0 : Math.sin(t * 1.4) * 2.0));
      axCurSpread = lerp(axCurSpread, targetSp, dt * 20);
      axCurScaleY = lerp(axCurScaleY, axAnim.centerScaleY + idleState.barScaleY * 0.45 + voz * 0.16, dt * 20);
      const targetTilt = (estado === 'pensando' ? Math.sin(t * 2.8) * 4.5 : 0)
        + pointerX * 3.4 + idleState.rotY * 12 + axAnim.emblemRot;
      axCurTilt = lerp(axCurTilt, targetTilt, dt * 10);

      const floatY = (reducedMotion ? 0 : Math.sin(t * 1.35) * 3.6) - voz * 3.2;
      const offX = pointerX * 8 + axAnim.emblemX;
      const offY = pointerY * 6 + floatY + axAnim.emblemY;
      axEmblemEl.setAttribute(
        'transform',
        `translate(${(180 + offX).toFixed(1)} ${(180 + offY).toFixed(1)}) rotate(${axCurTilt.toFixed(2)}) scale(${axAnim.emblemScale.toFixed(3)})`
      );

      const voiceTilt = estado === 'hablando' ? voz * 5.5 : 0;
      const lx = -axCurSpread + axAnim.leftX;
      const rx = axCurSpread + axAnim.rightX;
      const ly = idleState.chevY * 18 + axAnim.leftY + (estado === 'pensando' ? Math.sin(t * 4.2) * 5 : 0);
      const ry = -idleState.chevY * 18 + axAnim.rightY - (estado === 'pensando' ? Math.sin(t * 4.2) * 5 : 0);
      axLeftEl.setAttribute('transform', `translate(${lx.toFixed(1)} ${ly.toFixed(1)}) rotate(${(axAnim.leftRot - voiceTilt).toFixed(2)}) scale(${axAnim.leftScale.toFixed(3)})`);
      axRightEl.setAttribute('transform', `translate(${rx.toFixed(1)} ${ry.toFixed(1)}) rotate(${(axAnim.rightRot + voiceTilt).toFixed(2)}) scale(${axAnim.rightScale.toFixed(3)})`);
      axCenterEl.setAttribute('transform', `rotate(${axAnim.centerRot.toFixed(2)}) scale(${axAnim.centerScaleX.toFixed(3)} ${axCurScaleY.toFixed(3)})`);

      const auraSc = 0.92 + level * 0.28 + axAnim.auraBoost + (reducedMotion ? 0 : Math.sin(t * 1.2) * 0.035);
      axAuraEl.setAttribute('transform', `translate(${(180 + offX * 0.25).toFixed(1)} ${(180 + offY * 0.25).toFixed(1)}) scale(${auraSc.toFixed(3)})`);

      const outerDeg = reducedMotion ? 0 : (t * (estado === 'pensando' ? 76 : estado === 'hablando' ? 32 : 12) + idleState.dialZ * 57.3 + axAnim.ringOuterAdd);
      const cometDeg = reducedMotion ? 0 : (t * (estado === 'pensando' ? -155 : estado === 'hablando' ? -68 : -26) + axAnim.ringCometAdd);
      const innerDeg = reducedMotion ? 0 : (-t * (estado === 'pensando' ? 48 : 8) + axAnim.ringInnerAdd);
      const ringSc = 1 + idleState.dialScale * 0.4 + axAnim.ringScale + level * 0.07;
      const rxOff = (180 + offX * 0.45).toFixed(1);
      const ryOff = (180 + offY * 0.45).toFixed(1);
      axRingOuterEl.setAttribute('transform', `translate(${rxOff} ${ryOff}) rotate(${outerDeg.toFixed(2)}) scale(${ringSc.toFixed(3)})`);
      if (axRingCometEl) {
        axRingCometEl.setAttribute('transform', `translate(${rxOff} ${ryOff}) rotate(${cometDeg.toFixed(2)}) scale(${(ringSc * 1.01).toFixed(3)})`);
      }
      axRingInnerEl.setAttribute('transform', `translate(${rxOff} ${ryOff}) rotate(${innerDeg.toFixed(2)}) scale(${(1 + axAnim.ringScale * 0.6 + level * 0.035).toFixed(3)})`);

      // Partículas orbitales con parpadeo suave y expansión en gestos/voz
      const burst = axAnim.particleBurst + level * 0.65;
      for (let i = 0; i < axPartNodes.length; i++) {
        const pn = axPartNodes[i];
        const ang = pn.baseAng + (reducedMotion ? 0 : t * pn.speed * (estado === 'pensando' ? 3.2 : 1));
        const r = pn.baseR + burst * 16 + (reducedMotion ? 0 : Math.sin(t * 2.1 + pn.phase) * 4.5);
        pn.el.setAttribute('cx', (Math.cos(ang) * r).toFixed(1));
        pn.el.setAttribute('cy', (Math.sin(ang) * r).toFixed(1));
        const op = Math.min(0.95, 0.20 + Math.abs(Math.sin(t * 1.9 + pn.phase)) * 0.36 + burst * 0.42);
        pn.el.setAttribute('opacity', op.toFixed(2));
      }
    }
    return;
  }

  // Modo Sora: vidrio satinado con halo continuo y paralaje suave
  if (estilo === 'apple') {
    if (apEmblemEl) {
      const targetSp = (motionState.spreadBase + idleState.spread) * 32
        + (estado === 'hablando' ? voz * 16 : (reducedMotion ? 0 : Math.sin(t * 1.15) * 1.4));
      apCurSpread = lerp(apCurSpread, targetSp, dt * 18);
      apCurScaleY = lerp(apCurScaleY, 1 + idleState.barScaleY * 0.35 + voz * 0.12, dt * 18);
      const targetTilt = (estado === 'pensando' ? Math.sin(t * 2.1) * 2.2 : 0)
        + pointerX * 2.2 + idleState.rotY * 8;
      apCurTilt = lerp(apCurTilt, targetTilt, dt * 9);

      const floatY = (reducedMotion ? 0 : Math.sin(t * 1.1) * 2.6) - voz * 2.2;
      // Paralaje en 2 capas estilo Frost (el emblema flota delante del squircle)
      const sqX = pointerX * 3.2;
      const sqY = pointerY * 2.6 + floatY * 0.65;
      const mkX = pointerX * 7.2;
      const mkY = pointerY * 5.2 + floatY;
      const sc = apPress.s * (1 + idleState.dialScale * 0.25 + level * 0.045);

      apDiscEl.setAttribute('transform', `translate(${(180 + sqX).toFixed(1)} ${(180 + sqY).toFixed(1)}) scale(${sc.toFixed(3)})`);
      apEmblemEl.setAttribute('transform', `translate(${(180 + mkX).toFixed(1)} ${(180 + mkY).toFixed(1)}) rotate(${apCurTilt.toFixed(2)}) scale(${apPress.s.toFixed(3)})`);
      apLeftEl.setAttribute('transform', `translate(${(-apCurSpread).toFixed(1)} ${(idleState.chevY * 12).toFixed(1)})`);
      apRightEl.setAttribute('transform', `translate(${apCurSpread.toFixed(1)} ${(-idleState.chevY * 12).toFixed(1)})`);
      apCenterEl.setAttribute('transform', `scale(1 ${apCurScaleY.toFixed(3)})`);

      // Halo continuo Frost: sobrio en reposo, vivo al escuchar/hablar/pensar
      const baseGlow = tema === 'light' ? 0.34 : 0.44;
      const glowOp = Math.min(0.95, baseGlow + level * 0.48 + apPress.glow + (estado === 'pensando' ? 0.28 : 0));
      const auraSc = sc * (1.0 + level * 0.05 + (reducedMotion ? 0 : Math.sin(t * 1.2) * 0.015));
      apAuraEl.setAttribute('opacity', glowOp.toFixed(2));
      apAuraEl.setAttribute('transform', `translate(${(180 + sqX).toFixed(1)} ${(180 + sqY).toFixed(1)}) scale(${auraSc.toFixed(3)})`);
      apPrismRingEl.setAttribute('opacity', Math.min(0.95, 0.36 + level * 0.52 + apPress.glow + (estado === 'pensando' ? 0.3 : 0)).toFixed(2));

      // Flujo continuo del espectro Frost rotando suavemente dentro del degradado
      if (!reducedMotion && apPrismGradEl) {
        const gradDeg = (t * (estado === 'pensando' ? 78 : estado === 'hablando' ? 42 : 16)) % 360;
        apPrismGradEl.setAttribute('gradientTransform', `rotate(${gradDeg.toFixed(1)} 0.5 0.5)`);
      }
    }
    return;
  }

  // Modo Tonal: contenedor festoneado 12 pétalos + emblema plano tonal sincronizado con voz
  if (estilo === 'material3') {
    if (m3EmblemEl) {
      const targetSp = (motionState.spreadBase + idleState.spread) * 36
        + (estado === 'hablando' ? voz * 18 : (reducedMotion ? 0 : Math.sin(t * 1.4) * 1.4));
      m3CurSpread = lerp(m3CurSpread, targetSp, dt * 20);
      m3CurScaleY = lerp(m3CurScaleY, 1 + idleState.barScaleY * 0.45 + voz * 0.16, dt * 20);
      const targetTilt = (estado === 'pensando' ? Math.sin(t * 2.8) * 3.5 : 0)
        + pointerX * 2.4 + idleState.rotY * 10;
      m3CurTilt = lerp(m3CurTilt, targetTilt, dt * 10);

      const floatY = (reducedMotion ? 0 : Math.sin(t * 1.35) * 2.8) - voz * 2.4;
      const offX = pointerX * 5.0;
      const offY = pointerY * 3.8 + floatY;
      m3EmblemEl.setAttribute('transform', `translate(${(180 + offX).toFixed(1)} ${(180 + offY).toFixed(1)}) rotate(${m3CurTilt.toFixed(2)})`);
      m3LeftEl.setAttribute('transform', `translate(${(-m3CurSpread).toFixed(1)} ${(idleState.chevY * 15).toFixed(1)})`);
      m3RightEl.setAttribute('transform', `translate(${m3CurSpread.toFixed(1)} ${(-idleState.chevY * 15).toFixed(1)})`);
      m3CenterEl.setAttribute('transform', `scale(1 ${m3CurScaleY.toFixed(3)})`);

      const scalDeg = reducedMotion ? 0 : (t * (estado === 'pensando' ? 28 : estado === 'hablando' ? 14 : 4.5) + idleState.dialZ * 45);
      const scalSc = 0.98 + idleState.dialScale * 0.4 + level * 0.08;
      m3ScallopG.setAttribute('transform', `translate(${(180 + offX * 0.3).toFixed(1)} ${(180 + offY * 0.3).toFixed(1)}) rotate(${scalDeg.toFixed(2)}) scale(${scalSc.toFixed(3)})`);

      const orbDeg = reducedMotion ? 0 : (-t * (estado === 'pensando' ? 36 : 7));
      m3OrbitEl.setAttribute('transform', `translate(180 180) rotate(${orbDeg.toFixed(2)}) scale(${(1 + level * 0.04).toFixed(3)})`);
    }
    return;
  }

  rimLight.position.x = Math.cos(t * 0.4) * 4.2;
  rimLight.position.y = Math.sin(t * 0.3) * 2.5;

  if (!isDragging) {
    if (motionState.spinBoost > 0.3 && !reducedMotion) {
      targetRotY += dt * motionState.spinBoost;
      targetRotX = lerp(targetRotX, Math.sin(t * 1.4) * 0.10, dt * 3);
    } else if (estado === 'pantalla') {
      targetRotY = lerp(targetRotY, 0.36, dt * 4);
      targetRotX = lerp(targetRotX, -0.14, dt * 4);
    } else {
      targetRotY = lerp(targetRotY, pointerX * 0.28 + (reducedMotion ? 0 : Math.sin(t * 0.48) * 0.06), dt * 2.5);
      targetRotX = lerp(targetRotX, -pointerY * 0.16 + (reducedMotion ? 0 : Math.cos(t * 0.42) * 0.03), dt * 2.5);
    }
  }
  currentRotY = lerp(currentRotY, targetRotY, dt * 8);
  currentRotX = lerp(currentRotX, targetRotX, dt * 8);
  emblemRoot.rotation.y = currentRotY + idleState.rotY;
  emblemRoot.rotation.x = currentRotX + idleState.rotX;
  emblemRoot.position.y = (reducedMotion ? 0 : Math.sin(t * 1.3) * 0.035) + voz * 0.04;

  const spread = motionState.spreadBase + idleState.spread + (estado === 'hablando' ? voz * 0.30 : (reducedMotion ? 0 : Math.sin(t * 1.4) * 0.016));
  if (!introTl.isActive()) {
    leftChev.position.x  = lerp(leftChev.position.x, -spread, dt * 22);
    rightChev.position.x = lerp(rightChev.position.x, spread, dt * 22);
    leftChev.position.y  = lerp(leftChev.position.y, idleState.chevY, dt * 18);
    rightChev.position.y = lerp(rightChev.position.y, -idleState.chevY, dt * 18);
    leftChev.position.z  = lerp(leftChev.position.z, idleState.chevZ, dt * 18);
    rightChev.position.z = lerp(rightChev.position.z, idleState.chevZ, dt * 18);
    centerBar.rotation.y = idleState.barRotY;
    centerBar.scale.y    = lerp(centerBar.scale.y, 1.0 + idleState.barScaleY + voz * 0.16, dt * 22);
    centerBar.scale.z    = lerp(centerBar.scale.z, 1.0 + voz * 0.45, dt * 22);
    dialGroup.scale.setScalar(lerp(dialGroup.scale.x, motionState.dialScale + idleState.dialScale + voz * 0.04, dt * 8));
  }

  const sig = motionState.signalEnergy + (estado === 'hablando' ? voz * 0.7 : 0);
  matCenter.emissiveIntensity = lerp(matCenter.emissiveIntensity, sig * 0.46, dt * 16);
  signalLight.intensity = lerp(signalLight.intensity, sig * 2.0, dt * 14);

  if (!reducedMotion) {
    dialGroup.rotation.z = t * (estado === 'pensando' ? -0.40 : 0.03) + idleState.dialZ;
  }
  for (let i = 0; i < tickBars.length; i++) {
    const b = tickBars[i];
    let target = b.userData.base;
    if (estado === 'hablando') {
      target = b.userData.base + voz * (2.3 + Math.sin(t * 16 + i * 0.55) * 0.9);
    } else if (estado === 'escuchando') {
      target = b.userData.base + Math.abs(Math.sin(t * 5.5 + i * 0.35)) * 0.85;
    } else if (idleState.sweepAmp > 0.01) {
      const dist = Math.min(Math.abs(i - idleState.sweepPos), 48 - Math.abs(i - idleState.sweepPos));
      const wave = Math.max(0, 1 - dist / 4.2);
      target = b.userData.base + wave * wave * idleState.sweepAmp;
    }
    b.scale.y = lerp(b.scale.y, target, dt * 18);
  }

  renderer.render(scene, camera);
}
animate();

// ==================== SSE + TRANSCRIPCIÓN + ATAJOS ====================
const estadoTxt = document.getElementById('estado-txt');
function morphEstadoTexto(next) {
  if (!estadoTxt) return;
  const target = String(next || 'Listo');
  if (window.TakiTextTransition?.transitionText) {
    window.TakiTextTransition.transitionText(estadoTxt, target, { duration: 240 });
    return;
  }
  estadoTxt.setAttribute('aria-label', target);
  estadoTxt.textContent = target;
}
const feed = document.getElementById('feed');
const inp = document.getElementById('inp');

const LABELS = {
  esperando: 'Listo',
  escuchando: 'Escuchando',
  pensando: 'Procesando',
  hablando: 'Hablando',
  pantalla: 'Visión',
  error: 'Aviso',
};

let lastUser = '';
let lastAi = '';
let firstAiShown = false;

function agregarMensaje(rol, texto) {
  const div = document.createElement('div');
  div.className = 'msg ' + rol;

  const meta = document.createElement('div');
  meta.className = 'msg-meta';
  const who = document.createElement('span');
  who.className = 'msg-who';
  who.textContent = rol === 'user' ? 'Tú' : 'Taki';
  const ts = document.createElement('span');
  ts.textContent = horaActual();
  meta.append(who, ts);

  const b = document.createElement('div');
  b.className = 'msg-body';
  b.textContent = texto;

  div.append(meta, b);
  feed.appendChild(div);
  while (feed.children.length > 32) feed.removeChild(feed.firstChild);
  feed.scrollTop = feed.scrollHeight;

  if (!reducedMotion) {
    gsap.from(div, { y: 8, opacity: 0, duration: 0.24, ease: 'power3.out' });
  }
}

document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') {
    if (voiceOpen) togglePanelVoz(false);
    if (settingsOpen) togglePanelAjustes(false);
    if (dataOpen) togglePanelDatos(false);
    return;
  }
  if (e.key === '/' && document.activeElement !== inp && document.activeElement.tagName !== 'SELECT' && document.activeElement.tagName !== 'INPUT') {
    e.preventDefault();
    inp.focus();
  }
});

const es = new EventSource('/events');
es.onmessage = (ev) => {
  try {
    const d = JSON.parse(ev.data);
    const nuevo = d.estado || 'esperando';
    if (nuevo !== estado) {
      estado = nuevo;
      document.body.dataset.estado = estado;
      morphEstadoTexto(LABELS[estado] || 'Listo');
      transicionarEstadoGSAP(estado);
    }
    if (Array.isArray(d.envelope) && d.envelope.length > 0) {
      voiceEnvelope = d.envelope;
      voiceFps = d.fps || 25;
      // Compensa los ~45 ms de buffer de salida de audio para que el movimiento coincida con la sílaba
      voiceStartTime = performance.now() + 45;
    } else if (estado !== 'hablando') {
      voiceEnvelope = [];
    }
    if (d.usuario && d.usuario !== lastUser) {
      lastUser = d.usuario;
      agregarMensaje('user', d.usuario);
    }
    if (d.jarvis && d.jarvis !== lastAi) {
      lastAi = d.jarvis;
      firstAiShown = true;
      agregarMensaje('ai', d.jarvis);
      revisarPendientesBanner();
    }
    if (d.apariencia && typeof d.apariencia === 'object') {
      aplicarAparienciaRemota(d.apariencia, false);
    }
  } catch {}
};

// Precargar historial persistente al abrir la ventana
async function cargarHistorialInicial() {
  try {
    const r = await fetch('/historial');
    const data = await r.json();
    const msgs = Array.isArray(data.mensajes) ? data.mensajes : [];
    if (msgs.length > 0) {
      for (const m of msgs.slice(-24)) {
        agregarMensaje(m.rol === 'user' ? 'user' : 'ai', m.texto);
        if (m.rol === 'user') lastUser = m.texto;
        else { lastAi = m.texto; firstAiShown = true; }
      }
      requestAnimationFrame(() => { if (feed) feed.scrollTop = feed.scrollHeight; });
    }
  } catch {}
}
let _feedVisto = false;
document.addEventListener('visibilitychange', () => {
  if (!document.hidden && !_feedVisto && feed && feed.scrollHeight > 0) {
    _feedVisto = true;
    requestAnimationFrame(() => { feed.scrollTop = feed.scrollHeight; });
  }
});
cargarHistorialInicial().then(() => {
  setTimeout(() => {
    if (!firstAiShown) agregarMensaje('ai', 'Taki en línea. ¿En qué te ayudo?');
  }, 800);
});

window.nuevaCharla = async function() {
  try {
    await fetch('/nueva_charla', { method: 'POST' });
    feed.innerHTML = '';
    lastUser = '';
    lastAi = 'Conversación reiniciada. ¿En qué te ayudo?';
    firstAiShown = true;
    agregarMensaje('ai', lastAi);
    mostrarGuardado();
  } catch {}
};

window.exportarDatos = function() {
  window.location.href = '/exportar_datos';
  mostrarGuardado();
};

window.importarDatos = async function(inputEl) {
  const file = inputEl.files && inputEl.files[0];
  if (!file) return;
  try {
    const txt = await file.text();
    const parsed = JSON.parse(txt);
    const r = await fetch('/importar_datos', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(parsed),
    });
    const res = await r.json();
    if (res.ok) {
      mostrarGuardado();
      cargarAjustes();
      feed.innerHTML = '';
      firstAiShown = false;
      await cargarHistorialInicial();
      agregarMensaje('ai', 'Respaldo importado correctamente. Memoria, notas, agenda e historial restaurados.');
    } else {
      agregarMensaje('ai', 'No pude importar ese archivo de respaldo.');
    }
  } catch {
    agregarMensaje('ai', 'El archivo seleccionado no es un respaldo JSON válido de Taki.');
  } finally {
    inputEl.value = '';
  }
};

window.enviarRapido = async function(texto) {
  await fetch('/enviar', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ texto }),
  });
};

window.callar = async function() {
  voiceEnvelope = [];
  await fetch('/callar', { method: 'POST' });
};

document.getElementById('form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const t = inp.value.trim();
  if (!t) return;
  inp.value = '';
  await window.enviarRapido(t);
});

// ==================== PANTALLA EN VIVO ====================
let screenStream = null;
let frameTimer = null;
const btnScreen = document.getElementById('btn-screen');
const btnScreenLbl = document.getElementById('btn-screen-lbl');
const screenDock = document.getElementById('screen-dock');
const pipVideo = document.getElementById('screen-video');
const captureCanvas = document.createElement('canvas');

async function subirFrameActual() {
  if (!screenStream || pipVideo.readyState < 2 || !pipVideo.videoWidth) return false;
  const maxW = 1280;
  const scale = Math.min(1, maxW / pipVideo.videoWidth);
  captureCanvas.width = Math.round(pipVideo.videoWidth * scale);
  captureCanvas.height = Math.round(pipVideo.videoHeight * scale);
  const ctx = captureCanvas.getContext('2d');
  ctx.drawImage(pipVideo, 0, 0, captureCanvas.width, captureCanvas.height);
  const blob = await new Promise((res) => captureCanvas.toBlob(res, 'image/jpeg', 0.78));
  if (!blob) return false;
  await fetch('/frame', { method: 'POST', headers: { 'Content-Type': 'image/jpeg' }, body: blob });
  return true;
}

function detenerPantalla() {
  if (frameTimer) { clearInterval(frameTimer); frameTimer = null; }
  if (screenStream) { screenStream.getTracks().forEach((tr) => tr.stop()); screenStream = null; }
  pipVideo.srcObject = null;
  screenDock.classList.remove('visible');
  btnScreen.classList.remove('active');
  btnScreenLbl.textContent = 'Pantalla';
  fetch('/frame_clear', { method: 'POST' }).catch(() => {});
}

window.togglePantalla = async function() {
  if (screenStream) { detenerPantalla(); return; }
  try {
    screenStream = await navigator.mediaDevices.getDisplayMedia({
      video: { frameRate: { ideal: 5, max: 10 } },
      audio: false,
    });
    pipVideo.srcObject = screenStream;
    screenDock.classList.add('visible');
    if (!reducedMotion) gsap.from(screenDock, { y: -6, opacity: 0, duration: 0.2, ease: 'power3.out' });
    btnScreen.classList.add('active');
    btnScreenLbl.textContent = 'En vivo';
    screenStream.getVideoTracks()[0].addEventListener('ended', detenerPantalla);
    await new Promise((r) => setTimeout(r, 400));
    await subirFrameActual();
    frameTimer = setInterval(subirFrameActual, 1500);
  } catch (err) {
    console.warn('No se compartió pantalla:', err);
  }
};

window.analizarPantalla = async function() {
  if (screenStream) await subirFrameActual();
  await window.enviarRapido('Mira mi pantalla y dime brevemente qué ves');
};

// ==================== WEBCAM EN VIVO ====================
let camStream = null;
let camTimer = null;
const btnCam = document.getElementById('btn-cam');
const btnCamLbl = document.getElementById('btn-cam-lbl');
const camDock = document.getElementById('cam-dock');
const camVideo = document.getElementById('cam-video');
const camCanvas = document.createElement('canvas');

async function subirFrameCamara() {
  if (!camStream || camVideo.readyState < 2 || !camVideo.videoWidth) return false;
  const maxW = 960;
  const scale = Math.min(1, maxW / camVideo.videoWidth);
  camCanvas.width = Math.round(camVideo.videoWidth * scale);
  camCanvas.height = Math.round(camVideo.videoHeight * scale);
  const ctx = camCanvas.getContext('2d');
  ctx.drawImage(camVideo, 0, 0, camCanvas.width, camCanvas.height);
  const blob = await new Promise((res) => camCanvas.toBlob(res, 'image/jpeg', 0.80));
  if (!blob) return false;
  await fetch('/cam_frame', { method: 'POST', headers: { 'Content-Type': 'image/jpeg' }, body: blob });
  return true;
}

function detenerCamara() {
  if (camTimer) { clearInterval(camTimer); camTimer = null; }
  if (camStream) { camStream.getTracks().forEach((tr) => tr.stop()); camStream = null; }
  camVideo.srcObject = null;
  camDock.classList.remove('visible');
  btnCam.classList.remove('active');
  btnCamLbl.textContent = 'Cámara';
  fetch('/cam_frame_clear', { method: 'POST' }).catch(() => {});
}

window.toggleCamara = async function() {
  if (camStream) { detenerCamara(); return; }
  try {
    camStream = await navigator.mediaDevices.getUserMedia({
      video: { width: { ideal: 1280 }, height: { ideal: 720 }, facingMode: 'user' },
      audio: false,
    });
    camVideo.srcObject = camStream;
    camDock.classList.add('visible');
    if (!reducedMotion) gsap.from(camDock, { y: -6, opacity: 0, duration: 0.2, ease: 'power3.out' });
    btnCam.classList.add('active');
    btnCamLbl.textContent = 'Activa';
    camStream.getVideoTracks()[0].addEventListener('ended', detenerCamara);
    await new Promise((r) => setTimeout(r, 450));
    await subirFrameCamara();
    camTimer = setInterval(subirFrameCamara, 1500);
  } catch (err) {
    console.warn('No se pudo activar la cámara:', err);
    agregarMensaje('ai', 'No pude abrir la cámara. Revisa que esté conectada y con permisos.');
  }
};

window.analizarCamara = async function() {
  if (!camStream) {
    await window.toggleCamara();
    if (!camStream) return;
  } else {
    await subirFrameCamara();
  }
  await window.enviarRapido('Mira la cámara y dime brevemente qué ves o qué te estoy mostrando');
};

// ==================== MÓDULO DE VOZ (< 190ms EASE-OUT) ====================
const voicePanel = document.getElementById('voice-panel');
const btnVoice = document.getElementById('btn-voice');
const selVoice = document.getElementById('sel-voice');
const rngRate = document.getElementById('rng-rate');
const rngPitch = document.getElementById('rng-pitch');
const lblRate = document.getElementById('lbl-rate');
const lblPitch = document.getElementById('lbl-pitch');
let voiceOpen = false;

function fmtSigned(n, unit) { return (n >= 0 ? '+' : '') + n + unit; }
rngRate.addEventListener('input', () => { lblRate.textContent = fmtSigned(Number(rngRate.value), '%'); });
rngPitch.addEventListener('input', () => { lblPitch.textContent = fmtSigned(Number(rngPitch.value), 'Hz'); });

function actualizarGeneroVozUI(genero) {
  const fem = genero === 'femenino';
  LABELS.esperando = fem ? 'Lista' : 'Listo';
  if (estado === 'esperando' && estadoTxt) {
    morphEstadoTexto(LABELS.esperando);
  }
}

function esVozFemeninaSel() {
  const opt = selVoice.options[selVoice.selectedIndex];
  const grp = opt && opt.parentElement && opt.parentElement.label ? opt.parentElement.label.toLowerCase() : '';
  return grp.includes('femenin');
}

async function cargarVozActual() {
  try {
    const r = await fetch('/voz');
    const info = await r.json();
    if (info.voice) selVoice.value = info.voice;
    if (info.rate) {
      const n = parseInt(info.rate, 10);
      if (!Number.isNaN(n)) { rngRate.value = n; lblRate.textContent = fmtSigned(n, '%'); }
    }
    if (info.pitch) {
      const n = parseInt(info.pitch, 10);
      if (!Number.isNaN(n)) { rngPitch.value = n; lblPitch.textContent = fmtSigned(n, 'Hz'); }
    }
    actualizarGeneroVozUI(info.genero || (esVozFemeninaSel() ? 'femenino' : 'masculino'));
  } catch {}
}
cargarVozActual();

window.togglePanelVoz = function(forzar) {
  const next = typeof forzar === 'boolean' ? forzar : !voiceOpen;
  if (next === voiceOpen) return;
  if (next && settingsOpen) togglePanelAjustes(false);
  if (next && dataOpen) togglePanelDatos(false);
  voiceOpen = next;
  btnVoice.classList.toggle('active', voiceOpen);
  btnVoice.setAttribute('aria-expanded', String(voiceOpen));
  gsap.killTweensOf(voicePanel);
  if (voiceOpen) {
    voicePanel.style.display = 'block';
    gsap.fromTo(voicePanel,
      { y: -6, opacity: 0 },
      { y: 0, opacity: 1, duration: reducedMotion ? 0.01 : 0.17, ease: 'power3.out' }
    );
  } else {
    gsap.to(voicePanel, {
      y: -4, opacity: 0, duration: reducedMotion ? 0.01 : 0.14, ease: 'power2.out',
      onComplete: () => { voicePanel.style.display = 'none'; }
    });
  }
};

// ==================== PANEL DE AJUSTES EN VIVO ====================
const settingsPanel = document.getElementById('settings-panel');
const btnSettings = document.getElementById('btn-settings');
const spScroll = document.getElementById('sp-scroll');
const spSaved = document.getElementById('sp-saved');
let settingsOpen = false;
let savedTimer = null;

function mostrarGuardado() {
  spSaved.classList.add('show');
  clearTimeout(savedTimer);
  savedTimer = setTimeout(() => spSaved.classList.remove('show'), 1400);
}

function renderAjustes(grupos) {
  spScroll.innerHTML = '';
  const porSeccion = new Map();
  for (const g of grupos) {
    if (!porSeccion.has(g.seccion)) porSeccion.set(g.seccion, []);
    porSeccion.get(g.seccion).push(g);
  }
  for (const [sec, items] of porSeccion.entries()) {
    const wrap = document.createElement('div');
    const title = document.createElement('div');
    title.className = 'sp-sec-title';
    title.textContent = sec;
    const grp = document.createElement('div');
    grp.className = 'sp-group';

    for (const item of items) {
      const row = document.createElement('div');
      row.className = 'sp-row';

      const info = document.createElement('div');
      info.className = 'sp-info';
      const name = document.createElement('div');
      name.className = 'sp-name';
      name.textContent = item.titulo;
      const desc = document.createElement('div');
      desc.className = 'sp-desc';
      desc.textContent = item.desc;
      info.append(name, desc);

      const sw = document.createElement('button');
      sw.type = 'button';
      sw.className = 'sw-toggle';
      sw.setAttribute('role', 'switch');
      sw.setAttribute('aria-checked', String(Boolean(item.activo)));
      sw.setAttribute('aria-label', item.titulo);
      sw.addEventListener('click', async () => {
        const nuevo = sw.getAttribute('aria-checked') !== 'true';
        sw.setAttribute('aria-checked', String(nuevo));
        try {
          await fetch('/ajustes', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ [item.id]: nuevo }),
          });
          mostrarGuardado();
        } catch {}
      });

      row.append(info, sw);
      grp.appendChild(row);
    }
    wrap.append(title, grp);
    spScroll.appendChild(wrap);
  }
}

async function cargarAjustes() {
  try {
    const r = await fetch('/ajustes');
    const data = await r.json();
    if (Array.isArray(data.grupos)) renderAjustes(data.grupos);
  } catch {}
}
cargarAjustes();

window.togglePanelAjustes = function(forzar) {
  const next = typeof forzar === 'boolean' ? forzar : !settingsOpen;
  if (next === settingsOpen) return;
  if (next && voiceOpen) togglePanelVoz(false);
  if (next && dataOpen) togglePanelDatos(false);
  settingsOpen = next;
  btnSettings.classList.toggle('active', settingsOpen);
  btnSettings.setAttribute('aria-expanded', String(settingsOpen));
  gsap.killTweensOf(settingsPanel);
  if (settingsOpen) {
    cargarAjustes();
    settingsPanel.style.display = 'flex';
    gsap.fromTo(settingsPanel,
      { y: -6, opacity: 0 },
      { y: 0, opacity: 1, duration: reducedMotion ? 0.01 : 0.17, ease: 'power3.out' }
    );
  } else {
    gsap.to(settingsPanel, {
      y: -4, opacity: 0, duration: reducedMotion ? 0.01 : 0.14, ease: 'power2.out',
      onComplete: () => { settingsPanel.style.display = 'none'; }
    });
  }
};

// ==================== PANEL VISUAL: AGENDA / NOTAS / MEMORIA ====================
const dataPanel = document.getElementById('data-panel');
const dpList = document.getElementById('dp-list');
const dpForm = document.getElementById('dp-form');
const dpRowExtra = document.getElementById('dp-row-extra');
const dpInExtra = document.getElementById('dp-in-extra');
const dpInMain = document.getElementById('dp-in-main');
const dpInTime = document.getElementById('dp-in-time');
const dpCalBar = document.getElementById('dp-cal-bar');
const dpCalStatus = document.getElementById('dp-cal-status');
let dataOpen = false;
let dataTab = 'agenda';
let panelCache = { recordatorios: [], notas: [], recuerdos: [], calendario_conectado: false };

function formatearFechaCorta(iso) {
  try {
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return iso;
    const hoy = new Date();
    const mismoDia = d.toDateString() === hoy.toDateString();
    const hhmm = d.toTimeString().slice(0, 5);
    return mismoDia ? `Hoy ${hhmm}` : `${d.toLocaleDateString('es-MX', { day: '2-digit', month: 'short' })} ${hhmm}`;
  } catch { return iso; }
}

function renderPanelDatos() {
  dpList.innerHTML = '';
  dpCalBar.style.display = (dataTab === 'agenda' && panelCache.calendario_conectado) ? 'flex' : 'none';
  dpCalStatus.textContent = 'Google Calendar · Activo';

  // Ajustar inputs según pestaña
  if (dataTab === 'agenda') {
    dpRowExtra.style.display = 'none';
    dpInTime.style.display = '';
    dpInMain.placeholder = 'Recordarme...';
  } else if (dataTab === 'notas') {
    dpRowExtra.style.display = 'flex';
    dpInExtra.placeholder = 'Título de la nota...';
    dpInTime.style.display = 'none';
    dpInMain.placeholder = 'Contenido de la nota...';
  } else {
    dpRowExtra.style.display = 'none';
    dpInTime.style.display = 'none';
    dpInMain.placeholder = 'Dato personal para recordar...';
  }

  const lista = dataTab === 'agenda'
    ? (panelCache.recordatorios || [])
    : dataTab === 'notas'
      ? (panelCache.notas || [])
      : (panelCache.recuerdos || []);

  if (!lista.length) {
    const empty = document.createElement('div');
    empty.className = 'dp-empty';
    empty.textContent = dataTab === 'agenda'
      ? 'No tienes recordatorios pendientes.'
      : dataTab === 'notas'
        ? 'Aún no tienes notas guardadas.'
        : 'Todavía no hay recuerdos guardados.';
    dpList.appendChild(empty);
    return;
  }

  for (const item of lista) {
    const row = document.createElement('div');
    row.className = 'dp-item';
    const body = document.createElement('div');
    body.className = 'dp-item-body';
    const title = document.createElement('div');
    title.className = 'dp-item-title';
    const sub = document.createElement('div');
    sub.className = 'dp-item-sub';
    const meta = document.createElement('div');
    meta.className = 'dp-item-meta';

    const del = document.createElement('button');
    del.type = 'button';
    del.className = 'dp-del';
    del.innerHTML = '&times;';
    del.setAttribute('aria-label', 'Eliminar');

    if (dataTab === 'agenda') {
      title.textContent = item.mensaje || '';
      const esPend = Boolean(item.pendiente_confirmacion);
      if (esPend) row.classList.add('pending');
      meta.textContent = esPend
        ? `Pendiente de confirmar · aviso #${item.intentos || 1}`
        : formatearFechaCorta(item.cuando || '');
      body.append(title, meta);
      del.onclick = () => enviarAccionDatos({ accion: 'borrar_recordatorio', id: item.id });
      if (esPend) {
        const acts = document.createElement('div');
        acts.className = 'dp-actions';
        const okBtn = document.createElement('button');
        okBtn.type = 'button';
        okBtn.className = 'dp-ok';
        okBtn.textContent = '✓';
        okBtn.title = 'Confirmar recordatorio';
        okBtn.setAttribute('aria-label', 'Confirmar');
        okBtn.onclick = () => enviarAccionDatos({ accion: 'confirmar_recordatorio', id: item.id });
        acts.append(okBtn, del);
        row.append(body, acts);
        dpList.appendChild(row);
        continue;
      }
    } else if (dataTab === 'notas') {
      row.classList.add('is-note');
      title.textContent = item.titulo || 'Nota rápida';
      sub.textContent = item.contenido || '';
      meta.textContent = formatearFechaCorta(item.actualizada || '');
      body.append(title, sub, meta);
      del.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 6h18"/><path d="M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6M14 11v6"/></svg>';
      del.title = 'Eliminar nota';
      del.onclick = () => enviarAccionDatos({ accion: 'borrar_nota', titulo: item.titulo });
    } else {
      title.textContent = item.texto || '';
      meta.textContent = item.categoria || 'general';
      body.append(title, meta);
      del.onclick = () => enviarAccionDatos({ accion: 'borrar_recuerdo', texto: item.texto });
    }

    row.append(body, del);
    dpList.appendChild(row);
  }
}

const remBanner = document.getElementById('rem-banner');
const remBannerMsg = document.getElementById('rem-banner-msg');

function actualizarBannerPendientes() {
  const pends = (panelCache.recordatorios || []).filter((r) => r.pendiente_confirmacion);
  if (pends.length > 0) {
    remBannerMsg.textContent = pends.length === 1
      ? pends[0].mensaje
      : `${pends[0].mensaje} (+${pends.length - 1} más)`;
    remBanner.classList.add('visible');
  } else {
    remBanner.classList.remove('visible');
  }
}

async function revisarPendientesBanner() {
  try {
    const r = await fetch('/panel_datos');
    panelCache = await r.json();
    actualizarBannerPendientes();
    if (dataOpen) renderPanelDatos();
  } catch {}
}
setInterval(revisarPendientesBanner, 15000);
revisarPendientesBanner();

window.confirmarPendientesUI = async function() {
  await enviarAccionDatos({ accion: 'confirmar_recordatorio', id: 'todos_pendientes' });
  actualizarBannerPendientes();
};

async function cargarPanelDatos() {
  try {
    const r = await fetch('/panel_datos');
    panelCache = await r.json();
    actualizarBannerPendientes();
    renderPanelDatos();
  } catch {}
}

async function enviarAccionDatos(payload) {
  try {
    const r = await fetch('/panel_datos', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    panelCache = await r.json();
    actualizarBannerPendientes();
    renderPanelDatos();
  } catch {}
}

const DP_TITLES = { agenda: 'Agenda', notas: 'Notas', memoria: 'Memoria' };
const dpTitleEl = document.getElementById('dp-title');
const dpTabsBar = document.querySelector('.dp-tabs');
const dpDrafts = {
  agenda: { main: '', extra: '', time: '' },
  notas: { main: '', extra: '', time: '' },
  memoria: { main: '', extra: '', time: '' },
};
const dpScrolls = { agenda: 0, notas: 0, memoria: 0 };

function syncDpHeader(tab, immediate = false) {
  const label = DP_TITLES[tab] || 'Agenda';
  if (dpTitleEl) {
    if (window.TakiTextTransition?.transitionText) {
      window.TakiTextTransition.transitionText(dpTitleEl, label, { immediate: Boolean(immediate || !dataOpen) });
    } else {
      dpTitleEl.textContent = label;
    }
  }
  const activeBtn = document.getElementById('tab-' + tab);
  if (dpTabsBar && activeBtn) {
    window.TakiTextTransition?.syncTabIndicator?.(dpTabsBar, activeBtn, { variant: 'pill', immediate: Boolean(immediate || !dataOpen) });
  }
}

window.cambiarTabDatos = function(tab) {
  if (!DP_TITLES[tab]) return;
  const prevTab = dataTab;
  const changed = prevTab !== tab;
  if (changed && dpDrafts[prevTab]) {
    dpDrafts[prevTab] = { main: dpInMain.value, extra: dpInExtra.value, time: dpInTime.value };
    dpScrolls[prevTab] = dpList.scrollTop || 0;
  }
  dataTab = tab;
  ['agenda', 'notas', 'memoria'].forEach((t) => {
    const el = document.getElementById('tab-' + t);
    if (el) el.setAttribute('aria-selected', String(t === tab));
  });
  if (changed && dpDrafts[tab]) {
    dpInMain.value = dpDrafts[tab].main;
    dpInExtra.value = dpDrafts[tab].extra;
    dpInTime.value = dpDrafts[tab].time;
  }
  renderPanelDatos();
  dpList.scrollTop = dpScrolls[tab] || 0;
  syncDpHeader(tab, !changed);
  if (changed && dataOpen && !reducedMotion && transicionTexto) {
    if (typeof gsap !== 'undefined') {
      gsap.fromTo(dpList, { opacity: 0, y: 4 }, { opacity: 1, y: 0, duration: 0.16, ease: 'power3.out', overwrite: 'auto', clearProps: 'transform,opacity' });
    } else if (dpList.animate) {
      dpList.animate([{ opacity: 0, transform: 'translateY(4px)' }, { opacity: 1, transform: 'translateY(0)' }], { duration: 160, easing: 'cubic-bezier(0.22,1,0.36,1)' });
    }
  }
};

dpTabsBar?.addEventListener('keydown', (event) => {
  if (!['ArrowRight', 'ArrowLeft', 'Home', 'End'].includes(event.key)) return;
  const tabs = [...dpTabsBar.querySelectorAll('.dp-tab')];
  const idx = tabs.indexOf(document.activeElement);
  if (idx < 0) return;
  event.preventDefault();
  const next = event.key === 'Home' ? 0 : event.key === 'End' ? tabs.length - 1 : (idx + (event.key === 'ArrowRight' ? 1 : -1) + tabs.length) % tabs.length;
  const nextTab = tabs[next].id.replace(/^tab-/, '');
  tabs[next].focus();
  window.cambiarTabDatos(nextTab);
});

window.togglePanelDatos = function(forzar) {
  const next = typeof forzar === 'boolean' ? forzar : !dataOpen;
  if (next === dataOpen) return;
  if (next && voiceOpen) togglePanelVoz(false);
  if (next && settingsOpen) togglePanelAjustes(false);
  dataOpen = next;
  gsap.killTweensOf(dataPanel);
  if (dataOpen) {
    cargarPanelDatos();
    dataPanel.style.display = 'flex';
    syncDpHeader(dataTab, true);
    gsap.fromTo(dataPanel,
      { y: -6, opacity: 0 },
      { y: 0, opacity: 1, duration: reducedMotion ? 0.01 : 0.17, ease: 'power3.out' }
    );
  } else {
    gsap.to(dataPanel, {
      y: -4, opacity: 0, duration: reducedMotion ? 0.01 : 0.14, ease: 'power2.out',
      onComplete: () => { dataPanel.style.display = 'none'; }
    });
  }
};

window.abrirPanelDatos = function(tab) {
  cambiarTabDatos(tab || 'agenda');
  if (!dataOpen) togglePanelDatos(true);
  else cargarPanelDatos();
};

window.verGoogleCalendar = async function() {
  togglePanelDatos(false);
  await window.enviarRapido('¿Qué eventos tengo en Google Calendar en los próximos 3 días?');
};

dpForm.addEventListener('submit', async (e) => {
  e.preventDefault();
  const mainVal = dpInMain.value.trim();
  if (!mainVal) return;
  if (dataTab === 'agenda') {
    const tVal = dpInTime.value.trim().toLowerCase();
    let payload = { accion: 'crear_recordatorio', mensaje: mainVal, en_minutos: 15, hora: '' };
    if (/^\d{1,2}:\d{2}$/.test(tVal)) {
      payload = { accion: 'crear_recordatorio', mensaje: mainVal, en_minutos: 0, hora: tVal };
    } else if (/^\d+\s*h/.test(tVal)) {
      payload = { accion: 'crear_recordatorio', mensaje: mainVal, en_minutos: parseInt(tVal, 10) * 60, hora: '' };
    } else if (/^\d+/.test(tVal)) {
      payload = { accion: 'crear_recordatorio', mensaje: mainVal, en_minutos: parseInt(tVal, 10), hora: '' };
    }
    await enviarAccionDatos(payload);
    dpInMain.value = '';
    dpInTime.value = '';
    dpDrafts.agenda = { main: '', extra: '', time: '' };
  } else if (dataTab === 'notas') {
    const tit = dpInExtra.value.trim() || 'Nota rápida';
    await enviarAccionDatos({ accion: 'crear_nota', titulo: tit, contenido: mainVal });
    dpInExtra.value = '';
    dpInMain.value = '';
    dpDrafts.notas = { main: '', extra: '', time: '' };
  } else {
    await enviarAccionDatos({ accion: 'crear_recuerdo', texto: mainVal, categoria: 'general' });
    dpInMain.value = '';
    dpDrafts.memoria = { main: '', extra: '', time: '' };
  }
});

document.addEventListener('pointerdown', (e) => {
  if (e.target && typeof e.target.closest === 'function' && e.target.closest('#dk-select-menu')) return;
  if (voiceOpen && !voicePanel.contains(e.target) && !btnVoice.contains(e.target)) {
    togglePanelVoz(false);
  }
  if (settingsOpen && !settingsPanel.contains(e.target) && !btnSettings.contains(e.target)) {
    togglePanelAjustes(false);
  }
  if (dataOpen && !dataPanel.contains(e.target) && !e.target.closest('.key-strip')) {
    togglePanelDatos(false);
  }
});

// Menú personalizado para todos los <select> del Escritorio (incluidos Shadow DOM)
(() => {
  let menu = null;
  let activeSelect = null;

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

    const rootStyle = getComputedStyle(document.documentElement);
    const theme = document.documentElement.getAttribute('data-theme') === 'light' ? 'light' : 'dark';
    const el = document.createElement('div');
    el.id = 'dk-select-menu';
    el.setAttribute('role', 'listbox');
    el.dataset.theme = theme;
    el.style.setProperty('--dkm-accent', rootStyle.getPropertyValue('--accent').trim() || '#7c4dff');
    el.style.setProperty('--dkm-on-accent', rootStyle.getPropertyValue('--accent-ink').trim() || '#ffffff');

    const addOption = (opt) => {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'dkm-opt';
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
        g.className = 'dkm-group';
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
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    const width = Math.min(Math.max(rect.width, 180), vw - 24);
    const left = Math.max(12, Math.min(rect.left, vw - width - 12));
    const spaceBelow = Math.max(0, vh - rect.bottom - 14);
    const spaceAbove = Math.max(0, rect.top - 14);
    const openUp = spaceBelow < 150 && spaceAbove > spaceBelow;
    const maxH = Math.max(96, Math.min(240, openUp ? spaceAbove : spaceBelow));

    el.style.width = `${Math.round(width)}px`;
    el.style.left = `${Math.round(left)}px`;
    el.style.maxHeight = `${Math.round(maxH)}px`;
    if (openUp) {
      const h = Math.min(el.scrollHeight + 2, maxH);
      el.style.top = `${Math.max(10, Math.round(rect.top - h - 4))}px`;
    } else {
      el.style.top = `${Math.round(rect.bottom + 4)}px`;
    }

    const selectedBtn = el.querySelector('[aria-selected="true"]');
    if (selectedBtn && typeof selectedBtn.scrollIntoView === 'function') {
      selectedBtn.scrollIntoView({ block: 'nearest' });
    }
  }

  document.addEventListener('mousedown', (ev) => {
    const path = ev.composedPath();
    if (menu && path.includes(menu)) return;
    const sel = path.find((n) => n && n.tagName === 'SELECT');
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
    if (ev.key === 'Escape' && menu) {
      ev.preventDefault();
      ev.stopPropagation();
      closeMenu(true);
    }
  }, true);

  window.addEventListener('blur', () => closeMenu(false));
  window.addEventListener('resize', () => closeMenu(false));
})();

window.aplicarVoz = async function(probar = true) {
  actualizarGeneroVozUI(esVozFemeninaSel() ? 'femenino' : 'masculino');
  const r = await fetch('/voz', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      voice: selVoice.value,
      rate: fmtSigned(Number(rngRate.value), '%'),
      pitch: fmtSigned(Number(rngPitch.value), 'Hz'),
      probar,
    }),
  });
  try {
    const info = await r.json();
    if (info && info.genero) actualizarGeneroVozUI(info.genero);
  } catch {}
};
