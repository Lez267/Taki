"""Carrusel con rueda y eventos SSE en Qt/HTTP reales; sin audio, IA ni red externa."""
import argparse,json,sys
from pathlib import Path
from datetime import datetime
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from taki.ui import TakiUI
from taki.isla import desktop_modules,run_desktop

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output-dir',type=Path,default=ROOT/'work'/'preview');args=parser.parse_args();args.output_dir.mkdir(parents=True,exist_ok=True)
    qt=desktop_modules();Core,Gui,Widgets,Channel,WebCore,WebWidgets=qt
    app=Widgets.QApplication([]);window=[None];fail=[];pending=[]
    def check(v,message):
        if not v:fail.append(message)
    def js(script,cb=lambda _:None):
        if window[0]:window[0].page.runJavaScript(script,cb)
        else:fail.append('No se encontró la ventana')
    def find():window[0]=next((w for w in app.topLevelWidgets() if w.windowTitle()=='Taki · Isla'),None)
    def wheel(delta=90):js("(() => {const e=new WheelEvent('wheel',{deltaY:"+str(delta)+",bubbles:true,cancelable:true});document.getElementById('island').dispatchEvent(e);return e.defaultPrevented;})()",lambda v:check(v,'La rueda no navega en Panorama contraída'))
    def inspect(page,filename):
        if window[0]:window[0].grab().save(str(args.output_dir/filename))
        js("JSON.stringify({page:document.getElementById('island').dataset.card,closed:document.getElementById('workspace').hidden,overflow:document.documentElement.scrollWidth>innerWidth,calendar:document.querySelectorAll('#compact-calendar .calendar-day').length,weather:document.getElementById('compact-weather')?.textContent})",lambda raw:read(raw,page))
    def read(raw,page):
        d=json.loads(raw);check(d.get('page')==page,f'Tarjeta esperada {page}, llegó {d.get("page")}');check(d['closed'],'El carrusel desplegó el panel');check(not d['overflow'],'Desbordamiento horizontal')
        if page=='agenda':check(d['calendar']>=28,'Falta el mes en la tarjeta compacta')
        if page=='clima':check(d.get('weather') and 'Xalapa' in d['weather'] and '22' in d['weather'],'Falta clima real del backend en la tarjeta compacta')
        if window[0]:
            vis=window[0].mask().boundingRect() if not window[0].mask().isEmpty() else window[0].rect()
            check(abs(vis.width()-420)<=2,'El carrusel cambió de ancho');check(vis.height()<440,'La isla dejó de ser compacta')
    def manual_panel():
        js("(() => {document.getElementById('compact-open')?.click();const e=new WheelEvent('wheel',{deltaY:100,bubbles:true,cancelable:true});document.getElementById('island').dispatchEvent(e);return !document.getElementById('workspace').hidden && !e.defaultPrevented;})()",lambda v:check(v,'El panel explícito no abre o la rueda lo bloquea'))
    def collapse():js("document.getElementById('collapse-button').click()")
    def permission():
        item={'id':'permiso-prueba','nombre':'enviar_aviso_celular','argumentos':{'mensaje':'ficticio'}};pending.append(item);ui.publicar('permiso',permiso=item)
    permission_attempts=[0]
    def inspect_permission():
        js("JSON.stringify({closed:document.getElementById('workspace').hidden,prompt:document.getElementById('permission-prompt').hidden,state:document.getElementById('island').dataset.state,name:document.getElementById('permission-name').textContent})",lambda raw:permission_result(json.loads(raw)))
    def permission_result(d):
        if (d['closed'] or d['prompt']) and permission_attempts[0]<20:
            permission_attempts[0]+=1;Core.QTimer.singleShot(100,inspect_permission);return
        check(not d['closed'] and not d['prompt'],'El carrusel ocultó una aprobación sensible: '+str(d));app.quit()
    today=datetime.now().date().isoformat()
    data={'ciudad':'Xalapa','temperatura':22,'codigo':2,'es_dia':True,'actualizado':today+'T12:00','horas':[{'hora':today+f'T{h}:00','temperatura':21,'codigo':2,'es_dia':True} for h in range(13,19)]}
    with patch('taki.ui.guardar_puerto_activo'),patch('taki.ui.limpiar_puerto_activo'):
        ui=TakiUI(meta='Carrusel aislado',on_texto=lambda _:None,on_callar=lambda:None,puerto=0,
                  get_apariencia=lambda:{'vista':'panorama','paleta':'noche','reloj_24h':True,'mostrar_musica':True},
                  get_clima=lambda:{'datos':data,'cargando':False,'error':''},get_musica=lambda:{'pista':{'titulo':'Mariposas en el aire','artista':'Álvaro Díaz','reproductor':'spotify','estado':'Playing'}},
                  get_panel_datos=lambda:{'recordatorios':[{'id':'1','cuando':today+'T15:00:00','mensaje':'Estudiar'}]},
                  get_permisos=lambda:{'modo':'supervisado','pendientes':pending,'historial':[]})
        ui.iniciar(False)
        try:
            events=[(700,find),(1300,wheel),(2150,lambda:inspect('clima','taki-compacta-clima.png')),(2400,wheel),(3250,lambda:inspect('agenda','taki-compacta-agenda.png')),(3500,wheel),(4350,lambda:inspect('musica','taki-compacta-musica.png')),
                    (4600,lambda:ui.publicar('clima',etiqueta='Xalapa')),(5100,lambda:ui.publicar('hablando',jarvis='Clima de Xalapa')),(5500,lambda:ui.publicar('esperando')),(5900,lambda:inspect('clima','taki-compacta-clima-auto.png')),
                    (6200,lambda:ui.publicar('agenda')),(7000,lambda:inspect('agenda','taki-compacta-agenda-auto.png')),(7250,manual_panel),(7650,collapse),(8150,permission),(8850,inspect_permission)]
            for delay,fn in events:Core.QTimer.singleShot(delay,fn)
            run_desktop(qt,ui.url+'/isla',0,token=ui.clave)
        finally:ui.cerrar()
    print(json.dumps({'fallos':fail},ensure_ascii=False));return bool(fail)
if __name__=='__main__':raise SystemExit(main())
