(() => {
  'use strict';
  const demo = new URLSearchParams(location.search).get('demo') === '1';
  const $ = id => document.getElementById(id);
  const island = $('island');
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
  // Pellizcar el touchpad (Ctrl + rueda para el navegador) ampliaría la isla como si fuera una página web.
  window.addEventListener('wheel', event => { if (event.ctrlKey) event.preventDefault(); }, {passive:false,capture:true});
  const labels = {reposo:'Taki',escuchando:'Te escucho',pensando:'Un momento',hablando:'Taki',musica:'Música',clima:'El clima',agenda:'Tu agenda',permiso:'Necesito tu permiso',recordatorio:'Es hora de recordarlo',ejecutando:'En marcha',error:'Revisa la conexión'};
  const descriptions = {reposo:'Aquí, cuando me necesites',escuchando:'Puedes hablar con naturalidad',pensando:'Estoy conectando las ideas…',hablando:'Tengo algo para ti',musica:'Un momento para escuchar',clima:'El cielo de tu ciudad',agenda:'Tus próximos momentos',permiso:'Tú tienes la última palabra',recordatorio:'Tienes un recordatorio pendiente',ejecutando:'Me estoy ocupando de ello',error:'Intentando reconectar…'};
  const aliases = {idle:'reposo',listening:'escuchando',thinking:'pensando',speaking:'hablando',music:'musica',permission:'permiso',reminder:'recordatorio',executing:'ejecutando',listo:'reposo',inactivo:'reposo',esperando:'reposo'};
  const modeDescriptions = {consulta:'Taki puede responder y consultar información. Las acciones que cambian algo permanecen desactivadas.',supervisado:'La música, las aplicaciones y los recordatorios cotidianos pueden continuar. Las acciones sensibles, y las direcciones que elige la IA después de leer contenido ajeno, necesitan tu aprobación.',amplio:'Permite las herramientas compatibles sin preguntar por cada acción. Este modo no concede permisos del sistema ni eleva privilegios.'};
  let native = false;
  let expanded = false;
  let autoCollapseOutside = false;
  let lastExpandAt = 0;
  let activeTab = 'chat';
  let currentState = 'reposo';
  let connected = demo;
  let permission = null;
  let pending = [];
  let activity = [];
  let mode = 'supervisado';
  let reminders = [];
  let messages = [];
  let lastUser = '';
  let lastAssistant = '';
  let noticeTimer;
  let resizeTimer;
  let messageSeen = false;
  let eventSource;
  let destroyed = false;
  let initializationDone = false;
  let stateRevision = 0;
  let widgets;
  let djTimer;
  let djDirty = false;
  let djData = {opciones:{activo:false,estilo:'equilibrado',intervalo_minutos:15,atenuacion:30,datos_curiosos:false,hablar_sin_atenuar:false},pista:null,estado:'Apagado',comentario:null};
  const busy = new Set();
  const demoTimers = new Set();

  function text(value, fallback = '') {
    if (value === null || value === undefined) return fallback;
    return typeof value === 'string' ? value : String(value);
  }
  function element(tag, className, content) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (content !== undefined) node.textContent = text(content);
    return node;
  }
  let lastNativeW = 0, lastNativeH = 0;
  function bridgeResize(allowShrink = true) {
    if (destroyed) return;
    const nativeResize = window.TakiNative?.resize;
    if (!nativeResize) return;
    const bodyStyle = getComputedStyle(document.body);
    const horizontalPadding = parseFloat(bodyStyle.paddingLeft) + parseFloat(bodyStyle.paddingRight);
    const verticalPadding = parseFloat(bodyStyle.paddingTop) + parseFloat(bodyStyle.paddingBottom);
    // Usar offsetHeight (layout real sin deformación de GSAP scale) para nunca recortar bordes al iniciar.
    const earPad = (!expanded && island.dataset.vista === 'notch') ? 28 : 0;
    const targetW = (expanded ? 600 : (widgets?.collapsedWidth || 304)) + earPad + horizontalPadding;
    const targetH = Math.ceil((island.offsetHeight || island.getBoundingClientRect().height) + verticalPadding);
    const width = allowShrink ? targetW : Math.max(lastNativeW, targetW);
    const height = allowShrink ? targetH : Math.max(lastNativeH, targetH);
    if (width === lastNativeW && height === lastNativeH) return;
    lastNativeW = width;
    lastNativeH = height;
    try { nativeResize(width, height); } catch { /* The browser preview has no native shell. */ }
  }
  function resize(immediate = false) {
    clearTimeout(resizeTimer);
    if (immediate || reducedMotion.matches) {
      bridgeResize(true);
      requestAnimationFrame(() => bridgeResize(true));
      return;
    }
    // Crecer de inmediato (1 cambio de ventana) para animar a 144 fps sin recortes;
    // encoger 1 sola vez al terminar la animación para evitar destellos negros en QWebEngineView.
    requestAnimationFrame(() => bridgeResize(false));
    resizeTimer = setTimeout(() => bridgeResize(true), 210);
  }
  let collapsing = false;
  let pendingOpenTimer = null;
  let pendingOpenResize = null;
  let pendingShrinkRaf = 0;
  function cancelPendingExpand() {
    if (pendingOpenTimer) { clearTimeout(pendingOpenTimer); pendingOpenTimer = null; }
    if (pendingOpenResize) { window.removeEventListener('resize', pendingOpenResize); pendingOpenResize = null; }
    if (pendingShrinkRaf) { cancelAnimationFrame(pendingShrinkRaf); pendingShrinkRaf = 0; }
    island.classList.remove('is-pre-expanding');
  }
  function scrollChatToBottom() {
    const panel = $('chat-panel');
    if (!panel || panel.hidden || $('workspace').hidden) return;
    panel.scrollTop = panel.scrollHeight;
    requestAnimationFrame(() => {
      if (!panel.hidden && !$('workspace').hidden) panel.scrollTop = panel.scrollHeight;
    });
  }
  function expand(value, focus = false) {
    if (value) {
      if (expanded && !collapsing && !pendingOpenTimer) {
        if (focus) setTimeout(() => $('chat-input').focus(), reducedMotion.matches ? 0 : 80);
        return;
      }
      cancelPendingExpand();
      collapsing = false;
      lastExpandAt = Date.now();
      expanded = true;

      const isPan = island.dataset.vista === 'panorama';
      const needsPreResize = Boolean(window.TakiNative?.resize && !reducedMotion.matches && window.innerWidth < 560);
      if (needsPreResize) {
        island.style.setProperty('--pre-w', isPan ? '396px' : '304px');
        island.style.setProperty('--pre-h', isPan ? `${island.offsetHeight || 132}px` : '56px');
        island.style.setProperty('--pre-r', isPan ? '26px' : '29px');
        island.classList.add('is-pre-expanding');
      }
      island.classList.add('expanded');
      $('workspace').hidden = false;
      widgets?.expansionChanged();
      for (const id of ['avatar-button','summary-button','compact-open']) $(id).setAttribute('aria-expanded', 'true');
      $('avatar-button').setAttribute('aria-label', 'Contraer Taki');

      const startMorph = () => {
        cancelPendingExpand();
        bridgeResize(true);
        syncWorkspaceHeader(activeTab, true);
        if (activeTab === 'chat') scrollChatToBottom();
        if (window.TakiMotion) {
          window.TakiMotion.animateExpand(true);
        } else if (!reducedMotion.matches && $('workspace').animate) {
          $('workspace').animate([{opacity:0,transform:'translateY(-5px)'},{opacity:1,transform:'translateY(0)'}], {duration:160,easing:'cubic-bezier(.22,1,.36,1)'});
        }
        resize(true);
        if (focus) setTimeout(() => $('chat-input').focus(), reducedMotion.matches ? 0 : 120);
      };

      if (needsPreResize) {
        const bodyStyle = getComputedStyle(document.body);
        const hPad = parseFloat(bodyStyle.paddingLeft) + parseFloat(bodyStyle.paddingRight);
        const vPad = parseFloat(bodyStyle.paddingTop) + parseFloat(bodyStyle.paddingBottom);
        const preW = 600 + hPad;
        const preH = (isPan ? 627 : 571) + (demo ? 35 : 0) + vPad;
        lastNativeW = preW;
        lastNativeH = preH;
        try { window.TakiNative.resize(preW, preH); } catch {}
        pendingOpenResize = () => {
          if (window.innerWidth >= 560) requestAnimationFrame(startMorph);
        };
        window.addEventListener('resize', pendingOpenResize);
        pendingOpenTimer = setTimeout(startMorph, 95);
        return;
      }

      startMorph();
      return;
    }

    if (!expanded || collapsing) return;
    cancelPendingExpand();
      const finishCollapse = () => {
      collapsing = false;
      expanded = false;
      island.classList.remove('expanded');
      $('workspace').hidden = true;
      widgets?.expansionChanged();
      for (const id of ['avatar-button','summary-button','compact-open']) $(id).setAttribute('aria-expanded', 'false');
      $('avatar-button').setAttribute('aria-label', 'Abrir Taki');
      if ($('workspace').contains(document.activeElement)) document.activeElement?.blur?.();
      bridgeResize(true);
    };

    if (window.TakiMotion && !reducedMotion.matches && expanded && island.classList.contains('expanded')) {
      collapsing = true;
      for (const id of ['avatar-button','summary-button','compact-open']) $(id).setAttribute('aria-expanded', 'false');
      window.TakiMotion.animateExpand(false, finishCollapse);
    } else {
      finishCollapse();
    }
  }
  function notice(message, error = false, persistent = false) {
    clearTimeout(noticeTimer);
    $('notice').textContent = message;
    $('notice').classList.toggle('error', error);
    $('notice').hidden = !message;
    if (message && !persistent) noticeTimer = setTimeout(() => { $('notice').hidden = true; resize(); }, 6500);
    resize();
  }
  function connection(value) {
    connected = value;
    island.dataset.connection=value ? 'online' : 'offline';
    $('connection-dot').classList.toggle('offline', !value);
    $('connection-banner').hidden = value;
    $('footer-status').textContent = 'Sin conexión · reconectando';
    if (demo) $('footer-status').textContent = 'Demostración local · sin acciones reales';
    else if (value) $('footer-status').textContent = 'Tu asistente personal';
    if (!value) $('state-text').textContent = 'Sin conexión · reconectando…';
    else $('state-text').textContent = descriptions[currentState] || descriptions.reposo;
    resize();
  }
  async function request(path, data) {
    if (demo) throw new Error('La demostración no puede conectarse al asistente.');
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 12000);
    try {
      const response = await fetch(path, {method:data === undefined ? 'GET' : 'POST',headers:{'Content-Type':'application/json'},cache:'no-store',body:data === undefined ? undefined : JSON.stringify(data),signal:controller.signal});
      if (!response.ok) throw new Error(`El asistente no pudo completar la solicitud (${response.status}).`);
      const raw = await response.text();
      let result;
      try { result = raw ? JSON.parse(raw) : {}; } catch { result = {ok:true}; }
      if (result && (result.error || result.ok === false)) throw new Error(text(result.error || result.mensaje, 'No se pudo completar la acción.'));
      return result;
    } catch (error) {
      if (error.name === 'AbortError') throw new Error('La solicitud tardó demasiado. Revisa la conexión antes de volver a intentarlo.');
      throw error;
    } finally { clearTimeout(timer); }
  }
  async function action(key, fn, controls = []) {
    if (busy.has(key)) return;
    busy.add(key);
    controls.forEach(control => { control.disabled = true; });
    try { await fn(); } catch (error) { notice(error.message || 'No se pudo completar la acción. Inténtalo de nuevo.', true, true); }
    finally { busy.delete(key); controls.forEach(control => { control.disabled = false; }); resize(); }
  }
  const WORKSPACE_TITLES = {
    chat: ['Chat', 'Conversación en vivo'],
    agenda: ['Agenda', 'Calendario y recordatorios'],
    dj: ['Música', 'DJ personal y letras'],
    weather: ['Clima', 'Pronóstico y entorno'],
    system: ['Equipo', 'Rendimiento en tiempo real'],
    appearance: ['Diseño', 'Estilo visual'],
    permissions: ['Ajustes', 'General'],
    notifications: ['Avisos', 'Notificaciones recientes'],
    timers: ['Temporizador', 'Cuenta regresiva'],
    notes: ['Notas', 'Apuntes rápidos'],
  };
  function syncWorkspaceHeader(tab, immediate = false) {
    const [title, sub] = WORKSPACE_TITLES[tab] || ['Taki', ''];
    const titleEl = $('workspace-section-title');
    const subEl = $('workspace-section-sub');
    const wsHidden = $('workspace')?.hidden;
    const instant = Boolean(immediate || wsHidden);
    if (titleEl) {
      if (window.TakiTextTransition?.transitionText) window.TakiTextTransition.transitionText(titleEl, title, { immediate: instant });
      else titleEl.textContent = title;
    }
    if (subEl) {
      if (window.TakiTextTransition?.transitionText) window.TakiTextTransition.transitionText(subEl, sub, { immediate: instant, mode: 'whole' });
      else subEl.textContent = sub;
    }
    const tabsNav = document.querySelector('#workspace .tabs');
    const activeBtn = tabsNav?.querySelector(`[data-tab="${tab}"]`);
    if (tabsNav && activeBtn && !activeBtn.closest('.tabs-tools')) {
      window.TakiTextTransition?.syncTabIndicator?.(tabsNav, activeBtn, { variant: 'underline', immediate: instant });
    } else if (tabsNav) {
      window.TakiTextTransition?.syncTabIndicator?.(tabsNav, null, { variant: 'underline', immediate: true });
    }
  }
  const panelScrolls = Object.create(null);
  function panelElementForTab(tab) {
    return ['notifications','timers','notes'].includes(tab) ? $('tools-panel') : $(`${tab}-panel`);
  }
  function showTab(tab, load = true) {
    const prevPanel = panelElementForTab(activeTab);
    if (prevPanel && !prevPanel.hidden) panelScrolls[activeTab] = prevPanel.scrollTop || 0;
    activeTab = tab;
    island.dataset.tab = tab;
    widgets?.tabChanged(tab);
    document.querySelectorAll('[data-tab]').forEach(button => {
      const selected = button.dataset.tab === tab;
      button.classList.toggle('active', selected);
      if (selected) button.setAttribute('aria-current', 'page'); else button.removeAttribute('aria-current');
    });
    const isToolTab = ['notifications','timers','notes'].includes(tab);
    for (const name of ['chat','agenda','permissions','dj','weather','system','appearance']) $(`${name}-panel`).hidden = name !== tab;
    if ($('tools-panel')) $('tools-panel').hidden = !isToolTab;
    island.classList.toggle('dj-open',tab === 'dj');
    syncWorkspaceHeader(tab);
    const nextPanel = panelElementForTab(tab);
    if (nextPanel && tab !== 'chat' && typeof panelScrolls[tab] === 'number') {
      nextPanel.scrollTop = panelScrolls[tab];
    }
    if (load && tab === 'dj') refreshDJ();
    if (load && tab === 'agenda') refreshAgenda();
    if (load && tab === 'permissions') refreshPermissions();
    if (tab === 'chat' && expanded) {
      if (typeof panelScrolls.chat === 'number' && panelScrolls.chat > 0) nextPanel.scrollTop = panelScrolls.chat;
      else scrollChatToBottom();
    }
    if (expanded) window.TakiMotion?.animateTab(tab);
    resize();
  }
  let thinkingLabel = '';
  function syncThinkingBubble() {
    const log = $('messages');
    if (!log) return;
    const prev = log.querySelector('.message.thinking');
    if (prev) prev.remove();
    if (currentState !== 'pensando' && currentState !== 'ejecutando') return;
    const nearBottom = $('chat-panel').scrollHeight - $('chat-panel').scrollTop - $('chat-panel').clientHeight < 90;
    const row = element('article', 'message assistant thinking');
    row.setAttribute('aria-live', 'polite');
    const p = element('p', 'thinking-pill');
    const dots = element('span', 'thinking-dots');
    dots.setAttribute('aria-hidden', 'true');
    dots.append(element('i'), element('i'), element('i'));
    p.append(dots, element('span', '', thinkingLabel || (currentState === 'ejecutando' ? 'Ejecutando acción…' : 'Pensando respuesta…')));
    row.append(element('span', 'message-label', 'Taki'), p);
    log.append(row);
    window.TakiMotion?.animateMessage(row);
    if (nearBottom) $('chat-panel').scrollTop = $('chat-panel').scrollHeight;
  }
  function renderMessages(animateLast = false) {
    if (!messages.length) { syncThinkingBubble(); return; }
    const log = $('messages');
    const nearBottom = $('chat-panel').scrollHeight - $('chat-panel').scrollTop - $('chat-panel').clientHeight < 65;
    log.replaceChildren();
    let lastRow = null;
    for (const message of messages.slice(-80)) {
      const row = element('article', `message ${message.rol === 'user' ? 'user' : 'assistant'}`);
      row.append(element('span','message-label',message.rol === 'user' ? 'Tú' : 'Taki'), element('p','',message.texto));
      log.append(row);
      lastRow = row;
    }
    if (animateLast && lastRow) window.TakiMotion?.animateMessage(lastRow);
    syncThinkingBubble();
    const visible = !$('workspace').hidden && !$('chat-panel').hidden;
    if (nearBottom || !messageSeen) scrollChatToBottom();
    if (visible) messageSeen = true;
    widgets?.messagesChanged?.(messages);
  }
  function addMessage(role, value) {
    if (!text(value).trim()) return;
    messages.push({rol:role,texto:text(value)});
    if (messages.length > 100) messages.shift();
    renderMessages(true);
  }
  function applyState(payload = {}) {
    stateRevision++;
    const next = aliases[payload.estado] || payload.estado || currentState;
    currentState = labels[next] ? next : 'reposo';
    thinkingLabel = text(payload.etiqueta || payload.accion || '').replaceAll('_',' ');
    island.dataset.state = currentState;
    if (window.TakiMotion?.morphText) {
      window.TakiMotion.morphText($('state-label'), labels[currentState], { duration: 0.46, align: 'start', blur: 7 });
    } else {
      $('state-label').textContent = labels[currentState];
    }
    const summary = currentState === 'ejecutando' ? (payload.accion || payload.etiqueta || descriptions[currentState]).replaceAll('_',' ') : currentState === 'pensando' ? (payload.etiqueta || descriptions[currentState]) : ['escuchando','permiso'].includes(currentState) ? (payload.etiqueta || descriptions[currentState]) : payload.jarvis || payload.etiqueta || descriptions[currentState];
    $('state-text').textContent = connected ? text(summary) : 'Sin conexión · reconectando…';
    $('voice-button').setAttribute('aria-label',currentState === 'escuchando' ? 'Detener escucha' : 'Activar voz');
    $('voice-button').title = currentState === 'escuchando' ? 'Detener escucha' : 'Activar voz';
    if (payload.usuario && payload.usuario !== lastUser) { lastUser = text(payload.usuario); addMessage('user', lastUser); }
    if (payload.jarvis && payload.jarvis !== lastAssistant) { lastAssistant = text(payload.jarvis); addMessage('assistant',lastAssistant); }
    syncThinkingBubble();
    const incomingPermission = payload.permiso || payload.permission;
    if (incomingPermission && incomingPermission.id !== undefined) {
      pending = [incomingPermission,...pending.filter(item => String(item.id) !== String(incomingPermission.id))];
      showPermission(incomingPermission);
    } else if (currentState !== 'permiso' && permission && !pending.some(item => String(item.id) === String(permission.id))) showPermission(null);
    if (currentState==='permiso' || (island.dataset.vista==='esencial' && ['escuchando','pensando','hablando','musica','clima','agenda','recordatorio','ejecutando'].includes(currentState))) expand(true);
    if (!demo && !incomingPermission && (currentState === 'permiso' || permission)) refreshPermissions();
    if (currentState === 'clima' && expanded) { showTab('weather'); }
    if (['recordatorio','agenda'].includes(currentState) && expanded) { showTab('agenda'); }
    document.querySelectorAll('.demo-state').forEach(button => button.classList.toggle('active',button.dataset.state === currentState));
    if ($('demo-native-state')) $('demo-native-state').value = currentState;
    widgets?.stateChanged(payload,currentState);
    resize();
  }
  function showPermission(item) {
    permission = item || null;
    $('permission-prompt').hidden = !permission;
    island.classList.toggle('has-permission',Boolean(permission));
    if (permission) {
      $('permission-name').textContent = text(permission.nombre,'Acción pendiente');
      $('permission-description').textContent = text(permission.descripcion,'Revisa esta acción antes de permitir que Taki continúe.');
      const args = permission.argumentos;
      $('permission-arguments').textContent = typeof args === 'string' ? args : JSON.stringify(args || {},null,2);
      $('permission-details').open = false;
      expand(true);
    }
    renderPermissions();
    resize();
  }
  function renderPermissions() {
    $('permission-mode').value = mode;
    $('mode-description').textContent = modeDescriptions[mode] || modeDescriptions.supervisado;
    $('permission-count').hidden = !pending.length;
    $('permission-count').textContent = String(pending.length);
    $('permission-list').replaceChildren();
    if (!pending.length) $('permission-list').append(element('p','muted','No hay acciones esperando tu aprobación.'));
    for (const item of pending) {
      const row = element('div','pending-permission');
      const open = element('button','text-button','Revisar');
      open.addEventListener('click',() => showPermission(item));
      row.append(element('span','',item.nombre || 'Acción pendiente'),open);
      $('permission-list').append(row);
    }
    $('activity-list').replaceChildren();
    if (!activity.length) $('activity-list').append(element('p','muted','Las decisiones aparecerán aquí.'));
    for (const item of activity.slice(-15).reverse()) {
      const verdict = item.permitir === false || ['rechazado','denegado'].includes(item.estado) ? 'Rechazada' : item.permitir === true || ['permitido','aprobado'].includes(item.estado) ? 'Permitida' : text(item.estado || item.resultado,'Registrada');
      $('activity-list').append(element('div','activity-item',`${text(item.nombre,'Acción')} · ${verdict}`));
    }
  }
  async function refreshPermissions() {
    if (demo) { renderPermissions(); return; }
    await action('permissions-load',async () => {
      const data = await request('/permisos');
      pending = Array.isArray(data.pendientes) ? data.pendientes : [];
      activity = Array.isArray(data.historial) ? data.historial : [];
      mode = Object.hasOwn(modeDescriptions,data.modo) ? data.modo : 'supervisado';
      const match = permission && pending.find(item => String(item.id) === String(permission.id));
      showPermission(match || pending[0] || null);
    });
  }
  async function decide(allow) {
    if (!permission) return;
    const chosen = permission;
    await action('permission-decision',async () => {
      if (!demo) await request('/permisos',{id:chosen.id,permitir:allow});
      pending = pending.filter(item => String(item.id) !== String(chosen.id));
      activity.push({...chosen,permitir:allow});
      showPermission(pending[0] || null);
      notice(demo ? (allow ? 'Demostración: acción permitida. No se ejecutó ninguna acción real.' : 'Demostración: acción rechazada. No se ejecutó ninguna acción real.') : (allow ? 'Permiso enviado. Taki puede continuar.' : 'Acción rechazada.'));
      if (demo) applyState({estado:'reposo',jarvis:allow ? 'En una sesión real, continuaría con la acción que aprobaste.' : 'Entendido. Esa acción queda cancelada.'});
      else await refreshPermissions();
    },[$('approve-button'),$('reject-button')]);
  }
  function formatDate(value) {
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? text(value,'Sin fecha') : new Intl.DateTimeFormat('es-MX',{day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'}).format(date);
  }
  function renderAgenda() {
    $('agenda-count').hidden = !reminders.length;
    $('agenda-count').textContent = String(reminders.length);
    $('reminders').replaceChildren();
    if (!reminders.length) $('reminders').append(element('p','muted','No tienes recordatorios pendientes. Puedes crear uno aquí.'));
    const visibleReminders = widgets ? widgets.renderCalendar(reminders) : reminders;
    if (!visibleReminders.length && reminders.length) $('reminders').append(element('p','muted','No hay recordatorios para este día.'));
    for (const item of visibleReminders) {
      const row = element('article','reminder');
      const body = element('div','reminder-body');
      body.append(element('p','reminder-title',item.mensaje || item.titulo || 'Recordatorio'),element('p','reminder-date',item.pendiente_confirmacion ? 'Pendiente de confirmar' : formatDate(item.cuando)));
      row.append(element('span','reminder-marker'),body);
      if (item.pendiente_confirmacion) {
        const confirm = element('button','text-button','Confirmar');
        confirm.addEventListener('click',() => action(`reminder-${item.id}`,async () => {
          if (demo) { reminders = reminders.filter(entry => entry.id !== item.id); renderAgenda(); notice('Demostración: recordatorio confirmado.'); }
          else { await request('/panel_datos',{accion:'confirmar_recordatorio',id:item.id}); await refreshAgenda(); }
        },[confirm]));
        row.append(confirm);
      }
      $('reminders').append(row);
    }
  }
  async function refreshAgenda() {
    if (demo) { renderAgenda(); return; }
    await action('agenda-load',async () => {
      const data = await request('/panel_datos');
      reminders = Array.isArray(data.recordatorios) ? data.recordatorios : [];
      renderAgenda();
    },[$('refresh-agenda')]);
  }
  function renderDJ() {
    const options = djData.opciones || {};
    const song = djData.pista;
    const clean = (s, isArt = false) => {
      let v = String(s || '').replace(/\s*[\(\[]\s*(?:official\s+)?(?:music\s+)?(?:video|audio|visualizer|lyric(?:s)?(?:\s+video)?|hd|4k)\s*[\)\]]/gi, '');
      if (isArt) v = v.replace(/\s*-\s*topic\b/gi, '').replace(/^Yo([A-Z])/, '$1').replace(/VEVO\b/g, '');
      return v.replace(/\s+/g, ' ').trim();
    };
    const prettyPlayer = (rep) => {
      const r = String(rep || '').toLowerCase();
      if (r.includes('spotify')) return 'Spotify';
      if (r.includes('firefox')) return 'YouTube · Firefox';
      if (r.includes('chrom') || r.includes('brave')) return 'YouTube';
      return rep ? rep.split('.')[0] : '';
    };
    let title = song?.titulo ? clean(song.titulo, false) : (options.activo ? 'Esperando tu música' : 'Tu próxima canción');
    let artist = song ? clean(song.artista || 'Artista', true) : '';
    if (song && title.includes(' - ')) {
      const idx = title.indexOf(' - ');
      const l = title.slice(0, idx).trim(), r = title.slice(idx + 3).trim();
      if (l.length >= 2 && r.length >= 2) { title = r; artist = l; }
    }
    $('dj-song').textContent = title;
    $('dj-artist').textContent = song ? [artist, prettyPlayer(song.reproductor)].filter(Boolean).join(' · ') : 'YouTube, Spotify y reproductores compatibles';
    const djImg = $('dj-art-img');
    if (djImg) {
      const artSrc = song?.portada_rev && !demo ? `/musica/portada?v=${encodeURIComponent(song.portada_rev)}` : '';
      if (artSrc) {
        if (djImg.getAttribute('src') !== artSrc) djImg.src = artSrc;
        djImg.hidden = false;
      } else {
        djImg.hidden = true;
        djImg.removeAttribute('src');
      }
      djImg.parentElement?.classList.toggle('has-art', !!artSrc);
      djImg.parentElement?.classList.toggle('is-playing', song?.estado === 'Playing');
    }
    const djPlay = $('dj-play');
    if (djPlay) {
      const playingNow = song?.estado === 'Playing';
      djPlay.innerHTML = playingNow
        ? '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="6" y="4.5" width="4.2" height="15" rx="1.4"/><rect x="13.8" y="4.5" width="4.2" height="15" rx="1.4"/></svg>'
        : '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7.5 4.5 19.5 12 7.5 19.5V4.5Z"/></svg>';
      djPlay.setAttribute('aria-label', playingNow ? 'Pausar' : 'Reproducir');
    }
    for (const cid of ['dj-prev','dj-play','dj-next']) {
      if ($(cid)) $(cid).disabled = !song && !demo;
    }
    $('dj-status').textContent = text(djData.estado,'Apagado');
    $('dj-comment').hidden = !djData.comentario?.texto;
    $('dj-comment').textContent = text(djData.comentario?.texto);
    const source = text(djData.comentario?.fuente);
    let validSource = false;
    try { validSource = new URL(source).protocol === 'https:'; } catch {}
    $('dj-source').hidden = !validSource;
    if (validSource) $('dj-source').href = source; else $('dj-source').removeAttribute('href');
    $('dj-test').disabled = !options.activo || !!djData.ocupado;
    if (!djDirty) {
      $('dj-active').checked = !!options.activo;
      $('dj-style').value = options.estilo || 'equilibrado';
      for (const [id,key] of [['dj-interval','intervalo_minutos'],['dj-duck','atenuacion']]) {
        const select = $(id);
        const value = String(options[key] || (key === 'atenuacion' ? 65 : 15));
        if (![...select.options].some(option => option.value === value)) {
          const num = Number(value);
          const label = key === 'atenuacion'
            ? `Bajar ${Math.max(0, 100 - num)}% (queda al ${num}%)`
            : `Al menos ${value} min`;
          const option = element('option','',label);
          option.value = value; select.append(option);
        }
        select.value = value;
      }
      $('dj-facts').checked = !!options.datos_curiosos;
      $('dj-without-duck').checked = !!options.hablar_sin_atenuar;
    }
    resize();
  }
  async function refreshDJ() {
    if (demo) { renderDJ(); return; }
    await action('dj-load',async () => { djData = await request('/dj'); renderDJ(); });
  }
  function readDJFormOptions() {
    return {
      activo: $('dj-active').checked,
      estilo: $('dj-style').value,
      intervalo_minutos: Number($('dj-interval').value),
      atenuacion: Number($('dj-duck').value),
      datos_curiosos: $('dj-facts').checked,
      hablar_sin_atenuar: $('dj-without-duck').checked,
    };
  }
  $('dj-form').addEventListener('input',() => { djDirty = true; });
  $('dj-form').addEventListener('submit',event => {
    event.preventDefault();
    const options = readDJFormOptions();
    action('dj-save',async () => {
      if (demo) { djData.opciones=options; djData.estado=options.activo ? 'Demostración: DJ activado solo en esta vista' : 'Apagado'; }
      else djData = await request('/dj',options);
      djDirty = false; renderDJ();
      notice(demo ? 'Demostración: opciones guardadas solo en esta vista.' : 'Opciones DJ guardadas.');
    },[$('dj-save')]);
  });
  $('dj-refresh').addEventListener('click',refreshDJ);
  for (const [cid, act] of [['dj-prev','previous'],['dj-play','play-pause'],['dj-next','next']]) {
    $(cid)?.addEventListener('click', () => action(`dj-media-${act}`, async () => {
      if (!demo) {
        await request('/musica/control', { accion: act });
        setTimeout(refreshDJ, 260);
      }
    }, [$(cid)]));
  }
  $('dj-test').addEventListener('click',() => action('dj-test',async () => {
    if (demo) {
      djData.pista={titulo:'Mariposas en el aire',artista:'Álvaro Díaz',reproductor:'Demostración'};
      djData.comentario={texto:'Aquí aparecerá un comentario nuevo de tu IA sobre la canción que está sonando.',tipo:'comentario',fuente:''};
      djData.estado='Demostración: sin reproducción ni llamadas de IA'; renderDJ(); applyState({estado:'musica',etiqueta:'Vista previa de tu DJ personal'});
    } else {
      if (djDirty) {
        djData = await request('/dj', readDJFormOptions());
        djDirty = false;
        renderDJ();
      }
      const result=await request('/dj/comentar',{}); notice(result.mensaje || 'Prueba solicitada.',!result.ok);
      await refreshDJ();
    }
  },[$('dj-test')]));
  function later(fn, delay) { const timer = setTimeout(() => { demoTimers.delete(timer); fn(); },delay); demoTimers.add(timer); }
  function clearDemoTimers() { for (const timer of demoTimers) clearTimeout(timer); demoTimers.clear(); }
  function demoState(state) {
    clearDemoTimers();
    if (state !== 'permiso') { pending = []; showPermission(null); }
    const content = {
      reposo:{},escuchando:{usuario:'¿Qué tengo pendiente para hoy?'},pensando:{etiqueta:'Revisando tu agenda…'},hablando:{jarvis:'Tienes la tarde libre. Podemos reservar un momento para eso que llevas posponiendo.'},musica:{etiqueta:'Una pausa para volver a lo importante'},clima:{etiqueta:'El cielo de tu ciudad'},agenda:{etiqueta:'Tus próximos momentos'},recordatorio:{etiqueta:'Preparar la reunión de mañana'},ejecutando:{etiqueta:'Preparando tu espacio de trabajo…'},permiso:{permiso:{id:'demo-permission',nombre:'Abrir tu navegador',descripcion:'Taki quiere abrir una ventana para buscar los horarios que pediste.',argumentos:{aplicacion:'Navegador predeterminado',motivo:'Consultar horarios'}}}
    };
    if (state === 'permiso') pending = [];
    applyState({estado:state,...content[state]});
  }
  $('avatar-button').addEventListener('click',() => expand(!expanded));
  $('summary-button').addEventListener('click',() => expand(!expanded));
  $('collapse-button').addEventListener('click',() => expand(false));
  document.querySelectorAll('[data-tab]').forEach(button => button.addEventListener('click',() => showTab(button.dataset.tab)));
  document.querySelector('#workspace .tabs')?.addEventListener('keydown', event => {
    if (!['ArrowRight', 'ArrowLeft', 'Home', 'End'].includes(event.key)) return;
    const allTabs = [...document.querySelectorAll('#workspace .tabs [data-tab]')];
    const idx = allTabs.indexOf(document.activeElement);
    if (idx < 0) return;
    event.preventDefault();
    const next = event.key === 'Home' ? 0 : event.key === 'End' ? allTabs.length - 1 : (idx + (event.key === 'ArrowRight' ? 1 : -1) + allTabs.length) % allTabs.length;
    allTabs[next].focus();
    showTab(allTabs[next].dataset.tab);
  });
  $('approve-button').addEventListener('click',() => decide(true));
  $('reject-button').addEventListener('click',() => decide(false));
  $('refresh-agenda').addEventListener('click',refreshAgenda);
  $('voice-button').addEventListener('click',() => action('voice',async () => {
    if (island.dataset.vista !== 'notch') expand(true);
    if (demo) { demoState(currentState === 'escuchando' ? 'reposo' : 'escuchando'); return; }
    await request(currentState === 'escuchando' ? '/cancelar' : '/hotkey',{});
    notice(currentState === 'escuchando' ? 'Solicitud para detener la escucha enviada.' : 'Solicitud para activar la voz enviada.');
  },[$('voice-button')]));
  $('stop-button').addEventListener('click',() => action('stop',async () => {
    if (demo) { clearDemoTimers(); pending=[]; showPermission(null); applyState({estado:'reposo'}); notice('Demostración detenida.'); return; }
    const results = await Promise.allSettled([request('/callar',{}),request('/cancelar',{})]);
    const failed = results.filter(result => result.status === 'rejected');
    if (failed.length) throw new Error(failed.map(result => result.reason.message).join(' '));
    notice('Solicitud para detener Taki enviada.');
  },[$('stop-button')]));
  async function sendQuickMessage(rawValue, { openFullChat = false, controls = [] } = {}) {
    const value = text(rawValue).trim();
    if (!value) return false;
    let sent = false;
    await action('send', async () => {
      if (demo) {
        clearDemoTimers(); addMessage('user', value); lastUser = value;
        if (openFullChat) showTab('chat', false);
        applyState({estado: 'pensando'});
        later(() => applyState({estado: 'hablando', jarvis: 'Esta es una vista de demostración. En la sesión real, tu mensaje llegará a Taki y su respuesta aparecerá aquí.'}), 1000);
        sent = true;
      } else {
        await request('/enviar', {texto: value});
        if (lastUser !== value) { lastUser = value; addMessage('user', value); }
        if (openFullChat) showTab('chat', false);
        notice('Mensaje enviado.');
        sent = true;
      }
    }, controls);
    return sent;
  }
  $('chat-form').addEventListener('submit', async event => {
    event.preventDefault();
    const value = $('chat-input').value.trim();
    if (!value) { $('chat-input').focus(); return; }
    const ok = await sendQuickMessage(value, { openFullChat: true, controls: [$('send-button')] });
    if (ok && $('chat-input').value.trim() === value) $('chat-input').value = '';
    $('chat-input').focus();
  });
  $('messages').addEventListener('click', event => {
    const chip = event.target.closest?.('.chat-chip[data-prompt]');
    if (!chip) return;
    const prompt = chip.getAttribute('data-prompt') || '';
    if (!prompt) return;
    $('chat-input').value = prompt;
    $('chat-form').requestSubmit();
  });
  $('reminder-form').addEventListener('submit',event => {
    event.preventDefault();
    const message = $('reminder-text').value.trim();
    const minutes = Number($('reminder-minutes').value);
    if (!message || !Number.isInteger(minutes) || minutes < 1 || minutes > 525600) { notice('Escribe un recordatorio y un plazo de 1 a 525600 minutos.',true); return; }
    const submit = $('reminder-form').querySelector('button');
    action('create-reminder',async () => {
      if (demo) { reminders.push({id:`demo-${Date.now()}`,mensaje:message,cuando:new Date(Date.now()+minutes*60000).toISOString()}); renderAgenda(); }
      else { await request('/panel_datos',{accion:'crear_recordatorio',mensaje:message,en_minutos:minutes,hora:''}); await refreshAgenda(); }
      $('reminder-text').value=''; notice(demo ? 'Demostración: recordatorio creado solo en esta vista.' : 'Recordatorio creado.');
    },[submit]);
  });
  $('permission-mode').addEventListener('change',() => {
    const selected = $('permission-mode').value;
    action('mode',async () => {
      try {
        if (!demo) await request('/modo_permisos',{modo:selected});
        mode=selected; renderPermissions(); notice(demo ? 'Demostración: modo actualizado solo en esta vista.' : 'Modo de permisos actualizado.');
      } catch (error) { $('permission-mode').value=mode; throw error; }
    },[$('permission-mode')]);
  });
  function collapseIfOutsideAllowed(forceFromNative = false) {
    if (destroyed || permission) return;
    if (!forceFromNative && !autoCollapseOutside) return;
    if (expanded) {
      if (Date.now() - lastExpandAt < 240) return;
      expand(false);
      return;
    }
    if (widgets?.notchOpen) {
      widgets.closeNotch();
    }
  }
  window.TakiAutoCollapse = collapseIfOutsideAllowed;
  window.addEventListener('taki-escritorio-changed', ev => {
    if (ev.detail && typeof ev.detail.cerrar_al_clic_fuera === 'boolean') {
      autoCollapseOutside = ev.detail.cerrar_al_clic_fuera;
    }
  });
  window.addEventListener('blur', () => {
    if (!autoCollapseOutside || (!expanded && !widgets?.notchOpen) || permission) return;
    setTimeout(() => { if (!document.hasFocus()) collapseIfOutsideAllowed(false); }, 70);
  });
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) collapseIfOutsideAllowed(false);
  });
  document.addEventListener('pointerdown', ev => {
    if (!autoCollapseOutside || (!expanded && !widgets?.notchOpen) || permission) return;
    if (!island.contains(ev.target) && !ev.target.closest?.('#is-select-menu')) {
      collapseIfOutsideAllowed(false);
    }
  });
  document.addEventListener('keydown',event => {
    if (event.key === 'Escape') {
      if (document.getElementById('is-select-menu')) return;
      if (expanded) { event.preventDefault(); expand(false); document.activeElement?.blur?.(); return; }
      if (widgets?.notchOpen) { event.preventDefault(); widgets.closeNotch(); document.activeElement?.blur?.(); return; }
      if (island.contains(document.activeElement)) { document.activeElement?.blur?.(); }
    }
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') { event.preventDefault(); expand(true,true); showTab('chat',false); }
  });
  window.addEventListener('resize', () => resize(false));
  window.addEventListener('taki-native-ready',() => {
    native = true;
    lastNativeW = 0;
    lastNativeH = 0;
    document.body.classList.add('native');
    if (demo) {
      $('demo-controls').hidden = true;
      if (!$('demo-native-state')) {
        const label = element('label','sr-only','Estado de demostración');
        label.htmlFor = 'demo-native-state';
        const picker = element('select','demo-native-state');
        picker.id = 'demo-native-state';
        for (const button of $('demo-states').children) {
          const option = element('option','',button.textContent);
          option.value = button.dataset.state;
          picker.append(option);
        }
        picker.value = currentState;
        picker.addEventListener('change',() => demoState(picker.value));
        $('demo-banner').append(label,picker);
      }
    }
    try { window.TakiNative?.setTopFlush?.(island.dataset.vista === 'notch'); } catch {}
    bridgeResize(true);
    resize(true);
  });
  window.addEventListener('beforeunload',() => { destroyed=true; eventSource?.close(); clearDemoTimers(); clearTimeout(noticeTimer); clearTimeout(resizeTimer); clearInterval(djTimer); widgets?.dispose(); });
  if (typeof ResizeObserver === 'function') new ResizeObserver(() => resize(false)).observe(island);
  widgets = window.TakiWidgets.create({demo,island,request,action,notice,resize,renderAgenda,refreshAgenda,expand,showTab,sendQuickMessage,getMessages: () => messages});
  renderAgenda(); renderPermissions(); renderDJ();
  if (demo) {
    document.body.classList.add('demo');
    $('demo-banner').hidden=false; $('demo-controls').hidden=false;
    reminders=[{id:'demo-1',mensaje:'Preparar la reunión de mañana',cuando:new Date(Date.now()+45*60000).toISOString(),pendiente_confirmacion:true},{id:'demo-2',mensaje:'Tomar un descanso y salir a caminar',cuando:new Date(Date.now()+90*60000).toISOString()}];
    renderAgenda(); connection(true); applyState({estado:'reposo'});
    for (const state of ['reposo','escuchando','pensando','hablando','musica','clima','agenda','permiso','recordatorio','ejecutando']) {
      const button=element('button',`demo-state${state === 'reposo' ? ' active' : ''}`,{reposo:'En reposo',escuchando:'Escuchando',pensando:'Pensando',hablando:'Hablando',musica:'Música',clima:'El clima',agenda:'Tu agenda',permiso:'Permiso',recordatorio:'Recordatorio',ejecutando:'Ejecutando'}[state]);
      button.dataset.state=state; button.addEventListener('click',() => demoState(state)); $('demo-states').append(button);
    }
  } else {
    connection(false);
    djTimer=setInterval(() => { if (activeTab === 'dj' && !document.hidden) refreshDJ(); },4000);
    eventSource = new EventSource('/events');
    eventSource.onopen = () => { connection(true); if (initializationDone) { refreshPermissions(); if (activeTab === 'agenda') refreshAgenda(); if (activeTab === 'dj') refreshDJ(); } };
    eventSource.onerror = () => connection(false);
    eventSource.onmessage = event => {
      try { const payload=JSON.parse(event.data); if (payload && typeof payload === 'object' && !Array.isArray(payload)) applyState(payload); }
      catch { notice('No se pudo leer una actualización del asistente.',true); }
    };
    const revisionAtStart=stateRevision;
    Promise.allSettled([
      request('/estado').then(data => { if (stateRevision === revisionAtStart) applyState(data); }),
      request('/historial').then(data => {
        const history=Array.isArray(data.mensajes) ? data.mensajes : Array.isArray(data) ? data : [];
        const valid=history.filter(item => item && item.texto).slice(-80).map(item => ({rol:item.rol === 'user' ? 'user' : 'assistant',texto:text(item.texto)}));
        // Merge messages received while the initial history was in flight.
        const live=messages.filter(item => !valid.some(previous => previous.rol === item.rol && previous.texto === item.texto));
        messages=[...valid,...live];
        const user=[...messages].reverse().find(item => item.rol === 'user');
        const assistant=[...messages].reverse().find(item => item.rol !== 'user');
        lastUser=user?.texto || ''; lastAssistant=assistant?.texto || ''; renderMessages();
      }),request('/escritorio').then(data => {
        if (data && typeof data.cerrar_al_clic_fuera === 'boolean') autoCollapseOutside = data.cerrar_al_clic_fuera;
      }).catch(() => {}),refreshPermissions(),refreshAgenda(),refreshDJ(),widgets.load()
    ]).then(results => {
      initializationDone=true;
      const failures=results.filter(result => result.status === 'rejected');
      if (failures.length) notice('Algunos datos no se pudieron cargar. Abre Agenda o Permisos para volver a intentarlo.',true,true);
    });
  }
  resize();
})();
