import http.client
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

from taki import acceso
from taki.isla import entry_link, probe_health
from taki.ui import TakiUI


class AccesoLocalTests(unittest.TestCase):
    def setUp(self):
        for nombre in ("guardar_puerto_activo", "limpiar_puerto_activo"):
            parche = patch(f"taki.ui.{nombre}")
            parche.start()
            self.addCleanup(parche.stop)
        self.acciones = Mock(return_value={"ok": True})
        self.ui = TakiUI("prueba", on_texto=self.acciones, on_callar=self.acciones, on_hotkey=self.acciones,
                         on_permiso=self.acciones, on_modo_permisos=self.acciones, on_salir=self.acciones,
                         on_importar_datos=self.acciones, on_exportar_datos=lambda: {"notas": ["dato-privado"]},
                         get_historial=lambda: [{"texto": "dato-privado"}], puerto=0)
        self.ui.iniciar(abrir_ventana=False)
        self.addCleanup(self.ui.cerrar)

    def pedir(self, metodo, ruta, cabeceras=None, cuerpo=None):
        conexion = http.client.HTTPConnection("127.0.0.1", self.ui.puerto, timeout=3)
        try:
            conexion.request(metodo, ruta, body=cuerpo, headers=cabeceras or {})
            respuesta = conexion.getresponse()
            return respuesta.status, dict(respuesta.getheaders()), respuesta.read().decode("utf-8")
        finally:
            conexion.close()

    def test_ninguna_ruta_responde_sin_identificarse(self):
        rutas = self.ui.rutas_registradas()
        lecturas = [*rutas["get_json"], "/", "/isla", "/estado", "/events", "/exportar_datos", "/musica/portada", "/otra"]
        for cabeceras in ({}, {"X-Taki-Isla-Token": "otra"}, {"X-Taki-Isla-Token": "ñ"}, {"X-Taki-Isla-Token": ""},
                          {"Cookie": f"taki_acceso_{self.ui.puerto}=otra"},
                          {"Cookie": f"taki_acceso_{self.ui.puerto}={self.ui.clave}"}):
            for ruta in lecturas:
                with self.subTest(ruta=ruta, cabeceras=cabeceras):
                    estado, recibidas, cuerpo = self.pedir("GET", ruta, cabeceras)
                    self.assertEqual(estado, 401)
                    self.assertNotIn("dato-privado", cuerpo)
                    self.assertNotIn(self.ui.clave, repr(recibidas) + cuerpo)
        for ruta, modo in rutas["post"].items():
            with self.subTest(post=ruta):
                tipo = "image/png" if modo == "image" else "application/json"
                self.assertEqual(self.pedir("POST", ruta, {"Content-Type": tipo})[0], 401)
        self.acciones.assert_not_called()

    def test_la_clave_da_acceso_y_nunca_se_devuelve(self):
        cabeceras = {"X-Taki-Isla-Token": self.ui.clave}
        for ruta in ("/", "/isla", "/estado", "/historial"):
            estado, recibidas, cuerpo = self.pedir("GET", ruta, cabeceras)
            self.assertEqual(estado, 200)
            self.assertNotIn(self.ui.clave, repr(recibidas) + cuerpo)

    def test_salud_demuestra_la_clave_sin_revelarla(self):
        origen = self.ui.url
        self.assertTrue(probe_health(origen, self.ui.clave))
        self.assertFalse(probe_health(origen, "otra"))
        for reto in ("", "x", "z" * 32, "a" * 65):
            self.assertEqual(json.loads(self.pedir("GET", f"/salud?reto={reto}")[2])["prueba"], "")

    def test_enlace_de_entrada_sirve_una_vez(self):
        self.assertIsNone(entry_link(self.ui.url, "otra"))
        enlace = entry_link(self.ui.url, self.ui.clave)
        self.assertNotIn(self.ui.clave, enlace)
        ruta = enlace.removeprefix(self.ui.url)
        estado, cabeceras, _ = self.pedir("GET", ruta)
        self.assertEqual((estado, cabeceras["Location"]), (303, "/"))
        self.assertIn("HttpOnly", cabeceras["Set-Cookie"])
        self.assertIn("SameSite=Strict", cabeceras["Set-Cookie"])
        self.assertNotIn(self.ui.clave, cabeceras["Set-Cookie"])
        galleta = {"Cookie": cabeceras["Set-Cookie"].split(";")[0]}
        self.assertEqual(self.pedir("GET", "/historial", galleta)[0], 200)
        self.assertEqual(self.pedir("GET", ruta, galleta)[0], 303)  # Recargar la pestaña sigue funcionando.
        self.assertEqual(self.pedir("GET", ruta)[0], 401)
        # La cookie no protege frente a otra web por sí sola: el origen se sigue comprobando.
        self.assertEqual(self.pedir("POST", "/callar", {**galleta, "Origin": "https://example.invalid"})[0], 403)

    def test_enlace_de_entrada_caduca(self):
        with patch("taki.ui.VIGENCIA_ENTRADA_S", 0):
            enlace = self.ui.enlace_entrada()
        self.assertEqual(self.pedir("GET", enlace.removeprefix(self.ui.url))[0], 401)

    def test_solo_la_ventana_duena_puede_cerrar_el_motor(self):
        self.assertEqual(self.pedir("POST", "/salir", {"X-Taki-Isla-Token": self.ui.clave})[0], 403)
        self.acciones.assert_not_called()

    def test_la_clave_no_la_heredan_otros_programas(self):
        with patch.dict(os.environ, {acceso.VARIABLE: "del-dueno"}):
            ui = TakiUI("prueba", lambda _: None, lambda: None, puerto=0)
            self.assertEqual(ui.clave, "del-dueno")
            self.assertTrue(ui.tiene_ventana)
            self.assertNotIn(acceso.VARIABLE, os.environ)
        self.assertFalse(self.ui.tiene_ventana)
        self.assertGreater(len(self.ui.clave), 32)


