"""Pruebas unitarias para el enrutador local de comandos rápidos y su confirmación."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from taki.ajustes import Ajustes
from taki.app import crear_procesador
from taki.comandos_rapidos import (
    detectar_comando_rapido,
    formatear_fecha_natural,
    formatear_hora_natural,
    generar_onda_confirmacion,
    intentar_comando_rapido,
)
from taki.permisos import GestorPermisos


class DeteccionComandosRapidosTests(unittest.TestCase):
    def test_detecta_variantes_espanol_de_musica(self):
        casos = [
            ("pausa", "musica", "pausar"),
            ("¿Podrías pausar la música por favor?", "musica", "pausar"),
            ("Oye, ponle pausa al video ahorita", "musica", "pausar"),
            ("detén la canción", "musica", "pausar"),
            ("stop", "musica", "pausar"),
            ("play", "musica", "reproducir"),
            ("¿Podrías ponerle play a lo que estaba reproduciendo?", "musica", "reproducir"),
            ("dale play a la canción porfa", "musica", "reproducir"),
            ("quita la pausa", "musica", "reproducir"),
            ("reanuda el video", "musica", "reproducir"),
            ("siguiente", "musica", "siguiente"),
            ("cambia de canción por favor", "musica", "siguiente"),
            ("pasa a la siguiente rola", "musica", "siguiente"),
            ("salta esta canción", "musica", "siguiente"),
            ("anterior", "musica", "anterior"),
            ("pon la canción anterior", "musica", "anterior"),
            ("regresa a la pasada porfa", "musica", "anterior"),
            ("repite esta canción", "musica", "anterior"),
        ]
        for frase, tipo, accion in casos:
            with self.subTest(frase=frase):
                cmd = detectar_comando_rapido(frase)
                self.assertIsNotNone(cmd, f"No detectó: {frase}")
                self.assertEqual((cmd.tipo, cmd.accion), (tipo, accion))
                self.assertFalse(cmd.hablar_siempre)

    def test_detecta_variantes_volumen_y_porcentajes(self):
        self.assertEqual(detectar_comando_rapido("súbele a la música porfa").accion, "subir")
        self.assertEqual(detectar_comando_rapido("bájale un poquito").accion, "bajar")
        c_sub = detectar_comando_rapido("sube el volumen un 25 por ciento")
        self.assertEqual((c_sub.tipo, c_sub.accion, c_sub.porcentaje), ("volumen", "subir", 25))
        c_baj = detectar_comando_rapido("bájale 15%")
        self.assertEqual((c_baj.tipo, c_baj.accion, c_baj.porcentaje), ("volumen", "bajar", 15))
        c_pon = detectar_comando_rapido("pon el volumen al 40%")
        self.assertEqual((c_pon.tipo, c_pon.accion, c_pon.porcentaje), ("volumen", "poner", 40))
        c_mitad = detectar_comando_rapido("pon el volumen a la mitad")
        self.assertEqual((c_mitad.tipo, c_mitad.accion, c_mitad.porcentaje), ("volumen", "poner", 50))
        c_max = detectar_comando_rapido("volumen al máximo")
        self.assertEqual((c_max.tipo, c_max.accion, c_max.porcentaje), ("volumen", "poner", 100))
        self.assertEqual(detectar_comando_rapido("silencia el audio").accion, "silenciar")
        self.assertEqual(detectar_comando_rapido("pon en mute porfa").accion, "silenciar")
        self.assertEqual(detectar_comando_rapido("quita el silencio").accion, "activar_sonido")
        self.assertEqual(detectar_comando_rapido("unmute").accion, "activar_sonido")

    def test_detecta_consultas_instantaneas_que_siempre_hablan(self):
        for frase, tipo in [
            ("¿Qué horas son?", "hora"),
            ("dime la hora por favor", "hora"),
            ("¿qué día es hoy?", "fecha"),
            ("dime la fecha de hoy", "fecha"),
            ("¿qué canción está sonando?", "cancion_actual"),
            ("cómo se llama esta rola", "cancion_actual"),
            ("¿cuánta batería tengo?", "bateria"),
        ]:
            with self.subTest(frase=frase):
                cmd = detectar_comando_rapido(frase)
                self.assertIsNotNone(cmd, f"No detectó: {frase}")
                self.assertEqual(cmd.tipo, tipo)
                self.assertTrue(cmd.hablar_siempre)

    def test_no_intercepta_busquedas_ni_ordenes_compuestas(self):
        complejas = [
            "pon play a Álvaro Díaz",
            "podrías poner a Álvaro Díaz en YouTube, no podemos ser amigos",
            "pon la siguiente canción de Bad Bunny",
            "pausa la música y crea un recordatorio para las 6",
            "sube el volumen y dime el clima",
            "busca una canción de rock en Spotify",
            "¿qué hora es en Tokio?",
            "explícame por qué falla el audio",
            "reproduce la de Peso Pluma",
            "abre YouTube por favor",
            "podrías pasar",
        ]
        for frase in complejas:
            with self.subTest(frase=frase):
                self.assertIsNone(detectar_comando_rapido(frase), f"No debía interceptar: {frase}")

    def test_formato_natural_hora_y_fecha(self):
        self.assertEqual(formatear_hora_natural(datetime(2026, 12, 24, 17, 0)), "Son las 5 en punto de la tarde.")
        self.assertEqual(formatear_hora_natural(datetime(2026, 12, 24, 13, 15)), "Es la una y cuarto de la tarde.")
        self.assertEqual(formatear_hora_natural(datetime(2026, 12, 24, 21, 30)), "Son las 9 y media de la noche.")
        self.assertEqual(formatear_hora_natural(datetime(2026, 12, 24, 9, 42)), "Son las 9 con 42 de la mañana.")
        self.assertEqual(formatear_fecha_natural(datetime(2026, 12, 24, 12, 0)), "Hoy es jueves 24 de diciembre de 2026.")

    def test_onda_confirmacion_es_corta_suave_y_sin_clics(self):
        import numpy as np

        for tipo in ("ok", "error"):
            onda = generar_onda_confirmacion(tipo=tipo, sr=24000)
            self.assertEqual(onda.dtype, np.float32)
            self.assertTrue(np.all(np.isfinite(onda)))
            self.assertLess(len(onda), int(24000 * 0.2))
            self.assertLessEqual(float(np.max(np.abs(onda))), 0.30)
            self.assertAlmostEqual(float(onda[0]), 0.0, places=4)
            self.assertAlmostEqual(float(onda[-1]), 0.0, places=4)


class EjecucionYConfirmacionRapidaTests(unittest.TestCase):
    def test_respeta_ajustes_pc_control_y_gestor_permisos(self):
        with tempfile.TemporaryDirectory() as tmp:
            ajustes = Ajustes(Path(tmp) / "ajustes.json")
            permisos = GestorPermisos(Path(tmp) / "permisos.json")
            ejecutado = []

            def controlar_musica(accion: str) -> str:
                ejecutado.append(accion)
                return f"Listo, ejecutado: {accion}."

            envuelta = permisos.envolver(controlar_musica)
            herr = SimpleNamespace(permisos=permisos, lista_funciones=lambda: [envuelta])

            # 1. Con pc_control desactivado no ejecuta nada
            ajustes.actualizar({"pc_control": False})
            res_off = intentar_comando_rapido("pausa", herr, ajustes=ajustes)
            self.assertTrue(res_off.es_error)
            self.assertEqual(ejecutado, [])

            # 2. Con modo permisos 'consulta' (solo lectura), GestorPermisos bloquea controlar_musica
            ajustes.actualizar({"pc_control": True})
            permisos.establecer_modo("consulta")
            res_consulta = intentar_comando_rapido("pausa", herr, ajustes=ajustes)
            self.assertTrue(res_consulta.es_error)
            self.assertIn("permiso denegado", res_consulta.texto.lower())
            self.assertEqual(ejecutado, [])

            # 3. En modo supervisado sí ejecuta y refresca monitor visual
            permisos.establecer_modo("supervisado")
            refrescos = []
            res_ok = intentar_comando_rapido(
                "ponle pausa", herr, ajustes=ajustes, on_refrescar_musica=lambda: refrescos.append(1)
            )
            self.assertFalse(res_ok.es_error)
            self.assertFalse(res_ok.hablar_siempre)
            self.assertEqual(res_ok.texto, "Pausado.")
            self.assertEqual(ejecutado, ["pausar"])
            self.assertEqual(len(refrescos), 1)

    def test_crear_procesador_usa_sonido_voz_o_silencio_sin_llamar_al_llm(self):
        def controlar_musica(accion: str) -> str:
            return f"Listo, ejecutado: {accion}."

        herr = SimpleNamespace(permisos=None, lista_funciones=lambda: [controlar_musica])
        cerebro = SimpleNamespace(herramientas=herr, responder=MagicMock(return_value="Del LLM"))
        voz = SimpleNamespace(hablar=MagicMock())
        ui = SimpleNamespace(publicar=MagicMock())

        # Modo 'sonido': pausa toca tono local, no llama a LLM ni a voz.hablar
        estado_rt = {"confirmacion_rapida": "sonido", "atenuacion_escucha": 100}
        procesar = crear_procesador(cerebro, voz, ui, False, estado_rt)
        with patch("taki.comandos_rapidos.reproducir_tono_confirmacion", return_value=True) as mock_tono:
            resp = procesar("pausa")
        self.assertEqual(resp, "Pausado.")
        cerebro.responder.assert_not_called()
        voz.hablar.assert_not_called()
        mock_tono.assert_called_once_with("ok")

        # Pero una consulta de hora SIEMPRE habla aunque el modo sea 'sonido'
        # (reloj fijo: a la una se dice «es la una», no «son las»).
        for hora, esperado in ((13, "Es la una con 58 de la tarde."), (17, "Son las 5 con 58 de la tarde.")):
            voz.hablar.reset_mock()
            with self.subTest(hora=hora), \
                 patch("taki.comandos_rapidos.datetime", wraps=datetime) as reloj, \
                 patch("taki.comandos_rapidos.reproducir_tono_confirmacion", return_value=True) as mock_tono:
                reloj.now.return_value = datetime(2026, 12, 24, hora, 58)
                self.assertEqual(procesar("¿qué horas son?"), esperado)
                cerebro.responder.assert_not_called()
                voz.hablar.assert_called_once()
                mock_tono.assert_not_called()

        # Modo 'voz': pausa habla con voz y no toca el tono
        voz.hablar.reset_mock()
        estado_rt["confirmacion_rapida"] = "voz"
        with patch("taki.comandos_rapidos.reproducir_tono_confirmacion", return_value=True) as mock_tono:
            resp_voz = procesar("dale play a la canción")
        self.assertEqual(resp_voz, "Reproduciendo.")
        voz.hablar.assert_called_once_with("Reproduciendo.")
        mock_tono.assert_not_called()

        # Modo 'silencio': ni habla ni toca tono
        voz.hablar.reset_mock()
        estado_rt["confirmacion_rapida"] = "silencio"
        with patch("taki.comandos_rapidos.reproducir_tono_confirmacion", return_value=True) as mock_tono:
            resp_sil = procesar("siguiente canción")
        self.assertEqual(resp_sil, "Siguiente canción.")
        voz.hablar.assert_not_called()
        mock_tono.assert_not_called()

        # Orden compleja SÍ pasa al LLM
        resp_llm = procesar("pon No Podemos Ser Amigos de Álvaro Díaz en YouTube")
        self.assertEqual(resp_llm, "Del LLM")
        cerebro.responder.assert_called_once()


if __name__ == "__main__":
    unittest.main()
