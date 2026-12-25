import threading
import unittest
from types import SimpleNamespace as N
from pathlib import Path
from taki.herramientas import Herramientas

class AgendaIslaTests(unittest.TestCase):
    def herramienta(self,items):
        tool=object.__new__(Herramientas);tool._datos_lock=threading.RLock()
        tool.cfg=N(recordatorios_path=Path('/tmp/no-se-lee'))
        tool._leer_json_lista=lambda _:items
        return tool
    def test_consulta_incluso_vacia_abre_el_calendario(self):
        for items in ([],[{'cuando':'2026-12-22T15:00:00','mensaje':'Estudiar'}]):
            with self.subTest(items=items):
                tool=self.herramienta(items);events=[];tool.on_agenda_visual=lambda:events.append('agenda')
                result=tool.ver_recordatorios()
                self.assertTrue(result);self.assertEqual(events,['agenda'])
    def test_error_visual_no_rompe_agenda(self):
        tool=self.herramienta([])
        tool.on_agenda_visual=lambda:(_ for _ in ()).throw(RuntimeError('Ventana cerrada'))
        self.assertIn('No tienes',tool.ver_recordatorios())
