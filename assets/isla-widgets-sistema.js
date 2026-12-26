/* Dominio de monitor de sistema (CPU, RAM, disco, GPU, batería) y polling seguro para TakiWidgets. */
((root) => {
  'use strict';

  function demoSystem() {
    const base = [18, 22, 25, 21, 28, 24, 20, 26, 31, 27, 23, 25, 22, 26, 24];
    return {
      cpu: { nombre: 'Intel Core i5-13450HX', porcentaje: 24.0, nucleos_logicos: 10, nucleos_fisicos: 6, frecuencia_mhz: 3100, temperatura_c: 58.0, historial: base },
      ram: { porcentaje: 54.0, usado_gb: 8.6, total_gb: 16.0, disponible_gb: 7.4, tipo: 'DDR5', velocidad_mts: 4800, modulos: 1, ranuras: 2 },
      disco: { porcentaje: 62.0, usado_gb: 310.0, total_gb: 500.0, libre_gb: 190.0, ruta: '/', temperatura_c: 42.0, modelo: 'Disco de demostración', tipo: 'SSD NVMe' },
      gpu: { disponible: true, dedicada: true, nombre: 'NVIDIA GeForce RTX 4060', porcentaje: 19.0, temperatura_c: 49.0, vram_usada_gb: 1.6, vram_total_gb: 8.0, controlador: '572.83', consumo_w: 21.4, otras: ['Intel UHD Graphics'] },
      bateria: { presente: true, porcentaje: 82.0, cargando: true, minutos_restantes: null, modo: 'portatil', aviso_bajo_pct: 15 },
      equipo: { sistema: 'Linux', modelo: 'Equipo de demostración', tiempo_encendido_s: 9420, tiempo_encendido: '2h 37m', actualizado: '12:00:00' },
    };
  }

  function sysTone(pct, warn = 75, hot = 90) {
    if (typeof pct !== 'number' || !Number.isFinite(pct)) return 'ok';
    if (pct >= hot) return 'hot';
    if (pct >= warn) return 'warn';
    return 'ok';
  }

  function tempTone(c) {
    if (typeof c !== 'number' || !Number.isFinite(c)) return 'muted';
    if (c >= 82) return 'hot';
    if (c >= 65) return 'warn';
    return 'ok';
  }

  function formatMinutes(mins) {
    if (typeof mins !== 'number' || !Number.isFinite(mins) || mins <= 0) return '';
    const h = Math.floor(mins / 60), m = mins % 60;
    return h > 0 ? `${h}h ${String(m).padStart(2, '0')}m` : `${m} min`;
  }

  const joinInfo = (...parts) => parts.filter(Boolean).join(' · ');

  function ramInfo(ram) {
    const slots = ram.modulos ? `${ram.modulos} ${ram.modulos === 1 ? 'módulo' : 'módulos'}${ram.ranuras ? ` de ${ram.ranuras} ranuras` : ''}` : '';
    return joinInfo(ram.tipo, ram.velocidad_mts ? `${ram.velocidad_mts} MT/s` : '', slots);
  }

  function gpuInfo(gpu) {
    const vram = gpu.vram_total_gb
      ? (typeof gpu.vram_usada_gb === 'number' ? `VRAM ${gpu.vram_usada_gb}/${gpu.vram_total_gb} GB` : `VRAM ${gpu.vram_total_gb} GB`)
      : '';
    return joinInfo(
      vram,
      typeof gpu.consumo_w === 'number' ? `${Math.round(gpu.consumo_w)} W` : '',
      gpu.controlador ? `Controlador ${gpu.controlador}` : '',
      gpu.disponible ? '' : 'Sin sensor de carga'
    );
  }

  function createSystemModule({ state, transport, api, ui, callbacks }) {
    const { demo, island, request } = api;
    const { $, make, numeric } = ui;
    const { renderNotchBar, mkExpandInlineBtn } = callbacks;

    let activeReads = 0;

    function buildCpuSparkline(history) {
      const vals = Array.isArray(history) && history.length >= 2
        ? history.map((v) => Math.max(0, Math.min(100, Number(v) || 0)))
        : [Number(history?.[0]) || 0, Number(history?.[0]) || 0];
      const W = 480, H = 50, padX = 4, topY = 6, botY = 46;
      const step = (W - padX * 2) / Math.max(1, vals.length - 1);
      const pts = vals.map((v, i) => ({
        x: padX + i * step,
        y: botY - (v / 100) * (botY - topY),
      }));
      let line = `M ${pts[0].x.toFixed(1)} ${pts[0].y.toFixed(1)}`;
      for (let i = 0; i < pts.length - 1; i++) {
        const p0 = pts[i], p1 = pts[i + 1];
        const cx = ((p0.x + p1.x) / 2).toFixed(1);
        line += ` C ${cx} ${p0.y.toFixed(1)}, ${cx} ${p1.y.toFixed(1)}, ${p1.x.toFixed(1)} ${p1.y.toFixed(1)}`;
      }
      const area = `${line} L ${pts[pts.length - 1].x.toFixed(1)} ${H} L ${pts[0].x.toFixed(1)} ${H} Z`;
      const last = pts[pts.length - 1];
      const uid = state.nextUid('sc');
      const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
      svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
      svg.setAttribute('preserveAspectRatio', 'none');
      svg.setAttribute('class', 'sys-spark-svg');
      svg.setAttribute('aria-hidden', 'true');
      svg.innerHTML = `<defs><linearGradient id="${uid}" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="var(--it-accent)" stop-opacity="0.34"/><stop offset="100%" stop-color="var(--it-accent)" stop-opacity="0.01"/></linearGradient></defs>`
        + `<line x1="0" y1="${((topY + botY) / 2).toFixed(1)}" x2="${W}" y2="${((topY + botY) / 2).toFixed(1)}" class="sys-spark-grid"/>`
        + `<path d="${area}" fill="url(#${uid})"/>`
        + `<path d="${line}" fill="none" class="sys-spark-line" vector-effect="non-scaling-stroke"/>`
        + `<circle cx="${last.x.toFixed(1)}" cy="${last.y.toFixed(1)}" r="3.4" class="sys-spark-dot"/>`;
      return svg;
    }

    function sysIcon(svgBody) {
      const wrap = make('span', 'sys-icon');
      wrap.setAttribute('aria-hidden', 'true');
      wrap.innerHTML = `<svg viewBox="0 0 24 24">${svgBody}</svg>`;
      return wrap;
    }

    function renderNotchBattery() {
      const el = $('notch-battery');
      if (!el) return;
      const bat = state.sysData?.bateria;
      if (!bat) {
        el.hidden = true;
        return;
      }
      el.hidden = false;
      if (bat.presente && typeof bat.porcentaje === 'number') {
        const pct = Math.round(bat.porcentaje);
        el.className = 'notch-battery' + (bat.cargando ? ' is-charging' : pct <= 15 ? ' is-low' : '');
        el.innerHTML = `<span>${pct}%</span><i aria-hidden="true"><b style="width:${Math.max(8, Math.min(100, pct))}%"></b></i>`;
      } else {
        el.className = 'notch-battery is-ac';
        el.textContent = typeof state.sysData?.cpu?.porcentaje === 'number' ? `CPU ${Math.round(state.sysData.cpu.porcentaje)}%` : 'Equipo';
      }
    }

    function renderSystem() {
      const host = $('system-panel');
      if (!host) return;
      host.replaceChildren();
      const d = state.sysData;
      if (!d) {
        const empty = make('div', 'sys-empty');
        empty.append(make('p', 'muted', state.sysError || 'Leyendo sensores del equipo…'));
        host.append(empty);
        return;
      }

      const cpu = d.cpu || {};
      const ram = d.ram || {};
      const disco = d.disco || {};
      const gpu = d.gpu || {};
      const bat = d.bateria || {};
      const eq = d.equipo || {};

      const hero = make('article', 'sys-hero');
      const heroHead = make('div', 'sys-hero-head');
      const heroLeft = make('div', 'sys-hero-title');
      const cpuTitleRow = make('div', 'sys-card-label');
      cpuTitleRow.append(
        sysIcon('<rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4"/>'),
        make('span', '', cpu.nombre || 'Procesador · CPU')
      );
      const freqTxt = typeof cpu.frecuencia_mhz === 'number' ? `${(cpu.frecuencia_mhz / 1000).toFixed(2)} GHz` : '';
      const coresTxt = cpu.nucleos_fisicos ? `${cpu.nucleos_fisicos} núcleos` : '';
      const threadsTxt = cpu.nucleos_logicos ? `${cpu.nucleos_logicos} hilos` : '';
      heroLeft.append(cpuTitleRow, make('p', 'sys-sub', joinInfo(cpu.nombre ? 'Procesador' : '', coresTxt, threadsTxt, freqTxt) || 'Uso en tiempo real'));

      const heroRight = make('div', 'sys-hero-stats');
      const hasTemp = typeof cpu.temperatura_c === 'number' && Number.isFinite(cpu.temperatura_c);
      const tempPill = make('span', `sys-temp-pill is-${tempTone(cpu.temperatura_c)}`);
      tempPill.innerHTML = `<i aria-hidden="true"></i>${hasTemp ? `${cpu.temperatura_aproximada ? '≈' : ''}${Math.round(cpu.temperatura_c)}°C` : 'Temp N/D'}`;
      tempPill.title = !hasTemp
        ? 'El sistema no comparte la temperatura del procesador sin permisos de administrador'
        : cpu.temperatura_aproximada ? 'Temperatura aproximada: zona térmica del equipo' : 'Temperatura del procesador';
      const cpuVal = make('strong', `sys-hero-pct is-${sysTone(cpu.porcentaje, 70, 88)}`, numeric(cpu.porcentaje, '%'));
      heroRight.append(tempPill, cpuVal);
      heroHead.append(heroLeft, heroRight);

      const sparkWrap = make('div', 'sys-spark-wrap');
      sparkWrap.append(buildCpuSparkline(cpu.historial));
      hero.append(heroHead, sparkWrap);

      const grid = make('div', 'sys-grid');
      const mkBar = (pct, tone) => {
        const track = make('div', 'sys-bar');
        const fill = make('span', `sys-bar-fill is-${tone}`);
        fill.style.width = `${Math.max(2, Math.min(100, Number(pct) || 0))}%`;
        track.append(fill);
        return track;
      };

      const addInfo = (card, text, title = text) => {
        if (!text) return;
        const line = make('p', 'sys-detail is-info', text);
        line.title = title;
        card.append(line);
      };

      const ramCard = make('article', 'sys-card');
      const ramTop = make('div', 'sys-card-top');
      const ramLabel = make('div', 'sys-card-label');
      ramLabel.append(sysIcon('<rect x="3" y="7" width="18" height="10" rx="2"/><path d="M7 17v3M12 17v3M17 17v3M7 11h2M11 11h2M15 11h2"/>'), make('span', '', 'Memoria RAM'));
      ramTop.append(ramLabel, make('strong', `sys-metric is-${sysTone(ram.porcentaje, 78, 90)}`, numeric(ram.porcentaje, '%')));
      const ramDetail = make('p', 'sys-detail', `${ram.usado_gb ?? '—'} / ${ram.total_gb ?? '—'} GB · ${ram.disponible_gb ?? '—'} GB libres`);
      ramCard.append(ramTop, mkBar(ram.porcentaje, sysTone(ram.porcentaje, 78, 90)), ramDetail);
      addInfo(ramCard, ramInfo(ram), joinInfo(ram.fabricante, ramInfo(ram)));

      const diskCard = make('article', 'sys-card');
      const diskTop = make('div', 'sys-card-top');
      const diskLabel = make('div', 'sys-card-label');
      diskLabel.append(sysIcon('<ellipse cx="12" cy="6" rx="8" ry="3"/><path d="M4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6"/><path d="M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>'), make('span', '', `Disco (${disco.ruta || '/'})`));
      const diskRight = make('div', 'sys-right-inline');
      if (typeof disco.temperatura_c === 'number' && Number.isFinite(disco.temperatura_c)) {
        diskRight.append(make('span', 'sys-mini-tag', `${Math.round(disco.temperatura_c)}°C`));
      }
      diskRight.append(make('strong', `sys-metric is-${sysTone(disco.porcentaje, 82, 93)}`, numeric(disco.porcentaje, '%')));
      diskTop.append(diskLabel, diskRight);
      const diskDetail = make('p', 'sys-detail', `${disco.libre_gb ?? '—'} GB libres de ${disco.total_gb ?? '—'} GB`);
      diskCard.append(diskTop, mkBar(disco.porcentaje, sysTone(disco.porcentaje, 82, 93)), diskDetail);
      addInfo(diskCard, joinInfo(disco.tipo, disco.modelo));

      const gpuCard = make('article', 'sys-card');
      const gpuTop = make('div', 'sys-card-top');
      const gpuLabel = make('div', 'sys-card-label');
      gpuLabel.append(sysIcon('<rect x="3" y="6" width="18" height="12" rx="2.5"/><circle cx="9.5" cy="12" r="2.5"/><path d="M15 9.5h3M15 12h3M15 14.5h2"/>'), make('span', '', 'Gráficos · GPU'));
      const gpuRight = make('div', 'sys-right-inline');
      if (typeof gpu.temperatura_c === 'number' && Number.isFinite(gpu.temperatura_c)) {
        gpuRight.append(make('span', `sys-mini-tag is-${tempTone(gpu.temperatura_c)}`, `${Math.round(gpu.temperatura_c)}°C`));
      }
      if (gpu.disponible && typeof gpu.porcentaje === 'number') {
        gpuRight.append(make('strong', `sys-metric is-${sysTone(gpu.porcentaje, 80, 92)}`, numeric(gpu.porcentaje, '%')));
      } else {
        gpuRight.append(make('span', 'sys-chip', gpu.dedicada ? 'Dedicada' : 'Integrada'));
      }
      gpuTop.append(gpuLabel, gpuRight);
      const gpuBar = gpu.disponible && typeof gpu.porcentaje === 'number'
        ? mkBar(gpu.porcentaje, sysTone(gpu.porcentaje, 80, 92))
        : mkBar(100, 'subtle');
      const gpuDetail = make('p', 'sys-detail', gpu.nombre || 'GPU del sistema');
      gpuDetail.title = joinInfo(gpu.nombre, ...(gpu.otras || []));
      gpuCard.append(gpuTop, gpuBar, gpuDetail);
      addInfo(gpuCard, gpuInfo(gpu));
      if (gpu.otras?.length) addInfo(gpuCard, `También: ${gpu.otras.join(', ')}`);

      const batCard = make('article', 'sys-card');
      const batTop = make('div', 'sys-card-top');
      const batLabel = make('div', 'sys-card-label');
      if (bat.presente) {
        batLabel.append(sysIcon('<rect x="2.5" y="7" width="16.5" height="10" rx="2"/><path d="M21 10v4"/>'), make('span', '', 'Batería'));
        const low = !bat.cargando && typeof bat.porcentaje === 'number' && bat.porcentaje <= 15;
        const warn = !bat.cargando && typeof bat.porcentaje === 'number' && bat.porcentaje <= 28;
        const tone = bat.cargando ? 'ok' : low ? 'hot' : warn ? 'warn' : 'ok';
        const batRight = make('div', 'sys-right-inline');
        batRight.append(make('span', 'sys-mini-tag', `Aviso ≤${bat.aviso_bajo_pct || 15}%`));
        batRight.append(make('strong', `sys-metric is-${tone}`, numeric(bat.porcentaje, '%')));
        batTop.append(batLabel, batRight);
        const rem = formatMinutes(bat.minutos_restantes);
        const stateTxt = bat.cargando ? 'Conectado · cargando' : (rem ? `En batería · ~${rem}` : 'En batería');
        batCard.append(batTop, mkBar(bat.porcentaje, tone), make('p', 'sys-detail', stateTxt));
      } else {
        batLabel.append(sysIcon('<path d="M12 2v6M8 4v4M16 4v4M6 8h12v3a6 6 0 0 1-12 0V8ZM12 17v5"/>'), make('span', '', 'Energía'));
        batTop.append(batLabel, make('span', 'sys-chip is-ok', 'Corriente AC'));
        batCard.append(batTop, mkBar(100, 'ok'), make('p', 'sys-detail', 'PC de escritorio · sin avisos de batería'));
      }

      grid.append(ramCard, diskCard, gpuCard, batCard);

      const foot = make('div', 'sys-footer');
      const footLeft = make('span', 'sys-foot-meta');
      const liveDot = make('i', 'sys-live-dot');
      liveDot.setAttribute('aria-hidden', 'true');
      const footText = make('span', 'sys-foot-text', joinInfo(eq.modelo, eq.sistema || 'Sistema', `Encendido ${eq.tiempo_encendido || '—'}`));
      footText.title = footText.textContent;
      footLeft.append(liveDot, footText);
      const footRight = make('div', 'sys-foot-right');
      footRight.append(make('span', 'sys-foot-time', demo ? 'Demo' : (eq.actualizado || '')));
      const refBtn = make('button', 'text-button sys-refresh', 'Actualizar');
      refBtn.type = 'button';
      refBtn.addEventListener('click', () => readSystem(true));
      footRight.append(refBtn);
      foot.append(footLeft, footRight);

      host.append(hero, grid, foot);
    }

    function renderNotchSystem() {
      const host = $('notch-view-system');
      if (!host) return;
      host.replaceChildren();
      const d = state.sysData || (demo ? demoSystem() : null);
      if (!d) {
        const empty = make('div', 'notch-inline-empty');
        empty.append(
          make('strong', '', state.sysError ? 'Sensores no disponibles' : 'Leyendo sensores del equipo…'),
          make('span', '', state.sysError || 'CPU, temperatura, RAM, GPU y disco en vivo')
        );
        host.append(empty);
        return;
      }
      const cpu = d.cpu || {}, ram = d.ram || {}, disk = d.disco || {}, gpu = d.gpu || {}, bat = d.bateria || {};
      const mkTile = (label, valText, pct, tone, detail, badgeText = '', badgeTone = 'ok') => {
        const cardEl = make('div', 'nsys-tile');
        const top = make('div', 'nsys-top');
        top.append(make('span', 'nsys-lbl', label));
        if (badgeText) top.append(make('span', `nsys-badge is-${badgeTone}`, badgeText));
        const val = make('strong', `nsys-val is-${tone}`, valText);
        const track = make('div', 'nsys-bar');
        const fill = make('i', `is-${tone}`);
        fill.style.width = `${Math.max(4, Math.min(100, Math.round(Number(pct) || 0)))}%`;
        track.append(fill);
        const sub = make('span', 'nsys-sub', detail);
        sub.title = detail;
        cardEl.append(top, val, track, sub);
        return cardEl;
      };

      const cpuTemp = typeof cpu.temperatura_c === 'number' ? `${cpu.temperatura_aproximada ? '≈' : ''}${Math.round(cpu.temperatura_c)}°C` : '';
      const cpuSub = cpu.nombre || joinInfo(cpu.nucleos_fisicos ? `${cpu.nucleos_fisicos}C` : '', cpu.frecuencia_mhz ? `${(cpu.frecuencia_mhz / 1000).toFixed(1)} GHz` : '') || 'Procesador';
      const tileCpu = mkTile('CPU', numeric(cpu.porcentaje, '%'), cpu.porcentaje, sysTone(cpu.porcentaje, 75, 90), cpuSub, cpuTemp, tempTone(cpu.temperatura_c));

      const ramSub = ram.total_gb ? `${ram.usado_gb}/${ram.total_gb} GB` : 'Memoria';
      const tileRam = mkTile('RAM', numeric(ram.porcentaje, '%'), ram.porcentaje, sysTone(ram.porcentaje, 78, 90), ramSub);

      let tile3;
      if (gpu.disponible) {
        const gTemp = typeof gpu.temperatura_c === 'number' ? `${Math.round(gpu.temperatura_c)}°C` : '';
        const gVal = typeof gpu.porcentaje === 'number' ? numeric(gpu.porcentaje, '%') : (gTemp || 'Activa');
        const gSub = (gpu.nombre || 'GPU').replace(/^NVIDIA GeForce /, '');
        tile3 = mkTile('GPU', gVal, gpu.porcentaje ?? 35, sysTone(gpu.porcentaje, 80, 92), gSub, gTemp, tempTone(gpu.temperatura_c));
      } else if (bat.presente) {
        const low = !bat.cargando && typeof bat.porcentaje === 'number' && bat.porcentaje <= 15;
        tile3 = mkTile('Batería', numeric(bat.porcentaje, '%'), bat.porcentaje, bat.cargando ? 'ok' : low ? 'hot' : 'ok', bat.cargando ? 'Cargando' : 'En batería');
      } else {
        tile3 = mkTile('Energía', 'AC', 100, 'ok', 'Escritorio');
      }

      const dTemp = typeof disk.temperatura_c === 'number' ? `${Math.round(disk.temperatura_c)}°C` : '';
      const dSub = disk.total_gb ? `${Math.round(disk.usado_gb)}/${Math.round(disk.total_gb)} GB` : 'Disco';
      const tileDisk = mkTile('Disco', numeric(disk.porcentaje, '%'), disk.porcentaje, sysTone(disk.porcentaje, 82, 92), dSub, dTemp, tempTone(disk.temperatura_c));

      const grid = make('div', 'nsys-grid');
      grid.append(tileCpu, tileRam, tile3, tileDisk);
      host.append(grid, mkExpandInlineBtn('system', 'Abrir monitor completo'));
    }

    function shouldPollSystem() {
      if (transport.isDisposed() || document.hidden) return false;
      if (island.classList.contains('expanded') && state.tab === 'system') return true;
      if (state.options.vista === 'notch' && state.notchOpen && state.notchTab === 'system') return true;
      return false;
    }

    async function readSystem(manual = false) {
      if (transport.isDisposed()) return;
      if (demo) {
        state.sysData = demoSystem();
        renderSystem();
        if (state.options.vista === 'notch') {
          renderNotchBattery();
          renderNotchBar();
          if (state.notchOpen && state.notchTab === 'system') renderNotchSystem();
        }
        return;
      }
      if (activeReads > 0 && !manual) return;
      activeReads += 1;
      const token = transport.begin('system');
      try {
        const res = await request('/sistema');
        if (!token.isCurrent()) return;
        if (res && res.cpu) {
          state.sysData = res;
          state.sysError = '';
          renderSystem();
          if (state.options.vista === 'notch') {
            renderNotchBattery();
            renderNotchBar();
            if (state.notchOpen && state.notchTab === 'system') renderNotchSystem();
          }
        }
      } catch (err) {
        if (!token.isCurrent()) return;
        state.sysError = err?.message || 'No se pudieron leer los sensores.';
        if (!state.sysData) {
          renderSystem();
          if (state.options.vista === 'notch' && state.notchOpen && state.notchTab === 'system') renderNotchSystem();
        }
      } finally {
        activeReads = Math.max(0, activeReads - 1);
      }
    }

    function stopSystem() {
      transport.clearInterval('system');
      transport.invalidate('system');
    }

    function syncSystem() {
      if (!shouldPollSystem()) {
        stopSystem();
        return;
      }
      if (demo) {
        state.sysData = demoSystem();
        renderSystem();
        return;
      }
      readSystem();
      if (!transport.hasInterval('system')) {
        transport.setInterval('system', () => {
          if (shouldPollSystem()) readSystem();
          else stopSystem();
        }, 1800);
      }
    }

    return Object.freeze({
      demoSystem,
      renderSystem,
      renderNotchSystem,
      renderNotchBattery,
      shouldPollSystem,
      readSystem,
      stopSystem,
      syncSystem,
    });
  }

  const parts = root.__TakiWidgetsParts || (root.__TakiWidgetsParts = {});
  parts.sistema = Object.freeze({
    demoSystem,
    sysTone,
    tempTone,
    formatMinutes,
    ramInfo,
    gpuInfo,
    createSystemModule,
  });
})(typeof globalThis !== 'undefined' ? globalThis : window);
