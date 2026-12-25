"""Abrir aplicaciones nunca debe servir para eludir el control de permisos."""
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from taki.acciones import aplicaciones, sistema
from taki.acciones.comun import _norm


def lanzador(carpeta: Path, archivo: str, **campos) -> None:
    datos = {"Type": "Application", **campos}
    (carpeta / archivo).write_text(
        "[Desktop Entry]\n" + "".join(f"{k}={v}\n" for k, v in datos.items()), encoding="utf-8")


class AbrirAplicacionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.carpeta = Path(tmp.name)
        self.contexto = SimpleNamespace(_norm=_norm, abrir_sitio_o_app=lambda n: f"Abriendo {n}.")

    def abrir(self, nombre: str):
        with patch.object(sistema, "ES_WINDOWS", False), \
             patch.object(aplicaciones, "carpetas_aplicaciones", return_value=[self.carpeta]), \
             patch.object(sistema.shutil, "which", side_effect=lambda c: f"/usr/bin/{c}"), \
             patch.object(sistema.subprocess, "Popen") as popen:
            texto = sistema.abrir_aplicacion(self.contexto, nombre)
        return texto, (popen.call_args.args[0] if popen.called else None)

    def test_un_binario_del_path_sin_lanzador_no_se_ejecuta(self):
        for nombre in ("poweroff", "reboot", "shutdown", "systemctl", "dd", "pkill"):
            with self.subTest(nombre=nombre):
                texto, orden = self.abrir(nombre)
                self.assertIsNone(orden)
                self.assertIn("No encontré", texto)

    def test_un_lanzador_que_cambia_la_energia_tampoco_se_ejecuta(self):
        lanzador(self.carpeta, "apagar.desktop", Name="Apagar", Exec="systemctl poweroff")
        lanzador(self.carpeta, "reinicio.desktop", Name="Reinicio", Exec='sh -c "sleep 1; /usr/sbin/reboot"')
        for nombre in ("apagar", "reinicio"):
            with self.subTest(nombre=nombre):
                self.assertIsNone(self.abrir(nombre)[1])

    def test_una_aplicacion_del_menu_se_abre_por_nombre_id_o_ejecutable(self):
        lanzador(self.carpeta, "org.gnome.Calculator.desktop", Name="Calculator", **{"Name[es]": "Calculadora básica"},
                 Exec="gnome-calculator %U")
        for nombre in ("Calculator", "calculadora basica", "gnome-calculator", "org.gnome.Calculator"):
            with self.subTest(nombre=nombre):
                self.assertEqual(self.abrir(nombre)[1], ["gnome-calculator"])

    def test_se_ignoran_lanzadores_ocultos_de_terminal_o_danados(self):
        lanzador(self.carpeta, "oculta.desktop", Name="Oculta", Exec="oculta", NoDisplay="true")
        lanzador(self.carpeta, "consola.desktop", Name="Consola", Exec="consola", Terminal="true")
        (self.carpeta / "rota.desktop").write_bytes(b"\xff\xfe sin formato")
        for nombre in ("oculta", "consola", "rota"):
            with self.subTest(nombre=nombre):
                self.assertIsNone(self.abrir(nombre)[1])

    def test_el_catalogo_conocido_sigue_funcionando(self):
        self.assertEqual(self.abrir("Firefox")[1], ["/usr/bin/firefox"])


if __name__ == "__main__":
    unittest.main()
