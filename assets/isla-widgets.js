/* Taki conserva su identidad. Coordinador y fachada pública de widgets para la Isla y el Notch. */
((root) => {
  'use strict';

  function requireParts() {
    const parts = root.__TakiWidgetsParts || {};
    const missing = ['transporte', 'estado', 'clima', 'agenda', 'musica', 'sistema'].filter((k) => !parts[k]);
    if (missing.length) {
      throw new Error(`TakiWidgets: faltan módulos requeridos (${missing.join(', ')})`);
    }
    return parts;
  }

  root.TakiWidgets = Object.freeze({
    create(api) {
      const parts = requireParts();
      const ui = parts.estado;
      const { $, make, shortCity, DEFAULTS, CARDS, NOTCH_TAB_ORDER, NOTCH_TITLES } = ui;
      const {
        demo, island, request, action, notice, resize,
        renderAgenda, refreshAgenda, expand, showTab, sendQuickMessage, getMessages,
      } = api;

      const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;
      const transport = parts.transporte.createTransport();
      const state = ui.createState(reducedMotion);

      let lastWheel = 0;
      let wheelDistance = 0;
      let notchWheelAt = 0;
      let lastNotchLyricTxt = '';
      let lastPanLyricTxt = '';
      let lastPanLyricStyle = 'simple';
      let lastNotchClockSig = '';
      let lastNotchMetaSig = '';
      let lastNotchSongTxt = '';
      let esencialSavedText = '';

      const lateralStages = new WeakMap();
      const chunkTextCache = new WeakMap();

      let lyrics = null;
      let tools = null;

      function openPanel(tabName) {
        expand(true);
        showTab(tabName);
      }

      function mkExpandInlineBtn(targetTab, label) {
        const b = make('button', 'notch-expand-inline');
        b.type = 'button';
        b.title = label;
        b.setAttribute('aria-label', label);
        b.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M14 5h5v5M19 5l-7 7M10 6H6a1 1 0 0 0-1 1v11a1 1 0 0 0 1 1h11a1 1 0 0 0 1-1v-4"/></svg>';
        b.addEventListener('click', () => {
          state.notchOpen = false;
          openPanel(targetTab);
        });
        return b;
      }

      const weatherMod = parts.clima.createWeatherModule({
        state,
        transport,
        api,
        ui,
        callbacks: {
          openPanel,
          renderNotch: () => renderNotch(),
          mkExpandInlineBtn,
        },
      });

      const agendaMod = parts.agenda.createAgendaModule({
        state,
        transport,
        api,
        ui,
      });

      const musicMod = parts.musica.createMusicModule({
        state,
        transport,
        api,
        ui,
        callbacks: {
          renderHeader: () => renderHeader(),
          renderNotch: () => renderNotch(),
          renderPanoramaLyric: () => renderPanoramaLyric(),
          getLyrics: () => lyrics,
        },
      });

      const systemMod = parts.sistema.createSystemModule({
        state,
        transport,
        api,
        ui,
        callbacks: {
          renderNotchBar: () => renderNotchBar(),
          mkExpandInlineBtn,
        },
      });

      function controls() {
        $('appearance-view').value = state.options.vista;
        $('appearance-palette').value = state.options.paleta;
        $('appearance-24h').checked = state.options.reloj_24h;
        $('appearance-music').checked = state.options.mostrar_musica;
      }

      function setNotchMarquee(container, text, speed = 34, gap = 36) {
        if (!container) return;
        container.classList.remove('is-marquee', 'is-kinetic');
        container.textContent = text;
        if (reducedMotion || !text) return;
        transport.scheduleFrame(() => {
          if (!container.isConnected || container.textContent !== text) return;
          const cw = container.clientWidth;
          const sw = container.scrollWidth;
          if (cw <= 16 || sw <= cw + 2) return;
          const track = make('span', 'nb-mq-track');
          const first = make('span', 'nb-mq-item', text);
          const dup = make('span', 'nb-mq-item', text);
          dup.setAttribute('aria-hidden', 'true');
          track.append(first, dup);
          container.replaceChildren(track);
          const exactW = first.getBoundingClientRect().width || sw;
          const shift = exactW + gap;
          const dur = Math.max(5.5, (shift / speed) + 1.6);
          track.style.setProperty('--mq-gap', `${gap}px`);
          track.style.setProperty('--mq-shift', `-${shift.toFixed(1)}px`);
          track.style.setProperty('--mq-dur', `${dur.toFixed(2)}s`);
          container.classList.add('is-marquee');
        });
      }

      function setNotchKinetic(container, text, opts = {}) {
        if (!container) return;
        container.classList.remove('is-marquee', 'is-kinetic', 'is-swap');
        const build = root.TakiLyrics?.buildKineticFragment;
        if (reducedMotion || !text || !build) {
          container.textContent = text || '';
          return;
        }
        const speed = opts.speed || 42;
        const gap = opts.gap || 32;
        const frag = build(text, opts);
        const item = make('span', 'nb-kl-line');
        item.append(frag);
        container.replaceChildren(item);
        container.dataset.klText = text;
        void container.offsetWidth;
        container.classList.add('is-kinetic');
        transport.scheduleFrame(() => {
          if (!container.isConnected || container.dataset.klText !== text) return;
          const cw = container.clientWidth;
          const sw = item.getBoundingClientRect().width || container.scrollWidth;
          if (cw <= 16 || sw <= cw + 2) return;
          const track = make('span', 'nb-mq-track is-kinetic-mq');
          const first = make('span', 'nb-mq-item');
          first.append(item);
          const dup = make('span', 'nb-mq-item', text);
          dup.setAttribute('aria-hidden', 'true');
          track.append(first, dup);
          container.replaceChildren(track);
          const shift = sw + gap;
          const dur = Math.max(5.5, (shift / speed) + 1.8);
          track.style.setProperty('--mq-gap', `${gap}px`);
          track.style.setProperty('--mq-shift', `-${shift.toFixed(1)}px`);
          track.style.setProperty('--mq-dur', `${dur.toFixed(2)}s`);
          container.classList.add('is-marquee');
        });
      }

      function clearLateralStage(container) {
        if (!container) return;
        lateralStages.delete(container);
        container.classList.remove('is-lateral');
      }

      function measureTextChunks(container, text, maxWidth) {
        const lyApi = root.TakiLyrics;
        if (!container || !lyApi?.partitionBalancedChunks || !text || !maxWidth || maxWidth < 36) return null;
        const key = `${text}\0${Math.round(maxWidth / 4)}`;
        const cached = chunkTextCache.get(container);
        if (cached && cached.key === key) return cached;
        const tokens = text.split(/(\s+)/).filter(Boolean);
        const words = [];
        for (let i = 0; i < tokens.length; i++) {
          if (/^\s+$/.test(tokens[i])) {
            if (words.length) words[words.length - 1] += tokens[i];
          } else {
            words.push(tokens[i]);
          }
        }
        if (words.length <= 1) {
          const single = { key, chunks: [{ start: 0, end: words.length, width: maxWidth, text }] };
          chunkTextCache.set(container, single);
          return single;
        }
        const probe = document.createElement('span');
        probe.style.cssText = 'position:absolute;left:-9999px;top:0;visibility:hidden;white-space:pre;pointer-events:none;font:inherit;letter-spacing:inherit;';
        const spans = words.map((w) => {
          const s = document.createElement('span');
          s.style.display = 'inline-block';
          s.style.whiteSpace = 'pre';
          s.textContent = w;
          probe.append(s);
          return s;
        });
        container.append(probe);
        const widths = spans.map((s) => s.getBoundingClientRect().width);
        probe.remove();
        const rawChunks = lyApi.partitionBalancedChunks(widths, Math.max(40, maxWidth - 4));
        const chunks = rawChunks.map((c) => ({
          ...c,
          text: words.slice(c.start, c.end).join('').trim(),
        }));
        const out = { key, chunks };
        chunkTextCache.set(container, out);
        return out;
      }

      function resolveChunkedText(container, text, info, isBg = false) {
        const lyApi = root.TakiLyrics;
        if (!text || info.longLines === 'desplazar' || !lyApi?.selectActiveChunk || info.position === null) return text;
        const cw = container?.clientWidth || 0;
        if (cw < 48) return text;
        const measured = measureTextChunks(container, text, cw);
        if (!measured || measured.chunks.length <= 1) return text;
        const words = isBg ? info.bgWords : info.words;
        const start = isBg ? info.bgStart : info.lineStart;
        const end = isBg ? info.bgEnd : info.lineEnd;
        const idx = lyApi.selectActiveChunk(measured.chunks, words, start, end, info.position);
        return measured.chunks[idx]?.text || text;
      }

      function renderLateralBarStage(container, info, opts = {}) {
        const lyApi = root.TakiLyrics;
        if (!container || !lyApi) return;
        const isBg = !!opts.backing;
        const text = isBg ? (info.backing || '') : (opts.useLiveText ? (info.liveText || '') : (info.text || ''));
        const words = isBg ? (info.bgWords || null) : (info.words || null);
        const lineStart = isBg ? info.bgStart : info.lineStart;
        const lineEnd = isBg ? info.bgEnd : info.lineEnd;
        const hasWords = Array.isArray(words) && words.length > 0;
        const alignEnd = opts.center ? false : !!info.alignEnd;
        const useChunks = info.longLines !== 'desplazar';
        const stageKey = `${info.trackKey || ''}\0${info.lineIndex ?? -1}\0${isBg ? 1 : 0}\0${text}\0${hasWords ? words.length : 0}\0${alignEnd ? 1 : 0}`;
        let st = lateralStages.get(container);
        if (!st || st.key !== stageKey || !st.stage?.isConnected) {
          container.classList.remove('is-marquee', 'is-kinetic', 'is-swap', 'is-lyric-swap');
          container.classList.add('is-lateral');
          const sr = make('span', 'sr-only', text);
          const stage = make('span', 'lf-bar-stage');
          stage.setAttribute('aria-hidden', 'true');
          const wordEls = [];
          let lineEl = null;
          if (hasWords) {
            for (const w of words) {
              const sp = make('span', 'lf-bar-word', w.texto);
              stage.append(sp);
              wordEls.push(sp);
            }
          } else {
            lineEl = make('span', 'lf-bar-line', text);
            stage.append(lineEl);
          }
          container.replaceChildren(sr, stage);
          st = { key: stageKey, stage, wordEls, lineEl, widths: null, lefts: null, chunks: null, chunkIdx: -1, lineChunkIdx: -1, cw: 0 };
          lateralStages.set(container, st);
        }
        const cw = container.clientWidth || st.stage.clientWidth || 0;
        const isRed = !!info.reducedMotion || reducedMotion;
        const prof = lyApi.MOTION_PROFILES?.[info.intensity] || lyApi.MOTION_PROFILES?.media || { slidePx: 20, lineSlidePx: 20 };
        const slidePx = Math.round(prof.slidePx * (isBg ? 0.65 : 0.85));
        if (hasWords && st.wordEls.length === words.length) {
          if (!st.widths || Math.abs(cw - st.cw) > 2) {
            for (let i = 0; i < st.wordEls.length; i++) {
              st.wordEls[i].hidden = false;
              st.wordEls[i].style.transform = '';
            }
            st.widths = st.wordEls.map((el) => el.offsetWidth);
            st.lefts = st.wordEls.map((el) => el.offsetLeft);
            st.chunks = (cw > 36 && lyApi.partitionBalancedChunks) ? lyApi.partitionBalancedChunks(st.widths, Math.max(40, cw - 4)) : null;
            st.chunkIdx = -1;
            st.cw = cw;
          }
          const states = new Array(words.length);
          for (let i = 0; i < words.length; i++) {
            states[i] = lyApi.computeWordKineticState(words[i], lineStart, info.position, {
              intensity: info.intensity,
              reducedMotion: isRed,
              instant: !!info.jumped,
            });
            st.wordEls[i].style.setProperty('--sung', `${(states[i].progress * 100).toFixed(2)}%`);
            st.wordEls[i].style.opacity = states[i].opacity.toFixed(3);
            st.wordEls[i].classList.toggle('is-singing', states[i].singing);
          }
          if (cw > 12) {
            const multiChunk = useChunks && st.chunks && st.chunks.length > 1;
            if (multiChunk) {
              const nextChunkIdx = lyApi.selectActiveChunk(st.chunks, words, lineStart, lineEnd, info.position);
              const ch = st.chunks[nextChunkIdx];
              if (st.chunkIdx !== nextChunkIdx) {
                st.chunkIdx = nextChunkIdx;
                for (let i = 0; i < st.wordEls.length; i++) {
                  st.wordEls[i].hidden = i < ch.start || i >= ch.end;
                }
              }
              const subWidths = st.widths.slice(ch.start, ch.end);
              const subStates = states.slice(ch.start, ch.end);
              const subNat = [];
              let accLeft = 0;
              for (let k = 0; k < subWidths.length; k++) {
                subNat.push(accLeft);
                accLeft += subWidths[k];
              }
              const layout = lyApi.computeLateralRowLayout(subWidths, subStates, cw, {
                alignStart: !!opts.alignStart,
                alignEnd: !opts.alignStart && alignEnd,
                slidePx,
                reducedMotion: isRed,
                naturalLefts: subNat,
              });
              for (let k = 0; k < subWidths.length; k++) {
                const tx = layout.offsets[k];
                const el = st.wordEls[ch.start + k];
                el.style.transform = Math.abs(tx) < 0.05 ? '' : `translateX(${tx.toFixed(2)}px)`;
              }
            } else {
              if (st.chunkIdx !== -1) {
                st.chunkIdx = -1;
                for (let i = 0; i < st.wordEls.length; i++) st.wordEls[i].hidden = false;
              }
              const layout = lyApi.computeLateralRowLayout(st.widths, states, cw, {
                alignStart: !!opts.alignStart,
                alignEnd: !opts.alignStart && alignEnd,
                slidePx,
                reducedMotion: isRed,
                naturalLefts: st.lefts,
              });
              for (let i = 0; i < st.wordEls.length; i++) {
                const tx = layout.offsets[i];
                st.wordEls[i].style.transform = Math.abs(tx) < 0.05 ? '' : `translateX(${tx.toFixed(2)}px)`;
              }
            }
          }
        } else if (st.lineEl) {
          let displayText = text;
          let activeLineChunk = 0;
          let chunkProg = null;
          if (useChunks && cw > 48 && lyApi.selectActiveChunk) {
            const measured = measureTextChunks(container, text, cw);
            if (measured && measured.chunks.length > 1) {
              activeLineChunk = lyApi.selectActiveChunk(measured.chunks, null, lineStart, lineEnd, info.position);
              displayText = measured.chunks[activeLineChunk]?.text || text;
              const end = Number.isFinite(lineEnd) && lineEnd > lineStart ? lineEnd : lineStart + 3;
              const globalProg = Math.max(0, Math.min(1, (info.position - lineStart) / Math.max(0.2, end - lineStart)));
              const totalW = measured.chunks.reduce((s, c) => s + Math.max(1, c.width || 1), 0);
              let beforeW = 0;
              for (let c = 0; c < activeLineChunk; c++) beforeW += Math.max(1, measured.chunks[c].width || 1);
              const curW = Math.max(1, measured.chunks[activeLineChunk].width || 1);
              const startFrac = beforeW / totalW;
              const spanFrac = curW / totalW;
              chunkProg = Math.max(0, Math.min(1, (globalProg - startFrac) / Math.max(0.05, spanFrac)));
            }
          }
          if (st.lineEl.textContent !== displayText) {
            st.lineEl.textContent = displayText;
            if (!isRed && st.lineChunkIdx !== -1 && st.lineChunkIdx !== activeLineChunk) {
              st.lineEl.classList.remove('is-chunk-swap');
              void st.lineEl.offsetWidth;
              st.lineEl.classList.add('is-chunk-swap');
            }
          }
          st.lineChunkIdx = activeLineChunk;
          const lst = lyApi.computeLineKineticState({ inicio: lineStart, fin: lineEnd }, info.position, {
            intensity: info.intensity,
            reducedMotion: isRed,
            instant: !!info.jumped,
            alignEnd,
          });
          const shownProg = chunkProg !== null ? chunkProg : lst.progress;
          st.lineEl.style.setProperty('--line-sung', `${(shownProg * 100).toFixed(1)}%`);
          st.lineEl.style.opacity = lst.opacity.toFixed(3);
          const tx = lst.tx * (isBg ? 0.65 : 0.82);
          st.lineEl.style.transform = Math.abs(tx) < 0.05 ? '' : `translateX(${tx.toFixed(2)}px)`;
        }
      }

      function renderEsencialLyric() {
        const stEl = $('state-text');
        if (!stEl) return;
        const isEsencial = state.options.vista === 'esencial' && !island.classList.contains('expanded');
        const playing = !!(state.options.mostrar_musica && state.music?.estado === 'Playing' && state.music?.titulo);
        const idle = ['reposo', 'esperando'].includes(state.state);
        const live = isEsencial && playing && idle && state.notchLiveLyric.mode === 'letra' ? (state.notchLiveLyric.text || '') : '';
        if (!live) {
          if (stEl.classList.contains('is-esencial-lyric')) {
            clearLateralStage(stEl);
            stEl.classList.remove('is-esencial-lyric', 'is-kinetic', 'is-lyric-swap');
            if (esencialSavedText) stEl.textContent = esencialSavedText;
          }
          return;
        }
        if (!stEl.classList.contains('is-esencial-lyric')) {
          esencialSavedText = stEl.textContent || 'Aquí, cuando me necesites';
          stEl.classList.add('is-esencial-lyric');
        }
        const style = state.notchLiveLyric.style || 'simple';
        if (style === 'flujo' && state.notchLiveLyric.position !== null) {
          renderLateralBarStage(stEl, state.notchLiveLyric, { useLiveText: false, alignStart: true });
        } else if (style === 'cinetico' && !reducedMotion && root.TakiLyrics?.buildKineticFragment) {
          clearLateralStage(stEl);
          if (stEl.dataset.esLyric !== live || !stEl.classList.contains('is-kinetic')) {
            stEl.dataset.esLyric = live;
            stEl.classList.remove('is-lyric-swap', 'is-kinetic');
            stEl.replaceChildren(root.TakiLyrics.buildKineticFragment(live, { staggerMs: 46, maxWaveMs: 320 }));
            void stEl.offsetWidth;
            stEl.classList.add('is-kinetic');
          }
        } else {
          clearLateralStage(stEl);
          stEl.classList.remove('is-kinetic');
          if (stEl.textContent !== live || stEl.dataset.esLyric !== live) {
            stEl.dataset.esLyric = live;
            stEl.textContent = live;
            if (!reducedMotion && style === 'simple') {
              stEl.classList.remove('is-lyric-swap');
              void stEl.offsetWidth;
              stEl.classList.add('is-lyric-swap');
            }
          }
        }
      }

      function syncLiveBarMode() {
        const expanded = island.classList.contains('expanded');
        const playing = !!(state.options.mostrar_musica && state.music?.estado === 'Playing' && state.music?.titulo);
        if (state.options.vista === 'notch') {
          lyrics?.setBarActive?.(!state.notchOpen && !expanded && playing, false);
        } else if (state.options.vista === 'panorama') {
          lyrics?.setBarActive?.(!expanded && playing && (state.card === 'reloj' || state.card === 'musica'), true);
        } else {
          lyrics?.setBarActive?.(!expanded && playing && ['reposo', 'esperando'].includes(state.state), false);
        }
      }

      function renderPanoramaLyric() {
        const playing = !!(state.options.mostrar_musica && state.music?.estado === 'Playing' && state.music?.titulo);
        const isPan = state.options.vista === 'panorama' && !island.classList.contains('expanded');
        const live = isPan && playing ? (state.notchLiveLyric.liveText || '') : '';
        const style = state.notchLiveLyric.style || 'simple';
        const kinetic = style === 'cinetico' && !reducedMotion && !!root.TakiLyrics?.buildKineticFragment;
        const lateral = style === 'flujo' && state.notchLiveLyric.position !== null;
        const changed = lastPanLyricTxt !== live || lastPanLyricStyle !== style;
        const applyPanText = (el, alignStart = false) => {
          if (lateral) {
            renderLateralBarStage(el, state.notchLiveLyric, { useLiveText: true, alignStart });
            return;
          }
          clearLateralStage(el);
          if (kinetic) {
            el.classList.remove('is-lyric-swap', 'is-kinetic');
            const frag = document.createDocumentFragment();
            frag.append(document.createTextNode('♪ '), root.TakiLyrics.buildKineticFragment(live, { staggerMs: 46, maxWaveMs: 340 }));
            el.replaceChildren(frag);
            void el.offsetWidth;
            el.classList.add('is-kinetic');
          } else {
            el.classList.remove('is-kinetic');
            const txt = `♪ ${live}`;
            if (el.textContent !== txt || el.querySelector('.kl-mask')) {
              el.textContent = txt;
              if (!reducedMotion && changed && style === 'simple') {
                el.classList.remove('is-lyric-swap');
                void el.offsetWidth;
                el.classList.add('is-lyric-swap');
              }
            }
          }
        };
        const panEl = $('panorama-lyric');
        if (panEl) {
          const showClockLyric = Boolean(live && state.card === 'reloj');
          panEl.hidden = !showClockLyric;
          if (showClockLyric && (lateral || changed || !panEl.textContent)) applyPanText(panEl, true);
          else if (!showClockLyric) clearLateralStage(panEl);
        }
        const foot = $('compact-footnote');
        if (foot && state.card === 'musica') {
          if (live) {
            foot.classList.add('is-live-lyric');
            if (lateral || changed || !foot.textContent.startsWith('♪ ')) applyPanText(foot);
          } else if (foot.classList.contains('is-live-lyric')) {
            clearLateralStage(foot);
            foot.classList.remove('is-live-lyric', 'is-lyric-swap', 'is-kinetic');
            foot.textContent = demo ? 'Demostración · no reproduce audio real' : 'Audio en tiempo real · el modo DJ se activa por separado';
          }
        } else if (foot) {
          clearLateralStage(foot);
          foot.classList.remove('is-live-lyric', 'is-lyric-swap', 'is-kinetic');
        }
        lastPanLyricTxt = live;
        lastPanLyricStyle = style;
      }

      lyrics = root.TakiLyrics?.create({
        host: $('notch-view-music'),
        request,
        notice,
        control: musicMod.sendMusicControl,
        demo,
        resize,
        onLiveLine(info) {
          if (transport.isDisposed()) return;
          state.notchLiveLyric = info || { text: '', mode: 'cancion', style: 'simple', liveText: '' };
          if (state.options.vista === 'notch' && !state.notchOpen) renderNotchBar();
          if (state.options.vista === 'panorama') renderPanoramaLyric();
          if (state.options.vista === 'esencial') renderEsencialLyric();
        },
      });

      tools = root.TakiNotchTools?.create({
        request,
        notice,
        resize,
        refreshAgenda,
        demo,
        getPlayerName: () => state.music?.reproductor || '',
        onDesign() {
          state.notchOpen = false;
          openPanel('appearance');
        },
        onAiConfig() {
          state.notchOpen = false;
          openPanel('permissions');
          transport.scheduleTimeout(() => root.dispatchEvent(new CustomEvent('taki-open-ia-settings')), 80);
        },
        onPosition() {
          state.notchOpen = false;
          openPanel('permissions');
        },
        onPreview(value) {
          if (transport.isDisposed()) return;
          transport.clearTimeout('notchPreview');
          state.notchPreview = value;
          island.classList.toggle('has-notch-preview', !!value);
          renderNotchBar();
          if (value) {
            transport.setTimeout('notchPreview', () => {
              state.notchPreview = null;
              island.classList.remove('has-notch-preview');
              renderNotchBar();
            }, 6500);
          }
        },
        onOptions(value) {
          if (transport.isDisposed()) return;
          state.notchOptions = value;
          island.dataset.notchLogo = String(value.mostrar_logo !== false);
          queueMicrotask(() => { if (!transport.isDisposed()) renderNotchBar(); });
        },
        onLyricsOptions(value) {
          lyrics?.syncOptions?.(value);
        },
        onTimers(value) {
          if (transport.isDisposed()) return;
          state.notchTimers = value.map((t) => ({ ...t, at: performance.now() }));
          queueMicrotask(() => { if (!transport.isDisposed()) renderNotchBar(); });
        },
      });

      function applyOptions(value) {
        state.options = { ...DEFAULTS, ...value };
        if (!['esencial', 'panorama', 'notch'].includes(state.options.vista)) state.options.vista = 'esencial';
        if (!['noche', 'aurora', 'amanecer', 'ocaso'].includes(state.options.paleta)) state.options.paleta = 'noche';
        if (state.options.vista !== 'notch') state.notchOpen = false;
        island.dataset.vista = state.options.vista;
        island.dataset.paleta = state.options.paleta;
        document.body.classList.toggle('is-notch', state.options.vista === 'notch');
        try { root.TakiNative?.setTopFlush?.(state.options.vista === 'notch'); } catch {}
        controls();
        renderHeader();
        renderDeckVisibility();
        renderNotch();
        resize();
      }

      function fromControls() {
        return {
          vista: $('appearance-view').value,
          paleta: $('appearance-palette').value,
          reloj_24h: $('appearance-24h').checked,
          mostrar_musica: $('appearance-music').checked,
        };
      }

      function renderCompactStatus() {
        const label = island.dataset.connection === 'offline'
          ? 'Sin conexión · mostrando datos guardados'
          : state.state === 'escuchando'
            ? 'Te escucho…'
            : state.state === 'pensando'
              ? 'Un momento…'
              : state.state === 'hablando'
                ? 'Taki está respondiendo'
                : '';
        if ($('compact-status').textContent !== label) $('compact-status').textContent = label;
        $('compact-status').hidden = !label;
      }

      function renderHeader() {
        const now = new Date();
        const partsTime = new Intl.DateTimeFormat('es-MX', { hour: 'numeric', minute: '2-digit', hour12: !state.options.reloj_24h }).formatToParts(now);
        $('clock-time').textContent = partsTime.filter((p) => ['hour', 'minute', 'literal'].includes(p.type)).map((p) => p.value).join('').trim();
        $('clock-period').textContent = partsTime.find((p) => p.type === 'dayPeriod')?.value || '';
        $('clock-date').textContent = new Intl.DateTimeFormat('es-MX', { weekday: 'long', day: 'numeric', month: 'long' }).format(now);
        $('clock-time').dateTime = now.toISOString();
        let context = null;
        if (island.dataset.connection === 'offline') {
          context = { label: 'Sin conexión', title: 'Reconectando con Taki…', detail: 'Puedes volver a intentarlo en un momento' };
        } else if (!['reposo', 'esperando'].includes(state.state)) {
          const states = {
            escuchando: ['Te escucho', 'Dime qué necesitas'],
            pensando: ['Un momento', 'Estoy conectando las ideas'],
            hablando: ['Taki', 'Tengo algo para ti'],
            permiso: ['Tú decides', 'Hay una acción esperando tu permiso'],
            recordatorio: ['Es hora', 'Tienes un recordatorio'],
            ejecutando: ['En marcha', 'Me estoy ocupando de ello'],
            musica: ['Tu DJ personal', 'Un momento para escuchar'],
            clima: ['El clima', 'El cielo de tu ciudad'],
            error: ['Revisa la conexión', 'Intentando reconectar'],
          };
          const info = states[state.state] || ['Taki', 'Aquí, cuando me necesites'];
          context = state.state === 'musica' && state.music?.titulo
            ? { label: 'Estás escuchando', title: state.music.titulo, detail: state.music.artista || state.music.reproductor || '' }
            : {
              label: info[0],
              title: state.payload.etiqueta || (['hablando', 'recordatorio', 'musica'].includes(state.state) ? state.payload.jarvis : '') || info[1],
              detail: state.state === 'escuchando' ? 'Puedes hablar con naturalidad' : state.state === 'permiso' ? 'Expande para revisar los detalles' : '',
            };
        } else if (state.options.mostrar_musica && state.music?.estado === 'Playing' && state.music.titulo && !state.notchLiveLyric.liveText && Math.floor(Date.now() / 12000) % 2 === 1) {
          context = { label: 'Estás escuchando', title: state.music.titulo, detail: state.music.artista || state.music.reproductor };
        }
        const showContext = state.options.vista === 'panorama' && !!context;
        island.dataset.header = showContext ? (state.state === 'musica' || context?.label === 'Estás escuchando' ? 'music' : 'context') : 'clock';
        $('clock-face').hidden = showContext;
        $('widget-context').hidden = !showContext;
        renderCompactStatus();
        if (context) {
          $('widget-eyebrow').textContent = context.label;
          $('widget-title').textContent = context.title;
          $('widget-detail').textContent = context.detail;
        }
        syncLiveBarMode();
        if (state.options.vista === 'panorama') renderPanoramaLyric();
        if (state.options.vista === 'notch') renderNotchBar();
        if (state.options.vista === 'esencial') renderEsencialLyric();
      }

      function renderDeckVisibility() {
        const panorama = state.options.vista === 'panorama';
        const notch = state.options.vista === 'notch';
        const expanded = island.classList.contains('expanded');
        const deck = panorama && !expanded && state.card !== 'reloj';
        const showNotchBar = notch && !expanded && !state.notchOpen;
        const showNotchShelf = notch && !expanded && state.notchOpen;
        island.dataset.card = state.card;
        island.classList.toggle('notch-open', showNotchShelf);
        lyrics?.show(showNotchShelf && state.notchTab === 'music');
        if (!showNotchShelf) tools?.show(null);
        if ($('notch-bar')) $('notch-bar').hidden = !showNotchBar;
        if ($('notch-shelf')) $('notch-shelf').hidden = !showNotchShelf;
        if ($('notch-bar-toggle')) $('notch-bar-toggle').setAttribute('aria-expanded', String(showNotchShelf));
        $('compact-deck').hidden = !deck;
        $('compact-navigation').hidden = !panorama || expanded;
        const header = island.querySelector('.island-head');
        const hideHeader = deck || (notch && !expanded);
        header.hidden = hideHeader;
        header.inert = hideHeader;
        for (const name of ['clima', 'agenda', 'musica']) {
          $(name === 'clima' ? 'compact-weather' : name === 'agenda' ? 'compact-calendar' : 'compact-music').hidden = state.card !== name;
        }
        $('compact-agenda-list').hidden = state.card !== 'agenda';
        const compactTitle = { reloj: 'Tu momento', clima: 'El clima', agenda: 'Tu agenda', musica: 'Tu música' }[state.card] || '';
        const compactTitleEl = $('compact-page-name');
        if (compactTitleEl) {
          if (root.TakiTextTransition?.transitionText) {
            root.TakiTextTransition.transitionText(compactTitleEl, compactTitle, { immediate: !panorama || expanded });
          } else {
            compactTitleEl.textContent = compactTitle;
          }
        }
        $('compact-demo').hidden = !demo;
        document.querySelectorAll('#compact-navigation [data-card]').forEach((button) => {
          const active = button.dataset.card === state.card;
          button.classList.toggle('active', active);
          if (active) button.setAttribute('aria-current', 'page');
          else button.removeAttribute('aria-current');
        });
        $('compact-open').setAttribute('aria-expanded', String(expanded));
        renderCompactStatus();
        musicMod.syncSpectrum();
        syncLiveBarMode();
        if (panorama) renderPanoramaLyric();
        resize();
      }

      function setCard(next, direction = 0) {
        if (!CARDS.includes(next)) return;
        const prev = state.card;
        const changed = state.card !== next;
        const ghost = (changed && !reducedMotion && state.options.vista === 'panorama' && !island.classList.contains('expanded'))
          ? root.TakiMotion?.captureCardGhost?.(prev, next)
          : null;
        state.card = next;
        if (demo && state.card === 'musica' && !state.music) {
          state.music = { titulo: 'Mariposas en el aire', artista: 'Álvaro Díaz', reproductor: 'Demostración', estado: 'Playing' };
        }
        renderDeckVisibility();
        if (state.card === 'clima') {
          weatherMod.renderCompactWeather();
          weatherMod.readWeather();
        }
        if (state.card === 'agenda') {
          agendaMod.renderCompactCalendar();
          refreshAgenda();
        }
        if (state.card === 'musica') {
          musicMod.renderCompactMusic();
          musicMod.readMusic();
        }
        if (changed && !reducedMotion) {
          if (root.TakiMotion) {
            root.TakiMotion.animateCard(state.card, direction, ghost);
          } else {
            const target = state.card === 'reloj' ? island.querySelector('.island-head') : $('compact-deck');
            target.animate(
              [{ opacity: 0.3, transform: `translateY(${direction < 0 ? -9 : 9}px)` }, { opacity: 1, transform: 'translateY(0)' }],
              { duration: 180, easing: 'cubic-bezier(.2,.7,.2,1)' }
            );
          }
        }
      }

      function nextCard(direction) {
        setCard(CARDS[(CARDS.indexOf(state.card) + direction + CARDS.length) % CARDS.length], direction);
      }

      function copyAvatar() {
        const svg = document.querySelector('#avatar-button .orb')?.cloneNode(true);
        if (!svg) return;
        svg.querySelectorAll('[id]').forEach((el) => {
          const old = el.id;
          el.id = 'compact-' + old;
          svg.querySelectorAll('[fill],[stroke]').forEach((shape) => {
            for (const attr of ['fill', 'stroke']) {
              const value = shape.getAttribute(attr);
              if (value) shape.setAttribute(attr, value.replace(`url(#${old})`, `url(#compact-${old})`));
            }
          });
        });
        $('compact-avatar').replaceChildren(svg);
      }

      function wxBarSvg(code, isDay) {
        const id = `nbw-${code}-${isDay === false ? 'n' : 'd'}`;
        if (code >= 95) {
          return `<svg class="nb-wx-ic is-storm" viewBox="0 0 24 24" aria-hidden="true"><defs><linearGradient id="${id}c" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#94a3b8"/><stop offset="100%" stop-color="#475569"/></linearGradient></defs><path class="nb-wx-cloud" fill="url(#${id}c)" d="M17.5 14.5H7.2a3.7 3.7 0 0 1-.4-7.38A5.2 5.2 0 0 1 17 8.4a3.1 3.1 0 0 1 .5 6.1Z"/><path class="nb-wx-bolt" fill="#fbbf24" d="M12.8 11.2 9.4 16h2.5l-.9 4.2 4.1-5.4h-2.5l1.2-3.6Z"/></svg>`;
        }
        if ((code >= 51 && code < 71) || (code >= 80 && code <= 82)) {
          return `<svg class="nb-wx-ic is-rain" viewBox="0 0 24 24" aria-hidden="true"><defs><linearGradient id="${id}c" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#cbd5e1"/><stop offset="100%" stop-color="#64748b"/></linearGradient></defs><path class="nb-wx-cloud" fill="url(#${id}c)" d="M17.6 14H7.2a3.7 3.7 0 0 1-.4-7.38A5.2 5.2 0 0 1 17 7.9a3.1 3.1 0 0 1 .6 6.1Z"/><g class="nb-wx-drops" stroke="#60a5fa" stroke-width="1.8" stroke-linecap="round"><line class="d1" x1="8.8" y1="16" x2="7.8" y2="19.8"/><line class="d2" x1="12.6" y1="16.4" x2="11.6" y2="20.2"/><line class="d3" x1="16.2" y1="16" x2="15.2" y2="19.8"/></g></svg>`;
        }
        if ((code >= 71 && code <= 77) || code === 85 || code === 86) {
          return `<svg class="nb-wx-ic is-snow" viewBox="0 0 24 24" aria-hidden="true"><defs><linearGradient id="${id}c" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#e2e8f0"/><stop offset="100%" stop-color="#94a3b8"/></linearGradient></defs><path class="nb-wx-cloud" fill="url(#${id}c)" d="M17.6 13.8H7.2a3.7 3.7 0 0 1-.4-7.38A5.2 5.2 0 0 1 17 7.7a3.1 3.1 0 0 1 .6 6.1Z"/><g class="nb-wx-flakes" fill="#bae6fd"><circle class="f1" cx="8.8" cy="17.2" r="1.25"/><circle class="f2" cx="12.6" cy="18.6" r="1.25"/><circle class="f3" cx="16.2" cy="17.2" r="1.25"/></g></svg>`;
        }
        if (code === 1 || code === 2) {
          const orb = isDay === false
            ? '<path class="nb-wx-moon" fill="#a5b4fc" d="M16.5 4.2a4.6 4.6 0 1 0 4.8 6.4 3.7 3.7 0 0 1-4.8-6.4Z"/>'
            : '<g class="nb-wx-sun-peek"><circle cx="15.2" cy="8.4" r="3.9" fill="#fbbf24"/></g>';
          return `<svg class="nb-wx-ic is-partly" viewBox="0 0 24 24" aria-hidden="true"><defs><linearGradient id="${id}c" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#f8fafc"/><stop offset="100%" stop-color="#94a3b8"/></linearGradient></defs>${orb}<path class="nb-wx-cloud" fill="url(#${id}c)" d="M16.8 18.2H6.8a3.6 3.6 0 0 1-.4-7.18A5 5 0 0 1 16.3 12.2a3 3 0 0 1 .5 6Z"/></svg>`;
        }
        if (code >= 3) {
          return `<svg class="nb-wx-ic is-cloud" viewBox="0 0 24 24" aria-hidden="true"><defs><linearGradient id="${id}c" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#f1f5f9"/><stop offset="100%" stop-color="#94a3b8"/></linearGradient></defs><path class="nb-wx-cloud" fill="url(#${id}c)" d="M17.8 17.5H6.8a3.8 3.8 0 0 1-.4-7.58A5.4 5.4 0 0 1 17.2 11.2a3.2 3.2 0 0 1 .6 6.3Z"/></svg>`;
        }
        if (isDay === false) {
          return `<svg class="nb-wx-ic is-moon" viewBox="0 0 24 24" aria-hidden="true"><defs><linearGradient id="${id}m" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="#eef2ff"/><stop offset="100%" stop-color="#818cf8"/></linearGradient></defs><path class="nb-wx-moon" fill="url(#${id}m)" d="M19.4 14.3A7.4 7.4 0 0 1 9.7 4.6a7.6 7.6 0 1 0 9.7 9.7Z"/><path class="nb-wx-star s1" fill="#e0e7ff" d="M17.5 4.2 18 5.8l1.6.5-1.6.5-.5 1.6-.5-1.6-1.6-.5 1.6-.5Z"/><circle class="nb-wx-star s2" cx="20.4" cy="9.4" r="0.9" fill="#c7d2fe"/></svg>`;
        }
        return `<svg class="nb-wx-ic is-sun" viewBox="0 0 24 24" aria-hidden="true"><defs><radialGradient id="${id}s" cx="35%" cy="35%" r="70%"><stop offset="0%" stop-color="#fef08a"/><stop offset="55%" stop-color="#fbbf24"/><stop offset="100%" stop-color="#f59e0b"/></radialGradient></defs><g class="nb-wx-rays" stroke="#fbbf24" stroke-width="1.9" stroke-linecap="round"><line x1="12" y1="2.2" x2="12" y2="4.4"/><line x1="12" y1="19.6" x2="12" y2="21.8"/><line x1="2.2" y1="12" x2="4.4" y2="12"/><line x1="19.6" y1="12" x2="21.8" y2="12"/><line x1="5.1" y1="5.1" x2="6.6" y2="6.6"/><line x1="17.4" y1="17.4" x2="18.9" y2="18.9"/><line x1="5.1" y1="18.9" x2="6.6" y2="17.4"/><line x1="17.4" y1="6.6" x2="18.9" y2="5.1"/></g><circle class="nb-wx-orb" cx="12" cy="12" r="5" fill="url(#${id}s)"/></svg>`;
      }

      function renderNotchBar() {
        const main = $('notch-bar-main');
        const meta = $('notch-bar-meta');
        const eq = $('notch-bar-eq');
        const art = $('notch-bar-art');
        if (!main || !meta || !eq) return;
        const playing = state.options.mostrar_musica && state.music?.estado === 'Playing' && state.music?.titulo;
        syncLiveBarMode();
        const showPreview = !!state.notchPreview && !['escuchando', 'pensando', 'ejecutando', 'hablando', 'permiso'].includes(state.state);
        const prevLyricClass = island.classList.contains('has-notch-lyric');
        const setLyricMode = (on) => {
          island.classList.toggle('has-notch-lyric', !!on);
          island.classList.toggle('notch-lyric-focus', Boolean(on && state.notchLiveLyric.hideMicOnLyric !== false));
          if (!on) main.classList.remove('is-lyric-duet', 'is-lyric-chorus');
          if (prevLyricClass !== !!on) resize();
        };
        const setBarArt = (show) => {
          if (!art) {
            island.classList.remove('has-notch-art');
            return;
          }
          const rev = show && state.notchOptions.mostrar_portada !== false && state.music?.portada_rev && !demo ? String(state.music.portada_rev) : '';
          if (!rev) {
            art.hidden = true;
            island.classList.remove('has-notch-art');
            return;
          }
          if (art.dataset.rev !== rev) {
            art.dataset.rev = rev;
            art.dataset.failed = '';
            art.onload = () => {
              if (art.dataset.rev === rev && art.naturalWidth > 0) {
                art.hidden = false;
                island.classList.add('has-notch-art');
              }
            };
            art.onerror = () => {
              art.dataset.failed = '1';
              art.hidden = true;
              island.classList.remove('has-notch-art');
            };
            art.src = `/musica/portada?v=${encodeURIComponent(rev)}`;
          }
          if (art.dataset.failed === '1') {
            art.hidden = true;
            island.classList.remove('has-notch-art');
            return;
          }
          const ready = art.complete && art.naturalWidth > 0;
          art.hidden = !ready;
          island.classList.toggle('has-notch-art', ready);
        };
        island.classList.toggle('has-notch-preview', showPreview);
        if (showPreview) {
          setLyricMode(false);
          setBarArt(false);
          lastNotchClockSig = '';
          lastNotchMetaSig = '';
          lastNotchSongTxt = '';
          main.classList.remove('is-marquee');
          main.textContent = `${state.notchPreview.origen || 'Taki'} · ${state.notchPreview.titulo || ''}: ${state.notchPreview.cuerpo || ''}`;
          main.title = main.textContent;
          meta.textContent = '';
          eq.hidden = true;
          return;
        }
        main.removeAttribute('title');
        const activeTimer = state.notchTimers.find((t) => t.estado === 'activo' && t.restante - (performance.now() - t.at) / 1000 > 0);
        if (state.state === 'escuchando') {
          setLyricMode(false);
          setBarArt(false);
          lastNotchClockSig = '';
          lastNotchSongTxt = '';
          main.classList.remove('is-marquee');
          main.textContent = 'Te escucho…';
          eq.hidden = false;
        } else if (state.state === 'pensando' || state.state === 'ejecutando') {
          setLyricMode(false);
          setBarArt(false);
          lastNotchClockSig = '';
          lastNotchSongTxt = '';
          main.classList.remove('is-marquee');
          main.textContent = 'Pensando…';
          eq.hidden = true;
        } else if (state.state === 'hablando') {
          setLyricMode(false);
          setBarArt(false);
          lastNotchClockSig = '';
          lastNotchSongTxt = '';
          main.classList.remove('is-marquee');
          main.textContent = 'Taki';
          eq.hidden = false;
        } else if (activeTimer) {
          setLyricMode(false);
          setBarArt(false);
          lastNotchClockSig = '';
          lastNotchSongTxt = '';
          main.classList.remove('is-marquee');
          const left = Math.max(0, Math.ceil(activeTimer.restante - (performance.now() - activeTimer.at) / 1000));
          main.textContent = `${activeTimer.etiqueta || 'Temporizador'} · ${Math.floor(left / 60)}:${String(left % 60).padStart(2, '0')}`;
          eq.hidden = true;
        } else if (playing) {
          lastNotchClockSig = '';
          const showLyric = state.notchLiveLyric.mode === 'letra' && !!state.notchLiveLyric.text;
          setLyricMode(showLyric);
          setBarArt(true);
          if (showLyric) {
            lastNotchSongTxt = '';
            main.classList.remove('is-marquee');
            const leadTxt = state.notchLiveLyric.text;
            const bg = state.notchLiveLyric.backing || '';
            const lyStyle = ['simple', 'flujo', 'cinetico', 'sencillo'].includes(state.notchLiveLyric.style) ? state.notchLiveLyric.style : 'simple';
            const isChorus = !!state.notchLiveLyric.chorus;
            const isLateral = lyStyle === 'flujo' && state.notchLiveLyric.position !== null;
            main.classList.remove('is-lyric-duet');
            main.classList.toggle('is-lyric-chorus', isChorus);
            let stack = main.querySelector('.nb-lyric-stack');
            let leadEl = stack?.querySelector('.nb-lyric-lead');
            let bgEl = stack?.querySelector('.nb-lyric-bg');
            if (!stack || !leadEl || !bgEl) {
              stack = make('span', 'nb-lyric-stack');
              leadEl = make('span', 'nb-lyric-lead');
              bgEl = make('span', 'nb-lyric-bg');
              stack.append(leadEl, bgEl);
              main.replaceChildren(stack);
              lastNotchLyricTxt = '';
            }
            const shownLead = isLateral ? leadTxt : resolveChunkedText(leadEl, leadTxt, state.notchLiveLyric, false);
            const shownBg = (!bg || isLateral) ? bg : resolveChunkedText(bgEl, bg, state.notchLiveLyric, true);
            const lyKey = `${shownLead}\0${shownBg}\0${lyStyle}\0${isChorus ? 1 : 0}\0${state.notchLiveLyric.longLines || 'bloques'}`;
            if (isLateral) {
              renderLateralBarStage(leadEl, state.notchLiveLyric, { backing: false, center: true });
              if (bg) {
                renderLateralBarStage(bgEl, state.notchLiveLyric, { backing: true, center: true });
                stack.classList.add('has-bg');
              } else {
                clearLateralStage(bgEl);
                stack.classList.remove('has-bg');
              }
              lastNotchLyricTxt = lyKey;
            } else if (lastNotchLyricTxt !== lyKey) {
              const prevParts = lastNotchLyricTxt.split('\0');
              const prevLead = prevParts[0];
              const prevBg = prevParts[1] || '';
              const prevStyle = prevParts[2] || 'simple';
              const styleChanged = prevStyle !== lyStyle;
              const leadChanged = prevLead !== shownLead || styleChanged;
              const bgChanged = prevBg !== shownBg || styleChanged;
              if (leadChanged) {
                clearLateralStage(leadEl);
                if (lyStyle === 'cinetico') {
                  setNotchKinetic(leadEl, shownLead, { staggerMs: 48, maxWaveMs: 340, speed: 44, gap: 34 });
                } else if (lyStyle === 'sencillo') {
                  leadEl.classList.remove('is-swap', 'is-kinetic');
                  setNotchMarquee(leadEl, shownLead, 44, 34);
                } else {
                  setNotchMarquee(leadEl, shownLead, 44, 34);
                  if (!reducedMotion) {
                    leadEl.classList.remove('is-swap');
                    void leadEl.offsetWidth;
                    leadEl.classList.add('is-swap');
                  }
                }
              }
              if (shownBg) {
                if (bgChanged) {
                  clearLateralStage(bgEl);
                  if (lyStyle === 'cinetico') {
                    setNotchKinetic(bgEl, shownBg, { staggerMs: 38, maxWaveMs: 260, baseDelayMs: 65, speed: 40, gap: 28 });
                  } else {
                    setNotchMarquee(bgEl, shownBg, 40, 28);
                  }
                }
                stack.classList.add('has-bg');
              } else {
                clearLateralStage(bgEl);
                stack.classList.remove('has-bg');
              }
              lastNotchLyricTxt = lyKey;
            }
          } else {
            main.classList.remove('is-lyric-duet', 'is-lyric-chorus');
            lastNotchLyricTxt = '';
            const t = musicMod.cleanTrackText(state.music.titulo, false);
            const a = musicMod.cleanTrackText(state.music.artista || '', true).replace(/\s*-\s*Topic$/i, '').trim();
            const songLabel = a && !t.toLowerCase().includes(a.toLowerCase()) ? `${t} · ${a}` : t;
            if (lastNotchSongTxt !== songLabel) {
              lastNotchSongTxt = songLabel;
              setNotchMarquee(main, songLabel, 32, 36);
            }
          }
          eq.hidden = false;
        } else {
          setLyricMode(false);
          setBarArt(false);
          lastNotchLyricTxt = '';
          lastNotchSongTxt = '';
          main.classList.remove('is-marquee');
          const now = new Date();
          const hh = state.options.reloj_24h ? String(now.getHours()).padStart(2, '0') : String(now.getHours() % 12 || 12);
          const mm = String(now.getMinutes()).padStart(2, '0');
          const period = state.options.reloj_24h ? '' : (now.getHours() >= 12 ? 'pm' : 'am');
          const dayNum = String(now.getDate());
          const wk = new Intl.DateTimeFormat('es-MX', { weekday: 'short' }).format(now).replace(/\.$/, '').slice(0, 3);
          const clockSig = `${hh}:${mm}:${period}:${dayNum}:${wk}`;
          if (lastNotchClockSig !== clockSig) {
            lastNotchClockSig = clockSig;
            const wrap = make('span', 'nb-clock-wrap');
            const cal = make('span', 'nb-cal');
            cal.setAttribute('aria-hidden', 'true');
            cal.innerHTML = `<i class="nb-cal-top"></i><b>${dayNum}</b>`;
            const clk = make('span', 'nb-clock');
            clk.innerHTML = `${hh}<i class="nb-colon">:</i>${mm}${period ? `<em class="nb-period">${period}</em>` : ''}`;
            wrap.append(cal, clk);
            main.replaceChildren(wrap);
          }
          eq.hidden = true;
        }
        const isIdleClock = !showPreview && state.state !== 'escuchando' && state.state !== 'pensando' && state.state !== 'ejecutando' && state.state !== 'hablando' && !activeTimer && !playing;
        const wxTemp = (state.weather && typeof state.weather.temperatura === 'number') ? Math.round(state.weather.temperatura) : null;
        const wxCode = wxTemp !== null ? Number(state.weather.codigo || 0) : null;
        const wxDay = wxTemp !== null ? (state.weather.es_dia === false ? 0 : 1) : null;
        const bat = state.sysData?.bateria;
        const showSys = isIdleClock || wxTemp === null;
        const batPct = (showSys && bat?.presente && typeof bat.porcentaje === 'number') ? Math.max(0, Math.min(100, Math.round(bat.porcentaje))) : null;
        const batChg = batPct !== null ? (bat.cargando ? 1 : 0) : null;
        const cpuPct = (showSys && batPct === null && typeof state.sysData?.cpu?.porcentaje === 'number') ? Math.max(0, Math.min(100, Math.round(state.sysData.cpu.porcentaje))) : null;
        const metaSig = `${wxTemp}|${wxCode}|${wxDay}|${batPct}|${batChg}|${cpuPct}`;
        if (lastNotchMetaSig !== metaSig) {
          lastNotchMetaSig = metaSig;
          const partsMeta = [];
          if (wxTemp !== null) {
            const wChip = make('span', 'nb-chip nb-chip-wx');
            wChip.innerHTML = `${wxBarSvg(wxCode, wxDay === 1)}<span class="nb-wx-temp">${wxTemp}°</span>`;
            partsMeta.push(wChip);
          }
          if (batPct !== null) {
            const lvl = batChg ? 'is-chg' : (batPct <= 15 ? 'is-crit' : batPct <= 25 ? 'is-low' : 'is-ok');
            const bChip = make('span', `nb-chip nb-chip-bat ${lvl}`);
            const bolt = batChg ? '<svg class="nb-bat-bolt" viewBox="0 0 12 14" aria-hidden="true"><path d="M7.2 0.8 2 7.6h3.6L4.6 13.2 10 6.2H6.4Z"/></svg>' : '';
            bChip.innerHTML = `<i class="nb-bat-shell" aria-hidden="true"><b style="width:${Math.max(12, batPct)}%"></b>${bolt}</i><span class="nb-bat-pct">${batPct}%</span>`;
            partsMeta.push(bChip);
          } else if (cpuPct !== null) {
            const circ = 2 * Math.PI * 6;
            const off = (circ * (1 - cpuPct / 100)).toFixed(1);
            const cChip = make('span', 'nb-chip nb-chip-cpu');
            cChip.innerHTML = `<svg class="nb-cpu-ring" viewBox="0 0 16 16" aria-hidden="true"><circle class="nb-cpu-bg" cx="8" cy="8" r="6"/><circle class="nb-cpu-fg" cx="8" cy="8" r="6" stroke-dasharray="${circ.toFixed(1)}" stroke-dashoffset="${off}"/></svg><span>${cpuPct}%</span>`;
            partsMeta.push(cChip);
          }
          meta.replaceChildren(...partsMeta);
        }
      }

      function renderNotchShelf() {
        const mediaHost = $('notch-media');
        const agendaHost = $('notch-agenda');
        if (!mediaHost || !agendaHost) return;

        mediaHost.replaceChildren();
        const identified = state.options.mostrar_musica && state.music?.titulo;
        const playing = identified && state.music.estado === 'Playing';

        if (identified) {
          const cover = make('div', 'notch-cover');
          if (state.music.portada_rev && !demo) {
            const img = document.createElement('img');
            img.className = 'notch-cover-img';
            img.alt = '';
            img.src = `/musica/portada?v=${encodeURIComponent(state.music.portada_rev)}`;
            img.onerror = () => { cover.replaceChildren(musicMod.buildVinylSvg()); };
            cover.append(img);
            cover.classList.add('has-art');
          } else {
            cover.append(musicMod.buildVinylSvg());
          }
          const src = musicMod.sourceName(state.music.reproductor);

          const info = make('div', 'notch-track');
          let titleTxt = musicMod.cleanTrackText(state.music.titulo, false);
          let artistTxt = musicMod.cleanTrackText(state.music.artista || '', true).replace(/\s*-\s*Topic$/i, '').trim();
          if (titleTxt.includes(' - ')) {
            const idx = titleTxt.indexOf(' - ');
            const left = titleTxt.slice(0, idx).trim();
            const right = titleTxt.slice(idx + 3).trim();
            if (left.length >= 2 && right.length >= 2) {
              titleTxt = right;
              artistTxt = left;
            }
          }
          info.append(
            make('strong', 'notch-track-title', titleTxt),
            make('span', 'notch-track-artist', artistTxt || src || 'Reproduciendo')
          );

          const bars = make('div', 'notch-spec-bars');
          bars.setAttribute('aria-hidden', 'true');
          for (const h of [5, 9, 13, 16, 12, 18, 15, 11, 14, 16, 9, 5]) {
            const b = make('i');
            b.style.height = h + 'px';
            bars.append(b);
          }

          const ctrls = make('div', 'notch-ctrls');
          const mkBtn = (accion, label, svgPath, cls = '') => {
            const b = make('button', `notch-ctrl ${cls}`.trim());
            b.type = 'button';
            b.setAttribute('aria-label', label);
            b.title = label;
            b.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true">${svgPath}</svg>`;
            b.addEventListener('click', () => musicMod.sendMusicControl(accion, b));
            return b;
          };
          ctrls.append(
            mkBtn('previous', 'Anterior', '<path d="M18 19 8.5 12 18 5v14Z"/><rect x="5" y="5" width="2" height="14" rx="1"/>'),
            mkBtn('play-pause', playing ? 'Pausar' : 'Reproducir', playing ? '<rect x="6" y="4.5" width="4.2" height="15" rx="1.4"/><rect x="13.8" y="4.5" width="4.2" height="15" rx="1.4"/>' : '<path d="M7.5 4.5 19.5 12 7.5 19.5V4.5Z"/>', 'primary'),
            mkBtn('next', 'Siguiente', '<path d="M6 5 15.5 12 6 19V5Z"/><rect x="17" y="5" width="2" height="14" rx="1"/>')
          );
          const footRow = make('div', 'notch-media-foot');
          footRow.append(ctrls, bars);
          info.append(footRow);
          mediaHost.append(cover, info);
        } else {
          const idle = make('div', 'notch-idle-card');
          const now = new Date();
          const hm = new Intl.DateTimeFormat('es-MX', { hour: 'numeric', minute: '2-digit', hour12: !state.options.reloj_24h }).format(now);
          const rawDay = new Intl.DateTimeFormat('es-MX', { weekday: 'long', day: 'numeric', month: 'short' }).format(now).replace('.', '');
          const dayLong = rawDay ? rawDay.charAt(0).toUpperCase() + rawDay.slice(1) : '';
          idle.append(
            make('strong', 'notch-idle-time', hm),
            make('span', 'notch-idle-sub', dayLong)
          );
          const chips = make('div', 'notch-idle-chips');
          const btnTalk = make('button', 'notch-chip', 'Hablar');
          btnTalk.type = 'button';
          btnTalk.addEventListener('click', () => $('voice-button').click());
          const btnChat = make('button', 'notch-chip', 'Chat rápido');
          btnChat.type = 'button';
          btnChat.addEventListener('click', () => setNotchTab('chat'));
          chips.append(btnTalk, btnChat);
          idle.append(chips);
          mediaHost.append(idle);
        }
        mediaHost.classList.toggle('is-playing', Boolean(playing));
        if (musicMod.isSpecLive() && playing) mediaHost.classList.add('is-live-spectrum');

        agendaHost.replaceChildren();
        const today = new Date();
        const monthLabel = new Intl.DateTimeFormat('es-MX', { month: 'short' }).format(today).replace('.', '');
        const calTop = make('div', 'notch-cal-top');
        const monthCol = make('div', 'notch-cal-month');
        monthCol.append(make('strong', '', monthLabel), make('span', '', String(today.getFullYear())));

        const strip = make('div', 'notch-day-strip');
        const wdShort = ['dom', 'lun', 'mar', 'mié', 'jue', 'vie', 'sáb'];
        for (let off = -2; off <= 2; off++) {
          const d = new Date(today.getFullYear(), today.getMonth(), today.getDate() + off);
          const cell = make('button', 'notch-day' + (off === 0 ? ' is-today' : ''));
          cell.type = 'button';
          cell.append(make('span', '', wdShort[d.getDay()]), make('strong', '', String(d.getDate())));
          cell.addEventListener('click', () => {
            state.notchOpen = false;
            openPanel('agenda');
          });
          strip.append(cell);
        }
        calTop.append(monthCol, strip);

        const remWrap = make('div', 'notch-rem-box');
        if (state.agendaItems.length) {
          const first = state.agendaItems[0];
          const when = first.cuando ? new Date(first.cuando) : null;
          const hhmm = when && !Number.isNaN(when.getTime())
            ? new Intl.DateTimeFormat('es-MX', { hour: '2-digit', minute: '2-digit', hour12: !state.options.reloj_24h }).format(when)
            : '';
          const remRow = make('button', 'notch-rem-item');
          remRow.type = 'button';
          remRow.append(make('span', 'notch-rem-txt', first.mensaje || first.titulo || 'Recordatorio'));
          if (hhmm) remRow.append(make('span', 'notch-rem-time', hhmm));
          remRow.addEventListener('click', () => {
            state.notchOpen = false;
            openPanel('agenda');
          });
          remWrap.append(remRow);
        } else if (state.weather && typeof state.weather.temperatura === 'number') {
          const wxBtn = make('button', 'notch-rem-item');
          wxBtn.type = 'button';
          wxBtn.append(
            make('span', 'notch-rem-txt', `${shortCity(state.weather.ciudad)} · ${weatherMod.condition(state.weather.codigo)}`),
            make('span', 'notch-rem-time', `${Math.round(state.weather.temperatura)}°`)
          );
          wxBtn.addEventListener('click', () => setNotchTab('weather'));
          remWrap.append(wxBtn);
        } else {
          const emptyRow = make('button', 'notch-rem-item is-muted');
          emptyRow.type = 'button';
          emptyRow.append(make('span', 'notch-rem-txt', 'Sin pendientes próximos'));
          emptyRow.addEventListener('click', () => {
            state.notchOpen = false;
            openPanel('agenda');
          });
          remWrap.append(emptyRow);
        }

        agendaHost.append(calTop, remWrap);
        systemMod.renderNotchBattery();
      }

      function renderNotchChat() {
        const host = $('notch-view-chat');
        if (!host) return;
        const list = typeof getMessages === 'function' ? (getMessages() || []) : [];
        const lastAssist = [...list].reverse().find((m) => m.rol !== 'user');
        const lastUserMsg = [...list].reverse().find((m) => m.rol === 'user');
        const isThinking = state.state === 'pensando' || state.state === 'ejecutando';

        let form = $('notch-chat-form');
        let replyBox = $('notch-chat-reply');
        if (!form || !replyBox || !host.contains(form)) {
          host.replaceChildren();
          const topRow = make('div', 'nchat-top');
          replyBox = make('div', 'nchat-reply');
          replyBox.id = 'notch-chat-reply';
          topRow.append(replyBox, mkExpandInlineBtn('chat', 'Abrir conversación completa'));

          form = make('form', 'nchat-form');
          form.id = 'notch-chat-form';
          const input = make('input', 'nchat-input');
          input.id = 'notch-chat-input';
          input.type = 'text';
          input.placeholder = 'Escribe rápido a Taki…';
          input.maxLength = 600;
          input.autocomplete = 'off';
          const send = make('button', 'nchat-send');
          send.type = 'submit';
          send.setAttribute('aria-label', 'Enviar mensaje');
          send.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 19V5M6 11l6-6 6 6"/></svg>';
          form.append(input, send);
          form.addEventListener('submit', async (ev) => {
            ev.preventDefault();
            const val = input.value.trim();
            if (!val || typeof sendQuickMessage !== 'function') return;
            const ok = await sendQuickMessage(val, { openFullChat: false, controls: [send] });
            if (transport.isDisposed()) return;
            if (ok && input.value.trim() === val) input.value = '';
            renderNotchChat();
            input.focus();
          });
          host.append(topRow, form);
        }

        replyBox.replaceChildren();
        if (isThinking) {
          const pill = make('span', 'nchat-thinking');
          pill.innerHTML = '<span class="thinking-dots" aria-hidden="true"><i></i><i></i><i></i></span><span>Pensando respuesta…</span>';
          replyBox.append(pill);
        } else if (lastAssist && lastAssist.texto) {
          const prefix = make('span', 'nchat-who', 'Taki');
          const txt = make('p', 'nchat-text', lastAssist.texto);
          replyBox.append(prefix, txt);
        } else if (lastUserMsg && lastUserMsg.texto) {
          replyBox.append(make('span', 'nchat-who', 'Tú'), make('p', 'nchat-text', lastUserMsg.texto));
        } else {
          replyBox.append(make('span', 'nchat-who', 'Taki'), make('p', 'nchat-text is-muted', 'Escribe una idea o toca el micrófono sin salir del Notch.'));
        }
      }

      function setDjSub(next) {
        if (!['dj', 'lyrics'].includes(next)) return;
        state.djSub = next;
        if ($('dj-sub-main')) $('dj-sub-main').hidden = state.djSub !== 'dj';
        if ($('dj-sub-lyrics')) $('dj-sub-lyrics').hidden = state.djSub !== 'lyrics';
        document.querySelectorAll('[data-dj-sub]').forEach((b) => {
          const on = b.dataset.djSub === state.djSub;
          b.classList.toggle('active', on);
          b.setAttribute('aria-selected', String(on));
        });
        syncSharedWidgets();
        resize();
      }

      function syncSharedWidgets() {
        const expanded = island.classList.contains('expanded');
        const barPlay = state.options.vista === 'notch' && !state.notchOpen && !expanded && !!(state.options.mostrar_musica && state.music?.estado === 'Playing' && state.music?.titulo);
        lyrics?.setBarActive?.(barPlay);
        if (expanded) {
          if (['notifications', 'timers', 'notes'].includes(state.tab) && $('tools-panel')) tools?.show(state.tab, $('tools-panel'));
          else tools?.show(null);
          if (state.tab === 'dj' && state.djSub === 'lyrics' && $('dj-sub-lyrics')) {
            lyrics?.mountTo?.($('dj-sub-lyrics'));
            lyrics?.show(true);
          } else {
            lyrics?.show(false);
          }
          return;
        }
        if (state.options.vista === 'notch' && state.notchOpen) {
          if (state.notchTab === 'music' && $('notch-view-music')) {
            lyrics?.mountTo?.($('notch-view-music'));
            lyrics?.show(true);
          } else {
            lyrics?.show(false);
          }
          if (['notifications', 'timers', 'notes', 'settings'].includes(state.notchTab)) tools?.show(state.notchTab, $(`notch-view-${state.notchTab}`));
          else tools?.show(null);
          return;
        }
        lyrics?.show(false);
        tools?.show(null);
      }

      function syncNotchTabsUI(immediate = false) {
        const views = {
          home: $('notch-view-home'),
          weather: $('notch-view-weather'),
          system: $('notch-view-system'),
          chat: $('notch-view-chat'),
          music: $('notch-view-music'),
          notifications: $('notch-view-notifications'),
          timers: $('notch-view-timers'),
          notes: $('notch-view-notes'),
          settings: $('notch-view-settings'),
        };
        for (const [key, el] of Object.entries(views)) {
          if (el) el.hidden = key !== state.notchTab;
        }
        island.dataset.notchTab = state.notchTab;
        syncSharedWidgets();
        let activeNavBtn = null;
        document.querySelectorAll('#notch-shelf [data-notch-tab]').forEach((btn) => {
          const active = btn.dataset.notchTab === state.notchTab;
          btn.classList.toggle('active', active);
          btn.setAttribute('aria-selected', String(active));
          if (active && btn.closest('.notch-shelf-nav')) activeNavBtn = btn;
        });
        const instant = Boolean(immediate || !state.notchOpen || state.options.vista !== 'notch');
        const [title, hint] = NOTCH_TITLES[state.notchTab] || ['Inicio', ''];
        const titleEl = $('notch-section-title');
        const hintEl = $('notch-section-hint');
        if (titleEl) {
          if (root.TakiTextTransition?.transitionText) root.TakiTextTransition.transitionText(titleEl, title, { immediate: instant });
          else titleEl.textContent = title;
        }
        if (hintEl) {
          if (root.TakiTextTransition?.transitionText) root.TakiTextTransition.transitionText(hintEl, hint, { immediate: instant, mode: 'whole' });
          else hintEl.textContent = hint;
        }
        const navEl = document.querySelector('#notch-shelf .notch-shelf-nav');
        if (navEl) {
          root.TakiTextTransition?.syncTabIndicator?.(navEl, activeNavBtn, { variant: 'pill', immediate: instant });
        }
      }

      function setNotchTab(nextTab, animate = true) {
        if (!NOTCH_TAB_ORDER.includes(nextTab)) return;
        const changed = state.notchTab !== nextTab;
        state.notchTab = nextTab;
        syncNotchTabsUI(!animate);
        if (state.notchTab === 'home') {
          renderNotchShelf();
        } else if (state.notchTab === 'weather') {
          weatherMod.renderNotchWeather();
          if (!demo && !state.weather) weatherMod.readWeather();
        } else if (state.notchTab === 'system') {
          systemMod.renderNotchSystem();
        } else if (state.notchTab === 'chat') {
          renderNotchChat();
          transport.scheduleTimeout(() => {
            if (!document.activeElement?.closest?.('#notch-shelf .notch-shelf-nav')) {
              $('notch-chat-input')?.focus();
            }
          }, 40);
        }
        musicMod.syncSpectrum();
        systemMod.syncSystem();
        resize(true);
        if (animate && changed && !reducedMotion) {
          const activeView = $(`notch-view-${state.notchTab}`);
          if (activeView && root.gsap) {
            root.gsap.fromTo(
              activeView,
              { opacity: 0, y: 4 },
              { opacity: 1, y: 0, duration: 0.16, ease: 'power3.out', overwrite: 'auto', clearProps: 'transform,opacity' }
            );
          } else if (activeView?.animate) {
            activeView.animate(
              [{ opacity: 0, transform: 'translateY(4px)' }, { opacity: 1, transform: 'translateY(0)' }],
              { duration: 160, easing: 'cubic-bezier(0.22,1,0.36,1)' }
            );
          }
        }
      }

      function renderNotch() {
        if (state.options.vista !== 'notch') return;
        renderNotchBar();
        if (state.notchOpen) {
          syncNotchTabsUI();
          if (state.notchTab === 'home') renderNotchShelf();
          else if (state.notchTab === 'weather') weatherMod.renderNotchWeather();
          else if (state.notchTab === 'system') systemMod.renderNotchSystem();
          else if (state.notchTab === 'chat') renderNotchChat();
          systemMod.renderNotchBattery();
        }
        musicMod.syncSpectrum();
        systemMod.syncSystem();
      }

      function setNotchOpen(open) {
        if (state.options.vista !== 'notch' || island.classList.contains('expanded')) return;
        if (open) {
          if (state.notchOpen && !state.notchClosing) return;
          state.notchClosing = false;
          state.notchOpen = true;
          if (demo && !state.music) state.music = { titulo: 'Mariposas en el aire', artista: 'Álvaro Díaz', reproductor: 'Demostración', estado: 'Playing' };
          if (demo && !state.sysData) state.sysData = systemMod.demoSystem();
          renderDeckVisibility();
          setNotchTab(state.notchTab, false);
          systemMod.renderNotchBattery();
          resize(true);
          root.TakiMotion?.animateNotchShelf?.(true);
          if (!demo) {
            musicMod.readMusic();
            weatherMod.readWeather();
            if (!state.sysData) systemMod.readSystem();
          }
        } else {
          if (!state.notchOpen || state.notchClosing) return;
          const finish = () => {
            if (transport.isDisposed()) return;
            state.notchClosing = false;
            state.notchOpen = false;
            state.notchTab = 'home';
            systemMod.stopSystem();
            renderDeckVisibility();
            lastNotchSongTxt = '';
            lastNotchLyricTxt = '';
            renderNotchBar();
            if (island.contains(document.activeElement)) document.activeElement?.blur?.();
            resize(true);
          };
          if (root.TakiMotion?.animateNotchShelf && !reducedMotion) {
            state.notchClosing = true;
            root.TakiMotion.animateNotchShelf(false, finish);
          } else {
            finish();
          }
        }
      }

      if (demo) {
        root.TakiDemoLyrics = Object.freeze({
          setState(opts = {}) {
            if (opts.vista) applyOptions({ ...state.options, vista: opts.vista });
            if (opts.card && state.options.vista === 'panorama') setCard(opts.card);
            if (typeof opts.notchOpen === 'boolean' && state.options.vista === 'notch') {
              state.notchOpen = opts.notchOpen;
              if (opts.notchTab) state.notchTab = opts.notchTab;
              renderNotch();
            }
            if (opts.track) {
              state.music = opts.track;
              state.lastMusicKey = musicMod.musicKey(state.music);
              musicMod.renderCompactMusic();
            }
            if (opts.lyrics) lyrics?.setDemoData?.(opts.track || state.music, opts.lyrics);
            renderHeader();
            if (state.options.vista === 'notch') renderNotchBar();
            if (state.options.vista === 'panorama') renderPanoramaLyric();
            if (state.options.vista === 'esencial') renderEsencialLyric();
          },
        });
      }

      // Enlaces de formularios y navegación (todos gestionados por transport para limpieza en dispose)
      transport.listen($('appearance-form'), 'input', () => {
        state.dirty = true;
        state.appearanceRevision += 1;
        applyOptions(fromControls());
      });
      transport.listen($('appearance-form'), 'submit', (event) => {
        event.preventDefault();
        const next = fromControls();
        const revision = ++state.appearanceRevision;
        state.dirty = true;
        action('appearance-save', async () => {
          const result = demo ? next : await request('/apariencia', next);
          if (transport.isDisposed()) return;
          if (state.appearanceRevision === revision) {
            state.dirty = false;
            applyOptions(result);
          }
          notice(demo ? 'Demostración: diseño aplicado a esta ventana.' : 'Diseño guardado.');
        }, [$('appearance-save')]);
      });

      agendaMod.bindCalendarControls();
      weatherMod.bindWeatherForm();

      transport.listen(document, 'visibilitychange', () => {
        musicMod.syncSpectrum();
        systemMod.syncSystem();
      });

      transport.listen(island, 'wheel', (event) => {
        if (state.options.vista !== 'panorama' || island.classList.contains('expanded') || event.ctrlKey || event.metaKey) return;
        const delta = (Math.abs(event.deltaY) >= Math.abs(event.deltaX) ? event.deltaY : event.deltaX) * (event.deltaMode === 1 ? 16 : 1);
        if (!delta) return;
        event.preventDefault();
        const now = performance.now();
        const cooldown = island.dataset.cardFx === 'tarjetas_3d' ? 400 : 240;
        if (now - lastWheel < cooldown) return;
        if (Math.sign(delta) !== Math.sign(wheelDistance)) wheelDistance = 0;
        wheelDistance += delta;
        if (Math.abs(wheelDistance) < 42) return;
        lastWheel = now;
        nextCard(wheelDistance > 0 ? 1 : -1);
        wheelDistance = 0;
      }, { passive: false });

      transport.listen(island, 'keydown', (event) => {
        if (state.options.vista !== 'panorama' || island.classList.contains('expanded') || event.target.closest('input,select,textarea,[contenteditable=true]')) return;
        if (event.key === 'PageDown' || event.key === 'PageUp') {
          event.preventDefault();
          nextCard(event.key === 'PageDown' ? 1 : -1);
        }
      });

      document.querySelectorAll('#compact-navigation [data-card]').forEach((button) => {
        transport.listen(button, 'click', () => {
          const dir = Math.sign(CARDS.indexOf(button.dataset.card) - CARDS.indexOf(state.card)) || 1;
          setCard(button.dataset.card, dir);
        });
      });

      transport.listen($('compact-open'), 'click', () => openPanel({ reloj: 'chat', clima: 'weather', agenda: 'agenda', musica: 'dj' }[state.card]));
      transport.listen($('compact-expand'), 'click', () => openPanel({ reloj: 'chat', clima: 'weather', agenda: 'agenda', musica: 'dj' }[state.card]));
      transport.listen($('compact-footnote'), 'click', () => {
        if ($('compact-footnote').classList.contains('is-live-lyric')) {
          openPanel('dj');
          document.querySelector('[data-dj-sub="lyrics"]')?.click();
        }
      });
      transport.listen($('compact-voice'), 'click', () => $('voice-button').click());

      transport.listen($('notch-bar-toggle'), 'click', () => {
        const preview = !!state.notchPreview;
        setNotchOpen(true);
        if (preview) setNotchTab('notifications');
      });
      transport.listen($('notch-shelf-close'), 'click', () => setNotchOpen(false));
      transport.listen($('notch-shelf-expand'), 'click', () => {
        const map = { home: 'chat', chat: 'chat', music: 'dj', weather: 'weather', system: 'system', notifications: 'notifications', timers: 'timers', notes: 'notes', settings: 'appearance' };
        const dest = map[state.notchTab] || 'chat';
        state.notchOpen = false;
        openPanel(dest);
      });
      document.querySelectorAll('[data-dj-sub]').forEach((btn) => {
        transport.listen(btn, 'click', () => setDjSub(btn.dataset.djSub || 'dj'));
      });
      transport.listen($('notch-bar-mic'), 'click', () => $('voice-button').click());
      transport.listen($('notch-shelf-mic'), 'click', () => $('voice-button').click());
      document.querySelectorAll('#notch-shelf [data-notch-tab]').forEach((btn) => {
        transport.listen(btn, 'click', () => {
          const target = btn.dataset.notchTab || 'home';
          if (target === 'home' && state.notchTab === 'home') {
            setNotchOpen(false);
            return;
          }
          setNotchTab(target, true);
        });
      });
      document.querySelectorAll('[data-notch-open]').forEach((btn) => {
        transport.listen(btn, 'click', () => {
          const dest = btn.dataset.notchOpen || 'appearance';
          state.notchOpen = false;
          openPanel(dest);
        });
      });

      transport.listen(document.querySelector('#notch-shelf .notch-shelf-head'), 'wheel', (event) => {
        if (state.options.vista !== 'notch' || !state.notchOpen || island.classList.contains('expanded') || event.ctrlKey || event.metaKey) return;
        const delta = (Math.abs(event.deltaY) >= Math.abs(event.deltaX) ? event.deltaY : event.deltaX) * (event.deltaMode === 1 ? 16 : 1);
        if (!delta) return;
        event.preventDefault();
        const now = Date.now();
        if (now - notchWheelAt < 180) return;
        notchWheelAt = now;
        const idx = NOTCH_TAB_ORDER.indexOf(state.notchTab);
        const step = delta > 0 ? 1 : -1;
        const next = NOTCH_TAB_ORDER[(idx + step + NOTCH_TAB_ORDER.length) % NOTCH_TAB_ORDER.length];
        setNotchTab(next, true);
      }, { passive: false });

      transport.listen(document.querySelector('#notch-shelf .notch-shelf-nav'), 'keydown', (event) => {
        if (!['ArrowRight', 'ArrowLeft', 'Home', 'End'].includes(event.key)) return;
        const tabs = [...document.querySelectorAll('#notch-shelf .notch-shelf-nav [data-notch-tab]')];
        const idx = tabs.indexOf(document.activeElement);
        if (idx < 0) return;
        event.preventDefault();
        const next = event.key === 'Home' ? 0 : event.key === 'End' ? tabs.length - 1 : (idx + (event.key === 'ArrowRight' ? 1 : -1) + tabs.length) % tabs.length;
        tabs[next].focus();
        setNotchTab(tabs[next].dataset.notchTab || 'home', true);
        tabs[next].scrollIntoView({ block: 'nearest', inline: 'nearest' });
      });

      // Intervalos de fondo gestionados por transporte
      transport.setInterval('clock', renderHeader, 1000);
      transport.setInterval('music', musicMod.readMusic, 1800);
      transport.setInterval('notchSys', () => {
        if (state.options.vista === 'notch' && !state.notchOpen && !document.hidden && !demo) {
          systemMod.readSystem();
        }
      }, 20000);

      copyAvatar();
      renderDeckVisibility();
      if (demo) state.weather = weatherMod.demoWeather();
      applyOptions(DEFAULTS);
      weatherMod.renderWeather();

      return {
        get collapsedWidth() {
          if (state.options.vista === 'notch') return state.notchOpen ? 548 : (island.classList.contains('has-notch-lyric') ? 348 : 268);
          return state.options.vista === 'panorama' ? 396 : 304;
        },
        get notchOpen() {
          return state.options.vista === 'notch' && state.notchOpen;
        },
        closeNotch() {
          if (state.options.vista === 'notch' && state.notchOpen) setNotchOpen(false);
        },
        messagesChanged() {
          if (state.options.vista === 'notch' && state.notchOpen && state.notchTab === 'chat') renderNotchChat();
        },
        async load() {
          if (demo || transport.isDisposed()) return;
          const token = transport.begin('load');
          const result = await request('/apariencia');
          if (!token.isCurrent()) return;
          if (!state.dirty) {
            applyOptions(result);
            await musicMod.readMusic();
            if (!token.isCurrent()) return;
            await weatherMod.readWeather();
            if (!token.isCurrent()) return;
            await systemMod.readSystem();
          }
        },
        tabChanged(value) {
          state.tab = value;
          if (state.tab === 'weather') {
            if (demo) weatherMod.renderWeather();
            else weatherMod.readWeather();
          } else {
            weatherMod.stopWeather();
          }
          syncSharedWidgets();
          systemMod.syncSystem();
        },
        stateChanged(next, nextState) {
          state.payload = next;
          state.state = nextState;
          if (['clima', 'agenda', 'recordatorio', 'musica'].includes(nextState)) {
            setCard({ clima: 'clima', agenda: 'agenda', recordatorio: 'agenda', musica: 'musica' }[nextState]);
          }
          if (demo && state.state === 'musica') {
            state.music = { titulo: 'Mariposas en el aire', artista: 'Álvaro Díaz', estado: 'Playing' };
          }
          if (state.options.vista === 'notch' && state.notchOpen && !island.classList.contains('expanded')) {
            const notchMap = { clima: 'weather', musica: 'music', recordatorio: 'notifications' };
            if (notchMap[nextState] && state.notchTab !== notchMap[nextState]) {
              setNotchTab(notchMap[nextState], true);
            }
          }
          renderHeader();
          if (state.options.vista === 'notch') renderNotch();
        },
        renderCalendar(rem) {
          const out = agendaMod.renderCalendar(rem);
          if (state.options.vista === 'notch' && state.notchOpen && state.notchTab === 'home') {
            renderNotchShelf();
          }
          return out;
        },
        expansionChanged() {
          if (island.classList.contains('expanded')) state.notchOpen = false;
          renderDeckVisibility();
          if (state.options.vista === 'notch') renderNotch();
          syncSharedWidgets();
          musicMod.syncSpectrum();
          systemMod.syncSystem();
        },
        dispose() {
          transport.dispose();
          root.TakiTextTransition?.cancelAll?.();
          lyrics?.dispose();
          tools?.dispose();
          musicMod.stopSpectrum();
          systemMod.stopSystem();
        },
      };
    },
  });
})(typeof globalThis !== 'undefined' ? globalThis : window);
