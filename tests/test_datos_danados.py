"""Un archivo dañado o ilegible nunca debe hacer que se pierdan notas, recordatorios o recuerdos."""
import json
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from taki.acciones import productividad
from taki.herramientas import Herramientas
from taki.memoria import Memoria
from taki.persistencia import DatosIlegibles, leer_lista_json


class DatosDanadosTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.raiz = Path(tmp.name)
        self.h = object.__new__(Herramientas)
        self.h.cfg = SimpleNamespace(notas_path=self.raiz / "notas.json", recordatorios_path=self.raiz / "recordatorios.json")
        self.h._datos_lock = threading.RLock()
        self.h.notificador = SimpleNamespace(esta_configurado=lambda: False)

    def ilegible(self):
        return patch.object(Path, "read_bytes", side_effect=PermissionError(13, "Permiso denegado"))

    def test_nota_nueva_conserva_el_archivo_danado(self):
        original = '[{"titulo": "Vieja", "contenido": "importante"'
        self.h.cfg.notas_path.write_text(original, encoding="utf-8")
        self.assertIn("guardada", self.h.guardar_nota("Nueva", "texto"))
        copias = list(self.raiz.glob("notas.json.danado-*"))
        self.assertEqual([c.read_text(encoding="utf-8") for c in copias], [original])
        self.assertEqual([n["titulo"] for n in json.loads(self.h.cfg.notas_path.read_text(encoding="utf-8"))], ["Nueva"])

    def test_si_no_se_puede_leer_no_se_sobrescribe(self):
        original = json.dumps([{"titulo": "Vieja", "contenido": "importante", "mensaje": "Vieja"}])
        for ruta in (self.h.cfg.notas_path, self.h.cfg.recordatorios_path):
            ruta.write_text(original, encoding="utf-8")
        with self.ilegible():
            respuestas = [
                self.h.guardar_nota("Nueva", "texto"), self.h.borrar_nota("Vieja"),
                self.h.crear_recordatorio("Nuevo", en_minutos=5), self.h.eliminar_recordatorio("todos"),
                self.h.confirmar_recordatorio("Vieja"),
            ]
            with self.assertRaises(DatosIlegibles):
                productividad.accion_panel_datos(self.h, {"accion": "borrar_nota", "titulo": "Vieja"})
            self.assertEqual(self.h.leer_notas(), "Todavía no tienes notas guardadas.")
        for respuesta in respuestas:
            self.assertIn("No hice ningún cambio", respuesta)
        for ruta in (self.h.cfg.notas_path, self.h.cfg.recordatorios_path):
            self.assertEqual(ruta.read_text(encoding="utf-8"), original)

    def test_dos_archivos_danados_seguidos_no_se_pisan(self):
        ruta = self.h.cfg.notas_path
        for texto in ("{malo", '{"no": "es una lista"}'):
            ruta.write_text(texto, encoding="utf-8")
            self.assertEqual(leer_lista_json(ruta), [])
        self.assertEqual({c.read_text(encoding="utf-8") for c in self.raiz.glob("*.danado-*")}, {"{malo", '{"no": "es una lista"}'})

    def test_archivo_ausente_o_vacio_es_una_lista_vacia_sin_copias(self):
        self.assertEqual(leer_lista_json(self.h.cfg.notas_path), [])
        self.h.cfg.notas_path.write_text("", encoding="utf-8")
        self.assertEqual(leer_lista_json(self.h.cfg.notas_path), [])
        self.assertEqual(list(self.raiz.glob("*.danado-*")), [])

    def test_memoria_ilegible_al_arrancar_no_pierde_recuerdos(self):
        ruta = self.raiz / "memoria.json"
        original = json.dumps([{"texto": "Le gusta el té", "categoria": "general"}])
        ruta.write_text(original, encoding="utf-8")
        with self.ilegible():
            memoria = Memoria(ruta)
            self.assertIn("No hice ningún cambio", memoria.agregar("Vive en Xalapa"))
            self.assertIn("No hice ningún cambio", memoria.olvidar("té"))
        self.assertEqual(ruta.read_text(encoding="utf-8"), original)
        self.assertIn("Guardado", memoria.agregar("Vive en Xalapa"))
        self.assertEqual([i["texto"] for i in json.loads(ruta.read_text(encoding="utf-8"))], ["Le gusta el té", "Vive en Xalapa"])

    def test_memoria_danada_se_aparta(self):
        ruta = self.raiz / "memoria.json"
        ruta.write_text("[{", encoding="utf-8")
        self.assertIn("Guardado", Memoria(ruta).agregar("Vive en Xalapa"))
        self.assertEqual([c.read_text(encoding="utf-8") for c in self.raiz.glob("memoria.json.danado-*")], ["[{"])


if __name__ == "__main__":
    unittest.main()
