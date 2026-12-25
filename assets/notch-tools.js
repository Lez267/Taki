/* Herramientas locales de la isla. No importa dependencias ni consulta servicios externos. */
(() => {
  'use strict';
  const node = (tag, cls, text) => {
    const el = document.createElement(tag);
    if (cls) el.className = cls;
    if (text !== undefined) el.textContent = String(text);
    return el;
  };
  const button = (text, fn, cls = '') => {
    const el = node('button', `nt-button ${cls}`, text);
    el.type = 'button'; el.addEventListener('click', fn); return el;
  };
  const defaults = {mostrar_logo:true, mostrar_portada:true, notificaciones_taki:true, notificaciones_apps:false, previsualizar:true, privado:false};
  const clock = () => performance.now();
  const formatTime = seconds => {
    const value = Math.max(0, Math.ceil(Number(seconds) || 0));
    const hours = Math.floor(value / 3600), minutes = Math.floor(value % 3600 / 60);
    return `${hours ? `${hours}:` : ''}${String(minutes).padStart(2,'0')}:${String(value % 60).padStart(2,'0')}`;
  };
  const dateLabel = value => {
    const numeric = typeof value === 'number' || (typeof value === 'string' && /^-?\d+(\.\d+)?$/.test(value.trim()));
    const stamp = numeric ? Number(value) : value;
    const date = new Date(numeric && Math.abs(stamp) < 1e12 ? stamp * 1000 : stamp);
    return Number.isNaN(date.getTime()) ? '' : new Intl.DateTimeFormat('es-MX',{year:'numeric',day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'}).format(date);
  };
  const noteDateLabel = value => {
    if (!value) return '';
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return String(value);
    const now = new Date();
    const sameDay = date.getFullYear() === now.getFullYear() && date.getMonth() === now.getMonth() && date.getDate() === now.getDate();
    const hm = new Intl.DateTimeFormat('es-MX',{hour:'2-digit',minute:'2-digit'}).format(date);
    if (sameDay) return `Hoy · ${hm}`;
    const dm = new Intl.DateTimeFormat('es-MX',{day:'numeric',month:'short'}).format(date);
    return `${dm} · ${hm}`;
  };
  const SVG_EDIT = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 20h9"/><path d="M16.5 3.5a2.12 2.12 0 1 1 3 3L7 19l-4 1 1-4Z"/></svg>';
  const SVG_TRASH = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 6h18"/><path d="M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6M14 11v6"/></svg>';
  const SVG_NOTE_EMPTY = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z"/><path d="M14 2v6h6M8 13h8M8 17h5"/></svg>';
  window.TakiNotchTools = Object.freeze({create(api = {}) {
    const {request, demo = false} = api;
    const notice = api.notice || (() => {}), resize = api.resize || (() => {});
    let disposed = false, active = '', mounted = null, busy = false, initialized = false, notesLoaded = false;
    let options = {...defaults}, capabilities = {}, timers = [], notifications = [], notes = [];
    let lyricsOpts = {
      activo: false,
      desfase_ms: 0,
      modo_barra: 'cancion',
      estilo_letras: 'simple',
      intensidad_movimiento: 'media',
      mostrar_contexto: true,
      versos_largos: 'bloques',
      ocultar_micro_letra: true,
      desfases_reproductor: {},
    }, lyricsOptsBusy = false, activePlayerName = '';
    let optionsKey = '', errorText = '', notesError = '', notesBusy = false, nextDemoId = 1, ticker = null;
    const views = new Map(), seen = new Set(), pending = new Set();
    const demoTimers = new Map();
    if (demo) {
      notes = [{titulo:'Una idea para mañana',contenido:'Dar un paseo antes de empezar.\nReservar un momento para crear sin prisa.',actualizada:new Date().toISOString()}];
      notesLoaded = true;
      notifications = [{id:'demo-welcome',titulo:'Un lugar para tus pendientes',cuerpo:'Aquí verás los avisos de Taki.\nPuedes abrir cada aviso para leerlo completo.',origen:'Demostración',creado:new Date().toISOString()}];
      initialized = true; seen.add('demo-welcome');
    }
    const isVisible = () => !disposed && !document.hidden && active && mounted && mounted.isConnected && mounted.getClientRects().length > 0;
    const remaining = item => item.estado === 'activo' ? Math.max(0, item._seconds - (clock() - item._at) / 1000) : item._seconds;
    function emitTimers() {
      if (!disposed) api.onTimers?.(timers.map(item => ({id:item.id,etiqueta:item.etiqueta || 'Temporizador',restante:remaining(item),estado:item.estado})));
    }
    function applyOptions(next) {
      options = {...defaults,...next};
      const key = JSON.stringify(options);
      if (key !== optionsKey) { optionsKey = key; api.onOptions?.({...options}); }
      if (options.privado || !options.previsualizar) api.onPreview?.(null);
    }
    function accept(value = {}) {
      if (disposed) return;
      if (value.opciones) applyOptions(value.opciones);
      capabilities = value.capacidades || capabilities;
      if (Array.isArray(value.temporizadores)) {
        timers = value.temporizadores.filter(item => item.estado !== 'cancelado').map(item => ({...item,_seconds:Math.max(0,Number(item.restante) || 0),_at:clock()}));
        emitTimers();
      }
      if (Array.isArray(value.avisos)) {
        const retained = new Set(notifications.map(item => String(item.id)));
        const fresh = value.avisos.filter(item => !seen.has(String(item.id)) && !retained.has(String(item.id)));
        notifications = value.avisos;
        notifications.forEach(item => seen.add(String(item.id)));
        while (seen.size > 128) seen.delete(seen.values().next().value);
        if (initialized && options.previsualizar && !options.privado) {
          const newest = fresh[fresh.length - 1];
          if (newest) api.onPreview?.({...newest});
        }
      }
      initialized = true; errorText = ''; renderActive();
    }
    async function refresh() {
      if (disposed || busy || demo || document.hidden) return;
      busy = true;
      try { accept(await request('/notch')); }
      catch (error) { errorText = error.message || 'No se pudo conectar con Taki.'; renderActive(); }
      finally { busy = false; }
    }
    async function loadNotes() {
      if (disposed || demo || notesBusy) return;
      notesBusy = true;
      try { const value = await request('/panel_datos'); if (disposed) return; notes = value.notas || []; notesLoaded = true; notesError = ''; }
      catch (error) { notesError = error.message || 'No se pudieron cargar las notas.'; }
      finally { notesBusy = false; if (!disposed) renderActive(); }
    }
    const parseLyricsOpts = (raw = {}) => {
      const style = ['simple', 'flujo', 'cinetico', 'sencillo'].includes(raw.estilo_letras) ? raw.estilo_letras : 'simple';
      const intensity = ['suave', 'media', 'expresiva'].includes(raw.intensidad_movimiento) ? raw.intensidad_movimiento : 'media';
      const longLines = ['bloques', 'desplazar'].includes(raw.versos_largos) ? raw.versos_largos : 'bloques';
      const playerMap = raw.desfases_reproductor && typeof raw.desfases_reproductor === 'object' ? {...raw.desfases_reproductor} : {};
      return {
        activo: !!raw.activo,
        desfase_ms: Number(raw.desfase_ms) || 0,
        modo_barra: raw.modo_barra === 'letra' ? 'letra' : 'cancion',
        estilo_letras: style,
        intensidad_movimiento: intensity,
        mostrar_contexto: raw.mostrar_contexto !== false,
        versos_largos: longLines,
        ocultar_micro_letra: raw.ocultar_micro_letra !== false,
        desfases_reproductor: playerMap,
      };
    };
    async function loadLyricsOptions() {
      if (disposed || demo || lyricsOptsBusy) return;
      lyricsOptsBusy = true;
      try {
        const value = await request('/musica/letras');
        if (disposed) return;
        if (value?.pista?.reproductor) activePlayerName = String(value.pista.reproductor);
        if (value?.opciones && typeof value.opciones.activo === 'boolean') {
          lyricsOpts = parseLyricsOpts(value.opciones);
          api.onLyricsOptions?.({...lyricsOpts});
        }
      } catch {}
      finally { lyricsOptsBusy = false; if (!disposed && active === 'settings') renderActive(); }
    }
    async function saveLyricsOptions(patch) {
      if (disposed) return;
      if (demo) {
        const nextMap = patch.desfases_reproductor
          ? {...(lyricsOpts.desfases_reproductor || {}), ...patch.desfases_reproductor}
          : lyricsOpts.desfases_reproductor;
        lyricsOpts = parseLyricsOpts({...lyricsOpts, ...patch, desfases_reproductor: nextMap});
        api.onLyricsOptions?.({...lyricsOpts});
        renderActive();
        return;
      }
      if (pending.has('lyrics-opts')) return;
      pending.add('lyrics-opts');
      renderActive();
      try {
        const value = await request('/musica/letras', patch);
        if (disposed) return;
        if (value?.pista?.reproductor) activePlayerName = String(value.pista.reproductor);
        if (value?.opciones && typeof value.opciones.activo === 'boolean') {
          lyricsOpts = parseLyricsOpts(value.opciones);
        } else {
          lyricsOpts = parseLyricsOpts({...lyricsOpts, ...patch});
        }
        api.onLyricsOptions?.({...lyricsOpts});
      } catch (error) {
        notice(error.message || 'No se pudo guardar el ajuste de letras.');
      } finally {
        pending.delete('lyrics-opts');
        if (!disposed) renderActive();
      }
    }
    function demoAction(data) {
      if (data.accion === 'opciones') applyOptions({...options,...Object.fromEntries(Object.entries(data).filter(([key]) => key in defaults))});
      else if (data.accion === 'crear_temporizador') {
        const id = `demo-timer-${nextDemoId++}`;
        demoTimers.set(id,{id,etiqueta:data.etiqueta || 'Temporizador',estado:'activo',_seconds:data.segundos,_at:clock()});
      } else if (data.accion === 'descartar_aviso') notifications = notifications.filter(item => String(item.id) !== String(data.id));
      else {
        const item = demoTimers.get(data.id);
        if (item && data.accion === 'cancelar_temporizador') demoTimers.delete(data.id);
        else if (item) { item._seconds = remaining(item); item._at = clock(); item.estado = data.accion === 'pausar_temporizador' ? 'pausado' : 'activo'; }
      }
      timers = Array.from(demoTimers.values());
      emitTimers();
    }
    async function mutate(key, data, source) {
      if (disposed || pending.has(key)) return false;
      pending.add(key); if (source) source.disabled = true;
      try {
        if (demo) { demoAction(data); renderActive(); }
        else { const value = await request('/notch',data); if (disposed) return false; accept(value); await refresh(); }
        return true;
      } catch (error) { notice(error.message || 'No se pudo guardar el cambio.'); return false; }
      finally { pending.delete(key); if (source && source.isConnected) source.disabled = false;if (!disposed) renderActive(); }
    }
    function scaffold(title, description) {
      const root = node('section','notch-tools');
      root.setAttribute('aria-label', title);
      const header = node('header','nt-heading'); header.append(node('h2','',title),node('p','',description));
      const status = node('p','nt-status'); status.setAttribute('role','status'); status.hidden = true;
      root.append(header,status);
      return {root,status};
    }
    function empty(text) { return node('p','nt-empty',text); }
    function createTimers() {
      const view = scaffold('Temporizadores','Dale su tiempo a cada cosa.');
      const form = node('form','nt-timer-form');
      const durationLabel = node('label','nt-field','Minutos');
      const duration = node('input'); duration.type = 'number'; duration.min = '0.017'; duration.max = '1440'; duration.step = 'any'; duration.value = '5'; duration.required = true;
      duration.setAttribute('aria-label','Duración en minutos'); durationLabel.append(duration);
      const nameLabel = node('label','nt-field nt-label-field','Nombre');
      const name = node('input'); name.maxLength = 100; name.placeholder = 'Pausa, té, concentración…'; nameLabel.append(name);
      const start = node('button','nt-button nt-primary','Iniciar'); start.type = 'submit';
      form.append(durationLabel,nameLabel,start);
      const presets = node('div','nt-presets'); presets.setAttribute('aria-label','Duraciones rápidas');
      [1,5,15,25].forEach(minutes => presets.append(button(`${minutes} min`,() => {duration.value = String(minutes);duration.focus();})));
      form.addEventListener('submit',async event => {
        event.preventDefault(); const seconds = Math.round(Number(duration.value) * 60);
        if (!Number.isFinite(seconds) || seconds < 1 || seconds > 86400) {duration.setCustomValidity('Elige una duración de 1 segundo a 24 horas.');duration.reportValidity();return;}
        duration.setCustomValidity('');
        if (await mutate('create-timer',{accion:'crear_temporizador',segundos:seconds,etiqueta:name.value.trim()},start)) {name.value = '';notice(demo ? 'Temporizador de demostración iniciado.' : 'Temporizador iniciado.');}
      });
      duration.addEventListener('input',() => duration.setCustomValidity(''));
      const card = node('div','nt-timer-card');
      card.append(form,presets);
      const list = node('div','nt-timer-list'); view.root.append(card,list);
      view.rows = new Map(); view.list = list; return view;
    }
    function renderTimers(view) {
      const ids = new Set(timers.map(item => String(item.id)));
      view.rows.forEach((row,id) => {if (!ids.has(id)) {row.root.remove();view.rows.delete(id);}});
      view.list.querySelector('.nt-empty')?.remove();
      if (!timers.length) view.list.append(empty('Sin temporizadores. Elige unos minutos para empezar.'));
      timers.forEach(item => {
        const id = String(item.id); let row = view.rows.get(id);
        if (!row) {
          const root = node('article','nt-timer-row'), info = node('div','nt-timer-info'), title = node('h3'), state = node('span','nt-timer-state'), time = node('span','nt-timer-time');
          const toggle = button('Pausar',event => {const current = timers.find(t => String(t.id) === id);if (current) mutate(`timer-${id}`,{accion:current.estado === 'activo' ? 'pausar_temporizador' : 'reanudar_temporizador',id:current.id},event.currentTarget);});
          const cancel = button('Cancelar',event => mutate(`timer-${id}`,{accion:'cancelar_temporizador',id:item.id},event.currentTarget),'nt-quiet');
          info.append(title,state); const controls = node('div','nt-row-actions'); controls.append(toggle,cancel);root.append(info,time,controls);view.list.append(root);
          row = {root,title,state,time,toggle,cancel}; view.rows.set(id,row);
        }
        row.title.textContent = item.etiqueta || 'Temporizador';
        row.state.textContent = item.estado === 'terminado' ? 'Tiempo cumplido' : item.estado === 'pausado' ? 'En pausa' : 'En marcha';
        row.toggle.textContent = item.estado === 'pausado' ? 'Reanudar' : 'Pausar'; row.toggle.hidden = item.estado === 'terminado';row.cancel.hidden = item.estado === 'terminado';
        row.root.dataset.state = item.estado; row.time.textContent = formatTime(remaining(item));
        row.toggle.disabled = pending.has(`timer-${id}`); row.cancel.disabled = pending.has(`timer-${id}`);
      });
    }
    function createNotes() {
      const view = scaffold('Notas','Tus ideas siempre a la mano.');
      const countBadge = node('span','nt-notes-count','');
      countBadge.hidden = true;
      const headingEl = view.root.querySelector('.nt-heading');
      if (headingEl) headingEl.insertBefore(countBadge, headingEl.querySelector('p'));
      const grid = node('div','nt-notes-grid');
      const form = node('form','nt-note-form');
      const formHead = node('div','nt-note-form-head');
      const modePill = node('span','nt-note-mode','Nueva nota');
      const cancel = button('Cancelar',() => reset(),'nt-quiet nt-note-cancel');
      cancel.hidden = true;
      formHead.append(modePill,cancel);
      const title = node('input','nt-note-input-title');
      title.type = 'text'; title.maxLength = 200; title.placeholder = 'Título…'; title.setAttribute('aria-label','Título');
      const body = node('textarea','nt-note-input-body');
      body.rows = 4; body.maxLength = 10000; body.required = true; body.placeholder = 'Escribe una idea rápida…'; body.setAttribute('aria-label','Tu nota');
      const foot = node('div','nt-note-form-foot');
      const hint = node('span','nt-note-hint','Ctrl + ↵');
      const save = node('button','nt-button nt-primary nt-note-save','Guardar');
      save.type = 'submit';
      foot.append(hint,save);
      form.append(formHead,title,body,foot);
      let editingTitle = null;
      const syncEditing = () => {
        form.classList.toggle('is-editing', editingTitle !== null);
        view.list.querySelectorAll('.nt-note').forEach(el => {
          el.classList.toggle('is-editing', editingTitle !== null && el.dataset.noteTitle === editingTitle);
        });
      };
      const reset = () => {
        editingTitle = null;
        title.value = '';
        title.readOnly = false;
        body.value = '';
        cancel.hidden = true;
        modePill.textContent = 'Nueva nota';
        save.textContent = 'Guardar';
        syncEditing();
      };
      const startEdit = item => {
        editingTitle = item.titulo || 'Nota rápida';
        title.value = editingTitle;
        title.readOnly = true;
        body.value = item.contenido || '';
        cancel.hidden = false;
        modePill.textContent = 'Editando';
        save.textContent = 'Actualizar';
        syncEditing();
        body.focus();
      };
      body.addEventListener('keydown',event => {
        if ((event.ctrlKey || event.metaKey) && event.key === 'Enter') {
          event.preventDefault();
          form.requestSubmit();
        }
      });
      form.addEventListener('submit',async event => {
        event.preventDefault();if (pending.has('note-save')) return;
        const content = body.value.trim();if (!content) {body.setCustomValidity('Escribe algo para guardar la nota.');body.reportValidity();return;}
        const name = title.value.trim() || 'Nota rápida';pending.add('note-save');save.disabled = true;
        try {
          if (demo) {const item = {titulo:name,contenido:content,actualizada:new Date().toISOString()};notes = [...notes.filter(n => n.titulo !== name),item];}
          else {const value = await request('/panel_datos',{accion:'crear_nota',titulo:name,contenido:content});notes = value.notas || notes;}
          if (!disposed) {reset();renderActive();notice(demo ? 'Nota guardada en la demostración.' : 'Nota guardada.');if (!demo) api.refreshAgenda?.();}
        } catch (error) {notice(error.message || 'No se pudo guardar la nota.');}
        finally {pending.delete('note-save');save.disabled = false;}
      });
      body.addEventListener('input',() => body.setCustomValidity(''));
      const list = node('div','nt-note-list');
      grid.append(form,list);
      view.root.append(grid);
      Object.assign(view,{list,form,title,body,save,cancel,countBadge,reset,startEdit,syncEditing,getEditing:()=>editingTitle,notesKey:''});return view;
    }
    function renderNotes(view) {
      const count = notes.length;
      view.countBadge.textContent = count === 1 ? '1 nota' : `${count} notas`;
      view.countBadge.hidden = !notesLoaded || count === 0;
      const key = JSON.stringify(notes);if (view.notesKey === key && notesLoaded) {view.syncEditing();return;}view.notesKey = key;
      view.list.replaceChildren();
      if (!notes.length) {
        const box = node('div','nt-notes-empty');
        const ic = node('span','nt-notes-empty-ic');ic.innerHTML = SVG_NOTE_EMPTY;
        box.append(ic,node('strong','',notesLoaded ? 'Sin notas todavía' : 'Cargando notas…'),node('p','',notesLoaded ? 'Escribe una idea a la izquierda o pídele a Taki que la guarde.' : ''));
        view.list.append(box);
        return;
      }
      notes.slice().reverse().forEach(item => {
        const titulo = item.titulo || 'Nota rápida';
        const texto = item.contenido || '';
        const card = node('article','nt-note');
        card.dataset.noteTitle = titulo;
        const head = node('div','nt-note-head');
        const titleEl = node('h3','nt-note-title',titulo);
        const actions = node('div','nt-note-actions');
        const editBtn = node('button','nt-note-act nt-note-edit');
        editBtn.type = 'button'; editBtn.innerHTML = SVG_EDIT;
        editBtn.setAttribute('aria-label',`Editar ${titulo}`); editBtn.title = 'Editar nota';
        editBtn.addEventListener('click',event => {event.stopPropagation();view.startEdit(item);});
        const delBtn = node('button','nt-note-act nt-note-del');
        delBtn.type = 'button'; delBtn.innerHTML = SVG_TRASH;
        delBtn.setAttribute('aria-label',`Eliminar ${titulo}`); delBtn.title = 'Eliminar nota';
        delBtn.addEventListener('click',async event => {
          event.stopPropagation();
          if (delBtn.disabled) return;
          delBtn.disabled = true;
          card.classList.add('is-removing');
          try {
            if (demo) notes = notes.filter(n => (n.titulo || 'Nota rápida') !== titulo);
            else {const value = await request('/panel_datos',{accion:'borrar_nota',titulo:item.titulo});notes = value.notas || notes;}
            if (!disposed) {
              if (view.getEditing() === titulo) view.reset();
              renderActive();
              notice('Nota eliminada.');
              if (!demo) api.refreshAgenda?.();
            }
          } catch (error) {
            card.classList.remove('is-removing');
            delBtn.disabled = false;
            notice(error.message || 'No se pudo eliminar la nota.');
          }
        });
        actions.append(editBtn,delBtn);
        head.append(titleEl,actions);
        const content = node('p','nt-note-body',texto);
        const isLong = texto.length > 105 || (texto.match(/\n/g) || []).length >= 2;
        const foot = node('div','nt-note-foot');
        const date = node('span','nt-meta',noteDateLabel(item.actualizada));
        foot.append(date);
        let moreBtn = null;
        if (isLong) {
          moreBtn = node('span','nt-note-more','Ver más');
          foot.append(moreBtn);
          card.classList.add('is-expandable');
          card.addEventListener('click',() => {
            const expanded = card.classList.toggle('is-expanded');
            if (moreBtn) moreBtn.textContent = expanded ? 'Ver menos' : 'Ver más';
            resize();
          });
        }
        card.append(head,content,foot);
        view.list.append(card);
      });
      view.syncEditing();
    }
    function createNotifications() {
      const view = scaffold('Notificaciones','Los avisos que necesitan tu atención.');
      view.list = node('div','nt-notification-list');view.rows = new Map();view.root.append(view.list);return view;
    }
    function renderNotifications(view) {
      view.root.classList.toggle('nt-is-private',!!options.privado);
      if (options.privado) {
        view.list.replaceChildren(empty('Modo privado activo. Desactívalo en Opciones para leer tus avisos.'));view.rows.clear();return;
      }
      view.list.querySelector('.nt-empty')?.remove();
      const ids = new Set(notifications.map(item => String(item.id)));
      view.rows.forEach((row,id) => {if (!ids.has(id)) {row.root.remove();view.rows.delete(id);}});
      if (!notifications.length) view.list.append(empty('Todo al día. Los nuevos avisos aparecerán aquí.'));
      notifications.slice().reverse().forEach(item => {
        const id = String(item.id);let row = view.rows.get(id);
        if (!row) {
          const root = node('details','nt-notification'), summary = node('summary'), title = node('span','nt-notification-title'), meta = node('span','nt-meta'), content = node('p','nt-full-text');
          summary.append(title,meta);const actions = node('div','nt-row-actions');actions.append(button('Descartar',event => mutate(`notice-${id}`,{accion:'descartar_aviso',id:item.id},event.currentTarget),'nt-quiet'));
          root.append(summary,content,actions);root.addEventListener('toggle',resize);view.list.append(root);row = {root,title,meta,content};view.rows.set(id,row);
        }
        row.title.textContent = item.titulo || 'Aviso de Taki';row.meta.textContent = [item.origen || 'Taki',dateLabel(item.creado)].filter(Boolean).join(' · ');row.content.textContent = item.cuerpo || '';
      });
    }
    function appsAvailable() {
      const value = capabilities.notificaciones_apps;
      return value === true || !!(value && typeof value === 'object' && value.disponible === true);
    }
    function createSettings() {
      const view = scaffold('Opciones','');view.switches = new Map();
      const headEl = view.root.querySelector('.nt-heading');
      if (headEl) {
        const sub = headEl.querySelector('p');
        if (sub) sub.remove();
        const shortcuts = node('div','nt-head-actions');
        if (api.onDesign) {
          const b = button('Diseño',api.onDesign,'nt-quiet nt-head-pill');
          b.setAttribute('aria-label','Cambiar diseño');
          shortcuts.append(b);
        }
        if (api.onAiConfig) {
          const b = button('IA · Gemini',api.onAiConfig,'nt-quiet nt-head-pill');
          b.setAttribute('aria-label','Configurar clave API de Gemini u Ollama');
          shortcuts.append(b);
        }
        if (api.onPosition) {
          const b = button('Posición',api.onPosition,'nt-quiet nt-head-pill');
          b.setAttribute('aria-label','Posición y vistas');
          shortcuts.append(b);
        }
        if (shortcuts.childElementCount) headEl.append(shortcuts);
      }
      const makeSwitchRow = (key,label,description) => {
        const row = node('div','nt-setting'), copy = node('div','nt-setting-copy'), title = node('span','nt-setting-title',label), detail = node('p','nt-setting-detail',description);
        const toggle = button('',async event => {await mutate(`option-${key}`,{accion:'opciones',[key]:!options[key]},event.currentTarget);renderActive();},'nt-switch');
        toggle.setAttribute('role','switch');toggle.setAttribute('aria-label',label);copy.append(title,detail);row.append(copy,toggle);
        view.switches.set(key,{toggle,detail,description});
        return row;
      };
      const makeGroup = label => {
        const wrap = node('div','nt-group');
        wrap.append(node('span','nt-group-label',label));
        const card = node('div','nt-group-card');
        wrap.append(card);
        return {wrap,card};
      };

      const gMain = makeGroup('Barra y letras');
      gMain.card.append(
        makeSwitchRow('mostrar_logo','Mostrar logo','Identidad de Taki en la isla.'),
        makeSwitchRow('mostrar_portada','Portada en la barra','Muestra la carátula con música y letras; apagado usa el logo.')
      );
      const barModeRow = node('div','nt-setting nt-lyrics-bar-row');
      const barModeCopy = node('div','nt-setting-copy');
      barModeCopy.append(node('span','nt-setting-title','Barra en música'),node('p','nt-setting-detail','Nombre de la canción o letra en vivo.'));
      const barSeg = node('div','nt-seg');
      const songModeBtn = node('button','nt-seg-btn','Canción'); songModeBtn.type = 'button';
      const lyricModeBtn = node('button','nt-seg-btn','Letra'); lyricModeBtn.type = 'button';
      songModeBtn.addEventListener('click',() => saveLyricsOptions({modo_barra: 'cancion'}));
      lyricModeBtn.addEventListener('click',() => saveLyricsOptions({modo_barra: 'letra', activo: true}));
      barSeg.append(songModeBtn,lyricModeBtn);
      barModeRow.append(barModeCopy,barSeg);
      const styleRow = node('div','nt-setting nt-lyrics-style-row');
      const styleCopy = node('div','nt-setting-copy');
      styleCopy.append(node('span','nt-setting-title','Estilo de letras'),node('p','nt-setting-detail','Cinético lateral, resaltado estable, cascada o texto sencillo.'));
      const styleSelect = node('select','nt-select');
      styleSelect.setAttribute('aria-label','Estilo de letras');
      for (const [val, lbl] of [['flujo','Cinético (lateral)'],['simple','Resaltado estable'],['cinetico','Cascada vertical'],['sencillo','Texto sencillo']]) {
        const opt = document.createElement('option'); opt.value = val; opt.textContent = lbl; styleSelect.append(opt);
      }
      styleSelect.addEventListener('change',() => saveLyricsOptions({estilo_letras: styleSelect.value, activo: true}));
      styleRow.append(styleCopy,styleSelect);

      const motionRow = node('div','nt-setting nt-lyrics-motion-row');
      const motionCopy = node('div','nt-setting-copy');
      motionCopy.append(node('span','nt-setting-title','Intensidad de movimiento'),node('p','nt-setting-detail','Desplazamiento en modo cinético (respeta movimiento reducido).'));
      const motionSeg = node('div','nt-seg');
      const motionBtns = {};
      for (const [val, lbl] of [['suave','Suave'],['media','Media'],['expresiva','Expresiva']]) {
        const btn = node('button','nt-seg-btn',lbl); btn.type = 'button';
        btn.addEventListener('click',() => saveLyricsOptions({intensidad_movimiento: val}));
        motionSeg.append(btn);
        motionBtns[val] = btn;
      }
      motionRow.append(motionCopy,motionSeg);

      const ctxRow = node('div','nt-setting nt-lyrics-ctx-row');
      const ctxCopy = node('div','nt-setting-copy');
      ctxCopy.append(node('span','nt-setting-title','Contexto anterior y siguiente'),node('p','nt-setting-detail','Muestra versos vecinos en la vista ampliada.'));
      const ctxToggle = node('label','nt-toggle-check');
      const ctxInput = node('input'); ctxInput.type = 'checkbox'; ctxInput.setAttribute('aria-label','Mostrar contexto anterior y siguiente');
      const ctxTrack = node('span','nt-toggle-track'); ctxTrack.setAttribute('aria-hidden','true');
      ctxToggle.append(ctxInput,ctxTrack);
      ctxInput.addEventListener('change',() => saveLyricsOptions({mostrar_contexto: ctxInput.checked}));
      ctxRow.append(ctxCopy,ctxToggle);

      const longRow = node('div','nt-setting nt-lyrics-long-row');
      const longCopy = node('div','nt-setting-copy');
      longCopy.append(node('span','nt-setting-title','Versos largos en barra'),node('p','nt-setting-detail','Parte en bloques sincronizados o desplaza horizontalmente.'));
      const longSeg = node('div','nt-seg');
      const longBtns = {};
      for (const [val, lbl] of [['bloques','Bloques'],['desplazar','Desplazar']]) {
        const btn = node('button','nt-seg-btn',lbl); btn.type = 'button';
        btn.addEventListener('click',() => saveLyricsOptions({versos_largos: val}));
        longSeg.append(btn);
        longBtns[val] = btn;
      }
      longRow.append(longCopy,longSeg);

      const hideMicRow = node('div','nt-setting nt-lyrics-hidemic-row');
      const hideMicCopy = node('div','nt-setting-copy');
      hideMicCopy.append(node('span','nt-setting-title','Más espacio para letras'),node('p','nt-setting-detail','Oculta el micrófono del Notch hasta pasar el cursor.'));
      const hideMicToggle = node('label','nt-toggle-check');
      const hideMicInput = node('input'); hideMicInput.type = 'checkbox'; hideMicInput.setAttribute('aria-label','Ocultar micrófono hasta pasar el cursor');
      const hideMicTrack = node('span','nt-toggle-track'); hideMicTrack.setAttribute('aria-hidden','true');
      hideMicToggle.append(hideMicInput,hideMicTrack);
      hideMicInput.addEventListener('change',() => saveLyricsOptions({ocultar_micro_letra: hideMicInput.checked}));
      hideMicRow.append(hideMicCopy,hideMicToggle);

      const lyricsRow = node('div','nt-setting nt-lyrics-setting');
      const lyricsCopy = node('div','nt-setting-copy');
      lyricsCopy.append(node('span','nt-setting-title','Letras sincronizadas'),node('p','nt-setting-detail','Busca y sincroniza letras en Música.'));
      const lyricsToggle = node('label','nt-toggle-check');
      const lyricsInput = node('input'); lyricsInput.type = 'checkbox'; lyricsInput.setAttribute('aria-label','Letras sincronizadas');
      const lyricsTrack = node('span','nt-toggle-track'); lyricsTrack.setAttribute('aria-hidden','true');
      lyricsToggle.append(lyricsInput,lyricsTrack);
      lyricsInput.addEventListener('change',() => saveLyricsOptions({activo: lyricsInput.checked}));
      lyricsRow.append(lyricsCopy,lyricsToggle);

      const offsetRow = node('div','nt-setting nt-lyrics-offset-row');
      const offsetCopy = node('div','nt-setting-copy');
      const offsetTitle = node('span','nt-setting-title','Compensación temporal');
      const offsetDetail = node('p','nt-setting-detail','Por reproductor, aplicada una sola vez (en segundos).');
      offsetCopy.append(offsetTitle,offsetDetail);
      const stepper = node('div','nt-offset-stepper');
      const minusBtn = node('button','nt-offset-step','−'); minusBtn.type = 'button'; minusBtn.setAttribute('aria-label','Retrasar letras 0.2 segundos');
      const offsetInput = node('input','nt-offset-input'); offsetInput.type = 'number'; offsetInput.min = '-20'; offsetInput.max = '20'; offsetInput.step = '0.1'; offsetInput.value = '0'; offsetInput.setAttribute('aria-label','Compensación temporal en segundos');
      const unit = node('span','nt-offset-unit','s');
      const plusBtn = node('button','nt-offset-step','+'); plusBtn.type = 'button'; plusBtn.setAttribute('aria-label','Adelantar letras 0.2 segundos');
      const currentPlayerKey = () => {
        const name = activePlayerName || (typeof api.getPlayerName === 'function' ? api.getPlayerName() : '');
        return window.TakiLyrics?.normalizePlayerKey?.(name) || '';
      };
      const currentOffsetMs = () => {
        const pk = currentPlayerKey();
        const map = lyricsOpts.desfases_reproductor || {};
        if (pk && Number.isFinite(map[pk])) return map[pk];
        return Number(lyricsOpts.desfase_ms) || 0;
      };
      const commitOffset = sec => {
        const clamped = Math.max(-20, Math.min(20, Math.round(sec * 10) / 10));
        const ms = Math.round(clamped * 1000);
        const pk = currentPlayerKey();
        if (pk) saveLyricsOptions({desfases_reproductor: {[pk]: ms}});
        else saveLyricsOptions({desfase_ms: ms});
      };
      minusBtn.addEventListener('click',() => commitOffset(currentOffsetMs() / 1000 - 0.2));
      plusBtn.addEventListener('click',() => commitOffset(currentOffsetMs() / 1000 + 0.2));
      offsetInput.addEventListener('change',() => {
        const n = Number(offsetInput.value);
        if (Number.isFinite(n) && n >= -20 && n <= 20) commitOffset(n);
        else { offsetInput.value = String(currentOffsetMs() / 1000); notice('Usa un ajuste entre −20 y 20 segundos.'); }
      });
      stepper.append(minusBtn,offsetInput,unit,plusBtn);
      offsetRow.append(offsetCopy,stepper);
      gMain.card.append(barModeRow,lyricsRow,styleRow,longRow,hideMicRow,motionRow,ctxRow,offsetRow);
      view.lyricsControls = {lyricsInput,offsetInput,offsetTitle,minusBtn,plusBtn,songModeBtn,lyricModeBtn,styleSelect,motionBtns,ctxInput,longBtns,hideMicInput,currentPlayerKey,currentOffsetMs};

      const gPriv = makeGroup('Privacidad y avisos');
      const advDetails = node('details','nt-adv-details');
      const advSummary = node('summary','nt-adv-summary');
      advSummary.append(node('span','','Tipos de avisos'),node('small','','Taki, apps, vistas previas'));
      const advBody = node('div','nt-adv-body');
      advBody.append(
        makeSwitchRow('notificaciones_taki','Avisos de Taki','Recordatorios y temporizadores.'),
        makeSwitchRow('notificaciones_apps','Avisos de otras aplicaciones','Notificaciones del sistema.'),
        makeSwitchRow('previsualizar','Vista previa de avisos','Muestra nuevos avisos unos segundos.')
      );
      advDetails.append(advSummary,advBody);
      advDetails.addEventListener('toggle',resize);
      gPriv.card.append(advDetails,makeSwitchRow('privado','Modo privado','Oculta el contenido de avisos y vistas previas.'));

      const list = node('div','nt-setting-groups');
      list.append(gMain.wrap,gPriv.wrap);
      view.root.append(list);
      if (demo) view.root.append(node('p','nt-meta nt-demo-note','Demostración: los cambios se aplican solo a esta ventana.'));
      return view;
    }
    function renderSettings(view) {
      view.switches.forEach(({toggle,detail,description},key) => {
        const available = key !== 'notificaciones_apps' || appsAvailable();
        toggle.setAttribute('aria-checked',String(!!options[key]));toggle.disabled = (!available && !options[key]) || pending.has(`option-${key}`);
        const capability = capabilities.notificaciones_apps;
        detail.textContent = available ? description : typeof capability?.mensaje === 'string' ? capability.mensaje : 'No disponible en esta plataforma. Los avisos de Taki siguen disponibles.';
      });
      if (view.lyricsControls) {
        const {lyricsInput,offsetInput,offsetTitle,minusBtn,plusBtn,songModeBtn,lyricModeBtn,styleSelect,motionBtns,ctxInput,longBtns,hideMicInput,currentPlayerKey,currentOffsetMs} = view.lyricsControls;
        const busyLyrics = pending.has('lyrics-opts');
        const isLyricBar = lyricsOpts.modo_barra === 'letra';
        lyricsInput.checked = !!lyricsOpts.activo;
        lyricsInput.disabled = busyLyrics;
        songModeBtn.classList.toggle('active', !isLyricBar);
        lyricModeBtn.classList.toggle('active', isLyricBar);
        songModeBtn.setAttribute('aria-pressed', String(!isLyricBar));
        lyricModeBtn.setAttribute('aria-pressed', String(isLyricBar));
        songModeBtn.disabled = busyLyrics;
        lyricModeBtn.disabled = busyLyrics;
        if (document.activeElement !== styleSelect) styleSelect.value = lyricsOpts.estilo_letras || 'simple';
        styleSelect.disabled = busyLyrics;
        for (const [val, btn] of Object.entries(motionBtns)) {
          const activeM = (lyricsOpts.intensidad_movimiento || 'media') === val;
          btn.classList.toggle('active', activeM);
          btn.setAttribute('aria-pressed', String(activeM));
          btn.disabled = busyLyrics;
        }
        ctxInput.checked = lyricsOpts.mostrar_contexto !== false;
        ctxInput.disabled = busyLyrics;
        for (const [val, btn] of Object.entries(longBtns)) {
          const activeL = (lyricsOpts.versos_largos || 'bloques') === val;
          btn.classList.toggle('active', activeL);
          btn.setAttribute('aria-pressed', String(activeL));
          btn.disabled = busyLyrics;
        }
        hideMicInput.checked = lyricsOpts.ocultar_micro_letra !== false;
        hideMicInput.disabled = busyLyrics;
        const pk = currentPlayerKey();
        const pLbl = pk ? (window.TakiLyrics?.playerLabel?.(pk) || pk) : 'General';
        offsetTitle.textContent = `Compensación · ${pLbl}`;
        if (document.activeElement !== offsetInput) offsetInput.value = String(currentOffsetMs() / 1000);
        offsetInput.disabled = busyLyrics;
        minusBtn.disabled = busyLyrics;
        plusBtn.disabled = busyLyrics;
      }
    }
    function renderActive() {
      if (disposed || !active) return;const view = views.get(active);if (!view) return;
      const error = active === 'notes' ? notesError : errorText;
      view.status.textContent = error;view.status.hidden = !error;
      ({timers:renderTimers,notes:renderNotes,notifications:renderNotifications,settings:renderSettings})[active](view);resize();
    }
    function tick() {
      if (disposed || document.hidden) return;
      if (demo) demoTimers.forEach(item => {
        if (item.estado === 'activo' && remaining(item) <= 0) {
          item.estado = 'terminado';item._seconds = 0;
          const notification = {id:`notice-${item.id}`,titulo:'Tiempo cumplido',cuerpo:item.etiqueta,origen:'Temporizador · demostración',creado:new Date().toISOString()};
          notifications.push(notification);if (options.previsualizar && !options.privado && options.notificaciones_taki) api.onPreview?.(notification);
          emitTimers();renderActive();
        }
      });
      if (!isVisible() || active !== 'timers') return;
      const view = views.get('timers');timers.forEach(item => {const row = view?.rows.get(String(item.id));if (row) row.time.textContent = formatTime(remaining(item));});
    }
    function syncTicker() {
      clearInterval(ticker);ticker = null;
      if (isVisible() && active === 'timers') ticker = setInterval(tick,250);
    }
    function show(tab, container) {
      if (disposed) return;
      if (!['timers','notes','notifications','settings'].includes(tab) || !container) {active = '';mounted = null;syncTicker();return;}
      active = tab;mounted = container;
      if (!views.has(tab)) views.set(tab,({timers:createTimers,notes:createNotes,notifications:createNotifications,settings:createSettings})[tab]());
      const view = views.get(tab);if (view.root.parentElement !== container) container.replaceChildren(view.root);
      else if (container.firstElementChild !== view.root) container.replaceChildren(view.root);
      renderActive();syncTicker();if (tab === 'notes') loadNotes();if (tab === 'settings') loadLyricsOptions();refresh();
    }
    const poll = setInterval(() => {refresh();if (demo) {tick();emitTimers();}},1000);
    const visibility = () => {syncTicker();if (!document.hidden) {refresh();if (active === 'notes') loadNotes();}};
    document.addEventListener('visibilitychange',visibility);applyOptions(options);if (demo) emitTimers();refresh();
    return Object.freeze({show,refresh,dispose() {
      disposed = true;active = '';clearInterval(poll);clearInterval(ticker);document.removeEventListener('visibilitychange',visibility);api.onPreview?.(null);views.forEach(view => view.root.remove());views.clear();
    }});
  }});
})();
