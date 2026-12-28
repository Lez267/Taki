"""Preferencias y clima con Qt y HTTP reales; proveedor y música simulados."""
import argparse,json,sys,tempfile
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from taki.apariencia import Apariencia
from taki.clima_visual import ServicioClima
from taki.ui import TakiUI
from taki.isla import desktop_modules,run_desktop
from test_clima_visual import ClimaTests

def main():
    qt=desktop_modules();Core,Gui,Widgets,Channel,WebCore,WebWidgets=qt
    app=Widgets.QApplication([]);window=[None];fail=[]
    def check(v,msg):
        if not v:fail.append(msg)
    def js(s,cb=lambda _:None):
        if window[0]:window[0].page.runJavaScript(s,cb)
    def find():window[0]=next((w for w in app.topLevelWidgets() if w.windowTitle()=='Taki · Isla'),None)
    def request_weather():js("(() => {document.getElementById('summary-button').click();document.querySelector('[data-tab=weather]').click();document.getElementById('weather-city-input').value='Xalapa';document.getElementById('weather-form').requestSubmit();})()")
    def inspect():
        js("JSON.stringify({vista:document.getElementById('island').dataset.vista,city:document.getElementById('weather-city').textContent,temp:document.getElementById('weather-temperature').textContent,hours:document.querySelectorAll('#weather-panel .wx-time').length,status:document.getElementById('weather-status').textContent})",read)
    def read(raw):
        data=json.loads(raw);check(data['vista']=='panorama','No se cargó preferencia persistente')
        check(data['city']=='Xalapa' and data['temp']=='22°','No se mostraron datos del backend')
        check(data['hours']==7 and 'demostración' not in data['status'],'Clima sin horas o confundido con demo')
    def save():js("(() => {document.querySelector('[data-tab=appearance]').click();document.getElementById('appearance-palette').value='aurora';document.getElementById('appearance-24h').checked=true;document.getElementById('appearance-form').requestSubmit();})()")
    attempts=[0]
    def finish():
        data=Apariencia(appearance.ruta).serializar()
        if (data['paleta']!='aurora' or not data['reloj_24h']) and attempts[0]<20:
            attempts[0]+=1;Core.QTimer.singleShot(100,finish);return
        check(data['paleta']=='aurora' and data['reloj_24h'],'No se guardó el diseño desde Qt')
        check(len(calls)==1,'La tarjeta repitió la consulta de clima')
        app.quit()
    class Client:
        def consultar(self,city):
            calls.append(city)
            # Datos tipados del contrato; nunca se consulta un proveedor externo.
            from taki.clima_visual import ClienteClima
            def get(url):return {'results':[{'name':city,'latitude':19,'longitude':-96}]} if 'geocoding' in url else ClimaTests().datos()
            return ClienteClima(get).consultar(city)
    with tempfile.TemporaryDirectory() as tmp,patch('taki.ui.guardar_puerto_activo'),patch('taki.ui.limpiar_puerto_activo'):
        calls=[];appearance=Apariencia(Path(tmp)/'apariencia.json');appearance.actualizar({'vista':'panorama'})
        weather=ServicioClima(Client())
        ui=TakiUI(meta='Widgets aislados',on_texto=lambda _:None,on_callar=lambda:None,puerto=0,get_apariencia=appearance.serializar,on_apariencia=appearance.actualizar,get_clima=weather.estado,on_clima=weather.solicitar)
        ui.iniciar(False)
        try:
            for t,fn in [(700,find),(1500,request_weather),(4200,inspect),(4500,save),(5400,finish)]:Core.QTimer.singleShot(t,fn)
            run_desktop(qt,ui.url+'/isla',0,token=ui.clave)
        finally:weather.cerrar();ui.cerrar()
    print(json.dumps({'fallos':fail,'consultas_clima':len(calls)},ensure_ascii=False));return bool(fail)
if __name__=='__main__':raise SystemExit(main())
