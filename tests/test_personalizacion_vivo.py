"""Pruebas HTTP y de flujo para personalización en vivo desde bandeja."""
from __future__ import annotations

import json
from pathlib import Path
import queue
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from taki.apariencia import Apariencia
from taki.controladores.apariencia import aplicar_apariencia
from taki.controladores.perfil import aplicar_perfil
from taki.escritorio import ControlEscritorio
from taki.personalizacion import (
    PerfilPersonal,
    recopilar_y_validar_personalizacion,
)
from taki.ui import TakiUI


class _FakeOido:
    def __init__(self):
        self.llamadas: list[dict] = []

    def configurar_microfono(self, **kwargs):
        self.llamadas.append(dict(kwargs))


class _FakeCerebro:
    def __init__(self):
        self.recargas = 0

    def recargar_herramientas(self):
        self.recargas += 1


class _SseReader:
    def __init__(self, url: str, clave: str):
        self.clave = clave
        self.url = url
        self.eventos: queue.Queue[dict] = queue.Queue()
        self._stop = threading.Event()
        self._ready = threading.Event()
        self._resp = None
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self):
        self._thread.start()
        assert self._ready.wait(3), "SSE /events no respondió a tiempo"

    def _run(self):
        req = Request(self.url, headers={"Origin": self.url.rsplit("/events", 1)[0], "X-Taki-Isla-Token": self.clave})
        try:
            with urlopen(req, timeout=5) as resp:
                self._resp = resp
                self._ready.set()
                while not self._stop.is_set():
                    line = resp.readline()
                    if not line:
                        break
                    if line.startswith(b"data: "):
                        try:
                            self.eventos.put(json.loads(line[6:].decode("utf-8")))
                        except ValueError:
                            pass
        except OSError:
            self._ready.set()

    def esperar_evento(self, predicado, timeout: float = 3.0) -> dict | None:
        import time

        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            restante = max(0.05, deadline - time.monotonic())
            try:
                ev = self.eventos.get(timeout=restante)
            except queue.Empty:
                continue
            if predicado(ev):
                return ev
        return None

    def close(self):
        self._stop.set()
        if self._resp is not None:
            try:
                self._resp.close()
            except Exception:
                pass
        self._thread.join(timeout=1.0)


def _http_json(ui: TakiUI, path: str, payload: dict | None = None) -> tuple[int, dict]:
    origin = ui.url
    headers = {"Origin": origin, "X-Taki-Isla-Token": ui.clave}
    data = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload).encode("utf-8")
    req = Request(origin + path, data=data, headers=headers)
    try:
        with urlopen(req, timeout=4) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except HTTPError as err:
        return err.code, json.loads(err.read().decode("utf-8"))


class PersonalizacionEnVivoHttpTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.perfil = PerfilPersonal(self.root / "personalizacion.json")
        self.apariencia = Apariencia(self.root / "apariencia.json")
        self.cfg = SimpleNamespace(
            user_name="",
            nombre_asistente="Taki",
            wake_word="taki",
            trato_usuario="neutro",
            tono="natural",
            respuestas_acciones="completo",
            gustos_musicales="",
            intereses="",
            saludo_inicio="",
            saludar_inicio=True,
        )
        self.oido = _FakeOido()
        self.cerebro = _FakeCerebro()
        self.lock = threading.RLock()
        self.ui_ref: list[TakiUI | None] = [None]

        self.p_guardar = patch("taki.ui.guardar_puerto_activo")
        self.p_limpiar = patch("taki.ui.limpiar_puerto_activo")
        self.p_guardar.start()
        self.p_limpiar.start()

        self.ui = TakiUI(
            meta="Personalizacion en vivo",
            on_texto=lambda _: None,
            on_callar=lambda: None,
            puerto=0,
            get_perfil=self.perfil.serializar,
            on_perfil=lambda datos: aplicar_perfil(
                datos,
                self.perfil,
                self.cfg,
                self.cerebro,
                lock=self.lock,
                get_oido=lambda: self.oido,
            ),
            get_apariencia=self.apariencia.serializar,
            on_apariencia=lambda datos: aplicar_apariencia(
                datos,
                self.apariencia,
                get_ui=lambda: self.ui_ref[0],
            ),
        )
        self.ui_ref[0] = self.ui
        self.ui.iniciar(False)

    def tearDown(self):
        self.ui.cerrar()
        self.p_guardar.stop()
        self.p_limpiar.stop()
        self.tmp.cleanup()

    def test_validacion_previa_rechaza_wake_word_o_estilo_invalido(self):
        perfil_ok, ap_ok = recopilar_y_validar_personalizacion(
            {
                "nombre_usuario": "Sofía",
                "nombre_asistente": "Kase",
                "trato_usuario": "femenino",
                "tono": "cercano",
                "gustos_musicales": "indie",
                "intereses": "cine",
                "saludo_inicio": "Hola {nombre}, soy {asistente}.",
                "saludar_inicio": True,
            },
            {"estilo": "liquid", "tema": "light"},
        )
        self.assertEqual(perfil_ok["nombre_asistente"], "Kase")
        self.assertEqual(ap_ok["estilo"], "liquid")

        with self.assertRaises(ValueError):
            recopilar_y_validar_personalizacion(
                {"nombre_asistente": "Taki 123"},
                {"estilo": "astryx", "tema": "dark"},
            )
        with self.assertRaises(ValueError):
            recopilar_y_validar_personalizacion(
                {"nombre_asistente": "Taki"},
                {"estilo": "inexistente", "tema": "dark"},
            )

    def test_post_perfil_y_apariencia_actualizan_motor_activo_y_difunden_sse(self):
        sse = _SseReader(self.ui.url + "/events", self.ui.clave)
        sse.start()
        self.addCleanup(sse.close)

        st_p, res_p = _http_json(
            self.ui,
            "/perfil",
            {
                "nombre_usuario": "Lezama",
                "nombre_asistente": "Kase",
                "trato_usuario": "masculino",
                "tono": "cercano",
                "gustos_musicales": "Álvaro Díaz, indie",
                "intereses": "programación",
                "saludo_inicio": "Hola {nombre}, soy {asistente}.",
                "saludar_inicio": False,
            },
        )
        self.assertEqual(st_p, 200)
        self.assertEqual(res_p["nombre_asistente"], "Kase")
        self.assertEqual(self.cfg.user_name, "Lezama")
        self.assertEqual(self.cfg.nombre_asistente, "Kase")
        self.assertEqual(self.cfg.wake_word, "kase")
        self.assertEqual(self.cerebro.recargas, 1)
        self.assertEqual(
            self.oido.llamadas[-1],
            {"contexto_musical": "Álvaro Díaz, indie", "nombre_asistente": "Kase"},
        )

        st_a, res_a = _http_json(self.ui, "/apariencia", {"estilo": "liquid", "tema": "light"})
        self.assertEqual(st_a, 200)
        self.assertEqual(res_a["estilo"], "liquid")
        self.assertEqual(res_a["tema"], "light")

        ev = sse.esperar_evento(lambda d: isinstance(d.get("apariencia"), dict) and d["apariencia"].get("estilo") == "liquid")
        self.assertIsNotNone(ev, "No se recibió difusión SSE de apariencia")
        self.assertEqual(ev["apariencia"]["tema"], "light")

        # Persistencia real en disco gestionada por el motor
        self.assertEqual(PerfilPersonal(self.root / "personalizacion.json").serializar()["nombre_asistente"], "Kase")
        self.assertEqual(Apariencia(self.root / "apariencia.json").serializar()["estilo"], "liquid")

    def test_guardar_en_vivo_maneja_fallo_total_fallo_parcial_y_exito(self):
        llamadas: list[tuple[str, dict | None]] = []

        class _StubControl:
            closed = False
            guardar_personalizacion_en_vivo = ControlEscritorio.guardar_personalizacion_en_vivo

            def __init__(self, comportamientos):
                self._comportamientos = comportamientos

            def json_request(self, path, callback, data=None, max_bytes=256000, on_error=None):
                llamadas.append((path, data))
                modo, valor = self._comportamientos[path]
                if modo == "ok":
                    callback(valor)
                else:
                    on_error(valor)

        # 1. Fallo en /perfil: no toca /apariencia y reporta parcial=False
        out_fail: list[tuple] = []
        ctrl_fail = _StubControl({
            "/perfil": ("err", "El nombre de activación no es válido."),
            "/apariencia": ("ok", {"estilo": "liquid", "tema": "light"}),
        })
        ctrl_fail.guardar_personalizacion_en_vivo(
            {"nombre_asistente": "Malo"},
            {"estilo": "liquid", "tema": "light"},
            lambda ok, msg, parcial: out_fail.append((ok, msg, parcial)),
        )
        self.assertEqual([c[0] for c in llamadas], ["/perfil"])
        self.assertEqual(out_fail[0][0], False)
        self.assertEqual(out_fail[0][2], False)
        self.assertIn("no es válido", out_fail[0][1])

        # 2. Fallo parcial: /perfil OK, /apariencia falla -> reporta parcial=True honestamente
        llamadas.clear()
        out_partial: list[tuple] = []
        ctrl_partial = _StubControl({
            "/perfil": ("ok", {"nombre_asistente": "Kase"}),
            "/apariencia": ("err", "Error 500 simulado"),
        })
        ctrl_partial.guardar_personalizacion_en_vivo(
            {"nombre_asistente": "Kase"},
            {"estilo": "liquid", "tema": "light"},
            lambda ok, msg, parcial: out_partial.append((ok, msg, parcial)),
        )
        self.assertEqual([c[0] for c in llamadas], ["/perfil", "/apariencia"])
        self.assertEqual(out_partial[0][0], False)
        self.assertEqual(out_partial[0][2], True)
        self.assertIn("perfil se guardó", out_partial[0][1].lower())
        self.assertIn("apariencia", out_partial[0][1].lower())

        # 3. Éxito completo: ambos endpoints OK
        llamadas.clear()
        out_ok: list[tuple] = []
        ctrl_ok = _StubControl({
            "/perfil": ("ok", {"nombre_asistente": "Kase"}),
            "/apariencia": ("ok", {"estilo": "liquid", "tema": "light"}),
        })
        ctrl_ok.guardar_personalizacion_en_vivo(
            {"nombre_asistente": "Kase"},
            {"estilo": "liquid", "tema": "light"},
            lambda ok, msg, parcial: out_ok.append((ok, msg, parcial)),
        )
        self.assertEqual([c[0] for c in llamadas], ["/perfil", "/apariencia"])
        self.assertEqual(out_ok[0][0], True)
        self.assertEqual(out_ok[0][2], False)

    def test_cierre_forzado_durante_perfil_demorado_no_envia_apariencia(self):
        enviados: list[str] = []
        pendientes: list[tuple] = []
        cancelado_flag = {"valor": False}
        on_done_calls: list[tuple] = []

        class _DelayedStub:
            closed = False
            guardar_personalizacion_en_vivo = ControlEscritorio.guardar_personalizacion_en_vivo

            def json_request(self, path, callback, data=None, max_bytes=256000, on_error=None):
                enviados.append(path)
                pendientes.append((path, callback, on_error))

        stub = _DelayedStub()
        stub.guardar_personalizacion_en_vivo(
            {"nombre_asistente": "Kase"},
            {"estilo": "liquid", "tema": "light"},
            lambda ok, msg, parcial: on_done_calls.append((ok, msg, parcial)),
            cancelado=lambda: cancelado_flag["valor"],
        )
        self.assertEqual(enviados, ["/perfil"])
        # El diálogo se cierra forzosamente mientras /perfil sigue en vuelo
        cancelado_flag["valor"] = True
        _, cb_perfil, _ = pendientes.pop(0)
        cb_perfil({"nombre_asistente": "Kase"})
        self.assertEqual(enviados, ["/perfil"], "No debe enviar /apariencia tras cierre del diálogo")
        self.assertEqual(on_done_calls, [], "No debe invocar on_done tras cierre del diálogo")


if __name__ == "__main__":
    unittest.main()
