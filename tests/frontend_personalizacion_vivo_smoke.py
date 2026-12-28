"""Smoke Qt headless de personalización en vivo desde bandeja contra TakiUI real.

Comprueba:
1. Carga desde GET /perfil y GET /apariencia (sin leer archivos locales obsoletos).
2. Cancelación sin enviar POST ni mutar el motor.
3. Fallo en POST /perfil (conserva campos y muestra error recuperable) y reintento.
4. Fallo parcial (POST /perfil OK, POST /apariencia falla) con aviso honesto y reintento.
5. Guardado completo en vivo: actualiza cfg/wake word/oido/cerebro y difunde apariencia por SSE.
Sin micrófono ni proveedores externos.
"""
from __future__ import annotations

import json
from pathlib import Path
import queue
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6 import QtCore, QtGui, QtNetwork, QtWidgets
from taki.apariencia import Apariencia
from taki.controladores.apariencia import aplicar_apariencia
from taki.controladores.perfil import aplicar_perfil
from taki.escritorio import ControlEscritorio
from taki.personalizacion import PerfilPersonal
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


class _MiniTray:
    def __init__(self):
        self.mensajes: list[tuple[str, str]] = []

    def isVisible(self):
        return True

    def showMessage(self, title, msg, *_args):
        self.mensajes.append((title, msg))


class _LiveControllerHarness:
    """Ejecuta los métodos reales de ControlEscritorio con QNetworkAccessManager real."""

    request = ControlEscritorio.request
    json_request = ControlEscritorio.json_request
    _notificar_personalizacion = ControlEscritorio._notificar_personalizacion
    guardar_personalizacion_en_vivo = ControlEscritorio.guardar_personalizacion_en_vivo
    personalize = ControlEscritorio.personalize

    def __init__(self, qt, origin_url: str, app, token: str):
        self.token = token
        self.qt = qt
        self.N = QtNetwork
        self.origin = urlsplit(origin_url)
        self.demo = False
        self.closed = False
        self.desktop = QtWidgets.QWidget()
        self.tray = _MiniTray()
        self.network = QtNetwork.QNetworkAccessManager(app)
        self._personalize_wizard = None
        self._personalize_loading = False


def _pump_until(app, predicate, timeout_s: float = 4.0) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        app.processEvents()
        if predicate():
            return True
        time.sleep(0.02)
    return bool(predicate())


def _start_sse(url: str, clave: str):
    eventos: queue.Queue[dict] = queue.Queue()
    stop = threading.Event()
    ready = threading.Event()
    resp_holder = [None]

    def run():
        req = Request(url, headers={"Origin": url.rsplit("/events", 1)[0], "X-Taki-Isla-Token": clave})
        try:
            with urlopen(req, timeout=5) as resp:
                resp_holder[0] = resp
                ready.set()
                while not stop.is_set():
                    line = resp.readline()
                    if not line:
                        break
                    if line.startswith(b"data: "):
                        try:
                            eventos.put(json.loads(line[6:].decode("utf-8")))
                        except ValueError:
                            pass
        except OSError:
            ready.set()

    t = threading.Thread(target=run, daemon=True)
    t.start()
    assert ready.wait(3.0), "SSE no conectó"

    def close():
        stop.set()
        if resp_holder[0] is not None:
            try:
                resp_holder[0].close()
            except Exception:
                pass
        t.join(timeout=1.0)

    return eventos, close


