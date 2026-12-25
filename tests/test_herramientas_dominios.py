"""Contratos de la fachada y regresiones de la separación por dominio.

Sin audio, navegación, proveedores externos ni hilos reales del asistente.
"""
import inspect
import json
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from taki.herramientas import Herramientas, capturar_pantalla
from taki.acciones import archivos, capturas, musica, productividad, sistema, web
from taki.ajustes import Ajustes
from taki.config import Config
from taki.memoria import Memoria


class HerramientasDominiosTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.h = object.__new__(Herramientas)
        self.h.cfg = Config(ai_provider='ollama', **{
            f'{n}_path': root / f'{n}.json'
            for n in ('memoria', 'notas', 'recordatorios', 'ajustes', 'historial')
        })
        self.h.cfg.ha_url = ''
        self.h.cfg.ha_token = ''
        self.h.ajustes = Ajustes(self.h.cfg.ajustes_path)
        self.h.memoria = Memoria(self.h.cfg.memoria_path)
        self.h._datos_lock = threading.RLock()
        self.h.calendario = SimpleNamespace(esta_configurado=lambda: False, tiene_oauth_listo=lambda: False)
        self.h.permisos = None
        self.h._timers = []
        self.h._stop_event = threading.Event()

    def test_contrato_publico_conserva_firmas_y_documentacion_para_ia(self):
        contrato = json.loads((Path(__file__).parent / 'fixtures/herramientas_contrato.json').read_text())
        actual = {n: {'firma': str(inspect.signature(f)), 'doc': inspect.getdoc(f)}
                  for n, f in inspect.getmembers(Herramientas, inspect.isfunction) if not n.startswith('_')}
        self.assertEqual(actual, contrato)

    def test_fachada_delega_con_el_mismo_contexto_y_argumentos(self):
        casos = [
            (musica, 'buscar_youtube', ('consulta de prueba',)),
            (web, 'consultar_clima', ('Xalapa',)),
            (sistema, 'info_sistema', ()),
            (archivos, 'buscar_archivos', ('informe',)),
            (productividad, 'crear_recordatorio', ('Revisar proyecto',)),
        ]
        for modulo, nombre, args in casos:
            with self.subTest(nombre=nombre), patch.object(modulo, nombre, return_value='resultado') as ejecutar:
                self.assertEqual(getattr(self.h, nombre)(*args), 'resultado')
                # Los valores predeterminados se pasan explícitamente; contexto y argumentos
                # aportados deben ser los mismos, nunca una copia del estado.
                self.assertIs(ejecutar.call_args.args[0], self.h)
                self.assertEqual(ejecutar.call_args.args[1:1 + len(args)], args)

    def test_notas_y_recordatorios_persisten_y_panel_refleja_el_mismo_estado(self):
        self.h.notificador = SimpleNamespace(esta_configurado=lambda: False)
        self.h.guardar_nota('Proyecto', 'Separar responsabilidades')
        self.h.crear_recordatorio('Revisar cambios', en_minutos=5, avisar_celular=False)
        panel = self.h.obtener_panel_datos()
        self.assertEqual(panel['notas'][0]['titulo'], 'Proyecto')
        self.assertEqual(panel['recordatorios'][0]['mensaje'], 'Revisar cambios')
        self.assertEqual(json.loads(self.h.cfg.notas_path.read_text()), panel['notas'])
        self.assertIn('Separar responsabilidades', self.h.leer_notas('proyecto'))

    def test_servicio_notch_asignado_tarde_se_comparte_sin_copias(self):
        servicio = Mock()
        self.h.servicio_notch = servicio
        self.assertIn('puesto', self.h.poner_temporizador(120, 'Revisión'))
        servicio.accion.assert_called_once_with({'accion': 'crear_temporizador', 'segundos': 120, 'etiqueta': 'Revisión'})
        self.assertEqual(self.h._timers, [])

    def test_registro_respeta_grupos_y_envuelve_todas_las_funciones(self):
        originales = self.h.lista_funciones()
        nombres = [f.__name__ for f in originales]
        self.assertEqual(len(nombres), len(set(nombres)))
        self.assertTrue(all(f.__self__ is self.h for f in originales))
        permisos = Mock()
        permisos.envolver.side_effect = lambda f: ('protegida', f.__name__)
        self.h.permisos = permisos
        self.assertEqual(self.h.lista_funciones(), [('protegida', n) for n in nombres])
        self.h.ajustes.actualizar({'internet': False, 'pc_control': False})
        reducidas = {nombre for _, nombre in self.h.lista_funciones()}
        for nombre in ('buscar_youtube', 'reproducir_youtube', 'buscar_cancion', 'consultar_clima', 'controlar_musica'):
            self.assertNotIn(nombre, reducidas)
        self.assertIn('crear_recordatorio', reducidas)

    def test_captura_publica_conserva_funcion_y_cancelacion_limpia_timers(self):
        self.assertIs(capturar_pantalla, capturas.capturar_pantalla)
        timer = Mock()
        self.h._timers.append(timer)
        self.h.cancelar_temporizadores()
        timer.cancel.assert_called_once_with()
        self.assertTrue(self.h._stop_event.is_set())
        self.assertEqual(self.h._timers, [])


if __name__ == '__main__':
    unittest.main()
