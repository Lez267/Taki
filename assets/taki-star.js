/* Motor unificado de la Estrella Cromo + Órbita Elástica 360° para Escritorio 3D, La Isla y El Notch.
 * Adapta materiales, contenedor y reflejos a los 6 estilos: studio, apple, material3, doodles, astryx, liquid.
 * Soporta audio real (/musica/espectro) para Música Estelar ★ y envolvente de voz real al hablar. */
(() => {
  'use strict';

  const STAR_OUTER  = '100,20 115,72 178,56 127,104 140,152 96,125 40,178 70,113 33,88 81,78';
  const STAR_TRENCH = '100,36 111,77 161,65 121,103 131,140 97,119 54,160 76,110 47,91 84,83';
  const STAR_CORE   = '100,49 109,81 146,72 116,102 124,130 97,114 66,143 81,107 59,93 87,87';
  const STAR_SPEC   = '100,56 106,83 136,76 112,99 100,104 83,103 68,94 89,89';

  const CONSTELLATION = [
    { ang: 18,  r: 96,  s: 1.05, band: 0 },
    { ang: 48,  r: 108, s: 0.72, band: 2 },
    { ang: 78,  r: 92,  s: 0.92, band: 1 },
    { ang: 112, r: 106, s: 0.80, band: 2 },
    { ang: 142, r: 96,  s: 1.08, band: 0 },
    { ang: 174, r: 108, s: 0.74, band: 1 },
    { ang: 204, r: 94,  s: 1.00, band: 0 },
    { ang: 234, r: 109, s: 0.68, band: 2 },
    { ang: 264, r: 92,  s: 0.95, band: 1 },
    { ang: 296, r: 107, s: 0.78, band: 2 },
    { ang: 326, r: 96,  s: 1.12, band: 0 },
    { ang: 354, r: 105, s: 0.70, band: 1 },
  ];

  const BOIL_SEEDS = [2, 5, 9];

  function makeScallopPath() {
    const N = 12, STEPS = 96, R0 = 96, AMP = 6.8;
    let d = '';
    for (let i = 0; i < STEPS; i++) {
      const a = (i / STEPS) * Math.PI * 2;
      const r = R0 + AMP * Math.cos(N * a);
      d += (i === 0 ? 'M ' : ' L ') + (Math.cos(a) * r).toFixed(1) + ' ' + (Math.sin(a) * r).toFixed(1);
    }
    return d + ' Z';
  }
  const SCALLOP_D = makeScallopPath();

  function ellipsePerimeter(rx, ry) {
    const h = Math.pow(rx - ry, 2) / Math.pow(rx + ry, 2);
    return Math.PI * (rx + ry) * (1 + (3 * h) / (10 + Math.sqrt(4 - 3 * h)));
  }

  function ellipsePathD(rx, ry) {
    const x = rx.toFixed(2), y = ry.toFixed(2);
    return `M${x},0 A${x},${y} 0 1,1 -${x},0 A${x},${y} 0 1,1 ${x},0 Z`;
  }

  function stepSpring(val, vel, target, stiffness, damping, dt) {
    const nv = (vel + (target - val) * stiffness * dt) * Math.exp(-damping * dt);
    return [val + nv * dt, nv];
  }

  // ---- INSTANCIA VISUAL INDIVIDUAL (Escritorio, Isla, Compacto o Notch) ----
  class TakiStarEmblem {
    constructor(container, uid, opts = {}) {
      this.container = container;
      this.uid = uid;
      this.mini = Boolean(opts.mini);
      this.style = opts.style || 'studio';
      this.theme = opts.theme || 'dark';
      this.colorKey = opts.colorKey || '';
      this.el = null;
      this.mount();
    }

    setAppearance(style, theme, colorKey = '') {
      const nextStyle = style || 'studio';
      const nextTheme = theme === 'light' ? 'light' : 'dark';
      const nextKey = String(colorKey || '');
      if (nextStyle === this.style && nextTheme === this.theme && nextKey === this.colorKey && this.el) return;
      this.style = nextStyle;
      this.theme = nextTheme;
      this.colorKey = nextKey;
      this.mount();
    }

    mount() {
      if (!this.container) return;
      const { uid, mini, style, theme } = this;
      const isLight = theme === 'light';
      const isFlat = style === 'material3' || style === 'doodles';
      const isDoodle = style === 'doodles';
      const isApple = style === 'apple';
      const isM3 = style === 'material3';
      const isAstryx = style === 'astryx';
      const isLiquid = style === 'liquid';
      const isStudio = !isApple && !isM3 && !isDoodle && !isAstryx && !isLiquid;

      const swHalo  = mini ? 14 : 11.5;
      const swRing  = mini ? 9.4 : (isDoodle ? 7.2 : 6.4);
      const swSheen = mini ? 2.8 : 2.0;
      const swC1    = mini ? 5.0 : 3.2;
      const swC2    = mini ? 3.2 : 2.2;
      const blurStd = isFlat ? 0.1 : (mini ? 2.2 : 4.0);
      const initD   = ellipsePathD(76, 27);
      const gyroD   = ellipsePathD(98, 30);

      // ---- 1. CAPA DE FONDO POR ESTILO (Squircle Frost, Pétalos Tonal, Acuarela Boceto, Lente Prisma) ----
      let bgSVG = '';
      if (!mini) {
        const bgId = `${uid}-bg`;
        if (isApple) {
          bgSVG = `<svg viewBox="-26 -26 252 252" aria-hidden="true">
            <defs>
              <linearGradient id="${bgId}-prism" x1="0%" y1="0%" x2="100%" y2="100%">
                <stop offset="0%" stop-color="var(--ap-g1, #60a5fa)"/>
                <stop offset="40%" stop-color="var(--ap-g2, #a855f7)"/>
                <stop offset="76%" stop-color="var(--ap-g3, #f472b6)"/>
                <stop offset="100%" stop-color="var(--ap-g4, #fb923c)"/>
              </linearGradient>
              <linearGradient id="${bgId}-sq" x1="18%" y1="0%" x2="82%" y2="100%">
                <stop offset="0%" stop-color="var(--ap-sq-top, rgba(255,255,255,0.10))"/>
                <stop offset="100%" stop-color="var(--ap-sq-bot, rgba(255,255,255,0.03))"/>
              </linearGradient>
              <linearGradient id="${bgId}-rim" x1="15%" y1="0%" x2="85%" y2="100%">
                <stop offset="0%" stop-color="var(--ap-sq-edge-a, rgba(255,255,255,0.38))"/>
                <stop offset="48%" stop-color="var(--ap-sq-edge-b, rgba(255,255,255,0.06))"/>
                <stop offset="100%" stop-color="var(--ap-sq-edge-a, rgba(255,255,255,0.24))"/>
              </linearGradient>
              <filter id="${bgId}-blur" filterUnits="userSpaceOnUse" x="-160" y="-160" width="320" height="320">
                <feGaussianBlur stdDeviation="9"/>
              </filter>
            </defs>
            <g class="js-bg-aura" transform="translate(100 100)" opacity="0.46">
              <path d="M 0 -98 C 66 -98, 98 -66, 98 0 C 98 66, 66 98, 0 98 C -66 98, -98 66, -98 0 C -98 -66, -66 -98, 0 -98 Z" fill="none" stroke="url(#${bgId}-prism)" stroke-width="11" filter="url(#${bgId}-blur)"/>
            </g>
            <g class="js-bg-shell" transform="translate(100 100)">
              <path d="M 0 -98 C 66 -98, 98 -66, 98 0 C 98 66, 66 98, 0 98 C -66 98, -98 66, -98 0 C -98 -66, -66 -98, 0 -98 Z" fill="url(#${bgId}-sq)"/>
              <path d="M 0 -98 C 66 -98, 98 -66, 98 0 C 98 66, 66 98, 0 98 C -66 98, -98 66, -98 0 C -98 -66, -66 -98, 0 -98 Z" fill="none" stroke="url(#${bgId}-prism)" stroke-width="1.8" opacity="0.52"/>
              <path d="M 0 -97 C 65.2 -97, 97 -65.2, 97 0 C 97 65.2, 65.2 97, 0 97 C -65.2 97, -97 65.2, -97 0 C -97 -65.2, -65.2 -97, 0 -97 Z" fill="none" stroke="url(#${bgId}-rim)" stroke-width="1.2"/>
            </g>
          </svg>`;
        } else if (isM3) {
          bgSVG = `<svg viewBox="-26 -26 252 252" aria-hidden="true">
            <g class="js-bg-orbit" transform="translate(100 100)">
              <circle cx="0" cy="0" r="114" fill="none" stroke="var(--md-outline-var, rgba(160,170,165,0.45))" stroke-width="1.5" stroke-dasharray="8 11"/>
              <circle cx="0" cy="-114" r="4.8" fill="var(--md-primary, #7c4dff)"/>
            </g>
            <g class="js-bg-shell" transform="translate(100 100)">
              <path d="${SCALLOP_D}" fill="var(--md-primary-container, #2e2942)"/>
            </g>
          </svg>`;
        } else if (isDoodle) {
          bgSVG = `<svg viewBox="-26 -26 252 252" aria-hidden="true">
            <g class="js-bg-shell" transform="translate(100 100)">
              <path d="M -86 -16 C -92 -66, -40 -98, 12 -94 C 64 -88, 100 -50, 96 6 C 90 60, 46 96, -10 92 C -66 88, -84 36, -86 -16 Z" fill="var(--doodle-wash, rgba(168,85,247,0.22))"/>
            </g>
            <g class="js-bg-orbit" transform="translate(100 100)">
              <path d="M -112 -5 C -110 -66, -62 -114, 2 -112 C 64 -110, 114 -64, 112 3 C 110 66, 62 112, -4 111 C -66 110, -114 58, -112 -5 Z" fill="none" stroke="var(--doodle-line-soft, rgba(234,230,216,0.34))" stroke-width="1.8" stroke-linecap="round" stroke-dasharray="9 6 13 5"/>
            </g>
          </svg>`;
        } else if (isLiquid) {
          bgSVG = `<svg viewBox="-26 -26 252 252" aria-hidden="true">
            <defs>
              <linearGradient id="${bgId}-lrim" x1="0%" y1="0%" x2="100%" y2="100%">
                <stop offset="0%" stop-color="#ffffff" stop-opacity="${isLight ? '0.96' : '0.88'}"/>
                <stop offset="48%" stop-color="var(--ap-g2, var(--taki-aura))" stop-opacity="0.32"/>
                <stop offset="100%" stop-color="#ffffff" stop-opacity="${isLight ? '0.86' : '0.62'}"/>
              </linearGradient>
              <radialGradient id="${bgId}-llens" cx="30%" cy="22%" r="76%">
                <stop offset="0%" stop-color="#ffffff" stop-opacity="${isLight ? '0.52' : '0.26'}"/>
                <stop offset="56%" stop-color="var(--ap-g2, var(--taki-aura))" stop-opacity="0.10"/>
                <stop offset="100%" stop-color="var(--ap-g4, var(--taki-aura2))" stop-opacity="0.22"/>
              </radialGradient>
            </defs>
            <g class="js-bg-shell" transform="translate(100 100)">
              <circle cx="0" cy="0" r="102" fill="url(#${bgId}-llens)"/>
              <circle cx="0" cy="0" r="98" fill="none" stroke="url(#${bgId}-lrim)" stroke-width="2.2"/>
              <path d="M -64 -66 A 92 92 0 0 1 60 -70" fill="none" stroke="#ffffff" stroke-width="3.0" stroke-linecap="round" opacity="${isLight ? '0.85' : '0.68'}"/>
            </g>
          </svg>`;
        } else if (isAstryx) {
          bgSVG = `<svg viewBox="-26 -26 252 252" aria-hidden="true">
            <g class="js-bg-orbit" transform="translate(100 100)">
              <circle cx="0" cy="0" r="110" fill="none" stroke="var(--taki-aura2)" stroke-width="1.2" stroke-dasharray="4 10" opacity="0.42"/>
            </g>
          </svg>`;
        }
      }

      // ---- 2. CONSTELACIÓN DE 12 ESTRELLITAS ✦ (Música Estelar ★) ----
      const starSubset = mini ? [0, 3, 6, 9] : CONSTELLATION.map((_, i) => i);
      const constColorA = isM3 ? 'var(--md-primary, #7c4dff)'
        : isDoodle ? 'var(--doodle-tint, #a855f7)'
          : (isLight && isStudio ? 'var(--taki-aura)' : '#ffffff');
      const constColorB = isM3 ? 'var(--md-on-primary-container, #e2dfff)'
        : isDoodle ? 'var(--doodle-line, #23211d)'
          : 'var(--taki-aura2)';
      let constStars = '';
      for (const idx of starSubset) {
        const isAcc = idx % 2 === 0;
        constStars += `<g class="js-cstar" data-cidx="${idx}" transform="translate(0 0) scale(0)">
          <path d="M0,-9.5 L1.9,-1.9 L9.5,0 L1.9,1.9 L0,9.5 L-1.9,1.9 L-9.5,0 L-1.9,-1.9 Z" fill="${isAcc ? constColorA : constColorB}" ${isDoodle ? 'stroke="var(--doodle-line, #23211d)" stroke-width="1.4" stroke-linejoin="round"' : ''}/>
          ${!isFlat ? '<circle cx="0" cy="0" r="1.8" fill="var(--taki-aura-core)"/>' : ''}
        </g>`;
      }
      const fxSVG = `<svg viewBox="-26 -26 252 252" aria-hidden="true">
        <defs>
          ${!isFlat ? `<filter id="${uid}-fxg" filterUnits="userSpaceOnUse" x="-160" y="-160" width="320" height="320">
            <feGaussianBlur stdDeviation="${mini ? 1.4 : 2.1}" result="b"/>
            <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
          </filter>` : ''}
        </defs>
        <g class="js-const-grp" transform="translate(100 100)" opacity="0" ${!isFlat ? `filter="url(#${uid}-fxg)"` : ''}>
          ${!mini ? `<circle class="js-const-ring" cx="0" cy="0" r="96" fill="none" stroke="${isM3 ? 'var(--md-outline-var)' : isDoodle ? 'var(--doodle-line-soft)' : 'var(--taki-aura2)'}" stroke-width="${isDoodle ? '1.3' : '0.95'}" stroke-dasharray="2 10" opacity="0.40"/>` : ''}
          ${constStars}
        </g>
      </svg>`;

      // ---- 3. ANILLOS ORBITALES ATRÁS (z:1) Y ADELANTE (z:3) ADAPTADOS POR ESTILO ----
      const buildRing = (side) => {
        const isF = side === 'front';
        const p = `${uid}-${isF ? 'f' : 'b'}`;
        const maskRect = isF
          ? `<rect x="-180" y="0" width="360" height="150" fill="white" shape-rendering="crispEdges"/>`
          : `<rect x="-180" y="-150" width="360" height="150" fill="white" shape-rendering="crispEdges"/>`;

        let orbGradStops = `
          <stop offset="0%" stop-color="var(--taki-aura)" stop-opacity="0.80"/>
          <stop offset="48%" stop-color="var(--taki-aura)" stop-opacity="1"/>
          <stop offset="100%" stop-color="var(--taki-aura2)" stop-opacity="1"/>`;
        let orbGradDir = 'x1="0" y1="-40" x2="0" y2="40"';
        if (isApple || isLiquid) {
          orbGradDir = 'x1="-90" y1="-20" x2="90" y2="20"';
          orbGradStops = `
            <stop offset="0%" stop-color="var(--ap-g1, #60a5fa)"/>
            <stop offset="38%" stop-color="var(--ap-g2, #a855f7)"/>
            <stop offset="72%" stop-color="var(--ap-g3, #f472b6)"/>
            <stop offset="100%" stop-color="var(--ap-g4, #fb923c)"/>`;
        } else if (isM3) {
          orbGradStops = `
            <stop offset="0%" stop-color="var(--md-primary, #7c4dff)" stop-opacity="0.85"/>
            <stop offset="50%" stop-color="var(--md-primary, #7c4dff)" stop-opacity="1"/>
            <stop offset="100%" stop-color="var(--md-primary, #7c4dff)" stop-opacity="1"/>`;
        } else if (isDoodle) {
          orbGradStops = `
            <stop offset="0%" stop-color="var(--doodle-tint, #a855f7)"/>
            <stop offset="100%" stop-color="var(--doodle-tint, #a855f7)"/>`;
        }

        const cometStroke = isM3 ? 'var(--md-secondary-container, #ffffff)'
          : isDoodle ? 'var(--doodle-line, #23211d)'
            : 'var(--taki-aura-core)';
        const gyroStroke = isM3 ? 'var(--md-on-primary-container, #d8d4f2)'
          : isDoodle ? 'var(--doodle-line, #23211d)'
            : `url(#${p}-gyro)`;
        const glowAttr = isFlat ? '' : `filter="url(#${p}-glow)"`;
        const cgAttr = isFlat ? '' : `filter="url(#${p}-cg)"`;
        const doodleRingFilter = isDoodle ? `filter="url(#${p}-dl)"` : '';

        return `<svg viewBox="-26 -26 252 252" aria-hidden="true">
          <defs>
            ${!isFlat ? `<filter id="${p}-glow" filterUnits="userSpaceOnUse" x="-180" y="-150" width="360" height="300">
              <feGaussianBlur stdDeviation="${blurStd}" result="b1"/>
              <feGaussianBlur stdDeviation="1.2" result="b2"/>
              <feMerge><feMergeNode in="b1"/><feMergeNode in="b2"/><feMergeNode in="SourceGraphic"/></feMerge>
            </filter>
            <filter id="${p}-cg" filterUnits="userSpaceOnUse" x="-180" y="-150" width="360" height="300">
              <feGaussianBlur stdDeviation="1.6" result="b"/>
              <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
            </filter>` : ''}
            ${isDoodle ? `<filter id="${p}-dl" filterUnits="userSpaceOnUse" x="-180" y="-150" width="360" height="300">
              <feTurbulence class="js-turb-${side}" type="turbulence" baseFrequency="0.016" numOctaves="2" seed="2" result="n"/>
              <feDisplacementMap in="SourceGraphic" in2="n" scale="1.9" xChannelSelector="R" yChannelSelector="G"/>
            </filter>` : ''}
            <linearGradient id="${p}-orb" gradientUnits="userSpaceOnUse" ${orbGradDir}>${orbGradStops}</linearGradient>
            <linearGradient id="${p}-gyro" gradientUnits="userSpaceOnUse" x1="-98" y1="0" x2="98" y2="0">
              <stop offset="0%" stop-color="${isLight ? 'var(--taki-aura)' : '#ffffff'}" stop-opacity="0.88"/>
              <stop offset="50%" stop-color="var(--taki-aura2)" stop-opacity="0.96"/>
              <stop offset="100%" stop-color="${isLight ? 'var(--taki-aura)' : '#ffffff'}" stop-opacity="0.88"/>
            </linearGradient>
            <mask id="${p}-m" maskUnits="userSpaceOnUse" x="-180" y="-150" width="360" height="300">
              <rect x="-180" y="-150" width="360" height="300" fill="black"/>
              ${maskRect}
            </mask>
          </defs>

          <!-- Órbita giroscópica secundaria (Pensando) -->
          <g class="js-gyro-${side}" transform="translate(100 98) rotate(28)" opacity="0">
            <g mask="url(#${p}-m)" ${doodleRingFilter}>
              ${!isFlat ? `<path class="js-gyro-halo-${side}" d="${gyroD}" fill="none" stroke="var(--taki-aura2)" stroke-width="${mini ? 7.5 : 5.2}" opacity="0.28" ${glowAttr}/>` : ''}
              <path class="js-gyro-ring-${side}" d="${gyroD}" fill="none" stroke="${gyroStroke}" stroke-width="${mini ? 4.2 : (isDoodle ? 3.0 : 2.6)}" ${isDoodle ? 'stroke-dasharray="9 6"' : ''} opacity="0.84"/>
              <path class="js-gyro-comet-${side}" d="${gyroD}" fill="none" stroke="${cometStroke}" stroke-width="${mini ? 4.0 : 2.8}" stroke-linecap="round" ${cgAttr}/>
              <circle class="js-gyro-dot-${side}" cx="0" cy="0" r="${mini ? 3.2 : 2.4}" fill="${cometStroke}" ${cgAttr}/>
            </g>
          </g>

          <!-- Órbita elástica principal -->
          <g class="js-ring-${side}" transform="translate(100 96) rotate(-35)">
            <g mask="url(#${p}-m)" ${doodleRingFilter}>
              <path class="js-echo-${side}" d="${initD}" fill="none" stroke="${isDoodle ? 'var(--doodle-line)' : isM3 ? 'var(--md-primary)' : 'var(--taki-aura2)'}" stroke-width="2.5" opacity="0" ${cgAttr}/>
              ${!isFlat ? `<path class="js-halo-${side}" d="${initD}" fill="none" stroke="var(--taki-aura)" stroke-width="${swHalo}" stroke-linecap="round" opacity="0.34" ${glowAttr}/>` : `<path class="js-halo-${side}" d="${initD}" fill="none" stroke="none" opacity="0"/>`}
              ${isDoodle ? `<path class="js-doodle-ink-${side}" d="${initD}" fill="none" stroke="var(--doodle-line, #23211d)" stroke-width="${(swRing + 4.2).toFixed(1)}" stroke-linecap="round"/>` : ''}
              <path class="js-core1-${side}" d="${initD}" fill="none" stroke="url(#${p}-orb)" stroke-width="${swRing}" stroke-linecap="round"/>
              ${!isFlat ? `<path class="js-core2-${side}" d="${initD}" fill="none" stroke="url(#${p}-orb)" stroke-width="${swRing}" stroke-linecap="round" opacity="0.68" ${glowAttr}/>` : `<path class="js-core2-${side}" d="${initD}" fill="none" stroke="none" opacity="0"/>`}
              <path class="js-sheen-${side}" d="${initD}" fill="none" stroke="${isLiquid ? '#ffffff' : 'var(--taki-aura2)'}" stroke-width="${swSheen}" stroke-linecap="round" opacity="${isFlat ? '0' : (isLiquid ? '0.78' : '0.44')}"/>
              <path class="js-c1-${side}" d="${initD}" fill="none" stroke="${cometStroke}" stroke-width="${swC1}" stroke-linecap="round" ${cgAttr}/>
              <path class="js-c2-${side}" d="${initD}" fill="none" stroke="${isM3 ? 'var(--md-on-primary-container)' : '#ffffff'}" stroke-width="${swC2}" stroke-linecap="round" opacity="0" ${cgAttr}/>
              <circle class="js-dot0-${side}" cx="0" cy="0" r="${mini ? 3.8 : 2.8}" fill="${isDoodle ? 'var(--doodle-line)' : '#ffffff'}" opacity="${isM3 ? '0.88' : '0.94'}" ${cgAttr}/>
              <circle class="js-dot1-${side}" cx="0" cy="0" r="${mini ? 2.6 : 2.0}" fill="${cometStroke}" opacity="0" ${cgAttr}/>
              <circle class="js-dot2-${side}" cx="0" cy="0" r="${mini ? 2.2 : 1.7}" fill="${isM3 ? 'var(--md-primary)' : 'var(--taki-aura2)'}" opacity="0" ${cgAttr}/>
            </g>
          </g>
        </svg>`;
      };

      // ---- 4. ESTRELLA CENTRAL (z:2) ADAPTADA AL MATERIAL DE CADA UNO DE LOS 6 ESTILOS ----
      const s = `${uid}-s`;
      const starScale = (isApple || isM3 || isLiquid) && !mini ? 0.86 : 0.95;

      // Colores y materiales del marco, trinchera y núcleo según estilo + tema claro/oscuro
      let outStops, rimStops, coreStops, trenchFill, outerStroke, outerSw, coreStroke, showSpecular = true, showBevels = true;
      if (isStudio) {
        if (isLight) {
          outStops = `<stop offset="0%" stop-color="#6b7280"/><stop offset="18%" stop-color="#374151"/><stop offset="38%" stop-color="#111827"/><stop offset="54%" stop-color="#9ca3af"/><stop offset="76%" stop-color="#1f2937"/><stop offset="100%" stop-color="#6b7280"/>`;
          rimStops = `<stop offset="0%" stop-color="#ffffff"/><stop offset="35%" stop-color="#374151"/><stop offset="70%" stop-color="#e5e7eb"/><stop offset="100%" stop-color="#111827"/>`;
          coreStops = `<stop offset="0%" stop-color="#e5e7eb"/><stop offset="28%" stop-color="#9ca3af"/><stop offset="60%" stop-color="#4b5563"/><stop offset="88%" stop-color="#1f2937"/><stop offset="100%" stop-color="#6b7280"/>`;
          trenchFill = '#efede7';
          outerStroke = '#111827';
          outerSw = mini ? 2.2 : 1.3;
          coreStroke = `url(#${s}-rim)`;
        } else {
          // Nuestro diseño cromo líquido biselado original (Studio oscuro)
          outStops = `<stop offset="0%" stop-color="#ffffff"/><stop offset="16%" stop-color="#d4d8e2"/><stop offset="34%" stop-color="#4b505d"/><stop offset="50%" stop-color="#eef2f8"/><stop offset="68%" stop-color="#2c303a"/><stop offset="84%" stop-color="#cbd2df"/><stop offset="100%" stop-color="#ffffff"/>`;
          rimStops = `<stop offset="0%" stop-color="#ffffff"/><stop offset="28%" stop-color="#6b7280"/><stop offset="55%" stop-color="#f8fafc"/><stop offset="82%" stop-color="#374151"/><stop offset="100%" stop-color="#e5e7eb"/>`;
          coreStops = `<stop offset="0%" stop-color="#ffffff"/><stop offset="24%" stop-color="#e4e8f1"/><stop offset="52%" stop-color="#9aa1b2"/><stop offset="78%" stop-color="#4e5361"/><stop offset="93%" stop-color="#c9d0dd"/><stop offset="100%" stop-color="#7c8394"/>`;
          trenchFill = '#0a0a0d';
          outerStroke = '#ffffff';
          outerSw = mini ? 2.2 : 1.2;
          coreStroke = `url(#${s}-rim)`;
        }
      } else if (isApple) {
        outStops = `<stop offset="0%" stop-color="var(--ap-chev-a, #f5f5f7)"/><stop offset="50%" stop-color="var(--ap-chev-b, #a1a1a6)"/><stop offset="100%" stop-color="var(--ap-chev-a, #f5f5f7)"/>`;
        rimStops = `<stop offset="0%" stop-color="#ffffff" stop-opacity="0.85"/><stop offset="100%" stop-color="var(--ap-chev-b, #86868b)" stop-opacity="0.65"/>`;
        coreStops = `<stop offset="0%" stop-color="var(--ap-g1, #60a5fa)"/><stop offset="45%" stop-color="var(--ap-g2, #a855f7)"/><stop offset="82%" stop-color="var(--ap-g3, #f472b6)"/><stop offset="100%" stop-color="var(--ap-g4, #fb923c)"/>`;
        trenchFill = isLight ? '#f4f5f8' : '#14151a';
        outerStroke = isLight ? 'rgba(255,255,255,0.65)' : 'rgba(255,255,255,0.55)';
        outerSw = mini ? 2.0 : 1.1;
        coreStroke = 'rgba(255,255,255,0.45)';
      } else if (isM3) {
        outStops = `<stop offset="0%" stop-color="var(--md-on-primary-container, #e4e1f5)"/><stop offset="100%" stop-color="var(--md-on-primary-container, #e4e1f5)"/>`;
        rimStops = `<stop offset="0%" stop-color="var(--md-primary-container, #2e2942)"/><stop offset="100%" stop-color="var(--md-primary-container, #2e2942)"/>`;
        coreStops = `<stop offset="0%" stop-color="var(--md-primary, #7c4dff)"/><stop offset="100%" stop-color="var(--md-primary, #7c4dff)"/>`;
        trenchFill = 'var(--md-primary-container, #2e2942)';
        outerStroke = 'none';
        outerSw = 0;
        coreStroke = 'none';
        showSpecular = false;
        showBevels = false;
      } else if (isDoodle) {
        outStops = `<stop offset="0%" stop-color="var(--doodle-piece-fill, #ffffff)"/><stop offset="100%" stop-color="var(--doodle-piece-fill, #ffffff)"/>`;
        rimStops = `<stop offset="0%" stop-color="var(--doodle-line, #23211d)"/><stop offset="100%" stop-color="var(--doodle-line, #23211d)"/>`;
        coreStops = `<stop offset="0%" stop-color="var(--doodle-tint, #a855f7)"/><stop offset="100%" stop-color="var(--doodle-tint, #a855f7)"/>`;
        trenchFill = isLight ? '#fbfaf6' : '#1e1e1b';
        outerStroke = 'var(--doodle-line, #23211d)';
        outerSw = mini ? 4.4 : 3.6;
        coreStroke = 'var(--doodle-line, #23211d)';
        showSpecular = false;
        showBevels = false;
      } else if (isAstryx) {
        outStops = `<stop offset="0%" stop-color="var(--ax-chev-a, #f3f6fa)"/><stop offset="45%" stop-color="var(--ax-chev-b, #8b96a8)"/><stop offset="100%" stop-color="var(--ax-chev-a, #eef2f6)"/>`;
        rimStops = `<stop offset="0%" stop-color="#ffffff" stop-opacity="0.82"/><stop offset="100%" stop-color="var(--taki-aura2)" stop-opacity="0.55"/>`;
        coreStops = `<stop offset="0%" stop-color="var(--taki-aura2)"/><stop offset="55%" stop-color="var(--taki-aura)"/><stop offset="100%" stop-color="var(--taki-aura-deep)"/>`;
        trenchFill = isLight ? '#eef2f6' : '#111217';
        outerStroke = isLight ? 'rgba(10,19,23,0.45)' : 'rgba(255,255,255,0.68)';
        outerSw = mini ? 2.1 : 1.2;
        coreStroke = 'rgba(255,255,255,0.52)';
      } else {
        // Prisma: cristal refractado translúcido + filo especular blanco + núcleo prismático
        outStops = isLight
          ? `<stop offset="0%" stop-color="rgba(255,255,255,0.92)"/><stop offset="42%" stop-color="rgba(90,104,132,0.55)"/><stop offset="100%" stop-color="rgba(20,28,46,0.72)"/>`
          : `<stop offset="0%" stop-color="rgba(255,255,255,0.88)"/><stop offset="45%" stop-color="rgba(180,200,235,0.34)"/><stop offset="100%" stop-color="rgba(255,255,255,0.68)"/>`;
        rimStops = `<stop offset="0%" stop-color="#ffffff" stop-opacity="0.98"/><stop offset="50%" stop-color="var(--ap-g2, #a855f7)" stop-opacity="0.55"/><stop offset="100%" stop-color="#ffffff" stop-opacity="0.85"/>`;
        coreStops = `<stop offset="0%" stop-color="var(--ap-g1, #60a5fa)"/><stop offset="45%" stop-color="var(--ap-g2, #a855f7)"/><stop offset="100%" stop-color="var(--ap-g4, #34d399)"/>`;
        trenchFill = isLight ? 'rgba(244,248,255,0.78)' : 'rgba(10,14,24,0.74)';
        outerStroke = '#ffffff';
        outerSw = mini ? 2.6 : 1.8;
        coreStroke = '#ffffff';
      }

      const starFilterAttr = isDoodle ? `filter="url(#${s}-dl)"` : (isM3 ? '' : `filter="url(#${s}-sg)"`);

      const starSVG = `<svg viewBox="-26 -26 252 252" aria-hidden="true">
        <defs>
          <linearGradient id="${s}-out" x1="12%" y1="6%" x2="88%" y2="94%">${outStops}</linearGradient>
          <linearGradient id="${s}-rim" x1="90%" y1="10%" x2="10%" y2="90%">${rimStops}</linearGradient>
          <radialGradient id="${s}-core" cx="42%" cy="34%" r="64%">${coreStops}</radialGradient>
          <radialGradient id="${s}-neural" cx="50%" cy="50%" r="55%">
            <stop offset="0%" stop-color="${isM3 ? 'var(--md-secondary-container)' : 'var(--taki-aura-core)'}" stop-opacity="0.92"/>
            <stop offset="52%" stop-color="var(--taki-aura)" stop-opacity="0.48"/>
            <stop offset="100%" stop-color="var(--taki-aura)" stop-opacity="0"/>
          </radialGradient>
          <linearGradient id="${s}-spec" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stop-color="#ffffff" stop-opacity="0.92"/>
            <stop offset="45%" stop-color="#ffffff" stop-opacity="0.20"/>
            <stop offset="100%" stop-color="#ffffff" stop-opacity="0"/>
          </linearGradient>
          <linearGradient id="${s}-bounce" x1="20%" y1="90%" x2="85%" y2="25%">
            <stop offset="0%" stop-color="var(--taki-aura)" stop-opacity="0.44"/>
            <stop offset="50%" stop-color="var(--taki-aura2)" stop-opacity="0.18"/>
            <stop offset="100%" stop-color="var(--taki-aura)" stop-opacity="0"/>
          </linearGradient>
          <linearGradient id="${s}-glint" x1="0%" y1="0%" x2="100%" y2="0%">
            <stop offset="0%" stop-color="#ffffff" stop-opacity="0"/>
            <stop offset="36%" stop-color="#ffffff" stop-opacity="0.28"/>
            <stop offset="50%" stop-color="#ffffff" stop-opacity="0.98"/>
            <stop offset="64%" stop-color="var(--taki-aura2)" stop-opacity="0.34"/>
            <stop offset="100%" stop-color="#ffffff" stop-opacity="0"/>
          </linearGradient>
          <linearGradient id="${s}-sheen" x1="0%" y1="0%" x2="100%" y2="0%">
            <stop offset="0%" stop-color="#050608" stop-opacity="0.24"/>
            <stop offset="50%" stop-color="#ffffff" stop-opacity="0.70"/>
            <stop offset="100%" stop-color="#050608" stop-opacity="0.24"/>
          </linearGradient>
          <clipPath id="${s}-cf">
            <path fill-rule="evenodd" d="M${STAR_OUTER.replace(/ /g, ' L')} Z M${STAR_TRENCH.replace(/ /g, ' L')} Z"/>
          </clipPath>
          <clipPath id="${s}-cc">
            <polygon points="${STAR_CORE}"/>
          </clipPath>
          ${!isFlat ? `<filter id="${s}-sg" filterUnits="userSpaceOnUse" x="-40" y="-40" width="280" height="280">
            <feDropShadow dx="0" dy="0" stdDeviation="${mini ? 2.2 : 4.2}" flood-color="var(--taki-aura)" flood-opacity="${isLight ? 0.28 : 0.44}"/>
          </filter>
          <filter id="${s}-sp" filterUnits="userSpaceOnUse" x="-40" y="-40" width="280" height="280">
            <feGaussianBlur stdDeviation="2.2" result="b"/>
            <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
          </filter>` : ''}
          ${isDoodle ? `<filter id="${s}-dl" filterUnits="userSpaceOnUse" x="-40" y="-40" width="280" height="280">
            <feTurbulence class="js-turb-star" type="turbulence" baseFrequency="0.015" numOctaves="2" seed="2" result="n"/>
            <feDisplacementMap in="SourceGraphic" in2="n" scale="2.1" xChannelSelector="R" yChannelSelector="G"/>
          </filter>` : ''}
        </defs>
        <g ${starFilterAttr} transform="translate(100 100) scale(${starScale}) translate(-100 -100)">
          <polygon points="${STAR_OUTER}" fill="url(#${s}-out)" stroke="${outerStroke}" stroke-opacity="${isDoodle ? '1' : '0.72'}" stroke-width="${outerSw}" stroke-linejoin="${isDoodle ? 'round' : 'miter'}"/>
          ${showBevels ? `<path d="M100,20 L100,36 M178,56 L161,65 M140,152 L131,140 M40,178 L54,160 M33,88 L47,91" stroke="#ffffff" stroke-opacity="${isLight && isStudio ? '0.42' : '0.70'}" stroke-width="1.1"/>` : ''}
          <g clip-path="url(#${s}-cf)">
            <rect class="js-shade1" x="0" y="0" width="200" height="200" fill="url(#${s}-sheen)" opacity="0"/>
            <rect class="js-glint1" x="-140" y="-40" width="66" height="280" transform="rotate(24 100 100)" fill="url(#${s}-glint)" opacity="0"/>
          </g>
          <polygon points="${STAR_TRENCH}" fill="${trenchFill}" stroke="${isM3 ? 'none' : (isDoodle ? 'var(--doodle-line, #23211d)' : `url(#${s}-rim)`)}" stroke-width="${isM3 ? 0 : (isDoodle ? (mini ? 3.6 : 3.0) : (mini ? 3.2 : 2.1))}" stroke-linejoin="${isDoodle ? 'round' : 'miter'}"/>
          <g class="js-core" transform-origin="99 101">
            <polygon points="${STAR_CORE}" fill="url(#${s}-core)" stroke="${coreStroke}" stroke-width="${isM3 ? 0 : (isDoodle ? (mini ? 3.6 : 3.0) : (mini ? 2.8 : 2.2))}" stroke-linejoin="round"/>
            ${showSpecular ? `<polygon points="${STAR_CORE}" fill="url(#${s}-bounce)"/>` : ''}
            <polygon class="js-neural" points="${STAR_CORE}" fill="url(#${s}-neural)" opacity="0"/>
            ${showSpecular ? `<polygon points="${STAR_SPEC}" fill="url(#${s}-spec)"/>` : ''}
            <g clip-path="url(#${s}-cc)">
              <rect class="js-shade2" x="0" y="0" width="200" height="200" fill="url(#${s}-sheen)" opacity="0"/>
              <rect class="js-glint2" x="-140" y="-40" width="66" height="280" transform="rotate(24 100 100)" fill="url(#${s}-glint)" opacity="0"/>
            </g>
          </g>
          <g class="js-spark" transform="translate(100 22) scale(0)" opacity="0" ${!isFlat ? `filter="url(#${s}-sp)"` : ''}>
            <path d="M0,-15 L2.2,-2.2 L15,0 L2.2,2.2 L0,15 L-2.2,2.2 L-15,0 L-2.2,-2.2 Z" fill="${isDoodle ? 'var(--doodle-line)' : isM3 ? 'var(--md-primary)' : '#ffffff'}"/>
            <circle cx="0" cy="0" r="2.8" fill="var(--taki-aura-core)"/>
          </g>
        </g>
      </svg>`;

      this.container.innerHTML = `
        <div class="taki-star-host ${mini ? 'is-mini' : ''}" data-taki-style="${style}" data-taki-theme="${theme}">
          <div class="taki-l-glow"><div class="taki-ambient js-glow"></div></div>
          ${bgSVG ? `<div class="taki-l-bg">${bgSVG}</div>` : ''}
          <div class="taki-l-fx">${fxSVG}</div>
          <div class="taki-l-back">${buildRing('back')}</div>
          <div class="taki-l-star"><div class="taki-spin-rig js-rig">${starSVG}</div></div>
          <div class="taki-l-front">${buildRing('front')}</div>
        </div>
      `;

      const q = (sel) => this.container.querySelector(sel);
      this.el = {
        root: q('.taki-star-host'),
        glow: q('.js-glow'),
        bgShell: q('.js-bg-shell'),
        bgOrbit: q('.js-bg-orbit'),
        bgAura: q('.js-bg-aura'),
        rig: q('.js-rig'),
        core: q('.js-core'),
        neural: q('.js-neural'),
        constGrp: q('.js-const-grp'),
        constRing: q('.js-const-ring'),
        cStars: Array.from(this.container.querySelectorAll('.js-cstar')),
        rBack: q('.js-ring-back'),
        rFront: q('.js-ring-front'),
        gBack: q('.js-gyro-back'),
        gFront: q('.js-gyro-front'),
        gPaths: [
          q('.js-gyro-halo-back'), q('.js-gyro-ring-back'), q('.js-gyro-comet-back'),
          q('.js-gyro-halo-front'), q('.js-gyro-ring-front'), q('.js-gyro-comet-front'),
        ].filter(Boolean),
        gCB: q('.js-gyro-comet-back'),
        gCF: q('.js-gyro-comet-front'),
        gDotB: q('.js-gyro-dot-back'),
        gDotF: q('.js-gyro-dot-front'),
        paths: [
          q('.js-halo-back'), q('.js-doodle-ink-back'), q('.js-core1-back'), q('.js-core2-back'), q('.js-sheen-back'),
          q('.js-halo-front'), q('.js-doodle-ink-front'), q('.js-core1-front'), q('.js-core2-front'), q('.js-sheen-front'),
          q('.js-c1-back'), q('.js-c2-back'), q('.js-c1-front'), q('.js-c2-front'),
        ].filter(Boolean),
        echoB: q('.js-echo-back'),
        echoF: q('.js-echo-front'),
        cB1: q('.js-c1-back'),
        cF1: q('.js-c1-front'),
        cB2: q('.js-c2-back'),
        cF2: q('.js-c2-front'),
        dotsB: [q('.js-dot0-back'), q('.js-dot1-back'), q('.js-dot2-back')],
        dotsF: [q('.js-dot0-front'), q('.js-dot1-front'), q('.js-dot2-front')],
        shade1: q('.js-shade1'),
        shade2: q('.js-shade2'),
        glint1: q('.js-glint1'),
        glint2: q('.js-glint2'),
        spark: q('.js-spark'),
        turbs: [q('.js-turb-star'), q('.js-turb-back'), q('.js-turb-front')].filter(Boolean),
      };
    }

    isVisible() {
      return Boolean(this.el && this.el.root && this.el.root.offsetWidth > 0 && this.el.root.offsetHeight > 0);
    }

    applyFrame(f) {
      if (!this.el || !this.isVisible()) return;
      const { el, mini, style } = this;
      const isFlat = style === 'material3' || style === 'doodles';
      const ty = mini ? f.ty * 0.25 : f.ty;
      const rTy = mini ? f.ringTy * 0.25 : f.ringTy;

      // 0. Animación sutil del fondo de cada estilo (Pétalos Tonal, órbita Nebula/Boceto, aura Frost)
      if (el.bgOrbit) {
        el.bgOrbit.setAttribute('transform', `translate(100 100) rotate(${f.bgOrbitDeg.toFixed(1)})`);
      }
      if (el.bgShell && style === 'material3') {
        el.bgShell.setAttribute('transform', `translate(100 100) rotate(${(f.bgOrbitDeg * -0.45).toFixed(1)}) scale(${(1 + f.voiceBoost * 0.04).toFixed(3)})`);
      }
      if (el.bgAura) {
        el.bgAura.setAttribute('opacity', Math.min(0.95, 0.36 + f.glowOp * 0.55).toFixed(2));
      }

      // 1. Órbita elástica principal
      const d = ellipsePathD(f.rx, f.ry);
      for (let i = 0; i < el.paths.length; i++) el.paths[i].setAttribute('d', d);

      const ringTf = `translate(100 ${(96 + rTy).toFixed(2)}) rotate(${f.ringAngle.toFixed(2)})`;
      el.rBack.setAttribute('transform', ringTf);
      el.rFront.setAttribute('transform', ringTf);

      if (f.echoOp > 0.01) {
        const ed = ellipsePathD(f.echoRx, f.echoRy);
        el.echoB.setAttribute('d', ed); el.echoF.setAttribute('d', ed);
        el.echoB.setAttribute('opacity', f.echoOp.toFixed(2));
        el.echoF.setAttribute('opacity', f.echoOp.toFixed(2));
        const esw = Math.max(0.8, 3.6 * f.echoOp).toFixed(2);
        el.echoB.setAttribute('stroke-width', esw);
        el.echoF.setAttribute('stroke-width', esw);
      } else {
        el.echoB.setAttribute('opacity', '0'); el.echoF.setAttribute('opacity', '0');
      }

      const perim = ellipsePerimeter(f.rx, f.ry);
      const dash1 = (mini ? 56 : 46) + f.cometStretch;
      const dash2 = (mini ? 30 : 24) + f.cometStretch * 0.55;
      const da1 = `${dash1.toFixed(1)} ${Math.max(40, perim - dash1).toFixed(1)}`;
      const da2 = `${dash2.toFixed(1)} ${Math.max(40, perim - dash2).toFixed(1)}`;
      el.cB1.setAttribute('stroke-dasharray', da1); el.cF1.setAttribute('stroke-dasharray', da1);
      el.cB2.setAttribute('stroke-dasharray', da2); el.cF2.setAttribute('stroke-dasharray', da2);

      const off1 = (-((f.cometNorm * perim) % perim)).toFixed(1);
      const off2 = (-(((f.cometNorm + 0.5) * perim) % perim)).toFixed(1);
      el.cB1.setAttribute('stroke-dashoffset', off1); el.cF1.setAttribute('stroke-dashoffset', off1);
      el.cB2.setAttribute('stroke-dashoffset', off2); el.cF2.setAttribute('stroke-dashoffset', off2);
      el.cB2.setAttribute('opacity', f.secondCometOp.toFixed(2));
      el.cF2.setAttribute('opacity', f.secondCometOp.toFixed(2));

      try {
        const p0 = el.cF1.getPointAtLength(((f.cometNorm * perim) + dash1) % perim);
        el.dotsB[0].setAttribute('cx', p0.x.toFixed(1)); el.dotsB[0].setAttribute('cy', p0.y.toFixed(1));
        el.dotsF[0].setAttribute('cx', p0.x.toFixed(1)); el.dotsF[0].setAttribute('cy', p0.y.toFixed(1));
      } catch (_) {}

      const moteOp = Math.min(0.95, f.moteAlpha).toFixed(2);
      const a1 = f.moteAngle, a2 = -f.moteAngle * 1.25 + 2.1;
      const m1x = (Math.cos(a1) * (f.rx + 8)).toFixed(1), m1y = (Math.sin(a1) * (f.ry + 6)).toFixed(1);
      const m2x = (Math.cos(a2) * (f.rx - 5)).toFixed(1), m2y = (Math.sin(a2) * (f.ry + 9)).toFixed(1);
      el.dotsB[1].setAttribute('cx', m1x); el.dotsB[1].setAttribute('cy', m1y); el.dotsB[1].setAttribute('opacity', moteOp);
      el.dotsF[1].setAttribute('cx', m1x); el.dotsF[1].setAttribute('cy', m1y); el.dotsF[1].setAttribute('opacity', moteOp);
      el.dotsB[2].setAttribute('cx', m2x); el.dotsB[2].setAttribute('cy', m2y); el.dotsB[2].setAttribute('opacity', (f.moteAlpha * 0.78).toFixed(2));
      el.dotsF[2].setAttribute('cx', m2x); el.dotsF[2].setAttribute('cy', m2y); el.dotsF[2].setAttribute('opacity', (f.moteAlpha * 0.78).toFixed(2));

      // 2. Giroscopio secundario (Pensando)
      if (f.gyroAlpha > 0.01) {
        const gd = ellipsePathD(f.gyroRx, f.gyroRy);
        for (let i = 0; i < el.gPaths.length; i++) el.gPaths[i].setAttribute('d', gd);
        const gTf = `translate(100 ${(98 + rTy * 0.5).toFixed(2)}) rotate(${f.gyroAngle.toFixed(2)})`;
        el.gBack.setAttribute('transform', gTf);
        el.gFront.setAttribute('transform', gTf);
        el.gBack.setAttribute('opacity', f.gyroAlpha.toFixed(2));
        el.gFront.setAttribute('opacity', f.gyroAlpha.toFixed(2));

        const gPerim = ellipsePerimeter(f.gyroRx, f.gyroRy);
        const gDash = mini ? 48 : 42;
        const gDa = `${gDash} ${Math.max(40, gPerim - gDash).toFixed(1)}`;
        el.gCB.setAttribute('stroke-dasharray', gDa);
        el.gCF.setAttribute('stroke-dasharray', gDa);
        const gNorm = (1 - (f.gyroComet % 1)) % 1;
        const gOff = (-(gNorm * gPerim)).toFixed(1);
        el.gCB.setAttribute('stroke-dashoffset', gOff);
        el.gCF.setAttribute('stroke-dashoffset', gOff);
        try {
          const gp = el.gCF.getPointAtLength((gNorm * gPerim) % gPerim);
          el.gDotB.setAttribute('cx', gp.x.toFixed(1)); el.gDotB.setAttribute('cy', gp.y.toFixed(1));
          el.gDotF.setAttribute('cx', gp.x.toFixed(1)); el.gDotF.setAttribute('cy', gp.y.toFixed(1));
        } catch (_) {}
      } else {
        el.gBack.setAttribute('opacity', '0');
        el.gFront.setAttribute('opacity', '0');
      }

      // 3. Constelación estelar ✦ (Música 2 · Estelar ★)
      if (el.constGrp) {
        if (f.constAlpha > 0.01) {
          el.constGrp.setAttribute('opacity', f.constAlpha.toFixed(2));
          if (el.constRing) {
            el.constRing.setAttribute('r', (96 + f.constRadiusShift).toFixed(1));
            el.constRing.setAttribute('transform', `rotate(${(-f.constOrbit * 0.5).toFixed(1)})`);
          }
          for (let i = 0; i < el.cStars.length; i++) {
            const node = el.cStars[i];
            const idx = Number(node.dataset.cidx);
            const spec = CONSTELLATION[idx];
            const st = f.constStates[idx];
            const rad = ((spec.ang + f.constOrbit * (spec.band === 0 ? 1.0 : spec.band === 1 ? -0.75 : 1.35)) * Math.PI) / 180;
            const radius = spec.r + st.rOff;
            const x = (Math.cos(rad) * radius).toFixed(1);
            const y = (Math.sin(rad) * radius).toFixed(1);
            const sc = (spec.s * st.scale * (mini ? 1.35 : 1.0)).toFixed(2);
            node.setAttribute('transform', `translate(${x} ${y}) rotate(${st.rot.toFixed(1)}) scale(${sc})`);
            node.setAttribute('opacity', st.op.toFixed(2));
          }
        } else {
          el.constGrp.setAttribute('opacity', '0');
        }
      }

      // 4. Estrella 3D + paralaje interno + destellos metálicos
      el.rig.style.transform = `perspective(${mini ? 320 : 860}px) translate3d(0, ${ty.toFixed(2)}px, 0) rotateX(${f.rotX.toFixed(2)}deg) rotateY(${f.totalRotY.toFixed(2)}deg) rotateZ(${f.rotZ.toFixed(2)}deg) scale(${f.scale.toFixed(3)})`;
      el.core.setAttribute('transform', `translate(${f.corePx.toFixed(2)} ${f.corePy.toFixed(2)}) scale(${f.coreScale.toFixed(3)})`);
      el.neural.setAttribute('opacity', (isFlat ? f.neuralGlow * 0.35 : f.neuralGlow).toFixed(2));
      el.shade1.setAttribute('opacity', (isFlat ? 0 : f.edgeGleam * 0.80).toFixed(3));
      el.shade2.setAttribute('opacity', (isFlat ? 0 : f.edgeGleam * 0.58).toFixed(3));

      if (el.glow) {
        el.glow.style.opacity = f.glowOp.toFixed(2);
        el.glow.style.transform = `scale(${f.glowScale.toFixed(3)})`;
      }

      if (f.glintActive && !isFlat) {
        el.glint1.setAttribute('x', f.glintX); el.glint2.setAttribute('x', f.glintX);
        el.glint1.setAttribute('opacity', f.glintOp1); el.glint2.setAttribute('opacity', f.glintOp2);
        el.spark.setAttribute('opacity', f.sparkOp); el.spark.setAttribute('transform', f.sparkTf);
      } else {
        el.glint1.setAttribute('opacity', '0'); el.glint2.setAttribute('opacity', '0');
        el.spark.setAttribute('opacity', '0'); el.spark.setAttribute('transform', 'translate(100 22) scale(0)');
      }

      // Line-boil orgánico a 5-7 fps exclusivo para Boceto
      if (el.turbs.length && f.boilSeedChanged) {
        const sd = String(f.boilSeed);
        for (let i = 0; i < el.turbs.length; i++) el.turbs[i].setAttribute('seed', sd);
      }
    }
  }

  // ---- MOTOR CENTRAL COMPARTIDO (60-144 FPS) ----
  class TakiStarEngine {
    constructor(opts = {}) {
      this.getTelemetry = opts.getTelemetry || (() => ({ state: 'reposo', voice: 0, audio: null }));
      this.reducedMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      this.instances = [];
      this.running = false;

      this.simTime = 0;
      this.lastReal = performance.now();
      this.prevState = 'reposo';

      this.spinSeq = null;
      this.echoAnim = null;
      this.glintAnim = null;
      this.nextIdleGlint = 2.6;
      this.nextIdleSpin = 8.5;
      this.lastBeatIdx = -1;
      this.prevLiveBeat = 0;
      this.lastLiveDropAt = 0;
      this.lastLiveEchoAt = 0;
      this.lastLiveGlintAt = 0;
      this.liveBeatCount = 0;
      this.lastBoilMs = 0;
      this.boilIdx = 0;

      // Integradores elásticos
      this.rxCur = 76; this.rxVel = 0;
      this.ryCur = 27; this.ryVel = 0;
      this.angCur = -35; this.angVel = 0;
      this.rTyCur = 0; this.rTyVel = 0;
      this.gyroAlpha = 0; this.gyroComet = 0;
      this.constAlpha = 0; this.constOrbit = 0; this.constBurst = 0; this.constBurstVel = 0;
      this.constStates = CONSTELLATION.map(() => ({ scale: 0.4, rOff: 0, rot: 0, op: 0.5 }));
      this.thinkRotY = 0; this.thinkPhase = 0;
      this.cometNorm = 0; this.moteAngle = 0; this.bgOrbitDeg = 0;
      this.smoothBass = 0; this.smoothMid = 0; this.smoothHigh = 0; this.smoothBeat = 0;

      this._tick = this._tick.bind(this);
    }

    add(container, uid, opts = {}) {
      if (!container) return null;
      const inst = new TakiStarEmblem(container, uid, opts);
      this.instances.push(inst);
      if (!this.running) this.start();
      return inst;
    }

    setAppearance(style, theme, colorKey = '') {
      for (let i = 0; i < this.instances.length; i++) {
        this.instances[i].setAppearance(style, theme, colorKey);
      }
    }

    triggerEcho(dur = 0.64) {
      if (this.reducedMotion) return;
      this.echoAnim = { startSim: this.simTime, dur };
    }

    triggerGlint(dur = 0.72) {
      if (this.reducedMotion) return;
      this.glintAnim = { startSim: this.simTime, dur };
    }

    triggerSpin(dur = 1.18) {
      if (this.reducedMotion) return;
      this.spinSeq = { startSim: this.simTime, dur, glintFired: false };
      this.triggerEcho(0.66);
      this.rxVel += 145;
      this.ryVel += 52;
    }

    _evalSpin(p) {
      let deg = 0, openAmt = 0;
      if (p < 0.09) {
        const u = p / 0.09;
        const e = Math.sin(u * Math.PI * 0.5);
        deg = -12 * e;
        openAmt = Math.pow(e, 0.75);
      } else if (p < 0.78) {
        const u = (p - 0.09) / 0.69;
        const ease = 0.5 * (1 - Math.cos(Math.PI * Math.pow(u, 0.86)));
        deg = -12 + 379 * ease;
        openAmt = u < 0.66 ? 1.0 : Math.max(0.18, 1.0 - ((u - 0.66) / 0.34) * 0.82);
      } else {
        const u = (p - 0.78) / 0.22;
        deg = 360 + 7 * Math.cos(u * Math.PI * 1.5) * Math.pow(1 - u, 1.6);
        openAmt = Math.max(0, 0.18 * (1 - u));
      }
      return { deg, openAmt };
    }

    start() {
      if (this.running) return;
      this.running = true;
      this.lastReal = performance.now();
      requestAnimationFrame(this._tick);
    }

    _normalizeState(raw) {
      const s = String(raw || 'reposo').toLowerCase();
      if (s === 'esperando' || s === 'listo' || s === 'idle') return 'reposo';
      if (s === 'ejecutando' || s === 'accion') return 'accion';
      if (s === 'escuchando' || s === 'pensando' || s === 'hablando' || s === 'musica') return s;
      return 'reposo';
    }

    _tick(nowReal) {
      if (!this.running) return;
      requestAnimationFrame(this._tick);
      if (document.hidden || !this.instances.length) {
        this.lastReal = nowReal;
        return;
      }

      const dt = Math.min(0.04, Math.max(0.002, (nowReal - this.lastReal) / 1000));
      this.lastReal = nowReal;
      if (this.reducedMotion) {
        const staticFrame = {
          ty: 0, rotX: 0, totalRotY: 0, rotZ: 0, scale: 1, coreScale: 1, corePx: 0, corePy: 0, neuralGlow: 0,
          rx: 76, ry: 27, ringAngle: -35, ringTy: 0, echoRx: 76, echoRy: 27, echoOp: 0,
          gyroAlpha: 0, gyroRx: 98, gyroRy: 31, gyroAngle: 28, gyroComet: 0,
          constAlpha: 0, constOrbit: 0, constRadiusShift: 0, constStates: this.constStates,
          edgeGleam: 0, cometNorm: 0.18, cometStretch: 0, secondCometOp: 0,
          moteAlpha: 0, moteAngle: 0, glowOp: 0.52, glowScale: 1, voiceBoost: 0, bgOrbitDeg: 0,
          glintActive: false, glintX: '-140', glintOp1: '0', glintOp2: '0', sparkOp: '0', sparkTf: 'translate(100 22) scale(0)',
          boilSeedChanged: false, boilSeed: 2,
        };
        for (let i = 0; i < this.instances.length; i++) this.instances[i].applyFrame(staticFrame);
        return;
      }

      this.simTime += dt;
      const t = this.simTime;

      const tel = this.getTelemetry() || {};
      const state = this._normalizeState(tel.state);
      const voice = Math.max(0, Math.min(1, Number(tel.voice) || 0));
      const audio = tel.audio || null;

      // Reacciones al cambio de estado
      if (state !== this.prevState) {
        if (state === 'accion') {
          this.triggerSpin(1.08);
        } else if (state === 'pensando') {
          this.triggerEcho(0.76);
          this.rxVel += 110;
          this.thinkPhase = 0;
        } else if (state === 'escuchando') {
          this.triggerGlint(0.62);
          this.ryVel += 22;
        } else if (state === 'musica') {
          this.triggerEcho(0.62);
          this.triggerGlint(0.58);
          this.constBurstVel += 70;
        } else if (this.prevState === 'pensando') {
          this.triggerGlint(0.72);
        }
        this.prevState = state;
      }

      let ty = 0, rotX = 0, rotY = 0, rotZ = 0, scale = 1, coreScale = 1, neuralGlow = 0;
      let targetRx = 76, targetRy = 27, targetAngle = -35;
      let glowOp = 0.50, glowScale = 1, cometRate = 0.25, cometStretch = 0, secondCometOp = 0;
      let moteAlpha = 0, voiceBoost = 0;
      let gyroRx = 98, gyroRy = 31, gyroAngle = 28;

      const targetGyro = state === 'pensando' ? 1 : 0;
      this.gyroAlpha += (targetGyro - this.gyroAlpha) * Math.min(1, dt * 6.5);
      this.gyroComet = (this.gyroComet + (0.68 + this.gyroAlpha * 0.45) * dt) % 1;

      const targetConst = state === 'musica' ? 1 : 0;
      this.constAlpha += (targetConst - this.constAlpha) * Math.min(1, dt * 6.5);

      const bgSpd = state === 'pensando' ? 32 : state === 'musica' ? 20 : state === 'hablando' ? 14 : 6;
      this.bgOrbitDeg = (this.bgOrbitDeg + bgSpd * dt) % 360;

      if (state === 'pensando') {
        this.thinkPhase += dt;
        const pulse = 0.5 + 0.5 * Math.sin(this.thinkPhase * 2.5 - Math.PI / 2);
        const speed = 55 + Math.pow(pulse, 1.8) * 235;
        this.thinkRotY = (this.thinkRotY + speed * dt) % 360;
      } else if (this.thinkRotY > 0.5) {
        const rem = this.thinkRotY > 180 ? 360 - this.thinkRotY : -this.thinkRotY;
        this.thinkRotY = (this.thinkRotY + rem * Math.min(1, dt * 8.5) + 360) % 360;
        if (Math.abs(rem) < 0.8) this.thinkRotY = 0;
      }

      if (state === 'reposo') {
        ty = Math.sin(t * 1.55) * 4.0 + Math.sin(t * 0.7) * 1.2;
        rotY = Math.sin(t * 0.85) * 10;
        rotX = Math.cos(t * 1.05) * 4.8;
        rotZ = Math.sin(t * 0.65) * 1.4;
        targetAngle = -35 + Math.sin(t * 1.0) * 2.2;
        glowOp = 0.45 + Math.sin(t * 1.35) * 0.13;
        cometRate = 0.24;

        if (this.simTime > this.nextIdleGlint && !this.glintAnim) {
          this.triggerGlint(0.76);
          this.nextIdleGlint = this.simTime + 4.5 + Math.random() * 2.5;
        }
        if (this.simTime > this.nextIdleSpin && !this.spinSeq) {
          this.triggerSpin(1.18);
          this.nextIdleSpin = this.simTime + 10.5 + Math.random() * 4.0;
        }
      } else if (state === 'escuchando') {
        // Pulso armónico unificado de adentro hacia afuera: Núcleo -> Estrella -> Aro
        const w = 2.6;
        const wCore = 0.5 + 0.5 * Math.sin(t * w);
        const wStar = 0.5 + 0.5 * Math.sin(t * w - 0.34);
        const wRing = 0.5 + 0.5 * Math.sin(t * w - 0.62);

        ty = -1.2 - wStar * 2.6;
        scale = 1.03 + wStar * 0.04;
        rotX = -4.0 - wStar * 2.5;
        rotY = Math.sin(t * w * 0.5) * 4.5;
        coreScale = 1.01 + wCore * 0.065;
        neuralGlow = 0.16 + wCore * 0.34;
        targetRx = 75.5 + wRing * 3.0;
        targetRy = 27.5 + wRing * 2.8;
        targetAngle = -35.8 + (wRing - 0.5) * 2.4;
        glowOp = 0.62 + wRing * 0.24;
        glowScale = 1.05 + wRing * 0.10;
        cometRate = 0.48 + wRing * 0.22;
        cometStretch = 10 + wCore * 12;
        secondCometOp = 0.42 + wRing * 0.25;
        moteAlpha = 0.25 + wRing * 0.35;
      } else if (state === 'pensando') {
        const breath = 0.5 + 0.5 * Math.sin(t * 2.6);
        ty = Math.sin(t * 2.1) * 3.8;
        rotX = Math.sin(t * 1.9) * 12;
        rotZ = Math.cos(t * 1.6) * 4.5;
        coreScale = 1.02 + breath * 0.07;
        neuralGlow = 0.25 + breath * 0.55;

        targetRx = 104 + Math.sin(t * 2.5) * 4;
        targetRy = 35 + Math.cos(t * 2.5) * 4;
        targetAngle = -18 + Math.sin(t * 1.8) * 9;

        gyroRx = 99 + Math.cos(t * 2.5) * 4;
        gyroRy = 31 + Math.sin(t * 2.5) * 4;
        gyroAngle = 30 + Math.cos(t * 1.8) * 10;

        glowOp = 0.68 + breath * 0.22;
        glowScale = 1.14 + breath * 0.10;
        cometRate = 0.85 + breath * 0.35;
        cometStretch = 28 + breath * 16;
        secondCometOp = 0.95;
        moteAlpha = 0.94;
      } else if (state === 'hablando') {
        // Reactivo a la envolvente real del TTS (con cadencia suave de respaldo si llega en 0)
        const fallbackEnv = Math.max(0, Math.sin(t * 10.5) * 0.38 + Math.sin(t * 17.2) * 0.24 + 0.18);
        const env = voice > 0.02 ? Math.min(1, voice * 1.25) : fallbackEnv * 0.65;
        voiceBoost = env;
        scale = 1.01 + env * 0.085;
        coreScale = 1.0 + env * 0.15;
        neuralGlow = env * 0.44;
        rotX = -2.5 + env * 4.5;
        rotY = Math.sin(t * 2.4) * 5.0;
        targetRx = 76 + env * 7.5;
        targetRy = 27.5 + env * 4.5;
        targetAngle = -35.5 + Math.sin(t * 4.6) * 2.2;
        glowOp = 0.54 + env * 0.40;
        glowScale = 1.0 + env * 0.22;
        cometRate = 0.46 + env * 0.70;
        cometStretch = env * 24;
        secondCometOp = env * 0.88;
        moteAlpha = env * 0.62;
      } else if (state === 'musica') {
        // ---- MÚSICA 2 · ESTELAR ★ (Audio real /musica/espectro si existe, o groove 122 BPM de respaldo) ----
        let kick = 0, snare = 0, hihat = 0, buildTension = 0;
        let gPhase = t * 3.1;

        if (audio && audio.live) {
          const rawBass = Math.max(0, Math.min(1, Number(audio.bass) || 0));
          const rawMid  = Math.max(0, Math.min(1, Number(audio.mid)  || 0));
          const rawHigh = Math.max(0, Math.min(1, Number(audio.high) || 0));
          const rawBeat = Math.max(0, Math.min(1, Number(audio.beat) || rawBass));

          const kUp = 1 - Math.exp(-32 * dt);
          const kDn = 1 - Math.exp(-11 * dt);
          this.smoothBass += (rawBass - this.smoothBass) * (rawBass > this.smoothBass ? kUp : kDn);
          this.smoothMid  += (rawMid  - this.smoothMid)  * (rawMid  > this.smoothMid  ? kUp : kDn);
          this.smoothHigh += (rawHigh - this.smoothHigh) * (rawHigh > this.smoothHigh ? kUp : kDn);
          this.smoothBeat += (rawBeat - this.smoothBeat) * (rawBeat > this.smoothBeat ? kUp : kDn);

          kick = Math.min(1, this.smoothBeat * 1.15);
          snare = Math.min(1, this.smoothMid * 1.15);
          hihat = Math.min(1, this.smoothHigh * 1.2);

          // Detector real de transientes de bajo para ondas, destellos y drops 360° sincronizados con la canción!
          const beatJump = rawBeat - this.prevLiveBeat;
          this.prevLiveBeat = rawBeat;
          if (beatJump > 0.14 && rawBeat > 0.42 && this.simTime - this.lastLiveEchoAt > 0.34) {
            this.lastLiveEchoAt = this.simTime;
            this.liveBeatCount++;
            this.rxVel += 38;
            this.constBurstVel += 64;
            if (rawBeat > 0.68 && this.liveBeatCount >= 8 && !this.spinSeq && this.simTime - this.lastLiveDropAt > 6.0) {
              this.lastLiveDropAt = this.simTime;
              this.liveBeatCount = 0;
              this.triggerSpin(1.12);
              this.constBurstVel += 135;
            } else {
              this.triggerEcho(0.56);
            }
          } else if (rawMid > 0.56 && !this.glintAnim && this.simTime - this.lastLiveGlintAt > 1.2) {
            this.lastLiveGlintAt = this.simTime;
            this.triggerGlint(0.48);
            this.constBurstVel += 32;
          }
        } else {
          // Respaldo musical fluido 122 BPM cuando el espectro del sistema no está disponible
          const bpm = 122;
          const beatPos = (t * bpm) / 60;
          const beatIdx = Math.floor(beatPos);
          const frac = beatPos - beatIdx;
          const barBeat = beatIdx % 16;
          const isBuildUp = barBeat >= 12;
          const isDownbeat = barBeat % 4 === 0;
          const isSnare = barBeat % 2 === 1;
          gPhase = beatPos * Math.PI * 0.5;

          kick = Math.pow(1 - frac, 3.0);
          snare = isSnare ? Math.pow(1 - frac, 4.2) : 0;
          hihat = Math.pow(1 - ((beatPos * 2) % 1), 2.8);
          buildTension = isBuildUp ? ((barBeat - 12 + frac) / 4) : 0;

          if (beatIdx !== this.lastBeatIdx) {
            this.lastBeatIdx = beatIdx;
            if (barBeat === 0) {
              this.triggerSpin(1.12);
              this.constBurstVel += 140;
            } else if (isDownbeat) {
              this.triggerEcho(0.58);
              this.rxVel += 42;
              this.constBurstVel += 68;
            } else if (isSnare) {
              this.rxVel += 22;
              this.constBurstVel += 34;
              if (!this.glintAnim) this.triggerGlint(0.46);
            }
          }
        }

        // Movimiento 3D en figura-8 + golpe subwoofer (cero balanceo básico de lado a lado)
        scale = 0.98 + kick * 0.125 + snare * 0.03;
        ty = -kick * 4.2 + Math.sin(gPhase * 0.5) * 2.4;
        rotY = Math.sin(gPhase) * 14;
        rotX = -3 + kick * 10 + Math.cos(gPhase * 2) * 4.2;
        rotZ = Math.sin(gPhase * 0.5) * 1.8;
        coreScale = 1.0 + kick * 0.19 + snare * 0.05;
        neuralGlow = 0.20 + kick * 0.66 + buildTension * 0.32;

        targetRx = 76.5 + kick * 6.5 - buildTension * 3.0;
        targetRy = 28 + kick * 4.0;
        targetAngle = -35.5 + Math.sin(gPhase) * 2.4;

        glowOp = 0.54 + kick * 0.42 + buildTension * 0.20;
        glowScale = 1.0 + kick * 0.28;
        cometRate = 0.58 + kick * 0.55 + buildTension * 0.85;
        cometStretch = 14 + kick * 28 + buildTension * 24;
        secondCometOp = 0.88;
        moteAlpha = 0.52 + kick * 0.46;

        const targetBurst = buildTension > 0 ? (-buildTension * 14) : (kick * 8);
        [this.constBurst, this.constBurstVel] = stepSpring(this.constBurst, this.constBurstVel, targetBurst, 140, 10.5, dt);
        this.constOrbit = (this.constOrbit + (16 + kick * 24 + buildTension * 55) * dt) % 360;

        for (let i = 0; i < CONSTELLATION.length; i++) {
          const spec = CONSTELLATION[i];
          const twinkle = 0.5 + 0.5 * Math.sin(t * (4.2 + (i % 4) * 1.9) + i * 1.7);
          let energy = 0;
          if (spec.band === 0) energy = kick * 0.95 + twinkle * 0.25;
          else if (spec.band === 1) energy = snare * 0.90 + kick * 0.30 + twinkle * 0.35;
          else energy = hihat * 0.85 + buildTension * 0.55 + twinkle * 0.40;
          const st = this.constStates[i];
          const tScale = 0.35 + Math.min(1.25, energy) * 0.95;
          const tROff = this.constBurst + (spec.band === 0 ? kick * 9 : spec.band === 1 ? snare * 7 : hihat * 4);
          const rate = tScale > st.scale ? 24 : 8.5;
          st.scale += (tScale - st.scale) * Math.min(1, dt * rate);
          st.rOff  += (tROff - st.rOff) * Math.min(1, dt * 14);
          st.rot    = (st.rot + (28 + energy * 140) * dt) % 360;
          st.op     = Math.min(1, 0.28 + energy * 0.82);
        }
      } else if (state === 'accion') {
        ty = Math.sin(t * 2.0) * 2.4;
        targetAngle = -35;
        glowOp = 0.62 + Math.sin(t * 2.8) * 0.12;
      }

      // ---- SECUENCIA ELÁSTICA DE GIRO 360° (fluida 1.18 s, cero traspaso) ----
      let totalRotY = rotY + this.thinkRotY;
      if (this.spinSeq) {
        const p = (this.simTime - this.spinSeq.startSim) / this.spinSeq.dur;
        if (p >= 1) {
          this.spinSeq = null;
        } else {
          const seq = this._evalSpin(p);
          totalRotY += seq.deg;
          targetRx = Math.max(targetRx, 76 + seq.openAmt * 28);
          targetRy = Math.max(targetRy, 27 + seq.openAmt * 12);
          const levelAmt = Math.max(0, (seq.openAmt - 0.35) / 0.65);
          targetAngle = -35 + levelAmt * 18;

          scale *= 1 + Math.sin(p * Math.PI) * 0.06;
          cometRate = Math.max(cometRate, 0.55 + seq.openAmt * 0.95);
          cometStretch = Math.max(cometStretch, seq.openAmt * 38);
          secondCometOp = Math.max(secondCometOp, seq.openAmt * 0.95);
          moteAlpha = Math.max(moteAlpha, seq.openAmt * 0.98);
          glowOp = Math.max(glowOp, 0.58 + seq.openAmt * 0.38);
          glowScale = Math.max(glowScale, 1.0 + seq.openAmt * 0.24);

          if (p > 0.72 && !this.spinSeq.glintFired) {
            this.spinSeq.glintFired = true;
            this.triggerGlint(0.68);
            this.rxVel -= 95;
          }
        }
      }

      [this.rxCur, this.rxVel]   = stepSpring(this.rxCur, this.rxVel, targetRx, 200, 13.5, dt);
      [this.ryCur, this.ryVel]   = stepSpring(this.ryCur, this.ryVel, targetRy, 200, 13.5, dt);
      [this.angCur, this.angVel] = stepSpring(this.angCur, this.angVel, targetAngle, 165, 12.8, dt);
      [this.rTyCur, this.rTyVel] = stepSpring(this.rTyCur, this.rTyVel, ty * 0.62, 120, 10.5, dt);

      let echoRx = this.rxCur, echoRy = this.ryCur, echoOp = 0;
      if (this.echoAnim) {
        const ep = (this.simTime - this.echoAnim.startSim) / this.echoAnim.dur;
        if (ep >= 1) this.echoAnim = null;
        else {
          const easeOut = 1 - Math.pow(1 - ep, 2.6);
          echoRx = 78 + easeOut * 48;
          echoRy = 28 + easeOut * 23;
          echoOp = (1 - ep) * 0.76;
        }
      }

      const radY = (totalRotY * Math.PI) / 180;
      const edgeGleam = Math.pow(Math.abs(Math.sin(radY)), 1.65);
      const corePx = -Math.sin(radY) * 2.8;
      const corePy = Math.sin((rotX * Math.PI) / 180) * 2.4;

      this.cometNorm = (this.cometNorm + cometRate * dt) % 1;
      this.moteAngle += (1.8 + moteAlpha * 3.4) * dt;

      let glintActive = false, glintX = '-140', glintOp1 = '0', glintOp2 = '0', sparkOp = '0', sparkTf = 'translate(100 22) scale(0)';
      if (this.glintAnim) {
        const gp = (this.simTime - this.glintAnim.startSim) / this.glintAnim.dur;
        if (gp >= 1) this.glintAnim = null;
        else {
          glintActive = true;
          glintX = (-130 + gp * 380).toFixed(1);
          const op = Math.sin(gp * Math.PI);
          glintOp1 = (op * 0.94).toFixed(2);
          glintOp2 = (op * 0.84).toFixed(2);
          if (gp > 0.20 && gp < 0.74) {
            const sp = (gp - 0.20) / 0.54;
            sparkOp = Math.sin(sp * Math.PI).toFixed(2);
            sparkTf = `translate(100 22) rotate(${(sp * 80).toFixed(1)}) scale(${(Math.sin(sp * Math.PI) * 1.18).toFixed(2)})`;
          }
        }
      }

      // Line-boil para Boceto (5-7 fps)
      let boilSeedChanged = false;
      const boilMs = (state === 'hablando' || state === 'pensando' || state === 'musica') ? 145 : 270;
      if (nowReal - this.lastBoilMs >= boilMs) {
        this.lastBoilMs = nowReal;
        this.boilIdx = (this.boilIdx + 1) % BOIL_SEEDS.length;
        boilSeedChanged = true;
      }

      const frame = {
        ty, rotX, totalRotY, rotZ, scale, coreScale, corePx, corePy, neuralGlow, voiceBoost,
        rx: this.rxCur, ry: this.ryCur, ringAngle: this.angCur, ringTy: this.rTyCur,
        echoRx, echoRy, echoOp,
        gyroAlpha: this.gyroAlpha, gyroRx, gyroRy, gyroAngle, gyroComet: this.gyroComet,
        constAlpha: this.constAlpha, constOrbit: this.constOrbit, constRadiusShift: this.constBurst, constStates: this.constStates,
        edgeGleam, cometNorm: this.cometNorm, cometStretch, secondCometOp,
        moteAlpha, moteAngle: this.moteAngle, glowOp, glowScale, bgOrbitDeg: this.bgOrbitDeg,
        glintActive, glintX, glintOp1, glintOp2, sparkOp, sparkTf,
        boilSeedChanged, boilSeed: BOIL_SEEDS[this.boilIdx],
      };

      for (let i = 0; i < this.instances.length; i++) {
        this.instances[i].applyFrame(frame);
      }
    }
  }

  window.TakiStarEmblem = TakiStarEmblem;
  window.TakiStarEngine = TakiStarEngine;
})();
