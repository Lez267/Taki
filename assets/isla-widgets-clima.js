/* Dominio de clima: iconos SVG, pronóstico por horas/días, tarjetas bento y transporte seguro. */
((root) => {
  'use strict';

  const CONDITIONS = Object.freeze({
    0: 'Cielo despejado',
    1: 'Mayormente despejado',
    2: 'Parcialmente nublado',
    3: 'Nublado',
    45: 'Niebla',
    48: 'Niebla con escarcha',
    51: 'Llovizna ligera',
    53: 'Llovizna',
    55: 'Llovizna intensa',
    61: 'Lluvia ligera',
    63: 'Lluvia',
    65: 'Lluvia intensa',
    71: 'Nieve ligera',
    73: 'Nieve',
    75: 'Nieve intensa',
    80: 'Chubascos ligeros',
    81: 'Chubascos',
    82: 'Chubascos intensos',
    95: 'Tormenta',
    96: 'Tormenta con granizo',
    99: 'Tormenta con granizo',
  });

  const condition = (code) => CONDITIONS[code] || 'Condiciones variables';

  function createWeatherModule({ state, transport, api, ui, callbacks }) {
    const { demo, request, action, notice, resize } = api;
    const { $, make, dateKey, numeric, shortCity } = ui;
    const { openPanel, renderNotch, mkExpandInlineBtn } = callbacks;

    function icon(code, day = true) {
      const uid = state.nextUid('wi');
      const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
      svg.setAttribute('viewBox', '0 0 80 80');
      svg.setAttribute('class', 'wx-svg');
      const c = typeof code === 'number' ? code : -1;
      const isDay = day !== false;
      const isClear = c === 0 || c === 1;
      const isPartly = c === 2;
      const isCloudy = c === 3 || c === 45 || c === 48;
      const isStorm = c >= 95;
      const isSnow = c >= 71 && c < 80;
      const isRain = !isStorm && !isSnow && ((c >= 51 && c < 70) || (c >= 80 && c < 95));

      const defs = `<defs>
      <radialGradient id="${uid}-sun" cx="35%" cy="30%" r="68%">
        <stop offset="0%" stop-color="#fff099"/><stop offset="52%" stop-color="#ffb82e"/><stop offset="100%" stop-color="#f57c00"/>
      </radialGradient>
      <linearGradient id="${uid}-moon" x1="15%" y1="10%" x2="88%" y2="92%">
        <stop offset="0%" stop-color="#8cc8ff"/><stop offset="52%" stop-color="#4588f7"/><stop offset="100%" stop-color="#255de0"/>
      </linearGradient>
      <linearGradient id="${uid}-cl" x1="20%" y1="10%" x2="70%" y2="95%">
        <stop offset="0%" stop-color="#ffffff"/><stop offset="58%" stop-color="#e3eaf4"/><stop offset="100%" stop-color="#bcc8da"/>
      </linearGradient>
      <linearGradient id="${uid}-cl-dk" x1="20%" y1="10%" x2="70%" y2="95%">
        <stop offset="0%" stop-color="#d5deea"/><stop offset="55%" stop-color="#9aa8bc"/><stop offset="100%" stop-color="#748399"/>
      </linearGradient>
      <linearGradient id="${uid}-drop" x1="0%" y1="0%" x2="0%" y2="100%">
        <stop offset="0%" stop-color="#7dd3fc"/><stop offset="100%" stop-color="#3b82f6"/>
      </linearGradient>
    </defs>`;

      const sunFull = `<g class="weather-sun-icon"><circle cx="40" cy="40" r="24" fill="url(#${uid}-sun)"/><circle cx="33" cy="32" r="8" fill="#ffffff" opacity="0.22"/></g>`;
      const sunPeek = `<g class="weather-sun-icon"><circle cx="31" cy="31" r="17" fill="url(#${uid}-sun)"/><circle cx="26" cy="25" r="5.5" fill="#ffffff" opacity="0.22"/></g>`;
      const moonFull = `<path d="M47 13A27 27 0 1 0 68 55 21 21 0 1 1 47 13Z" fill="url(#${uid}-moon)"/>`;
      const moonPeek = `<path d="M35 12A18 18 0 1 0 50 40 14 14 0 1 1 35 12Z" fill="url(#${uid}-moon)"/>`;
      const cloudSoft = (fillId, dy = 0) => `<g transform="translate(0 ${dy})"><path d="M23 62h36c9.4 0 16-6.2 16-14.2 0-7.5-5.8-13.5-13.5-14-2.4-10.2-11.5-17.6-22.4-17.6-11.5 0-21 8.4-22.7 19.3C9.6 36.8 5 42.3 5 49c0 7.4 6 13 18 13Z" fill="url(#${fillId})"/></g>`;
      const rainDrops = `<g class="weather-rain" fill="url(#${uid}-drop)"><rect x="23" y="59" width="4" height="12" rx="2" transform="rotate(14 25 65)"/><rect x="38" y="62" width="4" height="12" rx="2" transform="rotate(14 40 68)"/><rect x="53" y="59" width="4" height="12" rx="2" transform="rotate(14 55 65)"/></g>`;
      const bolt = `<path d="M43 53 33 67h7l-3 10 13-15h-7.5l3.5-9Z" fill="#ffd43b"/>`;
      const snowDots = `<g fill="#e0f2fe"><circle cx="25" cy="66" r="3"/><circle cx="40" cy="70" r="3"/><circle cx="55" cy="66" r="3"/></g>`;

      let body = '';
      if (isClear && day !== null) {
        body = isDay ? sunFull : moonFull;
      } else if (isPartly && day !== null) {
        body = (isDay ? sunPeek : moonPeek) + cloudSoft(`${uid}-cl`, 4);
      } else if (isStorm) {
        body = cloudSoft(`${uid}-cl-dk`, -5) + bolt;
      } else if (isRain) {
        body = cloudSoft(`${uid}-cl-dk`, -5) + rainDrops;
      } else if (isSnow) {
        body = cloudSoft(`${uid}-cl`, -5) + snowDots;
      } else if (isCloudy || c < 0) {
        body = cloudSoft(`${uid}-cl`, 2);
      } else {
        body = (isDay ? sunPeek : moonPeek) + cloudSoft(`${uid}-cl`, 4);
      }
      svg.innerHTML = defs + body;
      return svg;
    }

    function demoWeather() {
      const now = new Date();
      const key = dateKey(now);
      const time = `${key}T${String(now.getHours()).padStart(2, '0')}:00`;
      const dias = Array.from({ length: 7 }, (_, d) => {
        const dt = new Date(now.getFullYear(), now.getMonth(), now.getDate() + d);
        const dk = dateKey(dt);
        const hi = [26, 18, 13, 20, 19, 18, 15][d];
        const lo = [13, 13, 9, 9, 12, 13, 10][d];
        const dHoras = Array.from({ length: 24 }, (_, h) => {
          const frac = Math.sin(Math.max(0, (h - 5) / 15) * Math.PI);
          return {
            hora: `${dk}T${String(h).padStart(2, '0')}:00`,
            temperatura: Math.round(lo + (hi - lo) * Math.max(0, frac)),
            codigo: [0, 61, 61, 3, 61, 61, 61][d],
            es_dia: h >= 7 && h <= 18,
            lluvia: [10, 65, 75, 20, 55, 60, 70][d],
            viento: Math.round(8 + d * 2 + Math.sin(h / 4) * 5),
          };
        });
        return {
          fecha: dk,
          codigo: [0, 61, 61, 3, 61, 61, 61][d],
          maxima: hi,
          minima: lo,
          sensacion_max: hi - 1,
          sensacion_min: lo - 1,
          lluvia_prob: [15, 65, 75, 20, 55, 60, 70][d],
          lluvia_mm: [0, 4.2, 8.5, 0.2, 3.1, 5.4, 6.8][d],
          viento_max: [14, 19, 22, 12, 16, 18, 21][d],
          viento_dir: [45, 120, 180, 225, 90, 135, 200][d],
          uv: [5, 4, 3, 6, 4, 4, 3][d],
          amanecer: `${dk}T06:57`,
          atardecer: `${dk}T18:12`,
          duracion_dia: 40500,
          horas: dHoras,
        };
      });
      return {
        ciudad: 'Ciudad de México · demostración',
        temperatura: 16,
        sensacion: 15,
        humedad: 73,
        punto_rocio: 11,
        viento: 10,
        viento_dir: 52,
        rafagas: 18,
        codigo: 0,
        es_dia: false,
        maxima: 26,
        minima: 13,
        zona_horaria: 'Horario de la ciudad',
        actualizado: time,
        amanecer: `${key}T06:57`,
        atardecer: `${key}T18:12`,
        uv: 4,
        presion: 1016,
        duracion_dia: 40500,
        nubosidad: 28,
        visibilidad_km: 16,
        precipitacion: 0,
        calidad_aire: { aqi: 42, aqi_eu: 34, pm25: 9.4, pm10: 18.2, ozono: 62, no2: 14 },
        horas: Array.from({ length: 8 }, (_, i) => ({
          hora: `${key}T${String((now.getHours() + i * 3 + 1) % 24).padStart(2, '0')}:00`,
          temperatura: [16, 16, 14, 19, 26, 25, 20, 17][i],
          codigo: [0, 0, 2, 2, 0, 0, 2, 0][i],
          es_dia: [false, false, true, true, true, true, false, false][i],
          lluvia: [0, 5, 10, 5, 0, 10, 15, 5][i],
          viento: [10, 9, 8, 12, 15, 14, 11, 9][i],
        })),
        dias,
      };
    }

    function fmtHourShort(iso) {
      const hh = parseInt(String(iso || '').slice(11, 13), 10);
      if (!Number.isFinite(hh)) return '—';
      if (state.options.reloj_24h) return `${String(hh).padStart(2, '0')}:00`;
      const p = hh >= 12 ? 'p.m.' : 'a.m.';
      const h12 = hh % 12 || 12;
      return `${h12} ${p}`;
    }

    function sampleHours(list, maxPts, fullDay = false) {
      if (!Array.isArray(list) || !list.length) return [];
      if (list.length <= maxPts) return list;
      if (fullDay && list.length >= 22 && maxPts === 7) {
        return [3, 6, 9, 12, 15, 18, 21].filter((i) => i < list.length).map((i) => list[i]);
      }
      const step = Math.max(1, Math.floor(list.length / maxPts));
      const out = [];
      for (let i = 0; i < list.length && out.length < maxPts; i += step) out.push(list[i]);
      return out;
    }

    function compassDir(deg) {
      if (typeof deg !== 'number' || !Number.isFinite(deg)) return '';
      const dirs = ['N', 'NE', 'E', 'SE', 'S', 'SO', 'O', 'NO'];
      return dirs[Math.round(((deg % 360) + 360) % 360 / 45) % 8];
    }

    function aqiMeta(aqi) {
      if (typeof aqi !== 'number' || !Number.isFinite(aqi)) return null;
      const v = Math.round(aqi);
      const pct = Math.max(2, Math.min(98, (v / 250) * 100));
      if (v <= 50) return { v, label: 'Buena', color: '#34d399', tip: 'Aire limpio, ideal para salir.', pct };
      if (v <= 100) return { v, label: 'Moderada', color: '#facc15', tip: 'Aceptable para la mayoría.', pct };
      if (v <= 150) return { v, label: 'Sensible', color: '#fb923c', tip: 'Grupos sensibles: reducir esfuerzo.', pct };
      if (v <= 200) return { v, label: 'Mala', color: '#f87171', tip: 'Evita ejercicio intenso afuera.', pct };
      return { v, label: 'Muy mala', color: '#c084fc', tip: 'Permanece en interiores si puedes.', pct };
    }

    function uvMeta(uv) {
      if (typeof uv !== 'number' || !Number.isFinite(uv)) return null;
      const v = Math.round(uv * 10) / 10;
      const pct = Math.max(3, Math.min(97, (v / 11) * 100));
      if (v < 3) return { v, label: 'Bajo', color: '#34d399', tip: 'Sin protección especial.', pct };
      if (v < 6) return { v, label: 'Moderado', color: '#facc15', tip: 'Usa lentes o bloqueador al mediodía.', pct };
      if (v < 8) return { v, label: 'Alto', color: '#fb923c', tip: 'Protección solar recomendada.', pct };
      if (v < 11) return { v, label: 'Muy alto', color: '#f87171', tip: 'Busca sombra entre 11 h y 16 h.', pct };
      return { v, label: 'Extremo', color: '#c084fc', tip: 'Evita exposición directa al sol.', pct };
    }

    function moonPhase(isoDate) {
      const dt = isoDate ? new Date(String(isoDate).slice(0, 10) + 'T12:00:00Z') : new Date();
      if (Number.isNaN(dt.getTime())) return null;
      // Referencia luna nueva: 2000-01-06 18:14 UTC; mes sinódico 29.53058867 d
      const days = (dt.getTime() - Date.UTC(2000, 0, 6, 18, 14, 0)) / 86400000;
      const synodic = 29.53058867;
      const cycle = ((days % synodic) + synodic) % synodic;
      const frac = cycle / synodic;
      const illum = Math.round((1 - Math.cos(frac * 2 * Math.PI)) * 50);
      const daysToFull = Math.round(((0.5 - frac + 1) % 1) * synodic);
      const phases = [
        'Luna nueva', 'Creciente', 'Cuarto creciente', 'Gibosa creciente',
        'Luna llena', 'Gibosa menguante', 'Cuarto menguante', 'Menguante',
      ];
      const idx = Math.floor(((frac + 0.0625) % 1) * 8);
      return { name: phases[idx], frac, illum, daysToFull };
    }

    function moonPhaseSvg(frac) {
      const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
      svg.setAttribute('viewBox', '0 0 32 32');
      svg.setAttribute('class', 'wx-moon-svg');
      svg.setAttribute('aria-hidden', 'true');
      const r = 12, cx = 16, cy = 16;
      const waxing = frac < 0.5;
      const k = Math.cos(frac * 2 * Math.PI);
      const rx = Math.max(0.01, Math.abs(k) * r);
      const outerSweep = waxing ? 1 : 0;
      const innerSweep = waxing ? (k > 0 ? 0 : 1) : (k > 0 ? 1 : 0);
      const litPath = frac < 0.02 || frac > 0.98
        ? ''
        : `M ${cx} ${cy - r} A ${r} ${r} 0 0 ${outerSweep} ${cx} ${cy + r} A ${rx.toFixed(2)} ${r} 0 0 ${innerSweep} ${cx} ${cy - r} Z`;
      svg.innerHTML = `<circle cx="${cx}" cy="${cy}" r="${r}" fill="rgba(255,255,255,0.08)" stroke="rgba(255,255,255,0.22)" stroke-width="1"/>${litPath ? `<path d="${litPath}" fill="#eef3fb"/>` : ''}`;
      return svg;
    }

    function buildWeatherChart(horas, metric, compact = false, fullDay = false) {
      const pts = sampleHours(horas, compact ? 6 : 7, fullDay);
      const wrap = make('div', 'wx-chart-wrap');
      if (!pts.length) return wrap;

      const vals = pts.map((h) => {
        if (metric === 'rain') return typeof h.lluvia === 'number' ? h.lluvia : 0;
        if (metric === 'wind') return typeof h.viento === 'number' ? h.viento : (typeof state.weather?.viento === 'number' ? state.weather.viento : 0);
        return typeof h.temperatura === 'number' ? h.temperatura : 0;
      });
      const minV = Math.min(...vals);
      const maxV = Math.max(...vals);
      const span = Math.max(metric === 'rain' ? 25 : 4, maxV - minV);

      const W = 440, H = compact ? 74 : 94;
      const padX = 28, topY = compact ? 22 : 24, botY = compact ? 52 : 66;
      const coords = vals.map((v, i) => {
        const x = pts.length === 1 ? W / 2 : padX + (i / (pts.length - 1)) * (W - padX * 2);
        const norm = (v - minV) / span;
        const y = botY - norm * (botY - topY);
        return { x, y, v, h: pts[i] };
      });

      let lineD = `M ${coords[0].x.toFixed(1)} ${coords[0].y.toFixed(1)}`;
      for (let i = 0; i < coords.length - 1; i++) {
        const p0 = coords[i], p1 = coords[i + 1];
        const mx = ((p0.x + p1.x) / 2).toFixed(1);
        lineD += ` C ${mx} ${p0.y.toFixed(1)}, ${mx} ${p1.y.toFixed(1)}, ${p1.x.toFixed(1)} ${p1.y.toFixed(1)}`;
      }
      const areaD = `${lineD} L ${coords[coords.length - 1].x.toFixed(1)} ${botY + 10} L ${coords[0].x.toFixed(1)} ${botY + 10} Z`;

      const cid = state.nextUid('wxc');
      const strokeCol = metric === 'rain' ? '#60a5fa' : metric === 'wind' ? '#38bdf8' : '#f5b82e';
      const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
      svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
      svg.setAttribute('class', 'wx-chart-svg');
      let labels = '';
      for (let i = 0; i < coords.length; i++) {
        const p = coords[i];
        const txt = metric === 'rain' ? `${Math.round(p.v)}%` : metric === 'wind' ? `${Math.round(p.v)}` : `${Math.round(p.v)}°`;
        labels += `<text x="${p.x.toFixed(1)}" y="${(p.y - 8).toFixed(1)}" text-anchor="middle" class="wx-val${i === 0 ? ' is-first' : ''}">${txt}</text>`;
        labels += `<text x="${p.x.toFixed(1)}" y="${H - 3}" text-anchor="middle" class="wx-time">${fmtHourShort(p.h.hora)}</text>`;
      }
      svg.innerHTML = `<defs><linearGradient id="${cid}" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="${strokeCol}" stop-opacity="0.34"/><stop offset="100%" stop-color="${strokeCol}" stop-opacity="0.02"/></linearGradient></defs><path d="${areaD}" fill="url(#${cid})"/><path d="${lineD}" fill="none" stroke="${strokeCol}" stroke-width="2.4" stroke-linecap="round"/>${labels}`;
      wrap.append(svg);
      return wrap;
    }

    function buildWeatherDays(dias) {
      const strip = make('div', 'wx-days');
      strip.setAttribute('role', 'group');
      strip.setAttribute('aria-label', 'Pronóstico de 7 días');
      if (!Array.isArray(dias) || !dias.length) return strip;
      const fmt = new Intl.DateTimeFormat('es-MX', { weekday: 'short' });
      const fmtFull = new Intl.DateTimeFormat('es-MX', { weekday: 'long', day: 'numeric', month: 'short' });
      dias.slice(0, 7).forEach((d, idx) => {
        const active = idx === state.selectedWeatherDay;
        const cell = make('button', `wx-day${idx === 0 ? ' is-today' : ''}${active ? ' is-selected' : ''}`);
        cell.type = 'button';
        cell.dataset.dayIndex = String(idx);
        cell.setAttribute('aria-pressed', String(active));
        const dt = new Date(String(d.fecha || '') + 'T12:00:00');
        const label = Number.isNaN(dt.getTime()) ? '—' : fmt.format(dt).replace(/\.$/, '');
        cell.setAttribute('aria-label', `${idx === 0 ? 'Hoy, ' : ''}${Number.isNaN(dt.getTime()) ? '' : fmtFull.format(dt)}: máx ${numeric(d.maxima, '°')}, mín ${numeric(d.minima, '°')}`);
        const ic = icon(d.codigo, true);
        const hi = make('strong', '', numeric(d.maxima, '°'));
        const lo = make('span', 'wx-day-lo', numeric(d.minima, '°'));
        const temps = make('div', 'wx-day-temps');
        temps.append(hi, lo);
        cell.append(make('span', 'wx-day-name', label), ic, temps);
        if (typeof d.lluvia_prob === 'number' && d.lluvia_prob >= 30) {
          cell.append(make('span', 'wx-day-rain', `${Math.round(d.lluvia_prob)}%`));
        }
        cell.addEventListener('click', () => {
          if (state.selectedWeatherDay !== idx) {
            state.selectedWeatherDay = idx;
            renderWeather();
          }
        });
        strip.append(cell);
      });
      return strip;
    }

    function wxBentoCard(title, svgPath, opts = {}) {
      const el = make('article', `wx-bento-card${opts.span2 ? ' is-span2' : ''}`);
      const head = make('div', 'wx-b-head');
      const ic = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
      ic.setAttribute('viewBox', '0 0 24 24');
      ic.setAttribute('class', 'wx-b-ico');
      ic.setAttribute('aria-hidden', 'true');
      ic.innerHTML = svgPath;
      head.append(ic, make('span', 'wx-b-title', title));
      if (opts.badge) {
        const b = make('span', 'wx-b-badge', opts.badge.text);
        if (opts.badge.color) b.style.setProperty('--wx-badge-c', opts.badge.color);
        head.append(b);
      }
      el.append(head);
      return el;
    }

    function wxScaleBar(pct, kind) {
      const bar = make('div', `wx-scale wx-scale-${kind}`);
      const dot = make('i', 'wx-scale-dot');
      dot.style.left = `${Math.max(3, Math.min(97, pct))}%`;
      bar.append(dot);
      return bar;
    }

    function renderWeatherBento(w, day, isToday) {
      const grid = $('weather-bento');
      if (!grid) return;
      grid.replaceChildren();
      const cardsOut = [];

      const aqi = isToday && w.calidad_aire ? aqiMeta(w.calidad_aire.aqi ?? w.calidad_aire.aqi_eu) : null;
      if (aqi) {
        const c = wxBentoCard('Calidad del aire', '<path d="M4 10h10a3 3 0 1 0-3-3"/><path d="M4 14h13a2.5 2.5 0 1 1-2.5 2.5"/><path d="M4 18h6"/>', {
          span2: true,
          badge: { text: aqi.label, color: aqi.color },
        });
        const row = make('div', 'wx-b-aqi-top');
        row.append(make('strong', 'wx-b-val', String(aqi.v)), make('span', 'wx-b-sub', aqi.tip));
        c.append(row, wxScaleBar(aqi.pct, 'aqi'));
        const pills = make('div', 'wx-b-pills');
        const ca = w.calidad_aire;
        if (typeof ca.pm25 === 'number') pills.append(make('span', 'wx-b-pill', `PM2.5 · ${Math.round(ca.pm25 * 10) / 10} µg/m³`));
        if (typeof ca.pm10 === 'number') pills.append(make('span', 'wx-b-pill', `PM10 · ${Math.round(ca.pm10 * 10) / 10} µg/m³`));
        if (typeof ca.ozono === 'number') pills.append(make('span', 'wx-b-pill', `O₃ · ${Math.round(ca.ozono)} µg/m³`));
        if (pills.childNodes.length) c.append(pills);
        cardsOut.push(c);
      }

      if (isToday && typeof w.sensacion === 'number') {
        const diff = typeof w.temperatura === 'number' ? Math.round(w.sensacion - w.temperatura) : 0;
        const note = Math.abs(diff) <= 1 ? 'Similar a la temperatura real' : diff > 1 ? 'Más cálido por la humedad' : 'Más fresco por el viento';
        const c = wxBentoCard('Sensación', '<path d="M14 14.76V5a2 2 0 1 0-4 0v9.76a4 4 0 1 0 4 0Z"/>');
        c.append(make('strong', 'wx-b-val', numeric(w.sensacion, '°')), make('p', 'wx-b-note', note));
        cardsOut.push(c);
      } else if (!isToday && (typeof day?.sensacion_max === 'number' || typeof day?.sensacion_min === 'number')) {
        const c = wxBentoCard('Sensación del día', '<path d="M14 14.76V5a2 2 0 1 0-4 0v9.76a4 4 0 1 0 4 0Z"/>');
        c.append(
          make('strong', 'wx-b-val', `${numeric(day.sensacion_max, '°')}`),
          make('p', 'wx-b-note', `Mínima percibida ${numeric(day.sensacion_min, '°')}`)
        );
        cardsOut.push(c);
      }

      const uvVal = isToday ? w.uv : day?.uv;
      const uv = uvMeta(uvVal);
      if (uv) {
        const c = wxBentoCard('Índice UV', '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41"/>', {
          badge: { text: uv.label, color: uv.color },
        });
        c.append(make('strong', 'wx-b-val', String(Math.round(uv.v))), wxScaleBar(uv.pct, 'uv'), make('p', 'wx-b-note', uv.tip));
        cardsOut.push(c);
      }

      if (isToday && typeof w.humedad === 'number') {
        const hum = Math.round(w.humedad);
        const comfort = hum < 30 ? 'Ambiente seco' : hum <= 65 ? 'Humedad confortable' : 'Ambiente húmedo';
        const c = wxBentoCard('Humedad', '<path d="M12 3.5C12 3.5 6 10.2 6 14.5a6 6 0 0 0 12 0C18 10.2 12 3.5 12 3.5Z"/>');
        c.append(
          make('strong', 'wx-b-val', `${hum}%`),
          make('p', 'wx-b-note', typeof w.punto_rocio === 'number' ? `Punto de rocío ${Math.round(w.punto_rocio)}° · ${comfort}` : comfort)
        );
        cardsOut.push(c);
      } else if (!isToday && (typeof day?.lluvia_prob === 'number' || typeof day?.lluvia_mm === 'number')) {
        const prob = typeof day.lluvia_prob === 'number' ? Math.round(day.lluvia_prob) : null;
        const mm = typeof day.lluvia_mm === 'number' ? Math.round(day.lluvia_mm * 10) / 10 : null;
        const c = wxBentoCard('Precipitación', '<path d="M12 3.5C12 3.5 6 10.2 6 14.5a6 6 0 0 0 12 0C18 10.2 12 3.5 12 3.5Z"/>');
        c.append(
          make('strong', 'wx-b-val', prob !== null ? `${prob}%` : `${mm ?? 0} mm`),
          make('p', 'wx-b-note', mm !== null ? `Acumulado estimado: ${mm} mm` : 'Probabilidad máxima del día')
        );
        cardsOut.push(c);
      }

      const spd = isToday ? w.viento : day?.viento_max;
      const dirDeg = isToday ? w.viento_dir : day?.viento_dir;
      if (typeof spd === 'number') {
        const dir = compassDir(dirDeg);
        const c = wxBentoCard(isToday ? 'Viento' : 'Viento máx.', '<path d="M3 8h11a2.5 2.5 0 1 0-2.5-2.5"/><path d="M3 12h15a2.5 2.5 0 1 1-2.5 2.5"/><path d="M3 16h8"/>', dir ? { badge: { text: dir } } : {});
        const valRow = make('div', 'wx-b-valrow');
        valRow.append(make('strong', 'wx-b-val', `${Math.round(spd)}`), make('span', 'wx-b-unit', 'km/h'));
        if (typeof dirDeg === 'number') {
          const arr = make('span', 'wx-b-arrow', '↑');
          arr.style.transform = `rotate(${Math.round(dirDeg)}deg)`;
          arr.setAttribute('aria-hidden', 'true');
          valRow.append(arr);
        }
        const sub = isToday && typeof w.rafagas === 'number'
          ? `Ráfagas de hasta ${Math.round(w.rafagas)} km/h`
          : dir ? `Dirección predominante ${dir}` : 'Velocidad del viento';
        c.append(valRow, make('p', 'wx-b-note', sub));
        cardsOut.push(c);
      }

      if (isToday && (typeof w.visibilidad_km === 'number' || typeof w.nubosidad === 'number')) {
        const c = wxBentoCard('Visibilidad y nubes', '<path d="M2 12s3.8-6 10-6 10 6 10 6-3.8 6-10 6S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/>');
        const visTxt = typeof w.visibilidad_km === 'number'
          ? (w.visibilidad_km >= 10 ? `${Math.round(w.visibilidad_km)} km` : `${w.visibilidad_km} km`)
          : `${Math.round(w.nubosidad)}%`;
        const visDesc = typeof w.visibilidad_km === 'number'
          ? (w.visibilidad_km >= 10 ? 'Vista muy clara' : w.visibilidad_km >= 5 ? 'Visibilidad moderada' : 'Visibilidad reducida')
          : 'Cobertura de nubes';
        const note = typeof w.nubosidad === 'number' ? `Nubosidad ${Math.round(w.nubosidad)}% · ${visDesc}` : visDesc;
        c.append(make('strong', 'wx-b-val', visTxt), make('p', 'wx-b-note', note));
        cardsOut.push(c);
      }

      if (isToday && typeof w.presion === 'number') {
        const p = Math.round(w.presion);
        const stateP = p < 1008 ? 'Presión baja' : p > 1020 ? 'Presión alta' : 'Presión estable';
        const rainMm = typeof w.precipitacion === 'number' && w.precipitacion > 0 ? ` · Lluvia ${w.precipitacion} mm` : '';
        const c = wxBentoCard('Presión', '<circle cx="12" cy="12" r="9"/><path d="M12 12l4-3"/><circle cx="12" cy="12" r="1.2"/>');
        const valRow = make('div', 'wx-b-valrow');
        valRow.append(make('strong', 'wx-b-val', String(p)), make('span', 'wx-b-unit', 'hPa'));
        c.append(valRow, make('p', 'wx-b-note', `${stateP}${rainMm}`));
        cardsOut.push(c);
      }

      const moon = moonPhase(isToday ? w.actualizado : day?.fecha);
      if (moon) {
        const c = wxBentoCard('Fase lunar', '<path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5Z"/>', {
          badge: { text: `${moon.illum}% luz` },
        });
        const row = make('div', 'wx-b-moon-row');
        const info = make('div', 'wx-b-moon-info');
        const fullNote = moon.daysToFull === 0
          ? 'Hoy es luna llena'
          : `Próxima luna llena en ${moon.daysToFull} ${moon.daysToFull === 1 ? 'día' : 'días'}`;
        info.append(make('strong', 'wx-b-moon-name', moon.name), make('p', 'wx-b-note', fullNote));
        row.append(moonPhaseSvg(moon.frac), info);
        c.append(row);
        cardsOut.push(c);
      }

      const halfCards = cardsOut.filter((el) => !el.classList.contains('is-span2'));
      if (halfCards.length % 2 === 1) {
        halfCards[halfCards.length - 1].classList.add('is-span2');
      }

      grid.hidden = cardsOut.length === 0;
      if (cardsOut.length) grid.append(...cardsOut);
    }

    function renderCompactWeather() {
      const host = $('compact-weather');
      if (!host) return;
      host.replaceChildren();
      if (state.weather) {
        const w = state.weather;
        const cardEl = make('div', 'weather-card wx-compact-card');
        cardEl.dataset.condition = w.codigo >= 51 ? 'rain' : w.es_dia === false ? 'night' : w.codigo >= 3 ? 'cloud' : 'sun';
        const head = make('div', 'wx-compact-head');
        const left = make('div', 'wx-compact-left');
        const icWrap = make('span', 'weather-icon');
        icWrap.append(icon(w.codigo, typeof w.es_dia === 'boolean' ? w.es_dia : null));
        left.append(icWrap, make('strong', 'weather-temperature', numeric(w.temperatura, '°')));
        const right = make('div', 'wx-compact-right');
        right.append(
          make('h2', 'weather-city', w.ciudad || 'Tu ciudad'),
          make('p', 'weather-condition', condition(w.codigo)),
          make('p', 'weather-range', `Humedad ${numeric(w.humedad, '%')} · Viento ${numeric(w.viento, ' km/h')}`)
        );
        head.append(left, right);
        cardEl.append(head, buildWeatherChart(w.horas || [], 'temp', true));
        host.append(cardEl);
      } else {
        const empty = make('div', 'compact-empty');
        empty.append(
          make('strong', '', state.weatherLoading ? 'Buscando el clima…' : 'El cielo, cuando quieras'),
          make('p', '', state.weatherError || 'Pídeme el clima de una ciudad o elígela en el panel.')
        );
        const choose = make('button', 'text-button', 'Elegir ciudad');
        choose.addEventListener('click', () => openPanel('weather'));
        empty.append(choose);
        host.append(empty);
      }
      if (state.card === 'clima') {
        $('compact-footnote').textContent = demo
          ? 'Demostración · datos ficticios'
          : state.weatherLoading
            ? 'Actualizando el pronóstico…'
            : state.weatherError || (state.weather ? `Open-Meteo · ${String(state.weather.actualizado || '').replace('T', ' · ')}` : 'Sin consulta automática de ubicación');
      }
      resize();
    }

    function renderNotchWeather() {
      const host = $('notch-view-weather');
      if (!host) return;
      host.replaceChildren();
      if (!state.weather) {
        const empty = make('div', 'notch-inline-empty');
        empty.append(
          make('strong', '', state.weatherLoading ? 'Consultando clima…' : 'Clima no configurado'),
          make('span', '', state.weatherError || 'Elige tu ciudad para ver el pronóstico en el Notch.')
        );
        const btn = make('button', 'notch-chip', 'Elegir ciudad');
        btn.type = 'button';
        btn.addEventListener('click', () => {
          state.notchOpen = false;
          openPanel('weather');
        });
        empty.append(btn);
        host.append(empty);
        return;
      }
      const w = state.weather;
      const left = make('div', 'nwx-left');
      const ic = make('span', 'nwx-icon');
      ic.append(icon(w.codigo, typeof w.es_dia === 'boolean' ? w.es_dia : null));
      const info = make('div', 'nwx-info');
      const top = make('div', 'nwx-top');
      top.append(
        make('strong', 'nwx-temp', numeric(w.temperatura, '°')),
        make('span', 'nwx-city', shortCity(w.ciudad))
      );
      const cond = make('span', 'nwx-cond', condition(w.codigo));
      const meta = make('span', 'nwx-meta', `${numeric(w.minima, '°')} / ${numeric(w.maxima, '°')} · Hum. ${numeric(w.humedad, '%')} · ${numeric(w.viento, ' km/h')}`);
      info.append(top, cond, meta);
      left.append(ic, info);

      const right = make('div', 'nwx-right');
      const hours = Array.isArray(w.horas) ? w.horas.slice(0, 5) : [];
      const strip = make('div', 'nwx-hours');
      for (const h of hours) {
        const col = make('div', 'nwx-hour');
        const hh = h.hora ? String(h.hora).slice(11, 16) : '--';
        const hi = make('span', 'nwx-hour-ic');
        hi.append(icon(h.codigo, typeof h.es_dia === 'boolean' ? h.es_dia : true));
        col.append(make('span', 'nwx-hour-t', hh), hi, make('strong', 'nwx-hour-v', numeric(h.temperatura, '°')));
        strip.append(col);
      }
      right.append(strip, mkExpandInlineBtn('weather', 'Abrir pronóstico completo'));
      host.append(left, right);
    }

    function renderWeather() {
      const w = state.weather;
      $('weather-status').textContent = state.weatherLoading
        ? 'Consultando el cielo de tu ciudad…'
        : state.weatherError || (demo ? 'Datos de demostración · no es un pronóstico real.' : w ? `Actualizado ${String(w.actualizado || '').replace('T', ' · ')} · horario de la ciudad` : 'Escribe una ciudad para ver su clima.');
      $('weather-card').hidden = !w;
      $('weather-sun').hidden = !w;
      $('weather-attribution').hidden = !w;
      if ($('weather-bento')) $('weather-bento').hidden = !w;
      if (!w) {
        renderCompactWeather();
        return;
      }
      if (w.ciudad !== state.lastWeatherCity) {
        state.lastWeatherCity = w.ciudad || '';
        state.selectedWeatherDay = 0;
      }
      const dias = Array.isArray(w.dias) ? w.dias : [];
      if (state.selectedWeatherDay < 0 || state.selectedWeatherDay >= dias.length) state.selectedWeatherDay = 0;
      const isToday = state.selectedWeatherDay === 0;
      const day = dias[state.selectedWeatherDay] || null;

      $('weather-city').textContent = w.ciudad || 'Tu ciudad';
      if (isToday || !day) {
        $('weather-condition').textContent = condition(w.codigo);
        $('weather-temperature').textContent = numeric(w.temperatura, '°');
        const rainNow = Array.isArray(w.horas) && w.horas[0] && typeof w.horas[0].lluvia === 'number' ? w.horas[0].lluvia : null;
        $('weather-range').textContent = `Máx. ${numeric(w.maxima, '°')} · Mín. ${numeric(w.minima, '°')}${rainNow !== null ? ` · Lluvia ${Math.round(rainNow)}%` : ''}`;
        $('weather-wind').textContent = `Viento ${numeric(w.viento, ' km/h')}`;
        $('weather-humidity').textContent = `Humedad ${numeric(w.humedad, '%')}`;
        $('weather-icon').replaceChildren(icon(w.codigo, typeof w.es_dia === 'boolean' ? w.es_dia : null));
        $('weather-card').dataset.condition = w.codigo >= 51 ? 'rain' : w.es_dia === false ? 'night' : w.codigo >= 3 ? 'cloud' : 'sun';
      } else {
        const dt = new Date(String(day.fecha || '') + 'T12:00:00');
        const dayTitle = Number.isNaN(dt.getTime())
          ? day.fecha
          : new Intl.DateTimeFormat('es-MX', { weekday: 'long', day: 'numeric', month: 'short' }).format(dt);
        const capDay = dayTitle ? dayTitle.charAt(0).toUpperCase() + dayTitle.slice(1) : '';
        $('weather-condition').textContent = `${capDay} · ${condition(day.codigo)}`;
        $('weather-temperature').textContent = numeric(day.maxima, '°');
        const prob = typeof day.lluvia_prob === 'number' ? ` · Lluvia ${Math.round(day.lluvia_prob)}%` : '';
        $('weather-range').textContent = `Máx. ${numeric(day.maxima, '°')} · Mín. ${numeric(day.minima, '°')}${prob}`;
        const dir = compassDir(day.viento_dir);
        $('weather-wind').textContent = `Viento máx. ${numeric(day.viento_max, ' km/h')}${dir ? ` ${dir}` : ''}`;
        $('weather-humidity').textContent = typeof day.lluvia_mm === 'number' ? `Precip. ${Math.round(day.lluvia_mm * 10) / 10} mm` : `UV máx. ${numeric(day.uv)}`;
        $('weather-icon').replaceChildren(icon(day.codigo, true));
        $('weather-card').dataset.condition = (day.codigo ?? 0) >= 51 ? 'rain' : (day.codigo ?? 0) >= 3 ? 'cloud' : 'sun';
      }

      const hoursBox = $('weather-hours');
      hoursBox.replaceChildren();
      const tabs = make('div', 'wx-tabs');
      for (const [key, lbl] of [['temp', 'Temperatura'], ['rain', 'Precipitaciones'], ['wind', 'Viento']]) {
        const b = make('button', 'wx-tab', lbl);
        b.type = 'button';
        b.dataset.metric = key;
        b.setAttribute('aria-pressed', String(state.weatherMetric === key));
        b.addEventListener('click', () => {
          state.weatherMetric = key;
          renderWeather();
        });
        tabs.append(b);
      }
      if (!isToday) {
        const back = make('button', 'wx-back-today', 'Volver a hoy');
        back.type = 'button';
        back.addEventListener('click', () => {
          state.selectedWeatherDay = 0;
          renderWeather();
        });
        tabs.append(back);
      }
      const chartHours = isToday ? (w.horas || []) : (Array.isArray(day?.horas) && day.horas.length ? day.horas : (w.horas || []));
      hoursBox.append(tabs, buildWeatherChart(chartHours, state.weatherMetric, false, !isToday));
      if (dias.length) {
        hoursBox.append(buildWeatherDays(dias));
      }

      const amanecer = isToday ? w.amanecer : (day?.amanecer || w.amanecer);
      const atardecer = isToday ? w.atardecer : (day?.atardecer || w.atardecer);
      const duracion = isToday ? w.duracion_dia : (day?.duracion_dia ?? w.duracion_dia);
      const uvTop = isToday ? w.uv : (day?.uv ?? w.uv);
      $('weather-sunrise').textContent = amanecer ? String(amanecer).slice(11, 16) : '—';
      $('weather-sunset').textContent = atardecer ? String(atardecer).slice(11, 16) : '—';
      $('weather-uv').textContent = numeric(uvTop);
      $('weather-pressure').textContent = isToday ? numeric(w.presion, ' hPa') : '—';
      $('weather-daylight').textContent = typeof duracion === 'number' ? `${Math.floor(duracion / 3600)} h ${Math.floor(duracion % 3600 / 60)} min de luz` : '';
      const sunrise = Date.parse(amanecer), sunset = Date.parse(atardecer), now = Date.parse(w.actualizado);
      const sun = $('weather-sun').querySelector('.sun-symbol');
      if (Number.isFinite(sunrise) && Number.isFinite(sunset) && sunset > sunrise) {
        const progress = isToday && Number.isFinite(now) ? Math.max(0, Math.min(1, (now - sunrise) / (sunset - sunrise))) : 0.5;
        sun.textContent = (isToday && w.es_dia === false) ? '☾' : '☀';
        sun.style.left = `calc(${5 + progress * 90}% - 11px)`;
        sun.style.top = `${55 - Math.sin(progress * Math.PI) * 51}px`;
      } else {
        sun.textContent = '';
      }

      renderWeatherBento(w, day, isToday);
      $('weather-attribution').textContent = demo
        ? 'Ejemplo visual con datos ficticios.'
        : `Datos: Open-Meteo (Clima y Calidad del Aire) · ${w.zona_horaria || 'horario local de la ciudad'} · °C`;
      renderCompactWeather();
      if (state.options.vista === 'notch') renderNotch();
      resize();
    }

    function stopWeather() {
      transport.clearTimeout('weatherPoll');
    }

    async function readWeather() {
      if (demo || transport.isDisposed()) return;
      const token = transport.begin('weather');
      try {
        const result = await request('/clima');
        if (!token.isCurrent()) return;
        state.weather = result.datos || null;
        state.weatherLoading = !!result.cargando;
        state.weatherError = result.error || '';
        if (typeof result.ciudad_guardada === 'string' && result.ciudad_guardada.trim()) {
          state.savedCity = result.ciudad_guardada.trim();
          const inp = $('weather-city-input');
          if (inp && !inp.value.trim()) inp.value = state.savedCity;
        }
        renderWeather();
        if (!state.weather && !state.weatherLoading && !state.weatherError && state.savedCity && !state.autoCityTried) {
          state.autoCityTried = true;
          const req = await request('/clima', { ciudad: state.savedCity });
          if (!token.isCurrent()) return;
          state.weather = req.datos || null;
          state.weatherLoading = !!req.cargando;
          state.weatherError = req.error || '';
          renderWeather();
        }
      } catch (error) {
        if (!token.isCurrent()) return;
        state.weatherLoading = false;
        state.weatherError = error.message;
        renderWeather();
      }
      if (!token.isCurrent()) return;
      transport.clearTimeout('weatherPoll');
      if (state.weatherLoading && (state.tab === 'weather' || state.card === 'clima')) {
        transport.setTimeout('weatherPoll', readWeather, 1000);
      }
    }

    function bindWeatherForm() {
      transport.listen($('weather-form'), 'submit', (event) => {
        event.preventDefault();
        const city = $('weather-city-input').value.trim();
        if (city.length < 2) {
          notice('Escribe una ciudad de al menos dos letras.', true);
          return;
        }
        action('weather-request', async () => {
          if (transport.isDisposed()) return;
          if (demo) {
            state.weather = demoWeather();
            state.weather.ciudad = `${city} · demostración`;
            state.weatherLoading = false;
            state.weatherError = '';
            renderWeather();
            return;
          }
          const token = transport.begin('weather');
          transport.clearTimeout('weatherPoll');
          const result = await request('/clima', { ciudad: city });
          if (!token.isCurrent()) return;
          state.weather = result.datos || null;
          state.weatherLoading = !!result.cargando;
          state.weatherError = result.error || '';
          renderWeather();
          if (state.weatherLoading) {
            transport.setTimeout('weatherPoll', readWeather, 1000);
          }
        }, [$('weather-search-button')]);
      });
    }

    return Object.freeze({
      condition,
      icon,
      demoWeather,
      renderWeather,
      renderCompactWeather,
      renderNotchWeather,
      readWeather,
      bindWeatherForm,
      stopWeather,
    });
  }

  const parts = root.__TakiWidgetsParts || (root.__TakiWidgetsParts = {});
  parts.clima = Object.freeze({ condition, createWeatherModule });
})(typeof globalThis !== 'undefined' ? globalThis : window);
