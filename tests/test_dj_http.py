import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from taki.ui import TakiUI
from taki.dj import ModoDJ
from test_dj import Musica


class DJHttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.generados=[]
        cls.dj=ModoDJ(Path(cls.tmp.name)/'dj.json',Musica(),lambda *_:cls.generados.append(True),lambda _:None)
        cls.patches=[patch('taki.ui.guardar_puerto_activo'),patch('taki.ui.limpiar_puerto_activo')]
        for p in cls.patches:p.start()
        cls.ui=TakiUI(meta='prueba',on_texto=lambda _:None,on_callar=lambda:None,puerto=0,
                      get_dj=cls.dj.serializar,on_dj=cls.dj.actualizar,on_dj_comentar=cls.dj.solicitar)
        cls.ui.iniciar(False)
    @classmethod
    def tearDownClass(cls):
        cls.ui.cerrar();cls.dj.cerrar();cls.tmp.cleanup()
        for p in cls.patches:p.stop()
    def req(self,method,path,data=None,headers=None):
        conn=http.client.HTTPConnection('127.0.0.1',self.ui.puerto,timeout=2)
        try:
            conn.request(method,path,body=json.dumps(data) if data is not None else None,
                         headers={'Content-Type':'application/json','X-Taki-Isla-Token':self.ui.clave,**(headers or {})})
            r=conn.getresponse();return r.status,json.loads(r.read()) if r.status==200 else r.read()
        finally:conn.close()
    def test_get_solo_consulta_estado_sin_llamar_ia(self):
        status,data=self.req('GET','/dj')
        self.assertEqual(status,200);self.assertIn('opciones',data);self.assertEqual(self.generados,[])
    def test_validacion_opciones_y_origen_sin_efectos(self):
        self.assertEqual(self.req('POST','/dj',{'activo':'sí'})[0],400)
        self.assertEqual(self.req('POST','/dj',{'activo':True},{'Origin':'https://example.invalid'})[0],403)
        self.assertFalse(self.dj.serializar()['opciones']['activo'])
    def test_editar_opciones_y_probar_apagado(self):
        status,data=self.req('POST','/dj',{'intervalo_minutos':25})
        self.assertEqual(status,200);self.assertEqual(data['opciones']['intervalo_minutos'],25)
        self.assertFalse(self.req('POST','/dj/comentar',{})[1]['ok'])
        self.assertEqual(self.generados,[])
