"""Una red colgada no debe bloquear a Taki de forma indefinida."""
from pathlib import Path
import socket
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from taki import cerebro as modulo
from taki.cerebro import Cerebro
from taki.config import Config
from taki.memoria import Memoria


class GeminiTimeoutTests(unittest.TestCase):
    def test_servidor_que_no_responde_devuelve_un_mensaje_claro(self):
        from google import genai

        servidor = socket.create_server(("127.0.0.1", 0))  # Acepta la conexión y nunca contesta.
        self.addCleanup(servidor.close)
        cliente_real = genai.Client

        def cliente_local(*, api_key, http_options):
            http_options.base_url = f"http://127.0.0.1:{servidor.getsockname()[1]}"
            return cliente_real(api_key=api_key, http_options=http_options)

        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            herramientas = SimpleNamespace(
                lista_funciones=lambda: [], permisos=None, ajustes=SimpleNamespace(activo=lambda _: False),
                calendario=SimpleNamespace(esta_configurado=lambda: False))
            cerebro = Cerebro(
                Config(ai_provider="gemini", gemini_api_key="clave-ficticia", historial_path=raiz / "historial.json"),
                Memoria(raiz / "memoria.json"), herramientas)
            with patch.object(modulo, "TIMEOUT_GEMINI_MS", 400), patch.object(genai, "Client", cliente_local):
                inicio = time.monotonic()
                respuesta = cerebro.responder("hola")
            self.addCleanup(cerebro.cerrar)
        self.assertLess(time.monotonic() - inicio, 10)
        self.assertIn("tardó demasiado", respuesta)

    def test_reconoce_el_limite_aunque_venga_envuelto(self):
        class ReadTimeout(Exception):
            pass

        envuelto = RuntimeError("fallo de red")
        envuelto.__cause__ = ReadTimeout()
        self.assertTrue(modulo._es_tiempo_agotado(envuelto))
        self.assertTrue(modulo._es_tiempo_agotado(TimeoutError()))
        self.assertFalse(modulo._es_tiempo_agotado(ValueError("429")))


if __name__ == "__main__":
    unittest.main()
