"""Prueba gráfica contra la API local con datos ficticios, sin iniciar app.main."""
import argparse
from pathlib import Path
import sys
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from taki.isla import desktop_modules,run_desktop
from taki.ui import TakiUI


def main():
    qt=desktop_modules();Core,Gui,Widgets,*_=qt
    app=Widgets.QApplication([])
    pending=[];failures=[];window=[None]
    def state():return {'modo':'supervisado','pendientes':list(pending),'historial':[]}
    with patch('taki.ui.guardar_puerto_activo'),patch('taki.ui.limpiar_puerto_activo'):
        ui=TakiUI(meta='prueba aislada',on_texto=lambda _:None,on_callar=lambda:None,get_permisos=state,puerto=0)
        ui.iniciar(False)
        try:
            def find():window[0]=next((w for w in app.topLevelWidgets() if w.windowTitle()=='Taki · Isla'),None)
            def js(script,callback):
                if window[0]:window[0].page.runJavaScript(script,callback)
                else:failures.append('No se encontró la ventana')
            def show():
                item={'id':'permiso-ficticio','nombre':'enviar_aviso_celular','descripcion':'Enviar un aviso ficticio','argumentos':{'mensaje':'prueba'}}
                pending.append(item);ui.publicar('permiso',permiso=item)
            def visible(value):
                if not value:failures.append('No se mostró el permiso pendiente')
            def expire():pending.clear();ui.publicar('esperando')
            def hidden(value):
                if not value:failures.append('El permiso vencido sigue visible')
            Core.QTimer.singleShot(700,find)
            Core.QTimer.singleShot(1100,show)
            Core.QTimer.singleShot(1900,lambda:js("!document.getElementById('permission-prompt').hidden",visible))
            Core.QTimer.singleShot(2100,expire)
            Core.QTimer.singleShot(3100,lambda:js("document.getElementById('permission-prompt').hidden",hidden))
            Core.QTimer.singleShot(3500,app.quit)
            run_desktop(qt,ui.url+'/isla',0,token=ui.clave)
        finally:ui.cerrar()
    print({'fallos':failures})
    return bool(failures)

if __name__=='__main__':raise SystemExit(main())
