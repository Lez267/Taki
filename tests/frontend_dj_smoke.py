"""Interacción real de Qt con opciones DJ y música/voz simuladas; no consume APIs."""
import argparse
import json
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from taki.dj import ModoDJ
from taki.isla import desktop_modules,run_desktop
from taki.ui import TakiUI
from test_dj import Musica


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--output-dir',type=Path,default=ROOT/'work'/'preview')
    args=parser.parse_args();args.output_dir.mkdir(parents=True,exist_ok=True)
    qt=desktop_modules();Core,Gui,Widgets,Channel,WebCore,WebWidgets=qt
    app=Widgets.QApplication([]);window=[None];failures=[];spoken=[];finish_checks=[0]
    def check(value,message):
        if not value:failures.append(message)
    def js(script,callback=lambda _:None):
        if window[0]:window[0].page.runJavaScript(script,callback)
        else:failures.append('No se encontró la ventana')
    def find():window[0]=next((w for w in app.topLevelWidgets() if w.windowTitle()=='Taki · Isla'),None)
    def open_dj():js("(() => { document.getElementById('summary-button').click();document.querySelector('[data-tab=dj]')?.click();return !!document.getElementById('dj-active');})()",lambda v:check(v,'Falta el panel DJ'))
    def enable():
        js("(() => {const e=document.getElementById('dj-active');if(!e)return false;if(e.checked)throw Error('El DJ no viene apagado');e.checked=true;document.getElementById('dj-form').requestSubmit();return true;})()")
    def test():
        check(dj.serializar()['opciones']['activo'],'Activar desde UI no se guardó')
        js("document.getElementById('dj-test')?.click()")
    def capture():
        check(len(spoken)==1,'La prueba manual no reprodujo exactamente un comentario')
        check(abs(media.volumen-.8)<.0001,'No se restauró el volumen de música')
        if window[0]:window[0].grab().save(str(args.output_dir/'taki-isla-dj.png'))
        js("JSON.stringify({visible:!document.getElementById('dj-panel')?.hidden,overflow:document.documentElement.scrollWidth>innerWidth,text:document.getElementById('dj-song')?.textContent,comment:document.getElementById('dj-comment')?.textContent,enabled:document.getElementById('dj-active')?.checked})",read)
    def read(raw):
        data=json.loads(raw)
        check(data['visible'] and not data['overflow'],'Panel oculto o desbordado')
        check(data['text'] and 'Mariposas' in data['text'],'Falta la canción detectada')
        check(data['comment'] and 'elección' in data['comment'],'Falta el comentario generado')
        check(data['enabled'],'Se perdió la selección de DJ')
    def disable():js("(() => {const e=document.getElementById('dj-active');if(e){e.checked=false;document.getElementById('dj-form').requestSubmit();}})()")
    def finish():
        # Esperar el resultado HTTP real: Qt puede agrupar temporizadores al renderizar.
        if dj.serializar()['opciones']['activo'] and finish_checks[0] < 20:
            finish_checks[0]+=1
            Core.QTimer.singleShot(100,finish)
            return
        check(not dj.serializar()['opciones']['activo'],'No se pudo apagar desde UI')
        app.quit()
    with tempfile.TemporaryDirectory() as tmp,patch('taki.ui.guardar_puerto_activo'),patch('taki.ui.limpiar_puerto_activo'):
        media=Musica()
        dj=ModoDJ(Path(tmp)/'dj.json',media,lambda *_:{'texto':'Qué buena elección, ¿te acompaña hoy?','tipo':'comentario','fuente':''},spoken.append)
        ui=TakiUI(meta='Prueba local DJ',on_texto=lambda _:None,on_callar=lambda:None,puerto=0,
                  get_dj=dj.serializar,on_dj=dj.actualizar,on_dj_comentar=dj.solicitar)
        ui.iniciar(False)
        try:
            for delay,fn in [(700,find),(1200,open_dj),(1700,enable),(2400,test),(6400,capture),(6900,disable),(7500,finish)]:Core.QTimer.singleShot(delay,fn)
            run_desktop(qt,ui.url+'/isla',0,token=ui.clave)
        finally:dj.cerrar();ui.cerrar()
    print(json.dumps({'fallos':failures,'comentarios':len(spoken)},ensure_ascii=False))
    return bool(failures)

if __name__=='__main__':raise SystemExit(main())
