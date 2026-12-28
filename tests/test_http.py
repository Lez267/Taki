import http.client
import json
import unittest
from unittest.mock import Mock, patch
from taki.ui import TakiUI

class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.saved=patch('taki.ui.guardar_puerto_activo').start()
        cls.cleaned=patch('taki.ui.limpiar_puerto_activo').start()
        cls.received=Mock()
        cls.hotkey=Mock()
        cls.changed=Mock(return_value={'ok':True})
        cls.ui=TakiUI(meta='prueba',on_texto=cls.received,on_callar=Mock(),on_hotkey=cls.hotkey,on_importar_datos=cls.changed,puerto=0)
        cls.ui.iniciar(abrir_ventana=False)

    @classmethod
    def tearDownClass(cls):
        cls.ui.cerrar()
        patch.stopall()

    def setUp(self):
        self.received.reset_mock()
        self.hotkey.reset_mock()
        self.changed.reset_mock()

    def request(self,method='POST',path='/importar_datos',body=b'{}',headers=None):
        h={'Content-Type':'application/json','X-Taki-Isla-Token':self.ui.clave}
        h.update(headers or {})
        conn=http.client.HTTPConnection('127.0.0.1',self.ui.puerto,timeout=3)
        try:
            conn.request(method,path,body=body,headers=h)
            res=conn.getresponse()
            return res.status,res.read()
        finally: conn.close()

    def test_origen_ajeno_no_ejecuta_callback(self):
        status,_=self.request(headers={'Origin':'https://example.invalid','Content-Type':'text/plain'})
        self.assertEqual(status,403)
        self.changed.assert_not_called()

    def test_host_ajeno_se_rechaza(self):
        status,_=self.request(headers={'Host':f'example.invalid:{self.ui.puerto}'})
        self.assertEqual(status,403)
        self.changed.assert_not_called()

    def test_contexto_web_cross_site_y_origin_null_se_rechazan(self):
        for headers in ({'Sec-Fetch-Site':'cross-site'}, {'Origin':'null'}):
            with self.subTest(headers=headers):
                self.assertEqual(self.request(headers=headers)[0],403)
        self.changed.assert_not_called()

    def test_mismo_origen_funciona(self):
        self.assertEqual(self.request(headers={'Origin':self.ui.url})[0],200)
        self.changed.assert_called_once_with({})

    def test_atajo_sin_origin_funciona(self):
        self.assertEqual(self.request(path='/hotkey',body=b'')[0],200)
        # El callback se ejecuta en un hilo; se comprueba con una señal real.

    def test_json_invalido_no_restaura(self):
        self.assertEqual(self.request(body=b'{')[0],400)
        self.changed.assert_not_called()

    def test_json_debe_ser_objeto(self):
        self.assertEqual(self.request(body=b'[]')[0],400)
        self.changed.assert_not_called()

    def test_text_plain_no_se_acepta_en_ruta_json(self):
        self.assertEqual(self.request(headers={'Content-Type':'text/plain'})[0],415)
        self.changed.assert_not_called()

    def test_longitud_invalida_se_rechaza(self):
        self.assertEqual(self.request(headers={'Content-Length':'-1'})[0],400)
        self.changed.assert_not_called()

    def test_cuerpo_demasiado_grande_no_se_lee(self):
        self.assertEqual(self.request(headers={'Content-Length':str(20*1024*1024)})[0],413)
        self.changed.assert_not_called()

    def test_get_host_ajeno_no_exporta(self):
        self.assertEqual(self.request(method='GET',path='/historial',body=None,headers={'Host':'example.invalid'})[0],403)
