import http.client
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from taki.ui import TakiUI
from taki.letras import ServicioLetras
from taki.notch import ServicioNotch


class NotchHttpTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.n=ServicioNotch(Path(self.tmp.name)/'notch.json',iniciar=False)
        self.l=ServicioLetras(Path(self.tmp.name)/'letras.json',lambda:{'pista':None})
        self.patches=[patch('taki.ui.guardar_puerto_activo'),patch('taki.ui.limpiar_puerto_activo')]
        for p in self.patches:p.start()
        self.ui=TakiUI('test',lambda _:None,lambda:None,puerto=0,get_notch=self.n.estado,on_notch=self.n.accion,get_letras=self.l.estado,on_letras=self.l.actualizar)
        self.ui.iniciar(False)
    def tearDown(self):
        if hasattr(self,'ui'):self.ui.cerrar()
        self.n.cerrar();self.l.cerrar();self.tmp.cleanup()
        for p in self.patches:p.stop()
    def req(self,path,data=None,origin=None):
        c=http.client.HTTPConnection('127.0.0.1',self.ui.puerto,timeout=2)
        try:
            c.request('POST' if data is not None else 'GET',path,body=json.dumps(data) if data is not None else None,headers={'Content-Type':'application/json','X-Taki-Isla-Token':self.ui.clave,**({'Origin':origin} if origin else {})})
            r=c.getresponse();return r.status,r.read()
        finally:c.close()
    def test_local_endpoints_settings_timer_and_lyrics(self):
        self.assertEqual(self.req('/notch')[0],200)
        status,raw=self.req('/notch',{'accion':'crear_temporizador','segundos':30,'etiqueta':'café'})
        self.assertEqual(status,200);self.assertEqual(json.loads(raw)['temporizadores'][0]['restante'],30)
        status,raw=self.req('/musica/letras',{'activo':True,'desfase_ms':-100})
        self.assertEqual(status,200);self.assertEqual(json.loads(raw)['opciones']['desfase_ms'],-100)
    def test_bad_origin_and_invalid_options_do_not_change_state(self):
        self.assertEqual(self.req('/notch',{'accion':'opciones','mostrar_logo':False},'https://example.invalid')[0],403)
        self.assertTrue(self.n.estado()['opciones']['mostrar_logo'])
        self.assertEqual(self.req('/notch',{'accion':'crear_temporizador','segundos':True})[0],400)
        self.assertEqual(self.req('/musica/letras',{'activo':'si'})[0],400)
        self.assertEqual(self.req('/musica/letras',{'desfase_ms':20001})[0],400)
        self.assertFalse(self.l.estado()['opciones']['activo'])
    def test_new_assets_are_served(self):
        for name in ('letras.js','letras.css','notch-tools.js','notch-tools.css'):
            self.assertEqual(self.req('/assets/'+name)[0],200)

if __name__=='__main__':unittest.main()
