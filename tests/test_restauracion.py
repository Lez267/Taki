"""Regresiones de respaldo sin acceder a los datos reales del usuario."""
import json
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from taki import app
from taki.ajustes import Ajustes
from taki.config import Config
from taki.memoria import Memoria


class RestauracionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.cfg = Config(ai_provider='ollama', **{f'{n}_path':root/f'{n}.json' for n in ('memoria','notas','recordatorios','ajustes','historial')})
        self.memoria = Memoria(self.cfg.memoria_path)
        self.memoria.agregar('anterior')
        self.ajustes = Ajustes(self.cfg.ajustes_path)
        self.herramientas = Mock()
        self.herramientas._datos_lock = threading.RLock()
        self.herramientas.notificador.canales_activos.return_value = []
        self.cerebro = Mock()
        captured = {}
        def ui_factory(**kwargs):
            captured.update(kwargs)
            return Mock(url='http://127.0.0.1:12345')
        with patch.multiple(app, cargar_config=lambda:self.cfg, Voz=Mock(), Memoria=lambda p:self.memoria, Ajustes=lambda p:self.ajustes, Herramientas=Mock(return_value=self.herramientas), Cerebro=Mock(return_value=self.cerebro), TakiUI=ui_factory, AtajoGlobalWindows=Mock(), TelegramBotListener=Mock(), DiscordBotListener=Mock(), modo_texto=Mock()), patch('sys.argv',['jarvis','--texto','--ui','--silencio']), patch.object(app.console,'print'):
            app.main()
        self.importar = captured['on_importar_datos']

    def test_restaurar_actualiza_memoria_y_conserva_recuerdos_al_guardar(self):
        res = self.importar({'version':1, 'memoria':[{'texto':'restaurado','categoria':'general'}]})
        self.assertTrue(res['ok'])
        self.assertEqual([x['texto'] for x in self.memoria.listar()], ['restaurado'])
        self.memoria.agregar('nuevo')
        self.assertEqual([x['texto'] for x in json.loads(self.cfg.memoria_path.read_text())], ['restaurado','nuevo'])

    def test_respaldo_invalido_no_modifica_ninguna_seccion(self):
        before=self.cfg.memoria_path.read_bytes()
        res=self.importar({'memoria':[{'texto':'restaurado'}], 'recordatorios':[{'mensaje':'mal','cuando':'no es una fecha'}]})
        self.assertFalse(res['ok'])
        self.assertEqual(self.cfg.memoria_path.read_bytes(),before)
        self.assertFalse(self.cfg.recordatorios_path.exists())

    def test_rechaza_elementos_sin_texto_y_tipos_invalidos(self):
        for value in ([None], [{'categoria':'general'}], [{'texto':42}], 'no lista'):
            with self.subTest(value=value):
                res=self.importar({'memoria':value})
                self.assertFalse(res['ok'])
                self.assertEqual(self.memoria.listar()[0]['texto'],'anterior')

    def test_rechaza_recordatorios_con_zona_y_contadores_invalidos(self):
        for item in ({'id':1,'mensaje':'x','cuando':'2026-12-24T10:00:00+01:00'}, {'id':1,'mensaje':'x','cuando':'2026-12-24T10:00:00','intentos':'oops'}):
            with self.subTest(item=item):
                self.assertFalse(self.importar({'recordatorios':[item]})['ok'])

    def test_fallo_de_escritura_no_cambia_memoria_en_ejecucion(self):
        with patch('taki.persistencia.os.fsync',side_effect=OSError('disco lleno')):
            res=self.importar({'memoria':[{'texto':'restaurado'}]})
        self.assertFalse(res['ok'])
        self.assertEqual([x['texto'] for x in self.memoria.listar()],['anterior'])

    def test_respaldo_vacio_o_version_desconocida_no_es_exito(self):
        for value in ({},{'version':999,'memoria':[]}):
            with self.subTest(value=value): self.assertFalse(self.importar(value)['ok'])
