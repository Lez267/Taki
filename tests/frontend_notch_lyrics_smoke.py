"""Ventana Qt real con música y letras inventadas; sin APIs ni micrófono."""
import json
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from taki.isla import desktop_modules,run_desktop
from taki.ui import TakiUI
from taki.notch import ServicioNotch

qt=desktop_modules();Core,Gui,Widgets,*_=qt
app=Widgets.QApplication([]);window=[None];failures=[];checks={};calls=[0]
out=ROOT/'work'/'notch-preview';out.mkdir(parents=True,exist_ok=True)
playing=[True];position=[1.0];anchor=[time.time()];style=['astryx'];appearance={'vista':'notch','estilo':'astryx','tema':'dark','color':'#3678ee','intensidad':75}
def song():
    return {'titulo':'Donde empieza el día','artista':'Taki · canción de prueba','album':'Sesión local','reproductor':'spotify','estado':'Playing' if playing[0] else 'Paused','duracion_seg':80,'posicion_seg':position[0]+(time.time()-anchor[0] if playing[0] else 0),'observado_en':time.time(),'velocidad':1}
lines=[{'inicio':1,'fin':5,'texto':'Enciende la mañana','palabras':[{'inicio':1,'fin':2.3,'texto':'Enciende '},{'inicio':2.3,'fin':3,'texto':'la '},{'inicio':3,'fin':5,'texto':'mañana'}]}, {'inicio':5,'fin':9,'texto':'Camina hacia la luz','palabras':[{'inicio':5,'fin':6.1,'texto':'Camina '},{'inicio':6.1,'fin':7,'texto':'hacia '},{'inicio':7,'fin':7.5,'texto':'la '},{'inicio':7.5,'fin':9,'texto':'luz'}]}, {'inicio':9,'fin':13,'texto':'Aquí comienza el día','palabras':[]}, {'inicio':13,'fin':17,'texto':'Una idea por descubrir','palabras':[]}]
def lyrics():
    calls[0]+=1
    return {'pista':song(),'estado':'lista','tipo':'palabra','lineas':lines,'fuente':'LRCLIB','opciones':{'activo':True,'desfase_ms':0}}
def js(code,callback=lambda _:None):
    if window[0]:window[0].page.runJavaScript(code,callback)
    else:failures.append('No se encontró la isla')
def check(ok,label):
    if not ok:failures.append(label)
def find():window[0]=next((w for w in app.topLevelWidgets() if w.windowTitle()=='Taki · Isla'),None)
def open_music():js("document.getElementById('notch-bar-toggle').click();document.querySelector('[data-notch-tab=music]').click()")
def read_state(label):
    js("JSON.stringify({line:(document.querySelector('.lyric-line.is-current .sr-only')||document.querySelector('.lyric-line.is-current'))?.textContent,words:[...document.querySelectorAll('.lyric-line.is-current .lyric-word')].map(w=>w.style.getPropertyValue('--sung')),text:document.getElementById('notch-shelf').innerText,overflow:document.documentElement.scrollWidth>innerWidth,music:!document.getElementById('notch-view-music').hidden,footerBottom:document.querySelector('.lyrics-player').getBoundingClientRect().bottom,shelfBottom:document.getElementById('notch-shelf').getBoundingClientRect().bottom})",lambda raw:checks.update({label:json.loads(raw)}))
def pause():position[0]=3.5;playing[0]=False;anchor[0]=time.time()
def seek():position[0]=6.0;playing[0]=True;anchor[0]=time.time()
def back():position[0]=1.1;playing[0]=False;anchor[0]=time.time()
def capture(name):
    def verified(raw):
        value=json.loads(raw)
        if name=='letras-claro':check(value['theme']=='light','No se aplicó tema claro')
        elif name.startswith('letras-'):check(value['style']==name[7:],'No se aplicó estilo '+name[7:])
        if window[0]:window[0].grab(window[0].mask().boundingRect()).save(str(out/(name+'.png')))
    js("JSON.stringify({style:document.getElementById('island').dataset.style,theme:document.getElementById('island').dataset.theme})",verified)
def next_style(name):
    style[0]=name
    js("document.getElementById('island').dataset.style="+json.dumps(name))
def tools():js("document.querySelector('[data-notch-tab=timers]').click()")
def finish():
    check(checks.get('first',{}).get('music'),'No abrió vista de música')
    check(not checks.get('first',{}).get('overflow',True),'Desbordamiento horizontal')
    check(checks.get('first',{}).get('footerBottom',999)<=checks.get('first',{}).get('shelfBottom',0),'La bandeja recorta letras o controles')
    a,b=checks.get('paused1',{}),checks.get('paused2',{})
    check(a.get('line')=='Enciende la mañana' and a.get('words')==b.get('words'),'Letras avanzan estando en pausa')
    check('Camina' in checks.get('seek',{}).get('line',''),'No siguió adelanto de canción')
    check('Enciende' in checks.get('back',{}).get('line',''),'No siguió retroceso de canción')
    app.quit()
with tempfile.TemporaryDirectory() as tmp,patch('taki.ui.guardar_puerto_activo'),patch('taki.ui.limpiar_puerto_activo'):
    n=ServicioNotch(Path(tmp)/'notch.json',iniciar=False)
    ui=TakiUI('Test Notch',lambda _:None,lambda:None,puerto=0,get_apariencia=lambda:appearance,on_apariencia=lambda d:(appearance.update(d) or appearance),get_musica=lambda:{'pista':song()},get_letras=lyrics,on_letras=lambda d:lyrics(),get_notch=n.estado,on_notch=n.accion,get_panel_datos=lambda:{'notas':[],'recordatorios':[]},get_sistema=lambda:{'bateria':{'presente':False},'cpu':{'porcentaje':21}},get_permisos=lambda:{'modo':'supervisado','pendientes':[],'historial':[]})
    ui.iniciar(False)
    steps=[(600,find),(1000,open_music),(2100,lambda:read_state('first')),(2300,lambda:capture('astryx-letras')),(2400,pause),(4100,lambda:read_state('paused1')),(5200,lambda:read_state('paused2')),(5400,seek),(6800,lambda:read_state('seek')),(6900,back),(8200,lambda:read_state('back')),(8400,tools),(8800,lambda:capture('temporizadores'))]
    steps.append((9100,lambda:js("document.querySelector('[data-notch-tab=music]').click()")))
    for i,name in enumerate(('studio','apple','material3','doodles','astryx')):
        t=9400+i*900
        steps.extend([(t,lambda name=name:js("document.querySelector('[data-is-style="+name+"]').click()")),(t+650,lambda name=name:capture('letras-'+name))])
    steps.extend([(14100,lambda:js("document.querySelector('[data-is-theme=light]').click()")),(14900,lambda:capture('letras-claro')),(15200,finish)])
    for delay,fn in steps:Core.QTimer.singleShot(delay,fn)
    try:run_desktop(qt,ui.url+'/isla',0,token=ui.clave)
    finally:ui.cerrar();n.cerrar()
print(json.dumps({'fallos':failures,'checks':checks,'lyricRequests':calls[0]},ensure_ascii=False));raise SystemExit(bool(failures))
