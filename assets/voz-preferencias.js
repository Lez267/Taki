/* Shared local settings widget. External voice calls require a deliberate button press. */
(() => {
  'use strict';
  if (customElements.get('taki-voz-preferencias')) return;
  const demo = new URLSearchParams(location.search).get('demo') === '1' || location.protocol === 'file:';
  const defaults = {engine:'edge',voice:'es-MX-JorgeNeural',rate:'+5%',pitch:'-3Hz',elevenlabs_voice_id:'',api_key_guardada:false,almacen_disponible:true};
  const providers = {edge:'Microsoft Edge',elevenlabs:'ElevenLabs'};
  const EDGE_VOICES = [
    ['México', [
      ['es-MX-JorgeNeural', 'Jorge · México (masculina)'],
      ['es-MX-DaliaNeural', 'Dalia · México (femenina)'],
    ]],
    ['Colombia', [
      ['es-CO-SalomeNeural', 'Salomé · Colombia (femenina)'],
      ['es-CO-GonzaloNeural', 'Gonzalo · Colombia (masculina)'],
    ]],
    ['España', [
      ['es-ES-AlvaroNeural', 'Álvaro · España (masculina)'],
      ['es-ES-ElviraNeural', 'Elvira · España (femenina)'],
      ['es-ES-XimenaNeural', 'Ximena · España (femenina)'],
    ]],
    ['Argentina', [
      ['es-AR-TomasNeural', 'Tomás · Argentina (masculina)'],
      ['es-AR-ElenaNeural', 'Elena · Argentina (femenina)'],
    ]],
    ['Otros países', [
      ['es-CL-LorenzoNeural', 'Lorenzo · Chile (masculina)'],
      ['es-CL-CatalinaNeural', 'Catalina · Chile (femenina)'],
      ['es-PE-AlexNeural', 'Alex · Perú (masculina)'],
      ['es-PE-CamilaNeural', 'Camila · Perú (femenina)'],
      ['es-US-AlonsoNeural', 'Alonso · EE. UU. (masculina)'],
      ['es-US-PalomaNeural', 'Paloma · EE. UU. (femenina)'],
    ]],
  ];
  const EDGE_VOICE_IDS = new Set(EDGE_VOICES.flatMap(([, list]) => list.map(([id]) => id)));
  const EDGE_OPTIONS_HTML = EDGE_VOICES.map(([grp, list]) =>
    `<optgroup label="${grp}">${list.map(([id, lbl]) => `<option value="${id}">${lbl}</option>`).join('')}</optgroup>`
  ).join('') + '<option value="__custom__">Otro identificador personalizado…</option>';

  class PreferenciasVoz extends HTMLElement {
    connectedCallback() {
      if (this.ready) return;
      this.ready = true;
      this.config = {...defaults};
      this.dirty = false;
      this.busy = false;
      const root = this.attachShadow({mode:'open'});
      root.innerHTML = `<link rel="stylesheet" href="/assets/voz-preferencias.css">
        <details><summary><span>Voz de Taki</span><small id="provider-name">Microsoft Edge</small></summary>
        <div class="content"><p class="intro">La misma voz para tus conversaciones y el DJ, en ambas vistas.</p>
        <p id="demo" class="notice" ${demo ? '' : 'hidden'}>Demostración local · sin conexión, guardado ni audio reales.</p>
        <form><fieldset><label for="engine">Proveedor</label><select id="engine"><option value="edge">Microsoft Edge · en línea</option><option value="elevenlabs">ElevenLabs · usa tu cuenta</option></select>
        <div id="edge-fields"><label for="edge-voice-picker">Voz</label><select id="edge-voice-picker">${EDGE_OPTIONS_HTML}</select><div id="edge-custom-wrap" hidden><label for="voice">Identificador personalizado</label><input id="voice" maxlength="128" autocomplete="off" placeholder="Ej. es-MX-JorgeNeural"></div><div class="pair"><div><label for="rate">Velocidad</label><input id="rate" value="+5%" maxlength="6" aria-describedby="edge-help"></div><div><label for="pitch">Tono</label><input id="pitch" value="-3Hz" maxlength="6" aria-describedby="edge-help"></div></div><p id="edge-help" class="help">Gratis y listas sin clave API. Velocidad: −50% a +100%. Tono: −50Hz a +50Hz.</p></div>
        <div id="eleven-fields" hidden><label for="api-key">Clave API de ElevenLabs</label><input id="api-key" type="password" maxlength="512" autocomplete="new-password" spellcheck="false" autocapitalize="none" aria-describedby="key-status"><p id="key-status" class="help"></p><p class="help">Opcional: obtén tu clave en <a href="https://elevenlabs.io/app/settings/api-keys" target="_blank" rel="noopener noreferrer" style="color:var(--it-accent-2,var(--accent,#6ea8ff));text-decoration:underline;">elevenlabs.io ↗</a>.</p><div class="actions key-actions"><button id="save-key" type="button">Guardar clave</button><button id="delete-key" type="button">Borrar clave guardada</button></div>
        <label for="elevenlabs_voice_id">Identificador de voz ElevenLabs</label><input id="elevenlabs_voice_id" maxlength="128" autocomplete="off" list="eleven-voices"><datalist id="eleven-voices"></datalist>
        <label for="voice-picker">Voces de tu cuenta</label><select id="voice-picker"><option value="">Consulta las voces para elegir una</option></select><div class="actions"><button id="list-voices" type="button">Consultar voces</button><button id="next-voices" type="button" hidden>Más voces</button></div>
        <p class="notice">Consultar voces contacta con ElevenLabs. Probar la voz y hablar con Taki envía el texto al servicio y consume créditos de tu cuenta. Abrir estos ajustes no consume créditos.</p></div>
        <div class="actions main-actions"><button class="primary" type="submit">Guardar voz</button><button id="test" type="button">Probar voz guardada</button><button id="refresh" type="button">Recargar</button></div></fieldset></form>
        <p id="status" role="status" aria-live="polite"></p></div></details>`;
      this.$ = id => root.getElementById(id);
      root.querySelector('form').addEventListener('submit', event => { event.preventDefault(); this.run(() => this.save()); });
      root.querySelector('form').addEventListener('input', event => { if (event.target.id !== 'api-key') this.dirty = true; });
      this.$('engine').addEventListener('change', () => { this.dirty = true; this.providerFields(); });
      this.$('edge-voice-picker').addEventListener('change', () => {
        const picked = this.$('edge-voice-picker').value;
        this.dirty = true;
        if (picked === '__custom__') {
          this.$('edge-custom-wrap').hidden = false;
          this.$('voice').focus();
        } else {
          this.$('edge-custom-wrap').hidden = true;
          this.$('voice').value = picked;
        }
      });
      this.$('save-key').addEventListener('click', () => this.run(() => this.saveKey()));
      this.$('delete-key').addEventListener('click', () => this.run(async () => { this.config = await this.request('/voz/configuracion', {borrar_api_key:true}); this.$('api-key').value = ''; this.keyStatus(); this.message('Clave borrada del almacén del sistema.'); this.broadcast(); }));
      this.$('list-voices').addEventListener('click', () => this.run(() => this.listVoices()));
      this.$('next-voices').addEventListener('click', () => this.run(() => this.listVoices(this.cursor)));
      this.$('voice-picker').addEventListener('change', () => { if (this.$('voice-picker').value) { this.$('elevenlabs_voice_id').value = this.$('voice-picker').value; this.dirty = true; } });
      this.$('test').addEventListener('click', () => this.run(async () => { if (this.dirty || this.$('api-key').value) throw new Error('Guarda los cambios antes de probar la voz.'); this.message('Preparando la voz guardada…'); await this.request('/voz/probar', {}); this.message('Prueba de voz terminada.'); }));
      this.$('refresh').addEventListener('click', () => this.run(() => this.refresh(true)));
      root.querySelector('details').addEventListener('toggle', () => { if (root.querySelector('details').open && !this.dirty) this.run(() => this.refresh()); });
      window.addEventListener('focus', () => { if (this.isConnected && !this.dirty && !this.busy) this.run(() => this.refresh()); });
      if (!demo && 'BroadcastChannel' in window) {
        this.channel = new BroadcastChannel('taki-voz');
        this.channel.onmessage = () => { if (this.isConnected && !this.dirty && !this.busy) this.run(() => this.refresh()); else this.message('La voz cambió en otra vista. Recarga para ver la configuración guardada.'); };
      }
      this.render();
      if (!demo) this.run(() => this.refresh());
    }
    message(text, error=false) { this.$('status').textContent = text; this.$('status').classList.toggle('error', error); }
    async request(path, payload) {
      if (demo) throw new Error('Demostración local: no se guardan opciones ni se realizan llamadas de voz.');
      const response = await fetch(path, {method:payload === undefined ? 'GET':'POST', headers:payload === undefined ? {} : {'Content-Type':'application/json'}, body:payload === undefined ? undefined : JSON.stringify(payload), cache:'no-store', credentials:'same-origin'});
      let data;
      try { data = await response.json(); } catch { throw new Error('No se pudo leer la respuesta del asistente.'); }
      if (!response.ok || data.error || data.ok === false) throw new Error(typeof data.error === 'string' ? data.error : 'No se pudo completar la operación de voz.');
      return data;
    }
    async run(action) {
      if (this.busy) return;
      this.busy = true;
      const fieldset = this.shadowRoot.querySelector('fieldset');
      fieldset.disabled = true;
      this.setAttribute('aria-busy', 'true');
      try { await action(); } catch (error) { this.message(error.message || 'No se pudo completar la operación.', true); }
      finally { this.busy = false; fieldset.disabled = false; this.removeAttribute('aria-busy'); this.keyStatus(); }
    }
    providerFields() {
      const provider = this.$('engine').value;
      for (const name of ['edge','eleven']) this.$(`${name}-fields`).hidden = provider !== (name === 'eleven' ? 'elevenlabs' : name);
    }
    keyStatus() {
      const available = this.config.almacen_disponible;
      this.$('key-status').textContent = !available ? 'El almacén seguro del sistema no está disponible. La clave no se guardará en archivos.' : this.config.api_key_guardada ? 'Hay una clave guardada en el almacén seguro del sistema. Nunca se muestra aquí.' : 'No hay una clave guardada. Se almacenará en el almacén seguro del sistema.';
      this.$('save-key').disabled = !available;
      this.$('delete-key').disabled = !available || !this.config.api_key_guardada;
    }
    render() {
      for (const key of ['engine','voice','rate','pitch','elevenlabs_voice_id']) this.$(key).value = this.config[key] || '';
      const v = this.config.voice || '';
      const picker = this.$('edge-voice-picker');
      const customWrap = this.$('edge-custom-wrap');
      if (picker && customWrap) {
        if (!v || EDGE_VOICE_IDS.has(v)) {
          picker.value = v || 'es-MX-JorgeNeural';
          customWrap.hidden = true;
        } else {
          picker.value = '__custom__';
          customWrap.hidden = false;
        }
      }
      this.$('provider-name').textContent = providers[this.config.engine] || 'Configura tu voz';
      this.$('api-key').value = '';
      this.providerFields(); this.keyStatus();
    }
    async refresh(force=false) {
      if (demo) { this.message('Demostración local: configura el aspecto sin acciones reales.'); return; }
      if (this.dirty && !force) return;
      this.config = await this.request('/voz/configuracion');
      this.dirty = false; this.render();
      if (force) this.message('Configuración guardada recargada.');
    }
    async saveKey() {
      const input = this.$('api-key');
      const key = input.value;
      input.value = '';
      if (!key) throw new Error('Escribe una clave API para guardarla.');
      this.config = await this.request('/voz/configuracion', {api_key:key});
      this.keyStatus(); this.message('Clave guardada. Ahora puedes consultar y elegir una voz.'); this.broadcast();
    }
    async save() {
      if (demo) { this.message('Demostración local: no se han guardado cambios.'); return; }
      if (this.$('api-key').value) throw new Error('Usa Guardar clave antes de guardar la voz.');
      const payload = {};
      for (const key of ['engine','voice','rate','pitch','elevenlabs_voice_id']) payload[key] = this.$(key).value.trim();
      this.config = await this.request('/voz/configuracion', payload);
      this.dirty = false; this.render(); this.message('Voz guardada para las dos vistas y el DJ.'); this.broadcast();
    }
    async listVoices(cursor=null) {
      if (this.$('api-key').value) throw new Error('Guarda la clave antes de consultar las voces.');
      this.message('Consultando las voces de tu cuenta…');
      const data = await this.request('/voz/voces', {cursor, page_size:100});
      if (!cursor) { this.$('voice-picker').replaceChildren(new Option('Elige una voz de tu cuenta', '')); this.$('eleven-voices').replaceChildren(); }
      for (const voice of data.voces || []) { this.$('voice-picker').add(new Option(voice.nombre, voice.voice_id)); this.$('eleven-voices').append(new Option(voice.nombre, voice.voice_id)); }
      this.cursor = data.siguiente;
      this.$('next-voices').hidden = !data.hay_mas || !this.cursor;
      this.message(data.voces?.length ? 'Elige una voz y pulsa Guardar voz.' : 'Tu cuenta no devolvió voces en esta página. Puedes indicar un identificador manualmente.');
    }
    broadcast() { this.channel?.postMessage({changed:true}); }
  }
  customElements.define('taki-voz-preferencias', PreferenciasVoz);
  let widget;
  function mount() {
    const panel = document.getElementById('permissions-panel') || document.getElementById('settings-panel');
    if (!panel) return;
    const container = panel.querySelector('#sp-scroll') || panel;
    if (!widget) widget = document.createElement('taki-voz-preferencias');
    if (!container.contains(widget)) container.append(widget);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', mount, {once:true}); else mount();
  // The existing desktop settings renderer rebuilds #sp-scroll on every open.
  new MutationObserver(mount).observe(document.documentElement, {childList:true, subtree:true});
})();
