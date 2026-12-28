"""Reproducción aislada del refresco de geometría al pasar de centrado a manual."""
import json
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from taki.escritorio import ControlEscritorio
from taki.escritorio_config import PreferenciasEscritorio
from taki.isla import desktop_modules,run_desktop
from taki.ui import TakiUI

qt=desktop_modules();Core,Gui,Widgets,*_=qt
app=Widgets.QApplication([])
results={}
with tempfile.TemporaryDirectory() as tmp,patch('taki.ui.guardar_puerto_activo'),patch('taki.ui.limpiar_puerto_activo'):
    prefs=PreferenciasEscritorio(Path(tmp)/'escritorio.json')
    prefs.actualizar({'vista':'isla'})
    ui=TakiUI('Revisión',lambda _:None,lambda:None,puerto=0,get_escritorio=prefs.serializar,on_escritorio=prefs.actualizar,
              get_apariencia=lambda:{'vista':'panorama','paleta':'noche','reloj_24h':True,'mostrar_musica':True},
              get_panel_datos=lambda:{'recordatorios':[]},get_permisos=lambda:{'pendientes':[],'historial':[],'modo':'supervisado'})
    ui.iniciar(False);controller=ControlEscritorio(ui.url+'/isla',prefs)
    def check():
        controller.timer.stop()
        window=controller.island
        window.resize_island(420,204)
        results['centrado_visible']=list(window._visible_size)
        controller.options=prefs.actualizar({'posicion':'manual'})
        window.resize_island(420,204)
        window.resize_island(624,600)
        results['manual_expandida']=[window.width(),window.height()]
        results['cache_visible']=list(window._visible_size)
        controller.receive_options(prefs.serializar())
        results['tras_refrescar_mismos_ajustes']=[window.width(),window.height()]
        print(json.dumps(results))
        app.quit()
    Core.QTimer.singleShot(1800,check)
    try:run_desktop(qt,ui.url+'/isla',0,controller=controller,token=ui.clave)
    finally:ui.cerrar()

assert results["manual_expandida"] == results["tras_refrescar_mismos_ajustes"], results
