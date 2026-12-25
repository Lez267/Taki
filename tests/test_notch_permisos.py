import tempfile
import unittest
from pathlib import Path
from taki.permisos import GestorPermisos

class NotchPermisosTests(unittest.TestCase):
    def test_consulta_permitemirar_pero_no_modificar_temporizadores(self):
        with tempfile.TemporaryDirectory() as tmp:
            g=GestorPermisos(Path(tmp)/'p.json',timeout=0)
            try:
                g.establecer_modo('consulta')
                self.assertTrue(g.solicitar('ver_temporizadores',{}))
                for name in ('pausar_temporizador','reanudar_temporizador','cancelar_temporizador'):
                    self.assertFalse(g.solicitar(name,{'identificador':'café'}))
            finally:g.cerrar()
    def test_supervisado_trata_controles_locales_como_crear_temporizador(self):
        with tempfile.TemporaryDirectory() as tmp:
            g=GestorPermisos(Path(tmp)/'p.json',timeout=0)
            try:
                for name in ('ver_temporizadores','pausar_temporizador','reanudar_temporizador','cancelar_temporizador'):
                    self.assertTrue(g.solicitar(name,{'identificador':'café'}))
                self.assertEqual(g.serializar()['pendientes'],[])
            finally:g.cerrar()