class ArchivoClaveTests(unittest.TestCase):
    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.ruta = Path(carpeta.name) / "datos" / "acceso.txt"

    def test_archivo_privado_y_de_un_solo_motor(self):
        acceso.guardar_clave("primera", self.ruta)
        if os.name == "posix":
            self.assertEqual(stat.S_IMODE(self.ruta.stat().st_mode), 0o600)
        acceso.guardar_clave("segunda", self.ruta)
        acceso.borrar_clave("primera", self.ruta)  # Otro motor ya la sustituyó.
        self.assertEqual(acceso.leer_clave(self.ruta), "segunda")
        acceso.borrar_clave("segunda", self.ruta)
        self.assertEqual(acceso.leer_clave(self.ruta), "")
        self.assertEqual(list(self.ruta.parent.iterdir()), [])

    @unittest.skipUnless(os.name == "posix" and shutil.which("curl") and shutil.which("bash"), "Requiere bash y curl")
    def test_atajo_de_linux_presenta_la_clave(self):
        raiz = self.ruta.parent.parent
        guion = shutil.copy(Path(__file__).resolve().parents[1] / "taki_hotkey.sh", raiz)
        pulsado = threading.Event()
        with patch("taki.ui.guardar_puerto_activo"), patch("taki.ui.limpiar_puerto_activo"):
            ui = TakiUI("prueba", lambda _: None, lambda: None, on_hotkey=pulsado.set, puerto=0)
            ui.iniciar(abrir_ventana=False)
            try:
                acceso.guardar_clave(ui.clave, self.ruta)
                (self.ruta.parent / "puerto.txt").write_text(str(ui.puerto), encoding="utf-8")
                subprocess.run(["bash", guion], check=True, timeout=10)
                self.assertTrue(pulsado.wait(3))
            finally:
                ui.cerrar()


if __name__ == "__main__":
    unittest.main()
