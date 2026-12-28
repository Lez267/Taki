import threading
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock

from taki.telegram_bot import TelegramBotListener

DUENO = 4001


def mensaje(chat=DUENO, tipo="private", autor=DUENO, texto="hola", **extra):
    datos = {"chat": {"id": chat, "type": tipo}, "text": texto, **extra}
    if autor is not None:
        datos["from"] = {"id": autor}
    return datos


class TelegramAutorizacionTests(unittest.TestCase):
    def crear(self, chat_id=str(DUENO)):
        self.log = []
        self.on_mensaje = Mock(return_value="respuesta")
        self.on_silenciar = Mock()
        return TelegramBotListener(
            cfg=NS(telegram_bot_token="token-ficticio", telegram_chat_id=chat_id),
            on_mensaje=self.on_mensaje, on_silenciar=self.on_silenciar,
            transcribir_audio=lambda _: "", get_voz_cfg=lambda: ("", "", ""), on_log=self.log.append,
        )

    def recorrer(self, bot, *mensajes):
        """Pasa los mensajes por el bucle real, sin red."""
        enviados = []

        def api(metodo, payload=None, timeout=0):
            if metodo == "getUpdates":
                if payload.get("timeout") == 0:
                    return {"result": []}
                bot._stop.set()
                return {"result": [{"update_id": i, "message": m} for i, m in enumerate(mensajes, 1)]}
            enviados.append((metodo, payload))
            return {}

        bot._api = api
        hilo = threading.Thread(target=bot._loop, daemon=True)
        hilo.start()
        hilo.join(5)
        self.assertFalse(hilo.is_alive())
        return enviados

    def test_el_dueno_en_su_chat_privado_recibe_respuesta(self):
        enviados = self.recorrer(self.crear(), mensaje(texto="abre youtube"))
        self.on_mensaje.assert_called_once_with("abre youtube")
        self.assertIn(("sendMessage", {"chat_id": str(DUENO), "text": "respuesta"}), enviados)

    def test_nadie_da_ordenes_desde_un_grupo_aunque_sea_el_configurado(self):
        for grupo, tipo in ((-500, "group"), (-100500, "supergroup")):
            with self.subTest(tipo=tipo):
                enviados = self.recorrer(
                    self.crear(str(grupo)),
                    mensaje(chat=grupo, tipo=tipo, autor=7),
                    mensaje(chat=grupo, tipo=tipo, autor=DUENO),
                    mensaje(chat=grupo, tipo=tipo, autor=7, texto="/silencio"),
                    mensaje(chat=grupo, tipo=tipo, autor=7, texto="", voice={"file_id": "x"}),
                )
                self.on_mensaje.assert_not_called()
                self.on_silenciar.assert_not_called()
                self.assertEqual(enviados, [])
                self.assertTrue(any("grupo" in linea for linea in self.log))

    def test_se_ignoran_otras_personas_y_mensajes_sin_autor_claro(self):
        enviados = self.recorrer(
            self.crear(),
            mensaje(chat=7, autor=7),
            mensaje(autor=7),
            mensaje(autor=None),
            mensaje(tipo="channel", autor=None),
            {"chat": "4001", "from": "4001", "text": "hola"},
            {"text": "hola"},
        )
        self.on_mensaje.assert_not_called()
        self.assertEqual(enviados, [])

    def test_sin_chat_configurado_no_autoriza_a_nadie(self):
        self.assertFalse(self.crear("")._autorizado({"chat": {"id": "", "type": "private"}, "from": {"id": ""}}))


if __name__ == "__main__":
    unittest.main()
