"""Pruebas end-to-end (loopback HTTP + controlador real de app + Cerebro real) para GET/POST /ia.

Cubre:
- Ruta real de aplicación `aplicar_configuracion_ia` + `Cerebro.reiniciar()` sin proveedores externos.
- Renovación real del cliente Gemini cuando cambia la clave API o el modelo.
- Limpieza del historial de Ollama al cambiar de proveedor/modelo.
- Rollback atómico ante fallos de escritura en disco o fallos del llavero (sin estados a medias).
"""
from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import threading
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch
import urllib.error
import urllib.request

from taki.ajustes import Ajustes
from taki.app import aplicar_configuracion_ia
from taki.cerebro import Cerebro
from taki.memoria import Memoria
from taki.primer_inicio import estado_proveedor
from taki.ui import TakiUI


class _AlmacenMemoria:
    def __init__(self, inicial: str = ""):
        self.valor = inicial
        self.fallar_guardar = False
        self.fallar_borrar = False

    def disponible(self) -> bool:
        return True

    def leer(self) -> str:
        return self.valor

    def guardar(self, clave: str) -> None:
        if self.fallar_guardar:
            raise RuntimeError("llavero bloqueado")
        self.valor = clave

    def borrar(self) -> None:
        if self.fallar_borrar:
            raise RuntimeError("llavero bloqueado")
        self.valor = ""


class _ClienteFalso:
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.closed = False
        self.created_chats: list[dict] = []
        self.chats = SimpleNamespace(create=self._create_chat)

    def _create_chat(self, **kwargs):
        self.created_chats.append(kwargs)
        return SimpleNamespace(model=kwargs.get("model"), api_key=self.api_key)

    def close(self):
        self.closed = True


class _HerramientasStub:
    def __init__(self, ajustes: Ajustes):
        self.ajustes = ajustes
        self.calendario = SimpleNamespace(esta_configurado=lambda: False)

    def lista_funciones(self):
        return []


class UiIaEndpointTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.datos_dir = Path(self.tmp.name)
        self.almacen = _AlmacenMemoria()
        self.cfg = SimpleNamespace(
            ai_provider="gemini",
            gemini_model="gemini-3.5-flash-lite",
            gemini_api_key="",
            ollama_model="qwen2.5:7b",
            ollama_url="http://localhost:11434",
            tts_voice="es-MX-JorgeNeural",
            historial_path=self.datos_dir / "historial.json",
            user_name="Alex",
            trato_usuario="neutro",
            tono="natural",
            respuestas_acciones="completo",
            gustos_musicales="",
            intereses="",
        )
        self.memoria = Memoria(self.datos_dir / "memoria.json")
        self.ajustes = Ajustes(self.datos_dir / "ajustes.json")
        self.herramientas = _HerramientasStub(self.ajustes)
        self.cerebro = Cerebro(self.cfg, self.memoria, self.herramientas)
        self.lock = threading.Lock()

        self.ui = TakiUI(
            "Test IA",
            on_texto=lambda _: None,
            on_callar=lambda: None,
            puerto=0,
            get_ia=lambda: estado_proveedor(self.cfg, almacen=self.almacen),
            on_ia=lambda payload: aplicar_configuracion_ia(
                payload,
                self.cfg,
                self.cerebro,
                lock=self.lock,
                datos_dir=self.datos_dir,
                almacen=self.almacen,
            ),
        )
        self.ui.iniciar(abrir_ventana=False)
        self.addCleanup(self.ui.cerrar)
        self.base = f"http://127.0.0.1:{self.ui.puerto}"

    def _request(self, method: str, path: str, body: dict | None = None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Origin": self.base, "X-Taki-Isla-Token": self.ui.clave}
        if data is not None:
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(f"{self.base}{path}", data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            try:
                raw = err.read().decode("utf-8", errors="replace")
            finally:
                err.close()
            try:
                parsed = json.loads(raw)
            except Exception:
                parsed = {"raw": raw}
            return err.code, parsed

    def test_post_ia_usa_controlador_real_cierra_cliente_viejo_y_crea_cliente_nuevo_con_nueva_clave(self):
        cliente_viejo = _ClienteFalso("old-key-000")
        self.cerebro._client = cliente_viejo
        self.cerebro._chat = object()
        self.cerebro._ollama_historial = [{"role": "user", "content": "hola"}]

        status, initial = self._request("GET", "/ia")
        self.assertEqual(status, 200)
        self.assertFalse(initial["gemini_clave_guardada"])

        status, updated = self._request(
            "POST",
            "/ia",
            {
                "ai_provider": "gemini",
                "gemini_model": "gemini-2.5-flash",
                "gemini_api_key": "test-fake-key-12345",
            },
        )
        self.assertEqual(status, 200)
        self.assertEqual(updated["gemini_model"], "gemini-2.5-flash")
        self.assertTrue(updated["gemini_clave_guardada"])
        self.assertEqual(self.almacen.valor, "test-fake-key-12345")
        self.assertEqual(self.cfg.gemini_api_key, "test-fake-key-12345")
        self.assertTrue((self.datos_dir / "proveedor.json").is_file())
        self.assertNotIn("test-fake-key-12345", (self.datos_dir / "proveedor.json").read_text(encoding="utf-8"))

        # Cerebro.reiniciar() debe haber cerrado y descartado la sesión previa.
        self.assertTrue(cliente_viejo.closed)
        self.assertIsNone(self.cerebro._client)
        self.assertIsNone(self.cerebro._chat)
        self.assertEqual(self.cerebro._ollama_historial, [])

        # Al iniciar de nuevo Gemini, debe construir un cliente nuevo con la nueva clave y modelo.
        creados: list[_ClienteFalso] = []

        def _client_factory(api_key: str, http_options=None):
            c = _ClienteFalso(api_key)
            c.http_options = http_options
            creados.append(c)
            return c

        fake_types = SimpleNamespace(
            ThinkingConfig=lambda **kw: kw,
            GenerateContentConfig=lambda **kw: kw,
            HttpOptions=lambda **kw: kw,
            Content=lambda **kw: kw,
            Part=SimpleNamespace(from_text=lambda text: text),
        )
        fake_genai = ModuleType("google.genai")
        fake_genai.Client = _client_factory
        fake_genai.types = fake_types
        fake_google = ModuleType("google")
        fake_google.genai = fake_genai

        with patch.dict(sys.modules, {"google": fake_google, "google.genai": fake_genai, "google.genai.types": fake_types}):
            self.cerebro._iniciar_gemini()

        self.assertEqual(len(creados), 1)
        self.assertEqual(creados[0].api_key, "test-fake-key-12345")
        self.assertGreater(creados[0].http_options["timeout"], 0)
        self.assertEqual(creados[0].created_chats[0]["model"], "gemini-2.5-flash")

    def test_post_ia_switch_to_ollama_and_clear_key(self):
        self.almacen.valor = "old-key"
        self.cfg.gemini_api_key = "old-key"
        cliente_viejo = _ClienteFalso("old-key")
        self.cerebro._client = cliente_viejo
        self.cerebro._ollama_historial = [{"role": "user", "content": "previo"}]

        status, updated = self._request(
            "POST",
            "/ia",
            {
                "ai_provider": "ollama",
                "ollama_model": "llama3.2",
                "ollama_url": "http://localhost:11434",
                "borrar_gemini_key": True,
            },
        )
        self.assertEqual(status, 200)
        self.assertEqual(updated["ai_provider"], "ollama")
        self.assertEqual(updated["ollama_model"], "llama3.2")
        self.assertFalse(updated["gemini_clave_guardada"])
        self.assertEqual(self.almacen.valor, "")
        self.assertTrue(cliente_viejo.closed)
        self.assertEqual(self.cerebro._ollama_historial, [])

    def test_fallo_de_escritura_en_disco_no_reemplaza_clave_ni_muta_memoria(self):
        self.almacen.valor = "clave-original"
        self.cfg.gemini_api_key = "clave-original"
        cliente_activo = _ClienteFalso("clave-original")
        self.cerebro._client = cliente_activo

        with patch("taki.primer_inicio.escribir_json_atomico", side_effect=OSError("disco lleno")):
            status, payload = self._request(
                "POST",
                "/ia",
                {
                    "ai_provider": "gemini",
                    "gemini_model": "gemini-2.5-flash",
                    "gemini_api_key": "clave-nueva-que-no-debe-quedar",
                },
            )

        self.assertEqual(status, 400)
        self.assertFalse(payload.get("ok", True))
        self.assertEqual(self.almacen.valor, "clave-original")
        self.assertEqual(self.cfg.gemini_api_key, "clave-original")
        self.assertEqual(self.cfg.gemini_model, "gemini-3.5-flash-lite")
        self.assertFalse(cliente_activo.closed)

    def test_fallo_de_llavero_revierte_archivo_proveedor_json_y_no_muta_memoria(self):
        ruta = self.datos_dir / "proveedor.json"
        contenido_inicial = json.dumps({"ai_provider": "gemini", "gemini_model": "gemini-3.5-flash-lite"})
        ruta.write_text(contenido_inicial, encoding="utf-8")
        self.almacen.valor = "clave-original"
        self.cfg.gemini_api_key = "clave-original"
        self.almacen.fallar_guardar = True

        status, payload = self._request(
            "POST",
            "/ia",
            {
                "ai_provider": "gemini",
                "gemini_model": "gemini-2.5-flash",
                "gemini_api_key": "clave-fallida",
            },
        )

        self.assertEqual(status, 400)
        self.assertFalse(payload.get("ok", True))
        self.assertEqual(ruta.read_text(encoding="utf-8"), contenido_inicial)
        self.assertEqual(self.almacen.valor, "clave-original")
        self.assertEqual(self.cfg.gemini_api_key, "clave-original")
        self.assertEqual(self.cfg.gemini_model, "gemini-3.5-flash-lite")

    def test_fallo_al_borrar_clave_elimina_proveedor_json_recien_creado(self):
        ruta = self.datos_dir / "proveedor.json"
        self.assertFalse(ruta.exists())
        self.almacen.valor = "clave-original"
        self.cfg.gemini_api_key = "clave-original"
        self.almacen.fallar_borrar = True

        status, payload = self._request(
            "POST",
            "/ia",
            {"ai_provider": "ollama", "ollama_model": "llama3.2", "borrar_gemini_key": True},
        )

        self.assertEqual(status, 400)
        self.assertFalse(payload.get("ok", True))
        self.assertFalse(ruta.exists())
        self.assertEqual(self.almacen.valor, "clave-original")
        self.assertEqual(self.cfg.ai_provider, "gemini")

    def test_lectura_previa_fallida_aborta_sin_borrar_ni_modificar_configuracion(self):
        ruta = self.datos_dir / "proveedor.json"
        contenido_inicial = json.dumps({"ai_provider": "gemini", "gemini_model": "gemini-3.5-flash-lite"})
        ruta.write_text(contenido_inicial, encoding="utf-8")
        self.almacen.valor = "clave-original"
        self.cfg.gemini_api_key = "clave-original"
        self.almacen.fallar_guardar = True

        original_read_bytes = Path.read_bytes

        def _fallar_solo_proveedor(p: Path):
            if p == ruta:
                raise PermissionError("sin permiso de lectura")
            return original_read_bytes(p)

        with patch.object(Path, "read_bytes", autospec=True, side_effect=_fallar_solo_proveedor):
            status, payload = self._request(
                "POST",
                "/ia",
                {
                    "ai_provider": "gemini",
                    "gemini_model": "gemini-2.5-flash",
                    "gemini_api_key": "clave-nueva",
                },
            )

        self.assertEqual(status, 400)
        self.assertFalse(payload.get("ok", True))
        self.assertIn("respaldar", payload.get("error", "").lower())
        self.assertTrue(ruta.exists())
        self.assertEqual(ruta.read_text(encoding="utf-8"), contenido_inicial)
        self.assertEqual(self.almacen.valor, "clave-original")
        self.assertEqual(self.cfg.gemini_model, "gemini-3.5-flash-lite")

    def test_fallo_al_restaurar_archivo_se_comunica_en_el_error(self):
        ruta = self.datos_dir / "proveedor.json"
        ruta.write_text(json.dumps({"ai_provider": "gemini", "gemini_model": "gemini-3.5-flash-lite"}), encoding="utf-8")
        self.almacen.fallar_guardar = True

        with patch("taki.primer_inicio._restaurar_archivo", side_effect=OSError("disco de solo lectura")):
            status, payload = self._request(
                "POST",
                "/ia",
                {
                    "ai_provider": "gemini",
                    "gemini_model": "gemini-2.5-flash",
                    "gemini_api_key": "clave-fallida",
                },
            )

        self.assertEqual(status, 400)
        self.assertFalse(payload.get("ok", True))
        self.assertIn("restaurar", payload.get("error", "").lower())

    def test_post_ia_rejects_invalid_provider_and_contradictory_key_flags(self):
        status, payload = self._request("POST", "/ia", {"ai_provider": "invalido"})
        self.assertEqual(status, 400)
        self.assertFalse(payload.get("ok", True))

        status, payload = self._request(
            "POST",
            "/ia",
            {"ai_provider": "gemini", "gemini_api_key": "abc", "borrar_gemini_key": True},
        )
        self.assertEqual(status, 400)
        self.assertFalse(payload.get("ok", True))


if __name__ == "__main__":
    unittest.main()
