"""Dos ventanas reales con un servidor compartido, sin IA/micrófono/proveedor externo."""
import argparse,json,sys,tempfile
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from taki.isla import desktop_modules,run_desktop
from taki.escritorio import ControlEscritorio
from taki.escritorio_config import PreferenciasEscritorio
from taki.ui import TakiUI

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output-dir',type=Path,default=ROOT/'work/preview');args=parser.parse_args();args.output_dir.mkdir(parents=True,exist_ok=True)
    qt=desktop_modules();Core,Gui,Widgets,*_=qt;app=Widgets.QApplication([]);fail=[]
    def check(v,msg):
        if not v:fail.append(msg)
    with tempfile.TemporaryDirectory() as tmp,patch('taki.ui.guardar_puerto_activo'),patch('taki.ui.limpiar_puerto_activo'):
        prefs=PreferenciasEscritorio(Path(tmp)/'escritorio.json');prefs.actualizar({'vista':'ambos','activacion':'atajo'})
        pending=[];backup=Path(tmp)/'backup.json'
        ui=TakiUI('Prueba compartida',lambda _:None,lambda:None,puerto=0,on_exportar_datos=lambda:{'version':1,'memoria':['dato ficticio']},get_escritorio=prefs.serializar,on_escritorio=prefs.actualizar,get_permisos=lambda:{'pendientes':pending,'historial':[],'modo':'supervisado'},get_voz_config=lambda:{'engine':'edge','voice':'es-MX-JorgeNeural','rate':'+5%','pitch':'-3Hz','elevenlabs_voice_id':'','api_key_guardada':False,'almacen_disponible':True})
        ui.iniciar(False);controller=ControlEscritorio(ui.url+'/isla',prefs)
        def both():
            check(controller.desktop.isVisible() and controller.island.isVisible(),'No se abrieron ambas interfaces')
            check(controller.origin.netloc==controller.page.url().authority(),'El escritorio usa otro motor')
            controller.desktop.grab().save(str(args.output_dir/'taki-escritorio-unificado.png'))
            controller.island.hide();controller.desktop.hide()
        def tray_restore():
            controller.tray.activated.emit(Widgets.QSystemTrayIcon.ActivationReason.Trigger)
            check(controller.desktop.isVisible() or controller.island.isVisible(),'La bandeja no restaura ventanas')
            controller.hide_all()
        def permission():
            check(not controller.desktop.isVisible() and not controller.island.isVisible(),'No se ocultaron las ventanas')
            item={'id':'test','nombre':'enviar','argumentos':{}};pending.append(item);ui.publicar('permiso',permiso=item)
        def approval():
            check(controller.island.isVisible(),'La aprobación quedó oculta')
            controller.island.page.runJavaScript("!document.getElementById('permission-prompt').hidden",lambda v:check(v,'Falta la aprobación en la isla'))
            controller.update({'activacion':'apagado'})
        def settings():
            check(prefs.serializar()['activacion']=='apagado','No se guardó micrófono apagado')
            controller.update({'vista':'escritorio'});ui.publicar('esperando')
        def visible_desktop():
            check(controller.desktop.isVisible() and not controller.island.isVisible(),'No cambió la vista compartida')
            controller.show_settings()
            controller.page.runJavaScript("typeof togglePanelAjustes==='function' && document.getElementById('settings-panel').style.display!=='none'",lambda v:check(v,'El escritorio no puede abrir sus ajustes sin WebGL'))
        def capture_settings():
            controller.desktop.grab().save(str(args.output_dir/'taki-ajustes-unificados.png'))
            controller.page.runJavaScript('exportarDatos()')
        def verify_export():
            check(backup.is_file() and 'dato ficticio' in backup.read_text(),'La exportación del escritorio no guarda el respaldo')
        def adjust_position():controller.position_dialog()
        def set_position():
            dialog=next((w for w in app.topLevelWidgets() if w.windowTitle()=='Posición de la isla'),None)
            check(dialog is not None,'Falta el ajuste visual de posición')
            if dialog:
                dialog.findChild(Widgets.QSpinBox,'position-x').setValue(60)
                dialog.findChild(Widgets.QSpinBox,'position-y').setValue(35)
                dialog.accept()
        def check_position():
            data=prefs.serializar();check(data['posicion']=='manual' and data['posicion_x']==60 and data['posicion_y']==35,'No se guardó la posición manual')
        try:
            for t,f in [(1800,both),(2000,tray_restore),(2200,permission),(2900,approval),(3600,settings),(4400,visible_desktop),(5200,capture_settings),(6000,verify_export),(6200,adjust_position),(6600,set_position),(7300,check_position),(7700,app.quit)]:Core.QTimer.singleShot(t,f)
            with patch.object(Widgets.QFileDialog,'getSaveFileName',return_value=(str(backup),'JSON')):
                run_desktop(qt,ui.url+'/isla',0,controller=controller,token=ui.clave)
        finally:ui.cerrar()
    print(json.dumps({'fallos':fail},ensure_ascii=False));return bool(fail)
if __name__=='__main__':raise SystemExit(main())
