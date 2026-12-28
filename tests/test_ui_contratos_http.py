"""Pruebas de contrato HTTP end-to-end (loopback) para TakiUI y servicios reales de configuración.

Verifica:
- Simetría del registro declarativo GET/POST (sin rutas huérfanas ni 404 por olvido).
- Recorrido real GET -> POST válido -> persistencia en disco -> GET actualizado -> POST inválido (400).
- Cumplimiento de fronteras HTTP: Content-Type (415), Origin/Host (403), rutas desconocidas (404).
- Ausencia total de fugas de secretos (claves API / tokens) en respuestas JSON o archivos en disco.
"""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
import urllib.error
import urllib.request

from taki.ajustes import Ajustes
from taki.apariencia import Apariencia
from taki.conexiones import ServicioConexiones
from taki.escritorio_config import PreferenciasEscritorio
from taki.letras import ServicioLetras
from taki.personalizacion import PerfilPersonal
from taki.primer_inicio import actualizar_proveedor, estado_proveedor
from taki.ui import TakiUI
from taki.voz_config import ServicioVoz


class _AlmacenSecretoMemoria:
    def __init__(self):
        self.valor = ""

    def disponible(self) -> bool:
        return True

    def leer(self) -> str:
        return self.valor

    def obtener(self):
        return self.valor or None

    def guardar(self, clave: str) -> None:
        self.valor = clave

    def borrar(self) -> None:
        self.valor = ""


class _KeyringMemoria:
    __module__ = "keyring.backends.SecretService"

    def __init__(self):
        self.datos: dict[tuple[str, str], str] = {}

    def get_password(self, service: str, key: str):
        return self.datos.get((service, key))

    def set_password(self, service: str, key: str, value: str):
        self.datos[(service, key)] = value

    def delete_password(self, service: str, key: str):
        self.datos.pop((service, key), None)


class _VozStub:
    engine = "edge"
    voice = "es-MX-JorgeNeural"
    rate = "+5%"
    pitch = "-3Hz"
    elevenlabs_voice_id = ""

    def __init__(self):
        self.ultima_config = None
        self.ultima_clave = ""

    def aplicar_configuracion(self, opciones, api_key="", cliente_elevenlabs=None):
        self.ultima_config = dict(opciones)
        self.ultima_clave = api_key


class UiContratosHttpTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.datos_dir = Path(self.tmp.name)

        self.cfg = SimpleNamespace(
            ai_provider="gemini",
            gemini_model="gemini-3.5-flash-lite",
            gemini_api_key="",
            ollama_model="qwen2.5:7b",
            ollama_url="http://localhost:11434",
            discord_token="",
            discord_allowed_user_id="",
            telegram_bot_token="",
            telegram_allowed_chat_id="",
        )
        self.almacen_ia = _AlmacenSecretoMemoria()
        self.almacen_voz = _AlmacenSecretoMemoria()
        self.keyring_conexiones = _KeyringMemoria()

        self.apariencia = Apariencia(self.datos_dir / "apariencia.json")
        self.perfil = PerfilPersonal(self.datos_dir / "personalizacion.json")
        self.escritorio = PreferenciasEscritorio(self.datos_dir / "escritorio.json")
        self.conexiones = ServicioConexiones(
            self.datos_dir / "conexiones.json",
            cfg=self.cfg,
            backend=self.keyring_conexiones,
        )
        self.letras = ServicioLetras(
            self.datos_dir / "letras.json",
            get_pista=lambda: {"pista": None},
            permitido=lambda: False,
            descargar=lambda *_a, **_kw: None,
        )
        self.voz_stub = _VozStub()
        self.servicio_voz = ServicioVoz(
            self.voz_stub,
            self.datos_dir / "voz.json",
            almacen=self.almacen_voz,
        )
        self.ajustes = Ajustes(self.datos_dir / "ajustes.json")
        self.nueva_charla_llamadas = 0

        self.ui = TakiUI(
            "Contrato HTTP",
            on_texto=lambda _: None,
            on_callar=lambda: None,
            puerto=0,
            get_ia=lambda: estado_proveedor(self.cfg, almacen=self.almacen_ia),
            on_ia=lambda d: actualizar_proveedor(d, self.cfg, datos_dir=self.datos_dir, almacen=self.almacen_ia),
            get_perfil=self.perfil.serializar,
            on_perfil=self.perfil.actualizar,
            get_apariencia=self.apariencia.serializar,
            on_apariencia=self.apariencia.actualizar,
            get_escritorio=self.escritorio.serializar,
            on_escritorio=self.escritorio.actualizar,
            get_conexiones=self.conexiones.estado,
            on_conexiones=self.conexiones.actualizar,
            get_letras=self.letras.estado,
            on_letras=self.letras.actualizar,
            get_voz_config=self.servicio_voz.configuracion,
            on_voz_config=self.servicio_voz.actualizar,
            get_ajustes=self.ajustes.serializar,
            on_actualizar_ajustes=self.ajustes.actualizar,
            on_nueva_charla=self._marcar_nueva_charla,
        )
        self.ui.iniciar(abrir_ventana=False)
        self.addCleanup(self.ui.cerrar)
        self.base = f"http://127.0.0.1:{self.ui.puerto}"

    def _marcar_nueva_charla(self):
        self.nueva_charla_llamadas += 1

    def _req(self, method: str, path: str, body=None, *, content_type: str | None = "application/json", origin: str | None = "DEFAULT"):
        raw = None
        headers = {"X-Taki-Isla-Token": self.ui.clave}
        if origin == "DEFAULT":
            headers["Origin"] = self.base
        elif origin is not None:
            headers["Origin"] = origin
        if body is not None:
            if isinstance(body, (bytes, bytearray)):
                raw = bytes(body)
            else:
                raw = json.dumps(body).encode("utf-8")
            if content_type is not None:
                headers["Content-Type"] = content_type
        req = urllib.request.Request(f"{self.base}{path}", data=raw, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                text = resp.read().decode("utf-8")
                return resp.status, json.loads(text) if text else {}
        except urllib.error.HTTPError as err:
            try:
                text = err.read().decode("utf-8", errors="replace")
            finally:
                err.close()
            try:
                parsed = json.loads(text)
            except Exception:
                parsed = {"raw": text}
            return err.code, parsed

    def test_registro_declarativo_cubre_todos_los_ajustes_y_bloquea_rutas_desconocidas(self):
        catalogo = self.ui.rutas_registradas()
        for ruta in ("/ia", "/perfil", "/apariencia", "/escritorio", "/conexiones", "/musica/letras", "/voz/configuracion", "/ajustes"):
            self.assertIn(ruta, catalogo["get_json"], f"Falta GET {ruta}")
            self.assertEqual(catalogo["post"].get(ruta), "json", f"Falta POST JSON {ruta}")
        self.assertEqual(catalogo["post"].get("/nueva_charla"), "empty")

        code_get, _ = self._req("GET", "/no-existe")
        code_post, _ = self._req("POST", "/no-existe", {"a": 1})
        self.assertEqual(code_get, 404)
        self.assertEqual(code_post, 404)

    def test_contrato_perfil(self):
        code, data = self._req("GET", "/perfil")
        self.assertEqual(code, 200)
        self.assertIn("nombre_asistente", data)

        code, saved = self._req("POST", "/perfil", {"nombre_usuario": "Alex", "trato_usuario": "neutro", "tono": "cercano"})
        self.assertEqual(code, 200)
        self.assertEqual(saved["nombre_usuario"], "Alex")
        self.assertEqual(saved["tono"], "cercano")

        code, reloaded = self._req("GET", "/perfil")
        self.assertEqual(code, 200)
        self.assertEqual(reloaded["nombre_usuario"], "Alex")

        code, err = self._req("POST", "/perfil", {"trato_usuario": "invalido"})
        self.assertEqual(code, 400)
        self.assertFalse(err.get("ok", True))

    def test_contrato_apariencia(self):
        code, data = self._req("GET", "/apariencia")
        self.assertEqual(code, 200)
        self.assertIn("estilo", data)

        code, saved = self._req("POST", "/apariencia", {"estilo": "astryx", "tema": "dark", "transicion_texto": True})
        self.assertEqual(code, 200)
        self.assertEqual(saved["estilo"], "astryx")
        self.assertTrue(saved["transicion_texto"])

        code, _ = self._req("POST", "/apariencia", {"estilo": "tema-inexistente"})
        self.assertEqual(code, 400)

    def test_contrato_escritorio(self):
        code, data = self._req("GET", "/escritorio")
        self.assertEqual(code, 200)
        self.assertIn("vista", data)

        code, saved = self._req("POST", "/escritorio", {"vista": "ambos", "iniciar_minimizado": True})
        self.assertEqual(code, 200)
        self.assertEqual(saved["vista"], "ambos")
        self.assertTrue(saved["iniciar_minimizado"])

        code, _ = self._req("POST", "/escritorio", {"vista": "no-existe"})
        self.assertEqual(code, 400)

    def test_contrato_voz_configuracion_sin_fuga_de_clave(self):
        code, data = self._req("GET", "/voz/configuracion")
        self.assertEqual(code, 200)
        self.assertEqual(data["engine"], "edge")

        code, saved = self._req("POST", "/voz/configuracion", {"engine": "edge", "voice": "es-ES-AlvaroNeural", "rate": "+10%", "pitch": "-2Hz"})
        self.assertEqual(code, 200)
        self.assertEqual(saved["voice"], "es-ES-AlvaroNeural")

        code, with_key = self._req("POST", "/voz/configuracion", {"api_key": "fake-eleven-secret-999"})
        self.assertEqual(code, 200)
        self.assertTrue(with_key["api_key_guardada"])
        self.assertNotIn("fake-eleven-secret-999", json.dumps(with_key))
        self.assertNotIn("fake-eleven-secret-999", (self.datos_dir / "voz.json").read_text(encoding="utf-8"))

        code, _ = self._req("POST", "/voz/configuracion", {"engine": "piper"})
        self.assertEqual(code, 400)

    def test_contrato_conexiones_sin_fuga_de_tokens(self):
        code, data = self._req("GET", "/conexiones")
        self.assertEqual(code, 200)
        self.assertIn("discord_token_guardado", data)
        self.assertTrue(data["almacen_disponible"])

        code, saved = self._req(
            "POST",
            "/conexiones",
            {"discord_bot_token": "fake-discord-token-1234567890", "discord_user_id": "123456789012345678"},
        )
        self.assertEqual(code, 200)
        self.assertTrue(saved["discord_token_guardado"])
        self.assertEqual(saved["discord_user_id"], "123456789012345678")
        self.assertNotIn("fake-discord-token", json.dumps(saved))
        self.assertNotIn("fake-discord-token", (self.datos_dir / "conexiones.json").read_text(encoding="utf-8"))

    def test_contrato_letras_y_ajustes(self):
        code, data = self._req("GET", "/musica/letras")
        self.assertEqual(code, 200)
        self.assertIn("opciones", data)

        code, saved = self._req("POST", "/musica/letras", {"activo": True, "estilo_letras": "cinetico", "versos_largos": "bloques"})
        self.assertEqual(code, 200)
        self.assertEqual(saved["opciones"]["estilo_letras"], "cinetico")
        self.assertEqual(saved["opciones"]["versos_largos"], "bloques")

        code, _ = self._req("POST", "/musica/letras", {"estilo_letras": "invalido"})
        self.assertEqual(code, 400)

        code, aj = self._req("GET", "/ajustes")
        self.assertEqual(code, 200)
        self.assertIn("valores", aj)

        code, _ = self._req("POST", "/ajustes", {"internet": "no-booleano"})
        self.assertEqual(code, 400)

    def test_contrato_ia_y_fronteras_http(self):
        # Content-Type incorrecto -> 415
        code, _ = self._req("POST", "/ia", b'{"ai_provider":"ollama"}', content_type="text/plain")
        self.assertEqual(code, 415)

        # Origen externo -> 403
        code, _ = self._req("POST", "/ia", {"ai_provider": "ollama"}, origin="https://sitio-externo.invalid")
        self.assertEqual(code, 403)

        # Ruta explícita /nueva_charla (no catch-all)
        code, res = self._req("POST", "/nueva_charla", b"", content_type=None)
        self.assertEqual(code, 200)
        self.assertTrue(res["ok"])
        self.assertEqual(self.nueva_charla_llamadas, 1)


if __name__ == "__main__":
    unittest.main()
