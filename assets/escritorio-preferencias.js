(() => {
  'use strict';
  const demo = new URLSearchParams(location.search).get('demo') === '1';
  const defaults = {
    vista: 'isla',
    activacion: 'atajo',
    respuesta_en: 'ambos',
    mostrar_al_escuchar: true,
    iniciar_minimizado: false,
    cerrar_al_clic_fuera: false,
    pantalla: 0,
    posicion: 'centrada',
    posicion_x: 0,
    posicion_y: 12,
    microfono: '',
    microfono_ganancia: 100,
    microfono_sensibilidad: 50,
    oido_perfil: 'auto',
    cancelacion_eco: false,
    atenuacion_escucha: 20,
    confirmacion_rapida: 'sonido',
  };
  let widget;

  function mount() {
    const host = document.getElementById('permissions-panel') || document.getElementById('settings-panel');
    if (!host) return;
    const container = host.querySelector('#sp-scroll') || host;
    if (widget) {
      if (!container.contains(widget)) container.append(widget);
      return;
    }
    const node = document.createElement('taki-escritorio');
    widget = node;
    container.append(node);
    const root = node.attachShadow({ mode: 'open' });
    root.innerHTML = `
      <link rel="stylesheet" href="/assets/escritorio-preferencias.css">
      <style>
        :host { margin-top: 4px !important; }
        [hidden] { display: none !important; }
        section { border-top: 0; padding: 2px 0 8px; display: flex; flex-direction: column; gap: 10px; }
        :host([data-section="general"]) .sec-mic { display: none !important; }
        :host([data-section="mic"]) .sec-general { display: none !important; }
        .sec-group { display: flex; flex-direction: column; gap: 10px; }
        .card {
          padding: 12px 13px;
          border-radius: 15px;
          background: var(--it-surface-2, var(--surface-2, #23262d));
          border: 1px solid var(--it-border, var(--rule, var(--line, rgba(255,255,255,.1))));
          display: flex;
          flex-direction: column;
          gap: 10px;
        }
        .sub-label {
          font-size: 10.5px;
          font-weight: 700;
          letter-spacing: .05em;
          text-transform: uppercase;
          color: var(--it-ink-3, var(--muted, #8c96a4));
          margin: 0;
        }
        .mode-grid {
          display: grid;
          grid-template-columns: 1fr 1fr;
          gap: 7px;
        }
        .mode-card {
          display: flex;
          align-items: center;
          gap: 9px;
          width: 100%;
          text-align: left;
          padding: 9px 10px;
          border-radius: 12px;
          background: var(--it-surface, var(--surface, rgba(255,255,255,.04)));
          color: var(--it-ink, var(--ink, #eef2f6));
          border: 1.5px solid var(--it-border, var(--rule, var(--line, rgba(255,255,255,.10))));
          cursor: pointer;
          transition: background 150ms, border-color 150ms, transform 120ms;
          min-height: 48px;
        }
        .mode-card:hover { border-color: var(--it-accent, var(--accent, #1d74f5)); }
        .mode-card:active { transform: scale(0.98); }
        .mode-card[aria-pressed="true"] {
          background: var(--it-accent-soft, rgba(29,116,245,.18));
          border-color: var(--it-accent, var(--accent, #1d74f5));
        }
        .mode-ico {
          width: 28px;
          height: 28px;
          border-radius: 8px;
          display: grid;
          place-items: center;
          background: var(--it-surface-2, rgba(255,255,255,.06));
          color: var(--it-ink-2, var(--ink-2, #b4bcc6));
          flex: none;
        }
        .mode-card[aria-pressed="true"] .mode-ico {
          background: var(--it-accent, var(--accent, #1d74f5));
          color: var(--it-on-accent, var(--accent-ink, #ffffff));
        }
        .mode-ico svg {
          width: 15px; height: 15px; fill: none; stroke: currentColor;
          stroke-width: 1.8; stroke-linecap: round; stroke-linejoin: round;
        }
        .mode-txt { display: flex; flex-direction: column; gap: 1px; min-width: 0; }
        .mode-txt strong { font-size: 12px; font-weight: 600; color: var(--it-ink, var(--ink, #eef2f6)); }
        .mode-txt span { font-size: 10px; color: var(--it-ink-3, var(--muted, #9aa3ae)); line-height: 1.25; }
        .mic-seg {
          display: grid;
          grid-template-columns: repeat(3, 1fr);
          gap: 5px;
          padding: 3px;
          border-radius: 12px;
          background: var(--it-surface, rgba(255,255,255,.04));
          border: 1px solid var(--it-border, var(--rule, rgba(255,255,255,.1)));
        }
        .mic-btn {
          width: 100%;
          justify-self: stretch;
          text-align: center;
          padding: 6px 6px;
          border-radius: 9px;
          background: transparent;
          color: var(--it-ink-2, var(--ink-2, var(--muted, #b4bcc6)));
          border: 0;
          font-size: 11.5px;
          font-weight: 600;
          min-height: 30px;
          transition: background 140ms, color 140ms;
        }
        .mic-btn:hover { color: var(--it-ink, #eef2f6); }
        .mic-btn[aria-pressed="true"] {
          background: var(--it-accent, var(--accent, #1d74f5));
          color: var(--it-on-accent, var(--accent-ink, #ffffff));
        }
        .switch-list {
          display: flex;
          flex-direction: column;
        }
        .sw-row {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 12px;
          padding: 7px 0;
          cursor: pointer;
          border-bottom: 1px solid color-mix(in srgb, var(--it-border, rgba(255,255,255,.1)) 65%, transparent);
        }
        .sw-row:first-child { padding-top: 2px; }
        .sw-row:last-child { padding-bottom: 2px; border-bottom: 0; }
        .sw-copy { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
        .sw-copy strong { font-size: 12px; font-weight: 550; color: var(--it-ink, var(--ink, #eef2f6)); }
        .sw-copy span { font-size: 10.5px; color: var(--it-ink-3, var(--muted, #8c96a4)); line-height: 1.32; }
        .aec-switch { position: relative; flex: none; width: 36px; height: 21px; }
        .aec-switch input { position: absolute; opacity: 0; inset: 0; margin: 0; cursor: pointer; }
        .aec-track {
          display: block; width: 36px; height: 21px; border-radius: 999px;
          background: var(--it-border, var(--rule, rgba(255,255,255,.22)));
          transition: background 160ms ease;
        }
        .aec-track::after {
          content: ''; position: absolute; top: 2.5px; left: 2.5px; width: 16px; height: 16px;
          border-radius: 50%; background: #ffffff; box-shadow: 0 1px 3px rgba(0,0,0,.28);
          transition: transform 180ms cubic-bezier(0.22, 1, 0.36, 1);
        }
        .aec-switch input:checked + .aec-track { background: var(--it-accent, var(--accent, #1d74f5)); }
        .aec-switch input:checked + .aec-track::after { transform: translateX(15px); }
        .aec-switch input:disabled + .aec-track { opacity: 0.45; }
        details.ep-disclosure {
          border-radius: 15px;
          background: var(--it-surface-2, var(--surface-2, #23262d));
          border: 1px solid var(--it-border, var(--rule, var(--line, rgba(255,255,255,.1))));
          overflow: hidden;
        }
        details.ep-disclosure > summary {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 10px;
          padding: 11px 13px;
          cursor: pointer;
          list-style: none;
          user-select: none;
        }
        details.ep-disclosure > summary::-webkit-details-marker { display: none; }
        details.ep-disclosure > summary > span {
          font-size: 12px;
          font-weight: 600;
          color: var(--it-ink, #eef2f6);
        }
        details.ep-disclosure > summary > small {
          margin-left: auto;
          font-size: 10.5px;
          color: var(--it-ink-3, #8c96a4);
        }
        details.ep-disclosure > summary::after {
          content: '›';
          font-size: 15px;
          line-height: 1;
          color: var(--it-ink-3, #8c96a4);
          transition: transform 160ms ease;
        }
        details.ep-disclosure[open] > summary::after {
          transform: rotate(90deg);
        }
        .ep-disclosure-body {
          padding: 0 13px 12px;
          display: flex;
          flex-direction: column;
          gap: 10px;
          border-top: 1px solid color-mix(in srgb, var(--it-border, rgba(255,255,255,.1)) 55%, transparent);
          padding-top: 10px;
        }
        .ext-desc { margin: 0; font-size: 11px; color: var(--it-ink-2, var(--muted, #9aa3ae)); line-height: 1.4; }
        .ext-btns { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; }
        .ext-btn {
          width: 100%;
          justify-self: stretch;
          padding: 8px 10px;
          border-radius: 999px;
          background: var(--it-surface, rgba(255,255,255,.06));
          color: var(--it-ink, #eef2f6);
          border: 1px solid var(--it-border, rgba(255,255,255,.14));
          font-size: 11.5px;
          font-weight: 600;
          min-height: 32px;
        }
        .ext-btn.primary {
          background: var(--it-accent, var(--accent, #1d74f5));
          color: var(--it-on-accent, #ffffff);
          border-color: transparent;
        }
        .ext-status { margin: 0; font-size: 11px; color: var(--it-accent-2, #7db6ff); line-height: 1.4; }
        .pos-seg { display: grid; grid-template-columns: 1fr 1fr; gap: 5px; padding: 3px; border-radius: 12px; background: var(--it-surface, rgba(255,255,255,.04)); border: 1px solid var(--it-border, rgba(255,255,255,.1)); }
        .pos-row { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; align-items: end; }
        .pos-row label, .field { display: grid; gap: 5px; font-size: 11px; color: var(--it-ink-2, var(--muted, #9aa3ae)); }
        .pos-row input[type="number"], input[type="password"], input[type="text"], select {
          width: 100%;
          padding: 7px 9px;
          border-radius: 9px;
          background: var(--it-surface, var(--surface-2, rgba(255,255,255,.06)));
          color: var(--it-ink, var(--ink, #eef2f6));
          border: 1px solid var(--it-border, var(--rule, rgba(255,255,255,.14)));
          font: inherit;
          font-size: 12px;
        }
        .conn-block {
          display: flex;
          flex-direction: column;
          gap: 7px;
          padding-top: 8px;
          border-top: 1px solid color-mix(in srgb, var(--it-border, rgba(255,255,255,.1)) 55%, transparent);
        }
        .conn-block:first-child { padding-top: 0; border-top: 0; }
        .conn-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
        .conn-head strong { font-size: 12px; font-weight: 600; color: var(--it-ink, #eef2f6); }
        .conn-badge {
          font-size: 10px; font-weight: 600; padding: 2px 7px; border-radius: 999px;
          background: var(--it-surface, rgba(255,255,255,.06));
          color: var(--it-ink-3, #8c96a4);
          border: 1px solid var(--it-border, rgba(255,255,255,.1));
        }
        .conn-badge.is-on {
          color: #34d399;
          border-color: rgba(52, 211, 153, 0.35);
          background: rgba(52, 211, 153, 0.12);
        }
        .conn-btns { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 2px; }
        .conn-status { margin: 0; font-size: 11px; line-height: 1.4; color: var(--it-accent-2, #7db6ff); }
        .conn-status.is-err { color: #f87171; }
        .conn-status:empty { display: none; }
        select option, select optgroup {
          background-color: var(--it-surface-2, var(--surface-2, #1c1d22));
          color: var(--it-ink, var(--ink, #eef2f6));
        }
        .mic-dev-row { display: grid; grid-template-columns: 1fr auto; gap: 6px; align-items: center; }
        .mic-refresh {
          width: 34px; height: 34px; min-height: 34px; padding: 0; border-radius: 9px;
          display: grid; place-items: center;
          background: var(--it-surface, rgba(255,255,255,.06));
          color: var(--it-ink, #eef2f6);
          border: 1px solid var(--it-border, rgba(255,255,255,.14));
          font-size: 14px;
        }
        .slider-row { display: grid; gap: 4px; }
        .slider-head { display: flex; justify-content: space-between; align-items: center; font-size: 11px; color: var(--it-ink-2, #9aa3ae); }
        .slider-head strong { color: var(--it-ink, #eef2f6); font-weight: 600; font-size: 11px; }
        input[type="range"] { width: 100%; accent-color: var(--it-accent, #1d74f5); cursor: pointer; }
        .mic-test-row { display: flex; align-items: center; gap: 8px; }
        .mic-test-btn {
          padding: 6px 12px; min-height: 30px; border-radius: 999px; font-size: 11.5px; font-weight: 600;
          background: var(--it-surface, rgba(255,255,255,.06));
          color: var(--it-ink, #eef2f6);
          border: 1px solid var(--it-border, rgba(255,255,255,.14));
          flex: none;
        }
        .mic-meter {
          flex: 1; height: 7px; border-radius: 999px; overflow: hidden;
          background: var(--it-surface, rgba(255,255,255,.08));
          border: 1px solid var(--it-border, rgba(255,255,255,.1));
        }
        .mic-meter-fill {
          height: 100%; width: 0%; border-radius: 999px;
          background: var(--it-accent, #1d74f5);
          transition: width 160ms ease-out;
        }
        .mic-test-msg { margin: 0; font-size: 11px; color: var(--it-ink-2, #9aa3ae); }
        .mic-test-msg:empty { display: none; }
        .mic-meta { margin: 2px 0 0; font-size: 10.5px; color: var(--it-ink-3, #8c96a4); line-height: 1.35; }
        .guide-box {
          padding: 9px 10px;
          border-radius: 10px;
          background: color-mix(in srgb, var(--it-accent, var(--accent, #1d74f5)) 8%, var(--it-surface, rgba(255,255,255,.03)));
          border: 1px solid color-mix(in srgb, var(--it-accent, var(--accent, #1d74f5)) 24%, transparent);
          display: flex;
          flex-direction: column;
          gap: 5px;
          font-size: 11px;
          line-height: 1.42;
          color: var(--it-ink-2, var(--muted, #b8c2cf));
        }
        .guide-box strong { color: var(--it-ink, var(--ink, #eef2f6)); font-weight: 620; }
        .guide-box ol { margin: 0; padding-left: 17px; display: flex; flex-direction: column; gap: 3px; }
        .ext-link {
          color: var(--it-accent-2, var(--accent, #6ea8ff));
          text-decoration: underline;
          text-underline-offset: 2px;
          font-weight: 560;
        }
        .ext-link:hover { opacity: 0.85; }
        .quick-links { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 2px; }
        .quick-link-pill {
          display: inline-flex;
          align-items: center;
          gap: 4px;
          padding: 4px 9px;
          border-radius: 999px;
          font-size: 10.5px;
          font-weight: 600;
          text-decoration: none;
          color: var(--it-accent-2, var(--accent, #6ea8ff));
          background: color-mix(in srgb, var(--it-accent, var(--accent, #1d74f5)) 12%, transparent);
          border: 1px solid color-mix(in srgb, var(--it-accent, var(--accent, #1d74f5)) 28%, transparent);
        }
        .quick-link-pill:hover {
          background: color-mix(in srgb, var(--it-accent, var(--accent, #1d74f5)) 22%, transparent);
        }
        .status { margin: 0; min-height: 14px; }
        .status:empty { display: none; }
      </style>
      <section aria-label="General y micrófono">
        <div class="sec-group sec-general">
          <div class="card">
            <div class="sub-label">Vista activa</div>
            <div class="mode-grid" role="group" aria-label="Vista activa">
              <button type="button" class="mode-card" data-vista="isla" aria-pressed="false">
                <span class="mode-ico"><svg viewBox="0 0 24 24"><rect x="3" y="7" width="18" height="10" rx="5"/><circle cx="9" cy="12" r="2"/></svg></span>
                <span class="mode-txt"><strong>Isla</strong><span>Flotante · oculta escritorio</span></span>
              </button>
              <button type="button" class="mode-card" data-vista="escritorio" aria-pressed="false">
                <span class="mode-ico"><svg viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/></svg></span>
                <span class="mode-txt"><strong>Escritorio</strong><span>Ventana 3D · oculta isla</span></span>
              </button>
              <button type="button" class="mode-card" data-vista="ambos" aria-pressed="false">
                <span class="mode-ico"><svg viewBox="0 0 24 24"><rect x="2" y="4" width="12" height="9" rx="2"/><rect x="10" y="12" width="12" height="8" rx="4"/></svg></span>
                <span class="mode-txt"><strong>Ambos</strong><span>Las 2 vistas · 1 motor</span></span>
              </button>
              <button type="button" class="mode-card" data-vista="fondo" aria-pressed="false">
                <span class="mode-ico"><svg viewBox="0 0 24 24"><path d="M4 17h16M7 12h10M10 7h4"/></svg></span>
                <span class="mode-txt"><strong>Bandeja</strong><span>Oculto en 2.º plano</span></span>
              </button>
            </div>
            <div id="resp-wrap" hidden>
              <div class="sub-label" style="margin-bottom:6px;">Al responder (con ambas abiertas)</div>
              <div class="mic-seg" role="group" aria-label="Dónde destacar respuestas">
                <button type="button" class="mic-btn" data-resp="ambos" aria-pressed="false">Ambas</button>
                <button type="button" class="mic-btn" data-resp="isla" aria-pressed="false">Isla</button>
                <button type="button" class="mic-btn" data-resp="escritorio" aria-pressed="false">Escritorio</button>
              </div>
            </div>
          </div>

          <div class="card">
            <div class="sub-label">Comportamiento</div>
            <div class="switch-list">
              <label class="sw-row">
                <span class="sw-copy"><strong>Contraer al clic fuera</strong><span>Oculta la isla expandida al cambiar de ventana.</span></span>
                <span class="aec-switch"><input type="checkbox" name="cerrar_al_clic_fuera"><span class="aec-track" aria-hidden="true"></span></span>
              </label>
              <label class="sw-row">
                <span class="sw-copy"><strong>Mostrar al escucharme</strong><span>Trae la ventana al frente cuando detecta tu voz.</span></span>
                <span class="aec-switch"><input type="checkbox" name="mostrar_al_escuchar"><span class="aec-track" aria-hidden="true"></span></span>
              </label>
              <label class="sw-row">
                <span class="sw-copy"><strong>Iniciar en bandeja</strong><span>Arranca en segundo plano sin abrir ventana.</span></span>
                <span class="aec-switch"><input type="checkbox" name="iniciar_minimizado"><span class="aec-track" aria-hidden="true"></span></span>
              </label>
            </div>
          </div>

          <details class="ep-disclosure">
            <summary><span>Posición de la isla</span><small>Monitor y ubicación</small></summary>
            <div class="ep-disclosure-body">
              <div class="pos-seg" role="group" aria-label="Ubicación de la isla">
                <button type="button" class="mic-btn" data-pos="centrada" aria-pressed="false">Arriba al centro</button>
                <button type="button" class="mic-btn" data-pos="manual" aria-pressed="false">Posición manual</button>
              </div>
              <label class="field">Monitor
                <select name="pantalla" aria-label="Monitor de la isla">
                  <option value="0">Pantalla principal (1)</option>
                  <option value="1">Pantalla secundaria (2)</option>
                  <option value="2">Pantalla 3</option>
                </select>
              </label>
              <div class="pos-row" id="pos-xy" hidden>
                <label>Posición X (px)<input type="number" name="posicion_x" min="0" max="15000" step="10"></label>
                <label>Posición Y (px)<input type="number" name="posicion_y" min="0" max="15000" step="10"></label>
              </div>
            </div>
          </details>

          <details class="ep-disclosure" id="ep-ia">
            <summary><span>Inteligencia artificial</span><small id="ia-summary">Gemini / Ollama</small></summary>
            <div class="ep-disclosure-body">
              <p class="ext-desc">Solo necesitas conectar tu IA para conversar. Las voces en español y el reconocimiento de voz ya funcionan sin clave.</p>
              <div class="conn-block">
                <div class="conn-head"><strong>Proveedor de IA</strong><span class="conn-badge" id="ia-badge">Sin configurar</span></div>
                <label class="field">Motor
                  <select id="ia-provider" aria-label="Proveedor de inteligencia artificial">
                    <option value="gemini">Gemini · clave API gratuita (recomendado)</option>
                    <option value="ollama">Ollama · 100% local en tu equipo</option>
                  </select>
                </label>
                <div class="guide-box" id="ia-guide-gemini">
                  <strong>Cómo conseguir tu clave de Gemini (gratis):</strong>
                  <ol>
                    <li>Abre <a class="ext-link" href="https://aistudio.google.com/apikey" target="_blank" rel="noopener noreferrer">Google AI Studio ↗</a> con tu cuenta de Google.</li>
                    <li>Pulsa <strong>Create API key</strong> y copia la clave (empieza con <code>AIza...</code>).</li>
                    <li>Pégala aquí abajo y pulsa <strong>Guardar IA</strong>.</li>
                  </ol>
                </div>
                <div class="guide-box" id="ia-guide-ollama" hidden>
                  <strong>Cómo usar Ollama local (sin internet):</strong>
                  <ol>
                    <li>Descarga e instala Ollama desde <a class="ext-link" href="https://ollama.com/download" target="_blank" rel="noopener noreferrer">ollama.com/download ↗</a>.</li>
                    <li>En tu terminal descarga un modelo, por ejemplo: <code>ollama pull qwen2.5:7b</code>.</li>
                    <li>Deja la dirección local y pulsa <strong>Guardar IA</strong>.</li>
                  </ol>
                </div>
                <label class="field" id="ia-key-wrap">Clave API de Gemini
                  <input type="password" id="ia-key" autocomplete="off" maxlength="512" placeholder="Pega tu clave de aistudio.google.com/apikey">
                </label>
                <label class="field">Modelo
                  <input type="text" id="ia-model" autocomplete="off" maxlength="100" placeholder="gemini-3.5-flash-lite">
                </label>
                <label class="field" id="ia-ollama-wrap" hidden>Dirección local de Ollama
                  <input type="text" id="ia-ollama-url" autocomplete="off" maxlength="120" placeholder="http://localhost:11434">
                </label>
                <p class="mic-meta" id="ia-hint">Tu clave se guarda cifrada en el almacén seguro del sistema y nunca se exporta ni se sube a internet.</p>
                <div class="conn-btns">
                  <button type="button" class="ext-btn primary" id="ia-save">Guardar IA</button>
                  <button type="button" class="ext-btn" id="ia-clear" hidden>Quitar clave</button>
                </div>
                <p class="conn-status" id="ia-status" role="status" aria-live="polite"></p>
              </div>
              <div class="guide-box">
                <strong>¿Qué más puedes conectar? (todo opcional)</strong>
                <span>• <strong>Voces en español:</strong> listas gratis por defecto (Edge). Si prefieres voces premium, pega tu clave en <em>Voz → ElevenLabs</em>.</span>
                <span>• <strong>Celular:</strong> controla Taki desde Discord o Telegram en la sección de abajo.</span>
                <span>• <strong>Agenda:</strong> conecta Google Calendar con <code>conectar_google_calendar.sh</code>.</span>
                <div class="quick-links">
                  <a class="quick-link-pill" href="https://aistudio.google.com/apikey" target="_blank" rel="noopener noreferrer">Clave Gemini ↗</a>
                  <a class="quick-link-pill" href="https://discord.com/developers/applications" target="_blank" rel="noopener noreferrer">Discord Bot ↗</a>
                  <a class="quick-link-pill" href="https://t.me/BotFather" target="_blank" rel="noopener noreferrer">Telegram BotFather ↗</a>
                  <a class="quick-link-pill" href="https://elevenlabs.io/app/settings/api-keys" target="_blank" rel="noopener noreferrer">ElevenLabs ↗</a>
                  <a class="quick-link-pill" href="https://console.cloud.google.com/apis/credentials" target="_blank" rel="noopener noreferrer">Google Calendar ↗</a>
                </div>
              </div>
            </div>
          </details>

          <details class="ep-disclosure">
            <summary><span>Extensión de YouTube</span><small>Saltar anuncios</small></summary>
            <div class="ep-disclosure-body">
              <p class="ext-desc">Pulsa automáticamente «Saltar» y sincroniza controles multimedia en Firefox, Chrome, Edge y Brave.</p>
              <div class="ext-btns">
                <button type="button" class="ext-btn primary" data-ext="firefox">Instalar en Firefox</button>
                <button type="button" class="ext-btn" data-ext="chromium">Chrome / Edge / Brave</button>
              </div>
              <p class="ext-status" role="status" aria-live="polite"></p>
            </div>
          </details>

          <details class="ep-disclosure" id="ep-conexiones">
            <summary><span>Discord y Telegram</span><small id="conn-summary">Control desde tu celular</small></summary>
            <div class="ep-disclosure-body">
              <p class="ext-desc">Habla con Taki por texto o notas de voz desde tu celular y recibe avisos. Los tokens se guardan en el almacén seguro del sistema.</p>
              <div class="conn-block">
                <div class="conn-head"><strong>Discord (DM privado)</strong><span class="conn-badge" id="dc-badge">Sin conectar</span></div>
                <label class="field">Bot Token
                  <input type="password" id="dc-token" autocomplete="off" maxlength="256" placeholder="Pega el token de tu bot de Discord">
                </label>
                <label class="field">Tu ID de usuario
                  <input type="text" id="dc-uid" autocomplete="off" maxlength="32" placeholder="Ej. 123456789012345678">
                </label>
                <p class="mic-meta">1. Abre <a class="ext-link" href="https://discord.com/developers/applications" target="_blank" rel="noopener noreferrer">Discord Developer Portal ↗</a> → <strong>New Application</strong> → <strong>Bot</strong> → copia el token y activa <strong>Message Content Intent</strong>. 2. Invita el bot a un servidor privado tuyo y pega tu ID de usuario.</p>
                <div class="conn-btns">
                  <button type="button" class="ext-btn primary" id="dc-save">Guardar</button>
                  <button type="button" class="ext-btn" id="dc-test">Probar DM</button>
                  <button type="button" class="ext-btn" id="dc-clear" hidden>Quitar token</button>
                </div>
                <p class="conn-status" id="dc-status" role="status" aria-live="polite"></p>
              </div>
              <div class="conn-block">
                <div class="conn-head"><strong>Telegram</strong><span class="conn-badge" id="tg-badge">Sin conectar</span></div>
                <label class="field">Bot Token
                  <input type="password" id="tg-token" autocomplete="off" maxlength="256" placeholder="Token de @BotFather">
                </label>
                <label class="field">Tu Chat ID
                  <input type="text" id="tg-cid" autocomplete="off" maxlength="32" placeholder="Obtén tu ID con @userinfobot">
                </label>
                <p class="mic-meta">1. Abre <a class="ext-link" href="https://t.me/BotFather" target="_blank" rel="noopener noreferrer">@BotFather ↗</a> y envía <code>/newbot</code> para obtener el token. 2. Envíale <code>/start</code> a tu bot y consulta tu Chat ID en <a class="ext-link" href="https://t.me/userinfobot" target="_blank" rel="noopener noreferrer">@userinfobot ↗</a>. Usa el de tu chat privado: con el de un grupo solo llegarán avisos.</p>
                <div class="conn-btns">
                  <button type="button" class="ext-btn primary" id="tg-save">Guardar</button>
                  <button type="button" class="ext-btn" id="tg-test">Probar</button>
                  <button type="button" class="ext-btn" id="tg-clear" hidden>Quitar token</button>
                </div>
                <p class="conn-status" id="tg-status" role="status" aria-live="polite"></p>
              </div>
            </div>
          </details>
        </div>

        <div class="sec-group sec-mic">
          <div class="card">
            <div class="sub-label">Activación</div>
            <div class="mic-seg" role="group" aria-label="Activación del micrófono">
              <button type="button" class="mic-btn" data-act="voz" aria-pressed="false">Por voz</button>
              <button type="button" class="mic-btn" data-act="atajo" aria-pressed="false">Botón / atajo</button>
              <button type="button" class="mic-btn" data-act="apagado" aria-pressed="false">Apagado</button>
            </div>
            <label class="field">Dispositivo de entrada
              <div class="mic-dev-row">
                <select name="microfono" aria-label="Seleccionar micrófono">
                  <option value="">Predeterminado del sistema</option>
                </select>
                <button type="button" class="mic-refresh" id="mic-refresh" title="Actualizar lista de micrófonos" aria-label="Actualizar micrófonos">↻</button>
              </div>
            </label>
            <div class="mic-test-row">
              <button type="button" class="mic-test-btn" id="mic-test-btn">Probar micro</button>
              <div class="mic-meter" aria-hidden="true"><div class="mic-meter-fill" id="mic-meter-fill"></div></div>
            </div>
            <p class="mic-test-msg" id="mic-test-msg" role="status" aria-live="polite"></p>
          </div>

          <div class="card">
            <div class="sub-label">Reconocimiento y audio</div>
            <label class="field">Rendimiento de reconocimiento
              <select name="oido_perfil" aria-label="Rendimiento del reconocimiento de voz">
                <option value="auto">Automático (según tu PC)</option>
                <option value="ligero">Ligero · bajo consumo (base · ~180 MB)</option>
                <option value="equilibrado">Equilibrado · preciso (small · ~480 MB)</option>
                <option value="preciso">Alta precisión · PC potente / GPU</option>
              </select>
              <p class="mic-meta" id="oido-hw-meta">Se adapta automáticamente a los recursos de tu equipo.</p>
            </label>
            <label class="field">Música al hablarte
              <select name="atenuacion_escucha" aria-label="Qué hacer con la música al hablarte">
                <option value="20">Bajar 80% · estilo Alexa (queda al 20%) ★</option>
                <option value="0">Pausar música (y reanudar al terminar)</option>
                <option value="10">Bajar 90% (queda al 10%)</option>
                <option value="5">Bajar 95% · casi silencio (queda al 5%)</option>
                <option value="30">Bajar 70% (queda al 30%)</option>
                <option value="50">Bajar 50% (queda al 50%)</option>
                <option value="70">Bajar 30% (queda al 70%)</option>
                <option value="100">No bajar ni pausar (100%)</option>
              </select>
              <p class="mic-meta">Baja o pausa YouTube, Spotify y navegadores mientras hablas con Taki y restaura al instante al terminar.</p>
            </label>
            <label class="field">Confirmación en acciones rápidas
              <select name="confirmacion_rapida" aria-label="Cómo confirmar acciones básicas de música y volumen">
                <option value="sonido">Sonido suave local · instantáneo ★</option>
                <option value="voz">Hablar confirmación con voz de Taki</option>
                <option value="silencio">Solo aviso visual (sin sonido ni voz)</option>
              </select>
              <p class="mic-meta">Aplica a pausa, play, cambiar canción y volumen. Preguntas como la hora o batería siempre responden con voz.</p>
            </label>
            <label class="sw-row" style="padding:2px 0 0;border:0;">
              <span class="sw-copy">
                <strong>Cancelación de eco (ignorar audio del PC)</strong>
                <span id="aec-meta">Resta música y videos de tu equipo antes de escuchar tu voz (~1% CPU).</span>
              </span>
              <span class="aec-switch">
                <input type="checkbox" name="cancelacion_eco" aria-label="Cancelación de eco">
                <span class="aec-track" aria-hidden="true"></span>
              </span>
            </label>
          </div>

          <details class="ep-disclosure">
            <summary><span>Ajuste fino</span><small>Ganancia y sensibilidad</small></summary>
            <div class="ep-disclosure-body">
              <div class="slider-row">
                <div class="slider-head"><span>Ganancia del micrófono</span><strong id="mic-gain-val">100%</strong></div>
                <input type="range" name="microfono_ganancia" min="50" max="250" step="5" value="100" aria-label="Ganancia del micrófono">
              </div>
              <div class="slider-row">
                <div class="slider-head"><span>Sensibilidad de detección</span><strong id="mic-sens-val">Normal (50%)</strong></div>
                <input type="range" name="microfono_sensibilidad" min="10" max="100" step="5" value="50" aria-label="Sensibilidad de detección">
              </div>
            </div>
          </details>
        </div>

        <p class="status" role="status" aria-live="polite"></p>
      </section>
    `;

    const status = root.querySelector('.status');
    const extStatus = root.querySelector('.ext-status');
    const chkOutside = root.querySelector('input[name="cerrar_al_clic_fuera"]');
    const chkShow = root.querySelector('input[name="mostrar_al_escuchar"]');
    const chkMin = root.querySelector('input[name="iniciar_minimizado"]');
    const respWrap = root.getElementById('resp-wrap');
    const selScreen = root.querySelector('select[name="pantalla"]');
    const posXY = root.getElementById('pos-xy');
    const inX = root.querySelector('input[name="posicion_x"]');
    const inY = root.querySelector('input[name="posicion_y"]');
    const selMic = root.querySelector('select[name="microfono"]');
    const btnMicRef = root.getElementById('mic-refresh');
    const rngGain = root.querySelector('input[name="microfono_ganancia"]');
    const lblGain = root.getElementById('mic-gain-val');
    const rngSens = root.querySelector('input[name="microfono_sensibilidad"]');
    const lblSens = root.getElementById('mic-sens-val');
    const btnMicTest = root.getElementById('mic-test-btn');
    const meterFill = root.getElementById('mic-meter-fill');
    const micTestMsg = root.getElementById('mic-test-msg');
    const selOidoPerfil = root.querySelector('select[name="oido_perfil"]');
    const selDuckListen = root.querySelector('select[name="atenuacion_escucha"]');
    const selQuickConfirm = root.querySelector('select[name="confirmacion_rapida"]');
    const oidoHwMeta = root.getElementById('oido-hw-meta');
    const chkAec = root.querySelector('input[name="cancelacion_eco"]');
    const aecMeta = root.getElementById('aec-meta');
    let current = { ...defaults };
    let saving = false;
    let lastLoad = 0;

    function sensLabel(v) {
      const n = Number(v) || 50;
      if (n <= 30) return `Baja · ruido alto (${n}%)`;
      if (n >= 75) return `Alta · voz suave (${n}%)`;
      return `Normal (${n}%)`;
    }

    function populateMics(devices) {
      if (!selMic) return;
      const list = Array.isArray(devices) && devices.length
        ? devices
        : [{ id: '', nombre: 'Predeterminado del sistema' }];
      const wanted = String(current.microfono || '');
      selMic.replaceChildren();
      let found = false;
      for (const dev of list) {
        const opt = document.createElement('option');
        opt.value = String(dev.id ?? '');
        opt.textContent = String(dev.nombre || 'Micrófono');
        if (opt.value === wanted) found = true;
        selMic.append(opt);
      }
      if (wanted && !found) {
        const extra = document.createElement('option');
        extra.value = wanted;
        extra.textContent = `${wanted} (desconectado)`;
        selMic.append(extra);
      }
      selMic.value = wanted;
    }

    function applyOidoInfo(info) {
      if (!info || typeof info !== 'object') return;
      if (oidoHwMeta) {
        const hw = info.resumen_hw ? `${info.resumen_hw} → ` : '';
        oidoHwMeta.textContent = `${hw}${info.etiqueta || info.modelo || 'Whisper local'}`;
      }
      if (aecMeta && info.aec_motivo) {
        aecMeta.textContent = info.aec_motivo;
      }
      if (chkAec && info.aec_disponible === false && !current.cancelacion_eco) {
        chkAec.disabled = true;
      } else if (chkAec) {
        chkAec.disabled = false;
      }
    }

    async function loadMicrophones() {
      if (demo) {
        populateMics([
          { id: '', nombre: 'Predeterminado del sistema' },
          { id: 'Micrófono integrado', nombre: 'Micrófono integrado' },
        ]);
        applyOidoInfo({
          resumen_hw: 'Demostración',
          etiqueta: 'Automático · small (CPU)',
          aec_disponible: true,
          aec_motivo: 'PipeWire WebRTC AEC3 listo (ignora música y videos de tu PC).',
        });
        return;
      }
      try {
        const r = await fetch('/microfonos', { cache: 'no-store' });
        if (r.ok) {
          const data = await r.json();
          populateMics(data.dispositivos);
          if (data.oido_info) applyOidoInfo(data.oido_info);
        }
      } catch {}
    }

    function render(data) {
      current = { ...defaults, ...data };
      root.querySelectorAll('[data-vista]').forEach((b) => {
        b.setAttribute('aria-pressed', String(b.dataset.vista === current.vista));
      });
      root.querySelectorAll('[data-act]').forEach((b) => {
        b.setAttribute('aria-pressed', String(b.dataset.act === current.activacion));
      });
      root.querySelectorAll('[data-resp]').forEach((b) => {
        b.setAttribute('aria-pressed', String(b.dataset.resp === current.respuesta_en));
      });
      if (respWrap) respWrap.hidden = current.vista !== 'ambos';
      root.querySelectorAll('[data-pos]').forEach((b) => {
        b.setAttribute('aria-pressed', String(b.dataset.pos === current.posicion));
      });
      if (selScreen) selScreen.value = String(Math.max(0, Math.min(2, Number(current.pantalla) || 0)));
      if (posXY) posXY.hidden = current.posicion !== 'manual';
      if (inX) inX.value = String(Number(current.posicion_x) || 0);
      if (inY) inY.value = String(Number(current.posicion_y) || 0);
      if (selMic) {
        const want = String(current.microfono || '');
        if ([...selMic.options].some((o) => o.value === want)) selMic.value = want;
      }
      if (rngGain) rngGain.value = String(Number(current.microfono_ganancia) || 100);
      if (lblGain) lblGain.textContent = `${Number(current.microfono_ganancia) || 100}%`;
      if (rngSens) rngSens.value = String(Number(current.microfono_sensibilidad) || 50);
      if (lblSens) lblSens.textContent = sensLabel(current.microfono_sensibilidad);
      if (selOidoPerfil) selOidoPerfil.value = String(current.oido_perfil || 'auto');
      if (selDuckListen) {
        const val = String(Number(current.atenuacion_escucha ?? 20));
        if (![...selDuckListen.options].some((o) => o.value === val)) {
          const n = Number(val);
          const extra = document.createElement('option');
          extra.value = val;
          extra.textContent = n <= 0 ? 'Pausar música (y reanudar al terminar)' : n >= 100 ? 'No bajar ni pausar (100%)' : `Bajar ${100 - n}% (queda al ${n}%)`;
          selDuckListen.append(extra);
        }
        selDuckListen.value = val;
      }
      if (selQuickConfirm) selQuickConfirm.value = String(current.confirmacion_rapida || 'sonido');
      if (chkAec) chkAec.checked = !!current.cancelacion_eco;
      if (chkOutside) chkOutside.checked = !!current.cerrar_al_clic_fuera;
      chkShow.checked = !!current.mostrar_al_escuchar;
      chkMin.checked = !!current.iniciar_minimizado;
    }

    async function save(patch) {
      if (saving) return;
      saving = true;
      const next = { ...current, ...patch };
      render(next);
      try {
        if (demo) {
          status.textContent = 'Demostración: cambio aplicado solo en esta vista.';
          window.dispatchEvent(new CustomEvent('taki-escritorio-changed', { detail: next }));
        } else {
          const response = await fetch('/escritorio', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(patch),
          });
          const result = await response.json();
          if (!response.ok || result.ok === false) throw new Error(result.error || 'No se pudo guardar.');
          render(result);
          const labels = { isla: 'Isla al mando', escritorio: 'Escritorio al mando', ambos: 'Ambas vistas activas', fondo: 'En segundo plano' };
          status.textContent = `${labels[result.vista] || 'Guardado'} · 1 motor compartido.`;
          window.dispatchEvent(new CustomEvent('taki-escritorio-changed', { detail: result }));
        }
      } catch (error) {
        status.textContent = error.message || 'No pude guardar las preferencias.';
      } finally {
        saving = false;
      }
    }

    async function load() {
      if (saving || Date.now() - lastLoad < 900) return;
      lastLoad = Date.now();
      if (demo) {
        render(defaults);
        return;
      }
      try {
        const response = await fetch('/escritorio', { cache: 'no-store' });
        if (response.ok) {
          const data = await response.json();
          if (data && data.vista) render(data);
        }
      } catch {}
    }

    root.querySelectorAll('[data-vista]').forEach((b) => {
      b.addEventListener('click', () => save({ vista: b.dataset.vista }));
    });
    root.querySelectorAll('[data-act]').forEach((b) => {
      b.addEventListener('click', () => save({ activacion: b.dataset.act }));
    });
    root.querySelectorAll('[data-resp]').forEach((b) => {
      b.addEventListener('click', () => save({ respuesta_en: b.dataset.resp }));
    });
    root.querySelectorAll('[data-pos]').forEach((b) => {
      b.addEventListener('click', () => save({ posicion: b.dataset.pos }));
    });
    selScreen?.addEventListener('change', () => save({ pantalla: Math.max(0, parseInt(selScreen.value, 10) || 0) }));
    const saveXY = () => save({
      posicion: 'manual',
      posicion_x: Math.max(0, Math.min(32767, parseInt(inX.value, 10) || 0)),
      posicion_y: Math.max(0, Math.min(32767, parseInt(inY.value, 10) || 0)),
    });
    inX?.addEventListener('change', saveXY);
    inY?.addEventListener('change', saveXY);
    selMic?.addEventListener('change', () => save({ microfono: selMic.value }));
    btnMicRef?.addEventListener('click', () => loadMicrophones());
    rngGain?.addEventListener('input', () => {
      if (lblGain) lblGain.textContent = `${rngGain.value}%`;
    });
    rngGain?.addEventListener('change', () => save({ microfono_ganancia: parseInt(rngGain.value, 10) || 100 }));
    rngSens?.addEventListener('input', () => {
      if (lblSens) lblSens.textContent = sensLabel(rngSens.value);
    });
    rngSens?.addEventListener('change', () => save({ microfono_sensibilidad: parseInt(rngSens.value, 10) || 50 }));
    selOidoPerfil?.addEventListener('change', async () => {
      await save({ oido_perfil: selOidoPerfil.value });
      loadMicrophones();
    });
    selDuckListen?.addEventListener('change', () => {
      const raw = parseInt(selDuckListen.value, 10);
      const val = Number.isFinite(raw) ? Math.max(0, Math.min(100, raw)) : 20;
      save({ atenuacion_escucha: val });
    });
    selQuickConfirm?.addEventListener('change', () => {
      const val = ['sonido', 'voz', 'silencio'].includes(selQuickConfirm.value) ? selQuickConfirm.value : 'sonido';
      save({ confirmacion_rapida: val });
    });
    chkAec?.addEventListener('change', async () => {
      await save({ cancelacion_eco: chkAec.checked });
      loadMicrophones();
    });
    btnMicTest?.addEventListener('click', async () => {
      if (demo) {
        if (meterFill) meterFill.style.width = '58%';
        if (micTestMsg) micTestMsg.textContent = 'Demostración · señal simulada (58%).';
        return;
      }
      btnMicTest.disabled = true;
      if (micTestMsg) micTestMsg.textContent = 'Escuchando 1 segundo… habla normal.';
      try {
        const r = await fetch('/microfono/probar', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            microfono: selMic ? selMic.value : current.microfono,
            microfono_ganancia: rngGain ? parseInt(rngGain.value, 10) || 100 : current.microfono_ganancia,
          }),
        });
        const res = await r.json();
        if (!r.ok || res.ok === false) throw new Error(res.error || 'No pude probar el micrófono.');
        const lvl = Math.max(0, Math.min(100, Number(res.nivel) || 0));
        if (meterFill) meterFill.style.width = `${lvl}%`;
        if (micTestMsg) micTestMsg.textContent = `${res.estado || 'Listo'} (${lvl}%).`;
      } catch (err) {
        if (meterFill) meterFill.style.width = '0%';
        if (micTestMsg) micTestMsg.textContent = err.message || 'Error al probar el micrófono.';
      } finally {
        btnMicTest.disabled = false;
      }
    });
    chkOutside?.addEventListener('change', () => save({ cerrar_al_clic_fuera: chkOutside.checked }));
    chkShow.addEventListener('change', () => save({ mostrar_al_escuchar: chkShow.checked }));
    chkMin.addEventListener('change', () => save({ iniciar_minimizado: chkMin.checked }));
    root.querySelectorAll('[data-ext]').forEach((b) => {
      b.addEventListener('click', async () => {
        if (demo) {
          extStatus.textContent = 'Demostración: carpeta extension/taki-yt.';
          return;
        }
        extStatus.textContent = 'Abriendo asistente de instalación…';
        try {
          const r = await fetch('/extension/abrir', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ navegador: b.dataset.ext }),
          });
          const res = await r.json();
          extStatus.textContent = res.mensaje || res.error || 'Carpeta abierta.';
        } catch {
          extStatus.textContent = 'No pude abrir la carpeta de la extensión.';
        }
      });
    });

    const connSummary = root.getElementById('conn-summary');
    const dcBadge = root.getElementById('dc-badge');
    const dcToken = root.getElementById('dc-token');
    const dcUid = root.getElementById('dc-uid');
    const dcSave = root.getElementById('dc-save');
    const dcTest = root.getElementById('dc-test');
    const dcClear = root.getElementById('dc-clear');
    const dcStatus = root.getElementById('dc-status');
    const tgBadge = root.getElementById('tg-badge');
    const tgToken = root.getElementById('tg-token');
    const tgCid = root.getElementById('tg-cid');
    const tgSave = root.getElementById('tg-save');
    const tgTest = root.getElementById('tg-test');
    const tgClear = root.getElementById('tg-clear');
    const tgStatus = root.getElementById('tg-status');

    function renderConexiones(c) {
      if (!c || typeof c !== 'object') return;
      if (dcUid && document.activeElement !== dcUid) dcUid.value = c.discord_user_id || '';
      if (tgCid && document.activeElement !== tgCid) tgCid.value = c.telegram_chat_id || '';
      if (dcToken) dcToken.placeholder = c.discord_token_guardado ? 'Token guardado · vacío para conservar' : 'Pega el token de tu bot de Discord';
      if (tgToken) tgToken.placeholder = c.telegram_token_guardado ? 'Token guardado · vacío para conservar' : 'Token de @BotFather';
      if (dcClear) dcClear.hidden = !c.discord_token_guardado;
      if (tgClear) tgClear.hidden = !c.telegram_token_guardado;
      if (dcBadge) {
        dcBadge.textContent = c.discord_activo ? 'Conectado' : c.discord_token_guardado ? 'Falta ID' : 'Sin conectar';
        dcBadge.classList.toggle('is-on', !!c.discord_activo);
      }
      if (tgBadge) {
        tgBadge.textContent = c.telegram_activo ? 'Conectado' : c.telegram_token_guardado ? 'Falta ID' : 'Sin conectar';
        tgBadge.classList.toggle('is-on', !!c.telegram_activo);
      }
      if (connSummary) {
        const active = [c.discord_activo ? 'Discord' : '', c.telegram_activo ? 'Telegram' : ''].filter(Boolean);
        connSummary.textContent = active.length ? `Activo · ${active.join(' y ')}` : 'Control desde tu celular';
      }
    }

    async function loadConexiones() {
      if (demo) {
        renderConexiones({ discord_activo: false, telegram_activo: false, discord_token_guardado: false, telegram_token_guardado: false });
        return;
      }
      try {
        const r = await fetch('/conexiones', { cache: 'no-store' });
        if (r.ok) renderConexiones(await r.json());
      } catch {}
    }

    async function saveConexion(canal, borrarToken = false) {
      const stEl = canal === 'discord' ? dcStatus : tgStatus;
      const tokEl = canal === 'discord' ? dcToken : tgToken;
      const idEl = canal === 'discord' ? dcUid : tgCid;
      if (!stEl) return;
      stEl.classList.remove('is-err');
      if (demo) { stEl.textContent = 'Demostración: no se guardan tokens.'; return; }
      const payload = canal === 'discord'
        ? { discord_user_id: (idEl?.value || '').trim() }
        : { telegram_chat_id: (idEl?.value || '').trim() };
      if (borrarToken) {
        payload[canal === 'discord' ? 'borrar_discord_token' : 'borrar_telegram_token'] = true;
      } else if (tokEl?.value.trim()) {
        payload[canal === 'discord' ? 'discord_bot_token' : 'telegram_bot_token'] = tokEl.value.trim();
      }
      stEl.textContent = 'Guardando…';
      try {
        const r = await fetch('/conexiones', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        });
        const res = await r.json();
        if (!r.ok || res.ok === false) throw new Error(res.error || 'No se pudo guardar.');
        if (tokEl) tokEl.value = '';
        renderConexiones(res);
        stEl.textContent = borrarToken ? 'Token eliminado del almacén seguro.' : 'Guardado y reconectado.';
      } catch (err) {
        stEl.classList.add('is-err');
        stEl.textContent = err.message || 'No se pudo guardar.';
      }
    }

    async function testConexion(canal) {
      const stEl = canal === 'discord' ? dcStatus : tgStatus;
      const btn = canal === 'discord' ? dcTest : tgTest;
      if (!stEl) return;
      stEl.classList.remove('is-err');
      if (demo) { stEl.textContent = 'Demostración: sin conexión externa.'; return; }
      if (btn) btn.disabled = true;
      stEl.textContent = 'Probando conexión…';
      try {
        const r = await fetch('/conexiones/probar', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ canal }),
        });
        const res = await r.json();
        if (!r.ok || res.ok === false) {
          stEl.classList.add('is-err');
          stEl.textContent = res.mensaje || res.error || 'Falló la prueba.';
        } else {
          stEl.textContent = res.mensaje || 'Conexión verificada.';
        }
      } catch {
        stEl.classList.add('is-err');
        stEl.textContent = 'No pude contactar al servidor local.';
      } finally {
        if (btn) btn.disabled = false;
      }
    }

    // ==================== INTELIGENCIA ARTIFICIAL (GEMINI / OLLAMA) ====================
    const iaDisclosure = root.getElementById('ep-ia');
    const iaSummary = root.getElementById('ia-summary');
    const iaBadge = root.getElementById('ia-badge');
    const iaProvider = root.getElementById('ia-provider');
    const iaKeyWrap = root.getElementById('ia-key-wrap');
    const iaGuideGemini = root.getElementById('ia-guide-gemini');
    const iaGuideOllama = root.getElementById('ia-guide-ollama');
    const iaKey = root.getElementById('ia-key');
    const iaModel = root.getElementById('ia-model');
    const iaOllamaWrap = root.getElementById('ia-ollama-wrap');
    const iaOllamaUrl = root.getElementById('ia-ollama-url');
    const iaHint = root.getElementById('ia-hint');
    const iaSave = root.getElementById('ia-save');
    const iaClear = root.getElementById('ia-clear');
    const iaStatus = root.getElementById('ia-status');
    let iaState = { ai_provider: 'gemini', gemini_model: 'gemini-3.5-flash-lite', ollama_model: 'qwen2.5:7b', ollama_url: 'http://localhost:11434', gemini_clave_guardada: false };

    function syncIaFields() {
      const isGemini = (iaProvider?.value || 'gemini') === 'gemini';
      if (iaKeyWrap) iaKeyWrap.hidden = !isGemini;
      if (iaGuideGemini) iaGuideGemini.hidden = !isGemini;
      if (iaGuideOllama) iaGuideOllama.hidden = isGemini;
      if (iaOllamaWrap) iaOllamaWrap.hidden = isGemini;
      if (iaClear) iaClear.hidden = !isGemini || !iaState.gemini_en_almacen;
      if (iaHint) {
        iaHint.textContent = isGemini
          ? 'Tu clave se guarda cifrada en el almacén seguro del sistema y nunca se exporta.'
          : 'Ollama corre 100% en tu PC sin enviar datos a internet.';
      }
    }

    function renderIa(info) {
      if (!info || typeof info !== 'object') return;
      iaState = { ...iaState, ...info };
      const prov = iaState.ai_provider === 'ollama' ? 'ollama' : 'gemini';
      if (iaProvider) iaProvider.value = prov;
      if (iaModel && document.activeElement !== iaModel) {
        iaModel.value = prov === 'gemini' ? (iaState.gemini_model || 'gemini-3.5-flash-lite') : (iaState.ollama_model || 'qwen2.5:7b');
      }
      if (iaOllamaUrl && document.activeElement !== iaOllamaUrl) {
        iaOllamaUrl.value = iaState.ollama_url || 'http://localhost:11434';
      }
      if (iaKey) {
        iaKey.placeholder = iaState.gemini_clave_guardada
          ? 'Clave guardada (pega una nueva para reemplazar)'
          : 'Pega tu clave de aistudio.google.com/apikey';
      }
      const ok = prov === 'ollama' || !!iaState.gemini_clave_guardada;
      if (iaBadge) {
        iaBadge.textContent = prov === 'ollama' ? 'Ollama local' : (iaState.gemini_clave_guardada ? 'Gemini listo' : 'Falta clave API');
        iaBadge.classList.toggle('is-ok', ok);
      }
      if (iaSummary) {
        iaSummary.textContent = prov === 'ollama' ? 'Ollama · local' : (iaState.gemini_clave_guardada ? 'Gemini · conectado' : 'Configurar clave API');
      }
      syncIaFields();
    }

    async function loadIa() {
      if (demo) {
        renderIa({ ai_provider: 'gemini', gemini_model: 'gemini-3.5-flash-lite', gemini_clave_guardada: false, gemini_en_almacen: false });
        return;
      }
      try {
        const r = await fetch('/ia', { cache: 'no-store' });
        if (r.ok) renderIa(await r.json());
      } catch {}
    }

    iaProvider?.addEventListener('change', () => {
      if (iaModel) {
        iaModel.value = iaProvider.value === 'ollama'
          ? (iaState.ollama_model || 'qwen2.5:7b')
          : (iaState.gemini_model || 'gemini-3.5-flash-lite');
      }
      syncIaFields();
    });

    async function saveIa(borrarKey = false) {
      if (!iaStatus) return;
      iaStatus.classList.remove('is-err');
      if (demo) { iaStatus.textContent = 'Demostración: no se guardan claves.'; return; }
      const prov = iaProvider?.value === 'ollama' ? 'ollama' : 'gemini';
      const payload = { ai_provider: prov };
      const m = (iaModel?.value || '').trim();
      if (prov === 'gemini') {
        if (m) payload.gemini_model = m;
        if (borrarKey) payload.borrar_gemini_key = true;
        else if (iaKey?.value.trim()) payload.gemini_api_key = iaKey.value.trim();
      } else {
        if (m) payload.ollama_model = m;
        const u = (iaOllamaUrl?.value || '').trim();
        if (u) payload.ollama_url = u;
      }
      iaStatus.textContent = 'Guardando…';
      try {
        const r = await fetch('/ia', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        });
        const res = await r.json();
        if (!r.ok || res.ok === false) throw new Error(res.error || 'No se pudo guardar.');
        if (iaKey) iaKey.value = '';
        renderIa(res);
        iaStatus.textContent = borrarKey ? 'Clave eliminada del almacén seguro.' : 'IA guardada y aplicada al instante.';
      } catch (err) {
        iaStatus.classList.add('is-err');
        iaStatus.textContent = err.message || 'No se pudo guardar.';
      }
    }

    iaSave?.addEventListener('click', () => saveIa(false));
    iaClear?.addEventListener('click', () => saveIa(true));
    window.addEventListener('taki-open-ia-settings', () => {
      if (iaDisclosure) {
        iaDisclosure.open = true;
        setTimeout(() => iaDisclosure.scrollIntoView({ behavior: 'smooth', block: 'nearest' }), 60);
      }
    });

    dcSave?.addEventListener('click', () => saveConexion('discord', false));
    dcClear?.addEventListener('click', () => saveConexion('discord', true));
    dcTest?.addEventListener('click', () => testConexion('discord'));
    tgSave?.addEventListener('click', () => saveConexion('telegram', false));
    tgClear?.addEventListener('click', () => saveConexion('telegram', true));
    tgTest?.addEventListener('click', () => testConexion('telegram'));

    load().then(() => { loadMicrophones(); loadConexiones(); loadIa(); });
    document.addEventListener('visibilitychange', () => { if (!document.hidden) load(); });
    window.addEventListener('taki-escritorio-changed', (ev) => {
      if (ev.detail && ev.detail.vista) render(ev.detail);
    });
    new MutationObserver(() => {
      if (host.getAttribute('hidden') === null) load();
    }).observe(host, { attributes: true, attributeFilter: ['hidden', 'style'] });
  }

  new MutationObserver(mount).observe(document.documentElement, { childList: true, subtree: true });
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', mount);
  else mount();
})();
