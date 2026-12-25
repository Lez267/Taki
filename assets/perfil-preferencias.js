(() => {
  'use strict';
  const demo = new URLSearchParams(location.search).get('demo') === '1';
  const GREETING_PRESETS = {
    cercano: 'Hola {nombre}. Soy {asistente}, estaré aquí cuando me necesites.',
    breve: 'Hola {nombre}, ¿en qué te ayudo?',
    discreto: '{asistente} listo.',
  };
  function detectGreetingMode(val) {
    const clean = String(val || '').trim();
    if (!clean) return 'cercano';
    for (const [k, tpl] of Object.entries(GREETING_PRESETS)) {
      if (clean === tpl) return k;
    }
    if (
      clean === 'Hola {nombre}. Soy {asistente}, aquí cuando me necesites.' ||
      clean === 'Hola {nombre}. Soy {asistente}, estoy aquí cuando me necesites.'
    ) return 'cercano';
    return 'personalizado';
  }
  function renderGreetingPreview(tpl, userName, assistantName) {
    return String(tpl || '')
      .replaceAll('{nombre}', (userName || '').trim() || 'de nuevo')
      .replaceAll('{asistente}', (assistantName || '').trim() || 'Taki');
  }
  const defaults = {
    nombre_usuario: '',
    nombre_asistente: 'Taki',
    trato_usuario: 'neutro',
    tono: 'natural',
    respuestas_acciones: 'completo',
    gustos_musicales: '',
    intereses: '',
    saludo_inicio: GREETING_PRESETS.cercano,
    saludar_inicio: true,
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
    const node = document.createElement('taki-perfil');
    widget = node;
    container.append(node);
    const root = node.attachShadow({ mode: 'open' });
    root.innerHTML = `
      <link rel="stylesheet" href="/assets/escritorio-preferencias.css">
      <style>
        :host { margin-top: 4px !important; }
        [hidden] { display: none !important; }
        section { border-top: 0; padding: 2px 0 8px; }
        form { display: flex; flex-direction: column; gap: 10px; }
        .card {
          padding: 12px 13px;
          border-radius: 15px;
          background: var(--it-surface-2, var(--surface-2, #23262d));
          border: 1px solid var(--it-border, var(--rule, rgba(255,255,255,.1)));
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
        input[type="text"], select {
          width: 100%;
          box-sizing: border-box;
          background: var(--it-surface, rgba(255,255,255,.05));
          color: var(--it-ink, var(--ink, inherit));
          border: 1px solid var(--it-border, var(--rule, rgba(255,255,255,.14)));
          border-radius: 9px;
          padding: 8px 10px;
          font: inherit;
          font-size: 12px;
        }
        input[type="text"]:focus, select:focus {
          outline: 2px solid var(--it-accent, var(--accent, #1d74f5));
          outline-offset: 1px;
          border-color: transparent;
        }
        label { font-size: 11px; gap: 5px; }
        .row2 {
          display: grid;
          grid-template-columns: 1fr 1fr;
          gap: 9px;
        }
        details.pp-disclosure {
          border-radius: 15px;
          background: var(--it-surface-2, var(--surface-2, #23262d));
          border: 1px solid var(--it-border, var(--rule, rgba(255,255,255,.1)));
          overflow: hidden;
        }
        details.pp-disclosure > summary {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 10px;
          padding: 11px 13px;
          cursor: pointer;
          list-style: none;
          user-select: none;
        }
        details.pp-disclosure > summary::-webkit-details-marker { display: none; }
        details.pp-disclosure > summary > span { font-size: 12px; font-weight: 600; color: var(--it-ink, #eef2f6); }
        details.pp-disclosure > summary > small { margin-left: auto; font-size: 10.5px; color: var(--it-ink-3, #8c96a4); }
        details.pp-disclosure > summary::after { content: '›'; font-size: 15px; line-height: 1; color: var(--it-ink-3, #8c96a4); transition: transform 160ms ease; }
        details.pp-disclosure[open] > summary::after { transform: rotate(90deg); }
        .pp-body {
          padding: 10px 13px 12px;
          border-top: 1px solid color-mix(in srgb, var(--it-border, rgba(255,255,255,.1)) 55%, transparent);
          display: flex;
          flex-direction: column;
          gap: 10px;
        }
        .sw-row {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 12px;
          padding-top: 2px;
          cursor: pointer;
        }
        .sw-row strong { font-size: 12px; font-weight: 550; color: var(--it-ink, #eef2f6); }
        .sw { position: relative; flex: none; width: 36px; height: 21px; }
        .sw input { position: absolute; opacity: 0; inset: 0; margin: 0; cursor: pointer; }
        .sw-track { display: block; width: 36px; height: 21px; border-radius: 999px; background: var(--it-border, rgba(255,255,255,.22)); transition: background 160ms ease; }
        .sw-track::after { content: ''; position: absolute; top: 2.5px; left: 2.5px; width: 16px; height: 16px; border-radius: 50%; background: #ffffff; box-shadow: 0 1px 3px rgba(0,0,0,.28); transition: transform 180ms cubic-bezier(0.22, 1, 0.36, 1); }
        .sw input:checked + .sw-track { background: var(--it-accent, #1d74f5); }
        .sw input:checked + .sw-track::after { transform: translateX(15px); }
        .greeting-preview {
          margin: 0;
          padding: 8px 10px;
          border-radius: 9px;
          background: var(--it-surface, rgba(255,255,255,.04));
          border: 1px solid color-mix(in srgb, var(--it-border, rgba(255,255,255,.1)) 70%, transparent);
          font-size: 11.5px;
          color: var(--it-ink-2, #cbd3de);
          line-height: 1.35;
        }
        .actions { display: flex; align-items: center; gap: 10px; }
        .status:empty { display: none; }
      </style>
      <section aria-label="Tu perfil y trato">
        <form>
          <div class="card">
            <div class="sub-label">Identidad y trato</div>
            <div class="row2">
              <label>¿Cómo te llamas?
                <input type="text" name="nombre_usuario" maxlength="60" placeholder="Ej. Alex, Sofía…">
              </label>
              <label>Nombre de activación
                <input type="text" name="nombre_asistente" maxlength="32" placeholder="Taki">
              </label>
            </div>
            <div class="row2">
              <label>¿Cómo me dirijo a ti?
                <select name="trato_usuario">
                  <option value="neutro">Neutro (sin género)</option>
                  <option value="femenino">Mujer · Ella</option>
                  <option value="masculino">Hombre · Él</option>
                </select>
              </label>
              <label>Tono de conversación
                <select name="tono">
                  <option value="natural">Natural y equilibrado</option>
                  <option value="cercano">Cercano y amigable</option>
                  <option value="formal">Formal y directo</option>
                </select>
              </label>
            </div>
            <label>Respuestas al ejecutar acciones
              <select name="respuestas_acciones">
                <option value="completo">Completas y conversacionales (normal)</option>
                <option value="breve">Breves y directas («Listo», «Pausado», «Hecho»)</option>
              </select>
            </label>
          </div>
          <details class="pp-disclosure">
            <summary><span>Gustos y saludo inicial</span><small>Música, intereses, voz</small></summary>
            <div class="pp-body">
              <label>Gustos musicales (opcional)
                <input type="text" name="gustos_musicales" maxlength="500" placeholder="Artistas o géneros que disfrutas">
              </label>
              <label>Intereses y temas (opcional)
                <input type="text" name="intereses" maxlength="400" placeholder="Ej. diseño, cine, programación…">
              </label>
              <label>Saludo al abrir
                <select name="saludo_modo" aria-label="Estilo de saludo al abrir">
                  <option value="cercano">Amigable (usa tu nombre automáticamente)</option>
                  <option value="breve">Breve y directo (usa tu nombre)</option>
                  <option value="discreto">Muy corto</option>
                  <option value="personalizado">Escribir mi propia frase</option>
                </select>
              </label>
              <label id="saludo-custom-wrap" hidden>Tu frase de bienvenida
                <input type="text" name="saludo_inicio" maxlength="300" placeholder="Ej. ¿Qué onda? Listo para empezar.">
              </label>
              <p class="greeting-preview" id="saludo-preview"></p>
              <label class="sw-row">
                <strong>Decir el saludo en voz alta al abrir</strong>
                <span class="sw"><input type="checkbox" name="saludar_inicio"><span class="sw-track" aria-hidden="true"></span></span>
              </label>
            </div>
          </details>
          <div class="actions">
            <button type="submit">Guardar perfil</button>
            <p class="status" role="status" aria-live="polite"></p>
          </div>
        </form>
      </section>
    `;

    const form = root.querySelector('form');
    const status = root.querySelector('.status');
    const button = root.querySelector('button');
    const saludoModo = form.elements.namedItem('saludo_modo');
    const saludoCustomWrap = root.getElementById('saludo-custom-wrap');
    const saludoPreview = root.getElementById('saludo-preview');
    let dirty = false;
    let lastLoad = 0;

    function effectiveGreeting() {
      const mode = saludoModo ? saludoModo.value : 'cercano';
      if (GREETING_PRESETS[mode]) return GREETING_PRESETS[mode];
      const custom = (form.elements.namedItem('saludo_inicio')?.value || '').trim();
      return custom || GREETING_PRESETS.cercano;
    }

    function syncGreetingUI() {
      const mode = saludoModo ? saludoModo.value : 'cercano';
      if (saludoCustomWrap) saludoCustomWrap.hidden = mode !== 'personalizado';
      if (saludoPreview) {
        const u = form.elements.namedItem('nombre_usuario')?.value || '';
        const a = form.elements.namedItem('nombre_asistente')?.value || 'Taki';
        saludoPreview.textContent = `Vista previa: «${renderGreetingPreview(effectiveGreeting(), u, a)}»`;
      }
    }

    function render(data) {
      for (const key of Object.keys(defaults)) {
        const field = form.elements.namedItem(key);
        if (!field) continue;
        if (field.type === 'checkbox') field.checked = data[key] !== undefined ? !!data[key] : defaults[key];
        else if (key === 'saludo_inicio') {
          const rawSaludo = data[key] !== undefined && data[key] !== null ? String(data[key]) : String(defaults[key]);
          const mode = detectGreetingMode(rawSaludo);
          if (saludoModo) saludoModo.value = mode;
          field.value = mode === 'personalizado' ? rawSaludo : '';
        } else {
          field.value = data[key] !== undefined && data[key] !== null ? String(data[key]) : String(defaults[key]);
        }
      }
      syncGreetingUI();
    }

    async function load() {
      if (dirty || Date.now() - lastLoad < 1000) return;
      lastLoad = Date.now();
      if (demo) {
        render(defaults);
        status.textContent = 'Demostración: perfil local.';
        return;
      }
      try {
        const response = await fetch('/perfil', { cache: 'no-store' });
        if (response.ok && !dirty) {
          const data = await response.json();
          if (data && typeof data === 'object' && 'nombre_asistente' in data) render(data);
        }
      } catch {
        status.textContent = 'No pude leer el perfil. Revisa la conexión local.';
      }
    }

    form.addEventListener('input', () => { dirty = true; syncGreetingUI(); });
    form.addEventListener('change', () => { dirty = true; syncGreetingUI(); });
    form.addEventListener('submit', async (event) => {
      event.preventDefault();
      button.disabled = true;
      const data = {};
      for (const key of Object.keys(defaults)) {
        const f = form.elements.namedItem(key);
        if (!f) continue;
        if (key === 'saludo_inicio') data[key] = effectiveGreeting();
        else data[key] = f.type === 'checkbox' ? f.checked : f.value.trim();
      }
      if (!data.nombre_asistente) data.nombre_asistente = 'Taki';
      try {
        if (demo) {
          status.textContent = 'Demostración: cambios aplicados solo al formulario.';
        } else {
          const response = await fetch('/perfil', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(data),
          });
          const result = await response.json();
          if (!response.ok || result.ok === false) throw new Error(result.error || 'No se pudo guardar.');
          render(result);
          status.textContent = 'Perfil guardado y aplicado al instante.';
        }
        dirty = false;
      } catch (error) {
        status.textContent = error.message || 'No pude guardar tu perfil.';
      } finally {
        button.disabled = false;
      }
    });

    load();
    document.addEventListener('visibilitychange', () => { if (!document.hidden) load(); });
    new MutationObserver(() => {
      if (host.getAttribute('hidden') === null) load();
    }).observe(host, { attributes: true, attributeFilter: ['hidden', 'style'] });
  }

  new MutationObserver(mount).observe(document.documentElement, { childList: true, subtree: true });
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', mount);
  else mount();
})();
