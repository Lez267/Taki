import http.client
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from taki.apariencia import Apariencia
from taki.ui import TakiUI


class AparienciaHttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.apariencia = Apariencia(Path(cls.tmp.name) / 'apariencia.json')
        cls.solicitudes = []
        cls.patches = [patch('taki.ui.guardar_puerto_activo'), patch('taki.ui.limpiar_puerto_activo')]
        for p in cls.patches:
            p.start()
        cls.ui = TakiUI(meta='prueba', on_texto=lambda _: None, on_callar=lambda: None,
                        puerto=0, get_apariencia=cls.apariencia.serializar,
                        on_apariencia=cls.apariencia.actualizar,
                        get_musica=lambda: {'pista': {'titulo': 'Prueba'}},
                        on_musica_control=lambda accion: {'ok': True, 'accion': accion},
                        on_extension=lambda nav: {'ok': True, 'navegador': nav},
                        get_perfil=lambda: {'nombre_asistente': 'Taki'},
                        on_perfil=lambda d: {'nombre_asistente': 'Taki', **d},
                        get_clima=lambda: {'datos': None, 'cargando': False, 'error': ''},
                        on_clima=lambda d: cls.solicitudes.append(d) or {'ok': True, 'datos': None, 'cargando': True, 'error': ''})
        cls.ui.iniciar(False)

    @classmethod
    def tearDownClass(cls):
        cls.ui.cerrar()
        cls.tmp.cleanup()
        for p in cls.patches:
            p.stop()

    def req(self, method, path, data=None, headers=None, raw=None):
        conn = http.client.HTTPConnection('127.0.0.1', self.ui.puerto, timeout=2)
        try:
            conn.request(method, path, body=raw if raw is not None else json.dumps(data) if data is not None else None,
                         headers={'Content-Type': 'application/json', 'X-Taki-Isla-Token': self.ui.clave, **(headers or {})})
            response = conn.getresponse()
            body = response.read()
            return response.status, json.loads(body) if response.status == 200 else body
        finally:
            conn.close()

    def test_lecturas_no_solicitan_clima(self):
        antes = len(self.solicitudes)
        self.assertEqual(self.req('GET', '/apariencia')[0], 200)
        self.assertEqual(self.req('GET', '/musica')[1]['pista']['titulo'], 'Prueba')
        self.assertIsNone(self.req('GET', '/clima')[1]['datos'])
        self.assertEqual(len(self.solicitudes), antes)

    def test_apariencia_se_valida_y_persiste(self):
        self.assertEqual(self.req('POST', '/apariencia', {'vista': 'panorama', 'paleta': 'aurora'})[0], 200)
        self.assertEqual(Apariencia(self.apariencia.ruta).serializar()['vista'], 'panorama')
        for datos in ({'reloj_24h': 'sí'}, {'paleta': 'verde'}, {'vista': []}, {'desconocido': True}):
            self.assertEqual(self.req('POST', '/apariencia', datos)[0], 400)

    def test_clima_solo_acepta_una_ciudad_explicita(self):
        for datos in ({}, {'ciudad': ''}, {'ciudad': 5}, {'ciudad': 'Xalapa', 'ip': True}, {'ciudad': 'x' * 201}):
            self.assertEqual(self.req('POST', '/clima', datos)[0], 400)
        status, datos = self.req('POST', '/clima', {'ciudad': ' Xalapa '})
        self.assertEqual(status, 200)
        self.assertTrue(datos['cargando'])
        self.assertEqual(self.solicitudes[-1], {'ciudad': 'Xalapa'})

    def test_origen_host_tipo_y_json_rechazados_sin_efectos(self):
        antes = len(self.solicitudes)
        for headers, esperado in (({'Origin': 'https://example.invalid'}, 403),
                                  ({'Host': 'example.invalid'}, 403),
                                  ({'Sec-Fetch-Site': 'cross-site'}, 403),
                                  ({'Content-Type': 'text/plain'}, 415)):
            self.assertEqual(self.req('POST', '/clima', {'ciudad': 'Xalapa'}, headers)[0], esperado)
        self.assertEqual(self.req('POST', '/clima', raw='{')[0], 400)
        self.assertEqual(self.req('POST', '/clima', [1])[0], 400)
        self.assertEqual(len(self.solicitudes), antes)

    def test_rutas_post_perfil_extension_y_control_musica(self):
        st, d = self.req('POST', '/perfil', {'trato_usuario': 'femenino', 'tono': 'cercano'})
        self.assertEqual((st, d['trato_usuario']), (200, 'femenino'))
        st, d = self.req('POST', '/extension/abrir', {'navegador': 'firefox'})
        self.assertEqual((st, d['ok']), (200, True))
        self.assertEqual(self.req('POST', '/extension/abrir', {'navegador': 'invalido'})[0], 400)
        st, d = self.req('POST', '/musica/control', {'accion': 'next'})
        self.assertEqual((st, d['accion']), (200, 'next'))
        self.assertEqual(self.req('POST', '/musica/control', {'accion': 'borrar'})[0], 400)
