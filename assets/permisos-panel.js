(() => {
  'use strict';
  if (window.__takiPermissionsPanel) return;
  window.__takiPermissionsPanel = true;
  const make = (tag, content, className) => {
    const node = document.createElement(tag);
    if (content !== undefined) node.textContent = String(content);
    if (className) node.className = className;
    return node;
  };
  const style = make('style');
  style.textContent = `
    .taki-permission-launcher{position:fixed;inset:auto 20px 20px auto;z-index:2147483000;border:1px solid #bfd2b970;border-radius:22px;background:#252d24;color:#eff3e8;padding:12px 17px;font:13px system-ui,sans-serif;box-shadow:0 4px 20px #0004;cursor:pointer}
    .taki-permission-dialog{width:min(460px,calc(100vw - 32px));max-height:calc(100vh - 40px);overflow:auto;background:#232720;color:#eff2e8;border:1px solid #80916d60;border-radius:22px;padding:24px;box-shadow:0 20px 80px #0007;font:14px/1.5 system-ui,sans-serif;text-align:left}
    .taki-permission-dialog::backdrop{background:#0007}.taki-permission-dialog h2{font-size:19px;line-height:1.4;margin:6px 0 12px;font-weight:500;overflow-wrap:anywhere}.taki-permission-dialog .op-eyeline{color:#e6cb92;font-size:12px;margin:0}.taki-permission-dialog p{white-space:pre-wrap;overflow-wrap:anywhere}.taki-permission-dialog details{font-size:12px;color:#c6cfbb;margin:15px 0}.taki-permission-dialog summary{cursor:pointer;padding:5px 0}.taki-permission-dialog pre{font:12px/1.5 monospace;white-space:pre-wrap;overflow-wrap:anywhere;max-height:170px;overflow:auto}.taki-permission-dialog .op-actions{display:flex;gap:10px;margin-top:20px}.taki-permission-dialog button{flex:1;min-height:40px;padding:9px 12px;border:1px solid #9daa8a70;border-radius:11px;background:#343c2e;color:#f0f3e8;font:13px system-ui,sans-serif;cursor:pointer}.taki-permission-dialog .op-allow{background:#bfd2b9;color:#253322;border-color:#bfd2b9}.taki-permission-dialog button:disabled{opacity:.55;cursor:wait}.taki-permission-dialog :focus-visible,.taki-permission-launcher:focus-visible{outline:2px solid #d1e2c4;outline-offset:4px}.taki-permission-dialog .op-feedback{font-size:12px;color:#f0bca7;margin:12px 0 0}.taki-permission-dialog .op-footer{display:flex;justify-content:space-between;gap:12px;margin-top:15px;font-size:11px;color:#b6c2a9}.taki-permission-dialog a{color:#c2d9b2}.taki-permission-dialog .op-later{border:0;background:none;padding:0;color:#c6cfbb;min-height:28px;font-size:11px;flex:0 auto}[hidden].taki-permission-launcher,[hidden].taki-permission-dialog{display:none!important}
  `;
  document.head.append(style);
  const launcher = make('button','Revisar permisos','taki-permission-launcher');
  launcher.type = 'button';
  launcher.hidden = true;
  const dialog = make('dialog',undefined,'taki-permission-dialog');
  dialog.id = 'taki-permission-dialog';
  dialog.setAttribute('aria-labelledby','op-title');
  dialog.setAttribute('aria-describedby','op-description');
  const eyebrow=make('p','Taki necesita tu decisión','op-eyeline');
  const title=make('h2'); title.id='op-title';
  const description=make('p'); description.id='op-description';
  const details=make('details'); const summary=make('summary','Ver detalles de la acción'); const args=make('pre'); details.append(summary,args);
  const feedback=make('p','','op-feedback'); feedback.setAttribute('role','status'); feedback.hidden=true;
  const actions=make('div',undefined,'op-actions');
  const reject=make('button','Rechazar'); reject.type='button';
  const approve=make('button','Permitir una vez','op-allow'); approve.type='button'; actions.append(reject,approve);
  const footer=make('div',undefined,'op-footer');
  const later=make('button','Revisar después','op-later'); later.type='button';
  const link=make('a','Abrir la isla'); link.href='/isla';
  footer.append(later,link); dialog.append(eyebrow,title,description,details,feedback,actions,footer);
  document.body.append(launcher,dialog);
  let pending=[];
  let current=null;
  let deciding=false;
  let refreshing=false;
  let disposed=false;
  let revision=0;
  let dismissedId=null;
  async function request(path,data) {
    const controller=new AbortController();
    const timeout=setTimeout(() => controller.abort(),12000);
    try {
      const response=await fetch(path,{method:data === undefined ? 'GET':'POST',cache:'no-store',headers:{'Content-Type':'application/json'},body:data === undefined ? undefined:JSON.stringify(data),signal:controller.signal});
      if (!response.ok) throw new Error(response.status === 404 || response.status === 409 ? 'Este permiso ya no está pendiente. Se actualizará la lista.' : `No se pudo enviar la decisión (${response.status}). Inténtalo de nuevo.`);
      const raw=await response.text();
      let result={}; try { result=JSON.parse(raw); } catch { /* Older servers return plain ok. */ }
      if (result.error || result.ok === false) throw new Error(String(result.error || result.mensaje || 'No se pudo registrar la decisión.'));
      return result;
    } catch (error) { if (error.name === 'AbortError') throw new Error('La solicitud tardó demasiado. Comprueba la conexión antes de volver a intentarlo.'); throw error; }
    finally { clearTimeout(timeout); }
  }
  function close() {
    if (dialog.open && typeof dialog.close === 'function') dialog.close();
    else { dialog.removeAttribute('open'); dialog.hidden=true; }
  }
  function show(item, force=false) {
    current=item || null;
    launcher.hidden=!pending.length;
    launcher.textContent=`Revisar ${pending.length === 1 ? 'permiso' : `${pending.length} permisos`}`;
    if (!current) { close(); return; }
    title.textContent=String(current.nombre || 'Acción pendiente');
    description.textContent=String(current.descripcion || 'Revisa esta acción antes de permitir que Taki continúe.');
    args.textContent=typeof current.argumentos === 'string' ? current.argumentos : JSON.stringify(current.argumentos || {},null,2);
    details.open=false;
    feedback.hidden=true;
    if (!force && dismissedId === String(current.id)) return;
    dialog.hidden=false;
    if (!dialog.open) {
      if (typeof dialog.showModal === 'function') dialog.showModal();
      else dialog.setAttribute('open','');
    }
  }
  async function refresh() {
    if (refreshing || disposed) return;
    refreshing=true;
    const revisionAtStart=revision;
    try {
      const data=await request('/permisos');
      if (revision !== revisionAtStart) return;
      pending=Array.isArray(data.pendientes) ? data.pendientes : [];
      const next=current && pending.find(item => String(item.id) === String(current.id));
      show(next || pending[0] || null);
    } catch (error) {
      if (current) { feedback.textContent=error.message; feedback.hidden=false; }
    } finally { refreshing=false; }
  }
  async function decide(permitir) {
    if (!current || deciding) return;
    const chosen=current;
    deciding=true; approve.disabled=true; reject.disabled=true; later.disabled=true; feedback.hidden=true;
    try {
      await request('/permisos',{id:chosen.id,permitir});
      revision++;
      pending=pending.filter(item => String(item.id) !== String(chosen.id));
      current=null; dismissedId=null; close(); show(pending[0] || null);
    } catch (error) {
      feedback.textContent=error.message; feedback.hidden=false;
      // Refresh stale requests, keeping the server as the source of truth.
      try {
        const data=await request('/permisos');
        pending=Array.isArray(data.pendientes) ? data.pendientes : [];
        if (!pending.some(item => String(item.id) === String(chosen.id))) show(pending[0] || null);
      } catch { /* Keep the explicit decision error visible for retry. */ }
    } finally { deciding=false; approve.disabled=false; reject.disabled=false; later.disabled=false; }
  }
  launcher.addEventListener('click',() => { dismissedId=null; show(pending[0] || null,true); refresh(); });
  later.addEventListener('click',() => { dismissedId=current ? String(current.id):null; close(); });
  dialog.addEventListener('cancel',event => { if (deciding) { event.preventDefault(); return; } dismissedId=current ? String(current.id):null; });
  approve.addEventListener('click',() => decide(true));
  reject.addEventListener('click',() => decide(false));
  const events=new EventSource('/events');
  events.onmessage=event => {
    try {
      const data=JSON.parse(event.data);
      const item=data.permiso || data.permission;
      if (item && item.id !== undefined) {
        revision++;
        pending=[item,...pending.filter(entry => String(entry.id) !== String(item.id))];
        if (!deciding) show(item);
      } else if (data.estado === 'permiso' || current) refresh();
    } catch { /* An incomplete state must not create a permission request. */ }
  };
  events.onopen=refresh;
  events.onerror=() => { if (current) { feedback.textContent='Sin conexión. La decisión se enviará cuando vuelvas a intentarlo.'; feedback.hidden=false; } };
  window.addEventListener('beforeunload',() => { disposed=true; events.close(); });
  refresh();
})();
