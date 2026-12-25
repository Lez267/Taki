"""Herramientas de la isla en Chrome real, con transporte local en memoria.

No inicia proveedores, HTTP ni integraciones del sistema.
"""
import argparse
import html
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = r"""
const failures=[],calls=[],previews=[],notices=[],timerSnapshots=[];
const check=(value,message)=>{if(!value)failures.push(message)};
const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const options={mostrar_logo:true,mostrar_portada:true,notificaciones_taki:true,notificaciones_apps:false,previsualizar:true,privado:false};
const createdSeconds=Math.floor(Date.now()/1000);
let timers=[],notes=[],avisos=[{id:'old',titulo:'Aviso anterior',cuerpo:'Una línea\nOtra línea',origen:'Taki',creado:createdSeconds}];
const snapshot=()=>({opciones:{...options},temporizadores:timers.map(x=>({...x})),avisos:avisos.map(x=>({...x})),capacidades:{notificaciones_apps:{disponible:false,mensaje:'No disponible en este sistema de prueba.'}}});
const request=async(path,data)=>{
  calls.push([path,data]);
  if(path==='/panel_datos'){
    if(data?.accion==='crear_nota')notes=[{titulo:data.titulo,contenido:data.contenido,actualizada:new Date().toISOString()}];
    if(data?.accion==='borrar_nota')notes=[];
    return {notas:notes};
  }
  if(data){
    if(data.accion==='crear_temporizador')timers.push({id:'timer',etiqueta:data.etiqueta,restante:data.segundos,estado:'activo'});
    if(data.accion==='pausar_temporizador')timers[0].estado='pausado';
    if(data.accion==='reanudar_temporizador')timers[0].estado='activo';
    if(data.accion==='cancelar_temporizador')timers[0].estado='cancelado';
    if(data.accion==='descartar_aviso')avisos=avisos.filter(x=>x.id!==data.id);
    if(data.accion==='opciones')Object.keys(options).forEach(key=>{if(key in data)options[key]=data[key]});
  }
  return snapshot();
};
(async()=>{
  const mount=document.querySelector('#mount');
  const tools=TakiNotchTools.create({request,onPreview:value=>{if(value)previews.push(value)},onTimers:value=>timerSnapshots.push(value),notice:value=>notices.push(value)});
  await wait(20);check(previews.length===0,'Los avisos iniciales provocaron una vista previa');
  tools.show('timers',mount);await wait(20);
  const duration=mount.querySelector('input[type=number]'),name=mount.querySelector('input:not([type=number])');
  duration.value='5';name.value='Una pausa';mount.querySelector('form').requestSubmit();await wait(30);
  check(mount.querySelector('.nt-timer-time')?.textContent==='05:00','No se creó el temporizador');
  const publicTimer=timerSnapshots.at(-1)?.[0];
  check(publicTimer?.id==='timer' && publicTimer?.etiqueta==='Una pausa' && publicTimer?.restante>299 && publicTimer?.estado==='activo','onTimers no recibió el temporizador normalizado');
  check(publicTimer && Object.keys(publicTimer).sort().join(',')==='estado,etiqueta,id,restante','onTimers expuso campos internos');
  const pause=mount.querySelector('.nt-timer-row button');pause.focus();await tools.refresh();
  check(document.activeElement===pause,'El polling reemplazó el botón con foco');pause.click();await wait(30);
  check(mount.querySelector('.nt-timer-state')?.textContent==='En pausa','No se pausó el temporizador');
  check(pause.textContent==='Reanudar','La acción de reanudación no apareció');pause.click();await wait(30);
  check(mount.querySelector('.nt-timer-state')?.textContent==='En marcha','No se reanudó el temporizador');
  mount.querySelectorAll('.nt-timer-row button')[1].click();await wait(30);
  check(!mount.querySelector('.nt-timer-row'),'Cancelar dejó un temporizador activo');
  tools.show('notes',mount);await wait(30);
  mount.querySelector('input').value='Idea';mount.querySelector('textarea').value='Primera línea\nSegunda línea';mount.querySelector('form').requestSubmit();await wait(30);
  check(mount.querySelector('.nt-note-title')?.textContent==='Idea','No se guardó la nota');
  mount.querySelector('.nt-note button').click();check(mount.querySelector('textarea').value.includes('Segunda línea'),'La edición perdió el contenido');
  check(mount.querySelector('input').readOnly,'Editar permitió renombrar y duplicar la nota');
  mount.querySelector('.nt-note-del').click();await wait(30);
  check(!mount.querySelector('.nt-note'),'Eliminar no borró la nota');
  check(!mount.querySelector('input').readOnly,'Eliminar la nota en edición no reinició el formulario');
  tools.show('notifications',mount);await wait(30);mount.querySelector('details').open=true;
  check(mount.querySelector('.nt-full-text').textContent==='Una línea\nOtra línea','Los avisos perdieron sus saltos de línea');
  const expectedDate=new Intl.DateTimeFormat('es-MX',{year:'numeric',day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'}).format(new Date(createdSeconds*1000));
  check(mount.querySelector('.nt-meta').textContent.includes(expectedDate),'La fecha epoch en segundos no coincide con el año y hora actuales');
  avisos.push({id:'new',titulo:'Nuevo aviso',cuerpo:'Texto completo\n'.repeat(60),origen:'Taki',creado:new Date().toISOString()});
  await tools.refresh();await tools.refresh();check(previews.length===1,'Un aviso nuevo no produjo exactamente una vista previa');
  const newDetails=Array.from(mount.querySelectorAll('details')).find(x=>x.textContent.includes('Nuevo aviso'));newDetails.open=true;
  const body=newDetails.querySelector('.nt-full-text');check(body.scrollHeight>body.clientHeight,'Un aviso largo no permite desplazamiento');
  tools.show('settings',mount);await wait(30);
  const switches=mount.querySelectorAll('[role=switch]');check(switches.length===6,'Faltan preferencias');
  check(switches[3].disabled && mount.textContent.includes('No disponible en este sistema'),'La integración no disponible se presentó como funcional');
  switches[5].click();await wait(30);check(switches[5].getAttribute('aria-checked')==='true','No se guardó el modo privado');
  tools.show('notifications',mount);await wait(30);check(!mount.querySelector('details') && mount.textContent.includes('Modo privado'),'El modo privado muestra contenido');
  avisos.push({id:'private',titulo:'Privado',cuerpo:'Secreto',origen:'Taki'});await tools.refresh();check(previews.length===1,'El modo privado mostró una vista previa');
  tools.show(null);options.privado=false;await tools.refresh();
  const retained=avisos[0];
  for(let i=0;i<160;i++){avisos=[retained,{id:`session-${i}`,titulo:'Nuevo aviso',cuerpo:'Un aviso de sesión'}];await tools.refresh();}
  const previewsAfterSession=previews.length;await tools.refresh();
  check(previews.length===previewsAfterSession,'Un aviso retenido volvió a mostrarse tras limitar la caché');
  check(previewsAfterSession===161,'La sesión larga perdió o repitió avisos nuevos');
  const count=calls.length,timerCount=timerSnapshots.length;tools.dispose();await wait(1100);check(calls.length===count,'dispose dejó una consulta activa');check(timerSnapshots.length===timerCount,'dispose dejó una actualización de temporizadores activa');
  let demoCalls=0;const demo=TakiNotchTools.create({demo:true,request:async()=>{demoCalls++;throw Error('La demo consultó la red')}});
  demo.show('timers',mount);mount.querySelector('input[type=number]').value='0.017';mount.querySelector('form').requestSubmit();await wait(30);check(!!mount.querySelector('.nt-timer-row'),'La demo no creó un temporizador');
  await wait(1300);check(mount.querySelector('.nt-timer-state')?.textContent==='Tiempo cumplido','El contador no llegó al final por sí solo');
  demo.show('notes',mount);await wait(30);check(!!mount.querySelector('.nt-note'),'La demo no muestra notas de ejemplo');
  demo.show('settings',mount);await wait(30);check(demoCalls===0,'La demo ejecutó llamadas del transporte');demo.dispose();
  document.querySelector('#result').textContent=JSON.stringify({failures,calls:calls.length,previews:previews.length,demoCalls});
})().catch(error=>{document.querySelector('#result').textContent=JSON.stringify({failures:[error.stack]})});
"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--chrome', default=shutil.which('google-chrome') or shutil.which('chromium'))
    args = parser.parse_args()
    if not args.chrome:
        raise SystemExit('Se necesita Chrome o Chromium para verificar la interfaz real.')
    css = (ROOT/'assets/notch-tools.css').read_text()
    source = (ROOT/'assets/notch-tools.js').read_text()
    page = '<!doctype html><meta charset="utf-8"><style>body{width:500px;background:#1f1f22;color:#edf0f3;font:14px sans-serif;--it-ink:#edf0f3;--it-ink-2:#aeb5bc;--it-surface-2:#28292c;--it-border:#45454a;--it-accent:#0171e3;--it-accent-2:#3e9efb;--it-btn-bg:#fff;--it-btn-ink:#111}'+css+'</style><main id="mount"></main><pre id="result">pending</pre><script>'+source+'</script><script>'+SCRIPT+'</script>'
    with tempfile.TemporaryDirectory(prefix='notch-tools-smoke-') as directory:
        path = Path(directory)/'tools.html'
        path.write_text(page)
        result = subprocess.run([args.chrome,'--headless','--no-sandbox','--disable-gpu','--disable-background-networking','--no-first-run','--no-default-browser-check','--virtual-time-budget=8000','--dump-dom',f'--user-data-dir={directory}/profile',path.as_uri()],capture_output=True,text=True,timeout=30)
        match = re.search(r'<pre id="result">(.*?)</pre>',result.stdout,re.S)
        if not match or match.group(1) == 'pending':
            print(result.stderr[-4000:])
            raise SystemExit('No se completó la verificación de Chrome.')
        report = json.loads(html.unescape(match.group(1)))
        print(json.dumps(report,ensure_ascii=False,indent=2))
        return bool(report['failures'])


if __name__ == '__main__':
    raise SystemExit(main())
