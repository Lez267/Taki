"""Un fallo de micrófono o de modelo no debe terminar el motor de Taki."""
import threading
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

from taki import app


class EscuchaResistenteTests(unittest.TestCase):
    def ejecutar(self, oido, *, solo_atajo=False, estado=None, procesar=None):
        self.ui = Mock()
        self.procesar = procesar or Mock(return_value="Hecho.")
        estado = {} if estado is None else estado
        with patch.object(app.console, "print"), patch.object(app, "ESPERAS_REINTENTO_ESCUCHA", (0.0,)), \
             patch("sys.stderr"):
            app.modo_continuo(
                NS(wake_word="taki", follow_up_seconds=8), self.procesar, NS(es_femenina=False), oido, self.ui, True,
                estado, NS(activo=lambda clave: solo_atajo and clave == "solo_atajo"), threading.Event())

    def errores(self):
        return [c for c in self.ui.publicar.call_args_list if c.args[0] == "error"]

    def test_sin_microfono_avisa_una_vez_y_se_recupera_al_conectarlo(self):
        oido = Mock(_whisper=object())
        oido.grabar_frase.side_effect = [OSError("sin dispositivo"), OSError("sin dispositivo"), object(), KeyboardInterrupt()]
        oido.transcribir.return_value = "Taki, qué hora es"
        self.ejecutar(oido)
        self.assertEqual(len(self.errores()), 1)
        self.assertEqual(self.errores()[0].kwargs["jarvis"], app.MENSAJE_FALLO_ESCUCHA)
        self.procesar.assert_called_once()

    def test_modelo_no_descargado_no_cierra_el_motor_y_se_reintenta(self):
        oido = Mock(_whisper=None)
        intentos = []

        def cargar():
            intentos.append(1)
            if len(intentos) < 3:
                raise RuntimeError("sin internet")
            oido._whisper = object()

        oido.cargar_modelo.side_effect = cargar
        oido.grabar_frase.side_effect = KeyboardInterrupt()
        self.ejecutar(oido)
        self.assertEqual(len(intentos), 3)
        self.assertEqual(len(self.errores()), 1)

    def test_con_atajo_un_fallo_no_deja_la_escucha_activada(self):
        estado = {"forzar_hasta": float("inf"), "forzado_pendiente": True}
        oido = Mock(_whisper=object())

        def grabar(**_):
            threading.Timer(0.05, lambda: estado.__setitem__("salir", True)).start()
            raise OSError("sin dispositivo")

        oido.grabar_frase.side_effect = grabar
        self.ejecutar(oido, solo_atajo=True, estado=estado)
        self.assertEqual(oido.grabar_frase.call_count, 1)
        self.assertFalse(estado["forzado_pendiente"])
        self.assertEqual(estado["forzar_hasta"], 0.0)

    def test_instalacion_incompleta_no_culpa_al_microfono(self):
        oido = Mock(_whisper=object())
        oido.grabar_frase.side_effect = [object(), KeyboardInterrupt()]
        oido.transcribir.side_effect = RuntimeError("Load model from faster_whisper/assets/silero_vad_v6.onnx failed")
        self.ejecutar(oido)
        self.assertEqual(self.errores()[0].kwargs["jarvis"], app.MENSAJE_INSTALACION_INCOMPLETA)
        self.procesar.assert_not_called()

    def test_una_orden_fallida_no_se_confunde_con_el_microfono(self):
        oido = Mock(_whisper=object())
        oido.grabar_frase.side_effect = [object(), KeyboardInterrupt()]
        oido.transcribir.return_value = "Taki, abre Spotify"
        self.ejecutar(oido, procesar=Mock(side_effect=RuntimeError("fallo")))
        self.assertEqual(len(self.errores()), 1)
        self.assertNotEqual(self.errores()[0].kwargs["jarvis"], app.MENSAJE_FALLO_ESCUCHA)


if __name__ == "__main__":
    unittest.main()
