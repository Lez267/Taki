import http.client,json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from taki.ui import TakiUI
from taki.escritorio_config import PreferenciasEscritorio

class EscritorioHttpTests(unittest.TestCase):
    def test_dos_clientes_comparten_ajustes_y_salir_requiere_token_del_supervisor(self):
        with tempfile.TemporaryDirectory() as tmp,patch('taki.ui.guardar_puerto_activo'),patch('taki.ui.limpiar_puerto_activo'),patch.dict(os.environ,{'TAKI_ISLA_TOKEN':'test-owner'}):
            prefs=PreferenciasEscritorio(Path(tmp)/'desktop.json');events=[]
            ui=TakiUI('test',lambda _:None,lambda:None,puerto=0,get_escritorio=prefs.serializar,on_escritorio=prefs.actualizar,get_voz_config=lambda:{'engine':'edge','api_key_guardada':True},on_salir=lambda:events.append('salir'))
            ui.iniciar(False)
            def call(method,path,data=None,headers=None):
                c=http.client.HTTPConnection('127.0.0.1',ui.puerto,timeout=3)
                h={'Content-Type':'application/json','X-Taki-Isla-Token':'test-owner',**(headers or {})}
                c.request(method,path,json.dumps(data) if data is not None else None,h)
                r=c.getresponse();raw=r.read();status=r.status;c.close();return status,raw
            try:
                self.assertEqual(call('POST','/escritorio',{'vista':'ambos','activacion':'apagado'})[0],200)
                state=json.loads(call('GET','/escritorio')[1]);self.assertEqual(state['vista'],'ambos');self.assertEqual(state['activacion'],'apagado')
                self.assertEqual(call('POST','/escritorio',{'activacion':'otro'})[0],400)
                self.assertEqual(call('POST','/escritorio',{'vista':'isla'},{'Origin':'https://foreign.test'})[0],403)
                self.assertEqual(call('POST','/salir',headers={'X-Taki-Isla-Token':'otra'})[0],401);self.assertEqual(events,[])
                self.assertEqual(call('POST','/salir')[0],200);self.assertEqual(events,['salir'])
                safe=json.loads(call('GET','/voz/configuracion')[1]);self.assertNotIn('api_key',safe)
            finally:ui.cerrar()
