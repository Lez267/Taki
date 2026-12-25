/* Dominio de música, controles multimedia y espectro de audio reactivo para TakiWidgets. */
((root) => {
  'use strict';

  const musicKey = (m) => (m ? `${m.titulo || ''}|${m.artista || ''}|${m.estado || ''}|${m.reproductor || ''}|${m.portada_rev || ''}` : '');

  function cleanTrackText(raw, isArtist = false) {
    let s = String(raw || '').trim();
    s = s.replace(/\s*[\(\[]\s*(?:official\s+)?(?:music\s+)?(?:video|audio|visualizer|lyric(?:s)?(?:\s+video)?|hd|4k)\s*[\)\]]/gi, '');
    if (isArtist) s = s.replace(/\s*-\s*topic\b/gi, '').replace(/^Yo([A-Z])/, '$1').replace(/VEVO\b/g, '');
    return s.replace(/\s+/g, ' ').trim();
  }

  function sourceName(rep) {
    const r = String(rep || '').toLowerCase();
    if (r.includes('spotify')) return 'Spotify';
    if (r.includes('firefox') || r.includes('chrom') || r.includes('brave') || r.includes('edge')) return 'YouTube';
    if (r.includes('vlc')) return 'VLC';
    return rep ? rep.split('.')[0] : '';
  }

  function buildVinylSvg() {
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('viewBox', '0 0 64 64');
    svg.setAttribute('class', 'cm-vinyl-svg');
    svg.innerHTML = '<defs><linearGradient id="cmv-sheen" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="#ffffff" stop-opacity="0.24"/><stop offset="48%" stop-color="#ffffff" stop-opacity="0.02"/><stop offset="100%" stop-color="#ffffff" stop-opacity="0.16"/></linearGradient></defs><circle cx="32" cy="32" r="29" class="cmv-disc"/><circle cx="32" cy="32" r="24" class="cmv-groove"/><circle cx="32" cy="32" r="19" class="cmv-groove"/><circle cx="32" cy="32" r="14" class="cmv-groove"/><circle cx="32" cy="32" r="29" fill="url(#cmv-sheen)"/><circle cx="32" cy="32" r="10.5" class="cmv-label"/><circle cx="32" cy="32" r="3" class="cmv-hole"/>';
    return svg;
  }

  function createMusicModule({ state, transport, api, ui, callbacks }) {
    const { demo, island, request, resize } = api;
    const { $, make } = ui;
    const { renderHeader, renderNotch, renderPanoramaLyric, getLyrics } = callbacks;

    let musicBusy = false;
    let specInFlight = false;
    let specLive = false;
    const specTarget = new Array(12).fill(0);
    const specCurr = new Array(12).fill(0);
    let specBeat = 0;
    let specBeatCurr = 0;
    let specLastMs = 0;

    const starAudio = (root.TakiAudio = { playing: false, live: false, bass: 0, mid: 0, high: 0, beat: 0 });

    function syncStarAudioPlaying() {
      const p = Boolean(!transport.isDisposed() && state.options.mostrar_musica && state.music?.estado === 'Playing');
      starAudio.playing = p;
      if (!p) {
        starAudio.live = false;
        starAudio.bass = 0;
        starAudio.mid = 0;
        starAudio.high = 0;
        starAudio.beat = 0;
      }
    }

    function stopSpectrum() {
      transport.clearInterval('spectrum');
      transport.cancelFrame('spectrum');
      transport.invalidate('spectrum');
      specInFlight = false;
      specLive = false;
      specLastMs = 0;
      syncStarAudioPlaying();
      starAudio.live = false;
      const host = $('compact-music');
      if (host) {
        host.classList.remove('is-live-spectrum');
        host.querySelectorAll('.compact-music-bars i').forEach((b) => {
          b.style.transform = '';
          b.style.opacity = '';
        });
      }
      const nHost = $('notch-media');
      if (nHost) {
        nHost.classList.remove('is-live-spectrum');
        nHost.querySelectorAll('.notch-spec-bars i').forEach((b) => {
          b.style.transform = '';
          b.style.opacity = '';
        });
      }
    }

    function shouldRunSpectrum() {
      syncStarAudioPlaying();
      if (demo || transport.isDisposed() || state.reducedMotion || document.hidden || !state.options.mostrar_musica || state.music?.estado !== 'Playing') {
        return false;
      }
      return state.options.vista === 'panorama' || state.options.vista === 'notch';
    }

    function tickSpectrumFrame(now) {
      if (!shouldRunSpectrum()) {
        stopSpectrum();
        return;
      }
      const dt = specLastMs ? Math.min(0.05, Math.max(0.002, (now - specLastMs) / 1000)) : 1 / 144;
      specLastMs = now;
      const kUp = 1 - Math.exp(-34 * dt);
      const kDown = 1 - Math.exp(-16 * dt);
      const isNotch = state.options.vista === 'notch' && state.notchOpen;
      const host = isNotch ? $('notch-media') : $('compact-music');
      const bars = host ? host.querySelectorAll(isNotch ? '.notch-spec-bars i' : '.compact-music-bars i') : null;
      const aura = host ? host.querySelector('.cm-aura') : null;
      const art = host ? host.querySelector(isNotch ? '.notch-cover' : '.compact-music-symbol') : null;
      if (specLive && bars && bars.length === 12 && !island.classList.contains('expanded')) {
        host.classList.add('is-live-spectrum');
        for (let i = 0; i < 12; i++) {
          const t = specTarget[i] || 0;
          const k = t > specCurr[i] ? kUp : kDown;
          specCurr[i] += (t - specCurr[i]) * k;
          const sy = Math.max(0.18, Math.min(1, 0.18 + specCurr[i] * 0.82));
          bars[i].style.transform = `scaleY(${sy.toFixed(3)})`;
          bars[i].style.opacity = (0.45 + specCurr[i] * 0.55).toFixed(2);
        }
        specBeatCurr += (specBeat - specBeatCurr) * (specBeat > specBeatCurr ? kUp : kDown);
        if (art) art.style.transform = `scale(${(1 + specBeatCurr * 0.065).toFixed(3)})`;
        if (aura) {
          aura.style.transform = `scale(${(0.92 + specBeatCurr * 0.32).toFixed(3)})`;
          aura.style.opacity = (0.30 + specBeatCurr * 0.50).toFixed(2);
        }
      }
      transport.requestFrame('spectrum', tickSpectrumFrame);
    }

    function syncSpectrum() {
      if (!shouldRunSpectrum()) {
        stopSpectrum();
        return;
      }
      if (!transport.hasInterval('spectrum')) {
        const poll = async () => {
          if (specInFlight || !shouldRunSpectrum()) return;
          specInFlight = true;
          const token = transport.begin('spectrum');
          try {
            const data = await request('/musica/espectro');
            if (!token.isCurrent() || !shouldRunSpectrum()) return;
            if (data && data.activo && Array.isArray(data.bandas) && data.bandas.length === 12) {
              specLive = true;
              let bSum = 0, mSum = 0, hSum = 0;
              for (let i = 0; i < 12; i++) {
                const v = Math.max(0, Math.min(1, Number(data.bandas[i]) || 0));
                specTarget[i] = v;
                if (i < 4) bSum += v;
                else if (i < 8) mSum += v;
                else hSum += v;
              }
              specBeat = Math.max(0, Math.min(1, Number(data.beat) || 0));
              starAudio.live = true;
              starAudio.bass = bSum / 4;
              starAudio.mid = mSum / 4;
              starAudio.high = hSum / 4;
              starAudio.beat = specBeat;
            } else {
              specLive = false;
              starAudio.live = false;
              const host = $('compact-music');
              if (host) host.classList.remove('is-live-spectrum');
            }
          } catch {
          } finally {
            specInFlight = false;
          }
        };
        poll();
        transport.setInterval('spectrum', poll, 36);
      }
      if (!transport.hasFrame('spectrum')) {
        transport.requestFrame('spectrum', tickSpectrumFrame);
      }
    }

    async function readMusic() {
      if (demo || transport.isDisposed() || musicBusy || document.hidden || !['panorama', 'notch'].includes(state.options.vista) || !state.options.mostrar_musica) {
        return;
      }
      musicBusy = true;
      const token = transport.begin('music');
      try {
        const data = await request('/musica');
        if (!token.isCurrent()) return;
        const next = data.pista || null;
        const nextKey = musicKey(next);
        const changed = nextKey !== state.lastMusicKey;
        state.music = next;
        getLyrics()?.setMusic(next);
        if (changed) {
          state.lastMusicKey = nextKey;
          renderHeader();
          renderCompactMusic();
          if (state.options.vista === 'notch') renderNotch();
          if (state.card === 'musica' && root.gsap && !state.reducedMotion) {
            const info = $('compact-music')?.querySelector('.compact-music-info');
            if (info) {
              root.gsap.fromTo(
                info,
                { opacity: 0, y: 6 },
                { opacity: 1, y: 0, duration: 0.17, ease: 'power3.out', overwrite: 'auto', clearProps: 'transform,opacity' }
              );
            }
          }
        }
      } catch {
        if (!token.isCurrent()) return;
        if (state.lastMusicKey !== '') {
          state.lastMusicKey = '';
          state.music = null;
          getLyrics()?.setMusic(null);
          renderHeader();
          renderCompactMusic();
        }
      } finally {
        musicBusy = false;
      }
    }

    async function sendMusicControl(accion, btn) {
      if (demo || transport.isDisposed()) return;
      if (btn && root.gsap && !state.reducedMotion) {
        root.gsap.fromTo(btn, { scale: 0.86 }, { scale: 1, duration: 0.22, ease: 'back.out(2.2)', overwrite: 'auto', clearProps: 'transform' });
      }
      try {
        const res = await request('/musica/control', { accion });
        if (transport.isDisposed()) return;
        if (res && res.aviso && state.card === 'musica') {
          $('compact-footnote').textContent = res.aviso;
          transport.setTimeout('musicHint', () => {
            if (state.card === 'musica') {
              $('compact-footnote').textContent = 'Audio en tiempo real · el modo DJ se activa por separado';
            }
          }, 5200);
        }
        transport.scheduleTimeout(readMusic, 260);
        transport.scheduleTimeout(readMusic, 850);
      } catch {}
    }

    function renderCompactMusic() {
      const host = $('compact-music');
      if (!host) return;
      host.replaceChildren();
      const identified = state.options.mostrar_musica && state.music?.titulo;
      const playing = identified && state.music.estado === 'Playing';

      const mainRow = make('div', 'cm-main-row');

      const artWrap = make('div', 'cm-art-wrap');
      const aura = make('span', 'cm-aura');
      aura.setAttribute('aria-hidden', 'true');
      const cover = make('div', 'compact-music-symbol');
      cover.setAttribute('aria-hidden', 'true');
      if (identified && state.music.portada_rev && !demo) {
        const img = document.createElement('img');
        img.className = 'cm-art-img';
        img.alt = '';
        img.src = `/musica/portada?v=${encodeURIComponent(state.music.portada_rev)}`;
        img.onerror = () => { cover.replaceChildren(buildVinylSvg()); };
        cover.append(img);
        cover.classList.add('has-art');
      } else {
        cover.append(buildVinylSvg());
      }
      artWrap.append(aura, cover);

      const body = make('div', 'compact-music-info');
      let titleTxt = identified ? cleanTrackText(state.music.titulo, false) : 'Sin música activa';
      let artistTxt = identified
        ? cleanTrackText(state.music.artista || '', true)
        : (state.options.mostrar_musica ? 'Pon algo en YouTube o Spotify' : 'Activa datos de música en Diseño');
      if (identified && titleTxt.includes(' - ')) {
        const idx = titleTxt.indexOf(' - ');
        const left = titleTxt.slice(0, idx).trim();
        const right = titleTxt.slice(idx + 3).trim();
        if (left.length >= 2 && right.length >= 2) {
          titleTxt = right;
          artistTxt = left;
        }
      }
      const src = identified ? sourceName(state.music.reproductor) : '';
      const metaSub = make('p', 'compact-music-artist');
      if (identified) {
        const dot = make('span', 'cm-live-dot');
        dot.setAttribute('aria-hidden', 'true');
        metaSub.append(dot);
      }
      metaSub.append(document.createTextNode(src && artistTxt ? `${artistTxt} · ${src}` : (artistTxt || src)));
      body.append(make('h2', '', titleTxt), metaSub);

      const bars = make('div', 'compact-music-bars');
      bars.setAttribute('aria-hidden', 'true');
      const seed = [5, 9, 13, 18, 14, 21, 19, 15, 12, 16, 9, 5];
      for (const h of seed) {
        const bar = make('i');
        bar.style.height = h + 'px';
        bars.append(bar);
      }

      mainRow.append(artWrap, body, bars);

      const ctrls = make('div', 'cm-controls');
      const mkBtn = (accion, label, svgPath, cls = '') => {
        const b = make('button', `cm-ctrl ${cls}`.trim());
        b.type = 'button';
        b.setAttribute('aria-label', label);
        b.title = label;
        b.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true">${svgPath}</svg>`;
        b.addEventListener('click', () => sendMusicControl(accion, b));
        return b;
      };
      ctrls.append(
        mkBtn('previous', 'Canción anterior', '<path d="M18 19 8.5 12 18 5v14Z"/><rect x="5" y="5" width="2" height="14" rx="1"/>'),
        mkBtn('play-pause', playing ? 'Pausar' : 'Reproducir', playing ? '<rect x="6" y="4.5" width="4.2" height="15" rx="1.4"/><rect x="13.8" y="4.5" width="4.2" height="15" rx="1.4"/>' : '<path d="M7.5 4.5 19.5 12 7.5 19.5V4.5Z"/>', 'primary'),
        mkBtn('next', 'Siguiente canción', '<path d="M6 5 15.5 12 6 19V5Z"/><rect x="17" y="5" width="2" height="14" rx="1"/>')
      );

      host.append(mainRow, ctrls);
      host.classList.toggle('is-playing', Boolean(playing));
      if (specLive && playing) host.classList.add('is-live-spectrum');
      if (state.card === 'musica') {
        $('compact-footnote').textContent = demo ? 'Demostración · no reproduce audio real' : 'Audio en tiempo real · el modo DJ se activa por separado';
        renderPanoramaLyric();
      }
      syncSpectrum();
      resize();
    }

    return Object.freeze({
      musicKey,
      cleanTrackText,
      sourceName,
      buildVinylSvg,
      isSpecLive: () => specLive,
      syncStarAudioPlaying,
      stopSpectrum,
      shouldRunSpectrum,
      syncSpectrum,
      readMusic,
      sendMusicControl,
      renderCompactMusic,
    });
  }

  const parts = root.__TakiWidgetsParts || (root.__TakiWidgetsParts = {});
  parts.musica = Object.freeze({
    musicKey,
    cleanTrackText,
    sourceName,
    buildVinylSvg,
    createMusicModule,
  });
})(typeof globalThis !== 'undefined' ? globalThis : window);