def main() -> int:
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    qt = (QtCore, QtGui, QtWidgets)
    failures: list[str] = []

    def check(cond: bool, msg: str):
        if not cond:
            failures.append(msg)

    with tempfile.TemporaryDirectory() as tmp, \
            patch("taki.ui.guardar_puerto_activo"), \
            patch("taki.ui.limpiar_puerto_activo"):
        engine_dir = Path(tmp) / "engine"
        stale_dir = Path(tmp) / "stale_parent"
        engine_dir.mkdir()
        stale_dir.mkdir()

        # Archivo local distinto en stale_dir para comprobar que bandeja NO lee disco local
        PerfilPersonal(stale_dir / "personalizacion.json").actualizar({"nombre_usuario": "ArchivoObsoleto", "nombre_asistente": "Viejo"})

        perfil = PerfilPersonal(engine_dir / "personalizacion.json")
        perfil.actualizar({"nombre_usuario": "InicialHTTP", "nombre_asistente": "Taki", "tono": "natural"})
        apariencia = Apariencia(engine_dir / "apariencia.json")
        apariencia.actualizar({"estilo": "astryx", "tema": "dark"})

        cfg = SimpleNamespace(
            user_name="InicialHTTP", nombre_asistente="Taki", wake_word="taki",
            trato_usuario="neutro", tono="natural", respuestas_acciones="completo",
            gustos_musicales="", intereses="", saludo_inicio="", saludar_inicio=True,
        )
        oido = _FakeOido()
        cerebro = _FakeCerebro()
        lock = threading.RLock()
        fault = {"perfil": False, "apariencia": False}
        perfil_gate = {"event": None, "entered": None}
        post_counts = {"perfil": 0, "apariencia": 0}
        ui_ref = [None]

        def on_perfil(datos):
            post_counts["perfil"] += 1
            if perfil_gate["entered"] is not None:
                perfil_gate["entered"].set()
            if perfil_gate["event"] is not None:
                perfil_gate["event"].wait(3.0)
            if fault["perfil"]:
                raise RuntimeError("Fallo simulado en /perfil")
            return aplicar_perfil(datos, perfil, cfg, cerebro, lock=lock, get_oido=lambda: oido)

        def on_apariencia(datos):
            post_counts["apariencia"] += 1
            if fault["apariencia"]:
                raise RuntimeError("Fallo simulado en /apariencia")
            return aplicar_apariencia(datos, apariencia, get_ui=lambda: ui_ref[0])

        ui = TakiUI(
            meta="Smoke personalización en vivo",
            on_texto=lambda _: None,
            on_callar=lambda: None,
            puerto=0,
            get_perfil=perfil.serializar,
            on_perfil=on_perfil,
            get_apariencia=apariencia.serializar,
            on_apariencia=on_apariencia,
        )
        ui_ref[0] = ui
        ui.iniciar(False)
        sse_q, close_sse = _start_sse(ui.url + "/events", ui.clave)
        try:
            with patch("taki.rutas.DATOS_DIR", stale_dir):
                ctrl = _LiveControllerHarness(qt, ui.url, app, ui.clave)

                # --- Escenario 1: Abrir desde bandeja carga desde HTTP y Cancelar no envía POST ---
                ctrl.personalize()
                check(_pump_until(app, lambda: ctrl._personalize_wizard is not None), "No abrió el wizard desde HTTP")
                wiz = ctrl._personalize_wizard
                user_edit = wiz.findChild(QtWidgets.QLineEdit, "profile-user")
                check(user_edit.text() == "InicialHTTP", f"Cargó dato incorrecto: {user_edit.text()!r}")
                user_edit.setText("Cancelado")
                wiz.button(QtWidgets.QWizard.WizardButton.CancelButton).click()
                check(_pump_until(app, lambda: ctrl._personalize_wizard is None), "Cancelar no cerró el wizard")
                check(post_counts["perfil"] == 0 and post_counts["apariencia"] == 0, "Cancelar envió POST inesperados")
                check(cfg.user_name == "InicialHTTP", "Cancelar modificó el motor")

                # --- Escenario 2: Fallo total en POST /perfil conserva campos y permite reintentar ---
                fault["perfil"] = True
                ctrl.personalize()
                check(_pump_until(app, lambda: ctrl._personalize_wizard is not None), "No reabrió el wizard")
                wiz = ctrl._personalize_wizard
                wiz.findChild(QtWidgets.QLineEdit, "profile-user").setText("Alex")
                wiz.findChild(QtWidgets.QLineEdit, "profile-assistant").setText("Kase")
                wiz.next()
                # Elegir tema Kagami (liquid) y Modo claro (light)
                for btn in wiz.currentPage().findChildren(QtWidgets.QPushButton, "pill"):
                    if btn.text() in ("Kagami", "Modo claro"):
                        btn.setChecked(True)
                wiz.next()
                wiz.button(QtWidgets.QWizard.WizardButton.FinishButton).click()

                err_lbl = wiz.findChild(QtWidgets.QLabel, "wiz-error")
                check(
                    _pump_until(app, lambda: err_lbl.isVisible() and "no se pudo guardar tu perfil" in err_lbl.text().lower()),
                    f"No mostró error recuperable de /perfil: {err_lbl.text()!r}",
                )
                check(ctrl._personalize_wizard is wiz, "El wizard se cerró tras fallo de /perfil")
                check(wiz.findChild(QtWidgets.QLineEdit, "profile-user").text() == "Alex", "Se perdió el campo usuario tras error")
                check(wiz.findChild(QtWidgets.QLineEdit, "profile-assistant").text() == "Kase", "Se perdió el wake word tras error")

                # --- Escenario 2b: Validación local rechaza wake word con números sin enviar POST ---
                before_posts = post_counts["perfil"]
                wiz.findChild(QtWidgets.QLineEdit, "profile-assistant").setText("Kase 123")
                wiz.button(QtWidgets.QWizard.WizardButton.FinishButton).click()
                app.processEvents()
                check(post_counts["perfil"] == before_posts, "Validación local envió POST con wake word inválido")
                check("solo letras" in err_lbl.text().lower(), f"Error de validación inesperado: {err_lbl.text()!r}")
                wiz.findChild(QtWidgets.QLineEdit, "profile-assistant").setText("Kase")

                # --- Escenario 3: Fallo parcial (/perfil OK, /apariencia falla) reporta honestamente y conserva wizard ---
                fault["perfil"] = False
                fault["apariencia"] = True
                wiz.button(QtWidgets.QWizard.WizardButton.FinishButton).click()
                check(
                    _pump_until(app, lambda: err_lbl.isVisible() and "perfil se guardó" in err_lbl.text().lower()),
                    f"No informó el fallo parcial honestamente: {err_lbl.text()!r}",
                )
                check(ctrl._personalize_wizard is wiz, "El wizard se cerró tras fallo parcial de apariencia")
                check(err_lbl.property("state") == "warn", "El aviso de fallo parcial no usó estado warn")
                check(cfg.wake_word == "kase", "El perfil ya guardado no se aplicó al motor en vivo")

                # --- Escenario 4: Reintento completo aplica apariencia en vivo, difunde SSE y cierra wizard ---
                fault["apariencia"] = False
                wiz.button(QtWidgets.QWizard.WizardButton.FinishButton).click()
                check(_pump_until(app, lambda: ctrl._personalize_wizard is None), "El reintento exitoso no cerró el wizard")
                check(cfg.user_name == "Alex" and cfg.nombre_asistente == "Kase" and cfg.wake_word == "kase", "Motor no reflejó el perfil en vivo")
                check(len(oido.llamadas) >= 1 and oido.llamadas[-1]["nombre_asistente"] == "Kase", "Oído no recibió el nuevo wake word")
                check(cerebro.recargas >= 1, "Cerebro no recargó herramientas tras actualizar perfil")
                check(apariencia.serializar()["estilo"] == "liquid" and apariencia.serializar()["tema"] == "light", "Apariencia no se guardó en el motor")
                check(any("aplicada en vivo" in m[1].lower() for m in ctrl.tray.mensajes), "No se mostró confirmación en vivo")

                # Confirmar difusión SSE hacia Escritorio e Isla sin recargar páginas
                sse_ok = False
                deadline = time.monotonic() + 2.0
                while time.monotonic() < deadline:
                    try:
                        ev = sse_q.get(timeout=0.1)
                        if isinstance(ev.get("apariencia"), dict) and ev["apariencia"].get("estilo") == "liquid":
                            sse_ok = True
                            break
                    except queue.Empty:
                        pass
                check(sse_ok, "No se difundió la apariencia por SSE /events")
                # Confirmar que stale_dir no fue modificado nunca por el padre Qt
                check(
                    PerfilPersonal(stale_dir / "personalizacion.json").serializar()["nombre_usuario"] == "ArchivoObsoleto",
                    "El proceso padre escribió indebidamente en DATOS_DIR local",
                )

                # --- Escenario 5: Respuesta demorada en /perfil bloquea cierre engañoso del usuario ---
                entered_a = threading.Event()
                release_a = threading.Event()
                perfil_gate["entered"] = entered_a
                perfil_gate["event"] = release_a
                ctrl.personalize()
                check(_pump_until(app, lambda: ctrl._personalize_wizard is not None), "No abrió wizard para escenario 5")
                wiz5 = ctrl._personalize_wizard
                wiz5.findChild(QtWidgets.QLineEdit, "profile-user").setText("Lento")
                wiz5.next()
                wiz5.next()
                wiz5.button(QtWidgets.QWizard.WizardButton.FinishButton).click()
                check(_pump_until(app, entered_a.is_set), "POST /perfil demorado no arrancó")
                cancel_btn = wiz5.button(QtWidgets.QWizard.WizardButton.CancelButton)
                check(not cancel_btn.isEnabled(), "CancelButton debe estar deshabilitado mientras guarda")
                wiz5.reject()
                wiz5.close()
                app.processEvents()
                err5 = wiz5.findChild(QtWidgets.QLabel, "wiz-error")
                check(ctrl._personalize_wizard is wiz5, "reject()/close() no debe cerrar el diálogo mientras guarda")
                check("no se deshacen" in err5.text().lower(), f"Mensaje al intentar cerrar guardando inesperado: {err5.text()!r}")
                release_a.set()
                check(_pump_until(app, lambda: ctrl._personalize_wizard is None), "El guardado demorado no cerró al terminar")
                check(cfg.user_name == "Lento", "El guardado demorado no actualizó el motor")

                # --- Escenario 6: Cierre forzado (shutdown) durante /perfil demorado NO dispara /apariencia ---
                entered_b = threading.Event()
                release_b = threading.Event()
                perfil_gate["entered"] = entered_b
                perfil_gate["event"] = release_b
                ctrl.personalize()
                check(_pump_until(app, lambda: ctrl._personalize_wizard is not None), "No abrió wizard para escenario 6")
                wiz6 = ctrl._personalize_wizard
                wiz6.findChild(QtWidgets.QLineEdit, "profile-user").setText("Shutdown")
                wiz6.next()
                wiz6.next()
                ap_before = post_counts["apariencia"]
                wiz6.button(QtWidgets.QWizard.WizardButton.FinishButton).click()
                check(_pump_until(app, entered_b.is_set), "POST /perfil de escenario 6 no arrancó")
                wiz6.forzar_cierre()
                check(_pump_until(app, lambda: ctrl._personalize_wizard is None), "forzar_cierre() no cerró el diálogo")
                release_b.set()
                # Dar margen para procesar la respuesta tardía de /perfil y confirmar que no envía /apariencia
                _pump_until(app, lambda: False, timeout_s=0.35)
                check(
                    post_counts["apariencia"] == ap_before,
                    f"Se envió POST /apariencia tras cierre forzado ({ap_before} -> {post_counts['apariencia']})",
                )
                perfil_gate["entered"] = None
                perfil_gate["event"] = None
        finally:
            close_sse()
            ui.cerrar()

    print(json.dumps({"fallos": failures}, ensure_ascii=False))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
