"""Servidor de la interfaz visual de Taki (Isla y Escritorio 3D) + flujo de pantalla en vivo."""
from __future__ import annotations

import json
import mimetypes
import platform
import queue
import secrets
import shutil
import socket
import subprocess
import threading
import time
import webbrowser
from dataclasses import dataclass
from http import HTTPStatus
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Optional
from urllib.parse import parse_qs, urlsplit

from . import acceso
from .atajo import guardar_puerto_activo, limpiar_puerto_activo
from .apariencia import Apariencia, DEFAULT as APARIENCIA_DEFAULT
from .clima_visual import validar_ciudad
from .config import BASE_DIR

ASSETS_DIR = BASE_DIR / "assets"
HTML_FILE = ASSETS_DIR / "taki3d.html"
# Un enlace de entrada sirve una sola vez y solo durante este tiempo.
VIGENCIA_ENTRADA_S = 600
PAGINA_SIN_ACCESO = """<!DOCTYPE html><html lang="es"><meta charset="utf-8"><title>Taki</title>
<body style="font:16px system-ui;max-width:34rem;margin:15vh auto;padding:0 1.5rem;line-height:1.5">
<h1 style="font-size:1.4rem">Abre Taki desde su ventana</h1>
<p>Por seguridad, esta dirección solo funciona si Taki te dio el enlace. Ábrelo desde su icono o,
si lo iniciaste en una consola, usa el enlace de entrada que aparece allí.</p></body></html>"""


@dataclass(frozen=True)
class _RutaPost:
    """Declaración única de ruta POST: agrupa modo de cuerpo y controlador."""

    modo: str  # "json" | "empty" | "image"
    controlador: Callable[[Any, dict, bytes], Optional[dict]]


def _puerto_libre(preferido: int = 8765) -> int:
    for port in (preferido, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return s.getsockname()[1]
            except OSError:
                continue
    return 8765


class TakiUI:
    def __init__(
        self,
        meta: str,
        on_texto: Callable[[str], None],
        on_callar: Callable[[], None],
        on_cambiar_voz: Optional[Callable[[str, str, str, bool], dict]] = None,
        get_voz_info: Optional[Callable[[], dict]] = None,
        on_hotkey: Optional[Callable[[], None]] = None,
        get_ajustes: Optional[Callable[[], dict]] = None,
        on_actualizar_ajustes: Optional[Callable[[dict], dict]] = None,
        get_panel_datos: Optional[Callable[[], dict]] = None,
        on_panel_datos: Optional[Callable[[dict], dict]] = None,
        get_historial: Optional[Callable[[], list[dict]]] = None,
        on_nueva_charla: Optional[Callable[[], None]] = None,
        on_exportar_datos: Optional[Callable[[], dict]] = None,
        on_importar_datos: Optional[Callable[[dict], dict]] = None,
        puerto: int = 8765,
        puerto_exacto: bool = False,
        get_permisos: Optional[Callable[[], dict]] = None,
        on_permiso: Optional[Callable[[dict], dict]] = None,
        on_modo_permisos: Optional[Callable[[dict], dict]] = None,
        on_cancelar: Optional[Callable[[], None]] = None,
        get_dj: Optional[Callable[[], dict]] = None,
        on_dj: Optional[Callable[[dict], dict]] = None,
        on_dj_comentar: Optional[Callable[[], dict]] = None,
        get_apariencia: Optional[Callable[[], dict]] = None,
        on_apariencia: Optional[Callable[[dict], dict]] = None,
        get_musica: Optional[Callable[[], dict]] = None,
        get_espectro: Optional[Callable[[], dict]] = None,
        get_musica_portada: Optional[Callable[[], tuple[bytes, str, str] | None]] = None,
        on_musica_control: Optional[Callable[[str], dict]] = None,
        get_clima: Optional[Callable[[], dict]] = None,
        on_clima: Optional[Callable[[dict], dict]] = None,
        get_sistema: Optional[Callable[[], dict]] = None,
        get_escritorio=None, on_escritorio=None,
        get_perfil=None, on_perfil=None,
        get_ia=None, on_ia=None,
        get_conexiones=None, on_conexiones=None, on_probar_conexiones=None,
        get_microfonos=None, on_probar_microfono=None,
        on_extension=None,
        get_voz_config=None, on_voz_config=None, on_voz_voces=None, on_voz_probar=None,
        on_salir=None,
        get_notch=None, on_notch=None, get_letras=None, on_letras=None,
    ):
        self.meta = meta
        self.on_texto = on_texto
        self.on_callar = on_callar
        self.on_cambiar_voz = on_cambiar_voz
        self.get_voz_info = get_voz_info
        self.on_hotkey = on_hotkey
        self.get_ajustes = get_ajustes
        self.on_actualizar_ajustes = on_actualizar_ajustes
        self.get_panel_datos = get_panel_datos
        self.on_panel_datos = on_panel_datos
        self.get_historial = get_historial
        self.on_nueva_charla = on_nueva_charla
        self.on_exportar_datos = on_exportar_datos
        self.on_importar_datos = on_importar_datos
        self.get_permisos = get_permisos
        self.on_permiso = on_permiso
        self.on_modo_permisos = on_modo_permisos
        self.on_cancelar = on_cancelar
        self.get_dj, self.on_dj, self.on_dj_comentar = get_dj, on_dj, on_dj_comentar
        self.get_apariencia, self.on_apariencia = get_apariencia, on_apariencia
        self.get_musica, self.get_espectro, self.get_clima, self.on_clima = get_musica, get_espectro, get_clima, on_clima
        self.get_sistema = get_sistema
        self.get_musica_portada, self.on_musica_control = get_musica_portada, on_musica_control
        self.get_escritorio,self.on_escritorio=get_escritorio,on_escritorio
        self.get_perfil,self.on_perfil=get_perfil,on_perfil
        self.get_ia,self.on_ia=get_ia,on_ia
        self.get_conexiones,self.on_conexiones,self.on_probar_conexiones=get_conexiones,on_conexiones,on_probar_conexiones
        self.get_microfonos,self.on_probar_microfono=get_microfonos,on_probar_microfono
        self.on_extension=on_extension
        self.get_voz_config,self.on_voz_config=get_voz_config,on_voz_config
        self.on_voz_voces,self.on_voz_probar=on_voz_voces,on_voz_probar
        self.on_salir=on_salir
        self.get_notch,self.on_notch=get_notch,on_notch
        self.get_letras,self.on_letras=get_letras,on_letras
        self._trabajos = threading.BoundedSemaphore(4)
        self.puerto = puerto if puerto_exacto else _puerto_libre(puerto)
        self.url = f"http://127.0.0.1:{self.puerto}"
        self._clave_dueno = acceso.recoger_clave_del_dueno()
        self.clave = self._clave_dueno or secrets.token_urlsafe(32)
        # El navegador recibe otra clave: solo sirve en su cookie, nunca como cabecera.
        self._sesion_navegador = secrets.token_urlsafe(32)
        self._cookie = f"taki_acceso_{self.puerto}"
        self._entradas: dict[str, float] = {}
        self._lock = threading.Lock()
        self._clientes: list[queue.Queue[str]] = []
        self._estado: dict = {
            "estado": "esperando",
            "meta": meta,
            "usuario": "",
            "jarvis": "Taki en línea. ¿En qué te ayudo?",
        }
        self._frame_bytes: Optional[bytes] = None
        self._frame_ts: float = 0.0
        self._cam_bytes: Optional[bytes] = None
        self._cam_ts: float = 0.0
        self._server: Optional[ThreadingHTTPServer] = None
        self._thread: Optional[threading.Thread] = None

    @property
    def tiene_ventana(self) -> bool:
        """Indica si lo inició la isla o el escritorio, que ya conocen la clave."""
        return bool(self._clave_dueno)

    def enlace_entrada(self) -> str:
        """Crea un enlace de un solo uso para abrir la interfaz en un navegador."""
        codigo = secrets.token_urlsafe(24)
        ahora = time.monotonic()
        with self._lock:
            self._entradas = {c: v for c, v in self._entradas.items() if v > ahora}
            self._entradas[codigo] = ahora + VIGENCIA_ENTRADA_S
        return f"{self.url}/entrar?codigo={codigo}"

    def _consumir_entrada(self, codigo: str) -> bool:
        with self._lock:
            return self._entradas.pop(codigo, 0.0) > time.monotonic()

    def ultimo_frame(self, max_antiguedad: float = 10.0) -> Optional[tuple[bytes, str]]:
        """Devuelve el último frame en vivo de la pantalla compartida si está fresco."""
        with self._lock:
            if self._frame_bytes and (time.monotonic() - self._frame_ts) <= max_antiguedad:
                return self._frame_bytes, "image/jpeg"
            return None

    def ultimo_frame_camara(self, max_antiguedad: float = 10.0) -> Optional[tuple[bytes, str]]:
        """Devuelve el último frame en vivo de la webcam si está fresco."""
        with self._lock:
            if self._cam_bytes and (time.monotonic() - self._cam_ts) <= max_antiguedad:
                return self._cam_bytes, "image/jpeg"
            return None

    def pantalla_activa(self) -> bool:
        return self.ultimo_frame() is not None

    def camara_activa(self) -> bool:
        return self.ultimo_frame_camara() is not None

    def publicar(
        self,
        estado: str,
        usuario: str | None = None,
        jarvis: str | None = None,
        etiqueta: str | None = None,
        meta: str | None = None,
        envelope: list[float] | None = None,
        fps: int | None = None,
        permiso: dict | None = None,
        accion: str | None = None,
        apariencia: dict | None = None,
    ) -> None:
        with self._lock:
            self._estado["estado"] = estado
            if estado != "permiso":
                self._estado.pop("permiso", None)
            if permiso is not None:
                self._estado["permiso"] = permiso
            if accion is not None:
                self._estado["accion"] = accion
            elif estado != "ejecutando":
                self._estado.pop("accion", None)
            if meta is not None:
                self._estado["meta"] = meta
            if usuario is not None:
                self._estado["usuario"] = usuario
            if jarvis is not None:
                self._estado["jarvis"] = jarvis
            if apariencia is not None:
                self._estado["apariencia"] = dict(apariencia)
            payload = dict(self._estado)
            if etiqueta:
                payload["etiqueta"] = etiqueta
            if envelope is not None:
                payload["envelope"] = envelope
                payload["fps"] = fps or 25
            data = json.dumps(payload, ensure_ascii=False)
            vivos = []
            for q in self._clientes:
                try:
                    q.put_nowait(data)
                    vivos.append(q)
                except Exception:
                    pass
            self._clientes = vivos

    def _construir_rutas_get_json(self) -> dict[str, Callable[[], dict]]:
        """Tabla declarativa única de rutas GET que devuelven JSON sin cabeceras especiales."""
        ui = self
        return {
            "/escritorio": lambda: ui.get_escritorio() if ui.get_escritorio else {},
            "/perfil": lambda: ui.get_perfil() if ui.get_perfil else {},
            "/ia": lambda: ui.get_ia() if ui.get_ia else {},
            "/conexiones": lambda: ui.get_conexiones() if ui.get_conexiones else {},
            "/microfonos": lambda: ui.get_microfonos() if ui.get_microfonos else {"dispositivos": []},
            "/voz/configuracion": lambda: ui.get_voz_config() if ui.get_voz_config else {},
            "/apariencia": lambda: ui.get_apariencia() if ui.get_apariencia else dict(APARIENCIA_DEFAULT),
            "/notch": lambda: ui.get_notch() if ui.get_notch else {"opciones": {}, "avisos": [], "temporizadores": [], "capacidades": {}},
            "/musica/letras": lambda: ui.get_letras() if ui.get_letras else {"estado": "desactivado", "lineas": [], "opciones": {"activo": False, "desfase_ms": 0}},
            "/musica": lambda: ui.get_musica() if ui.get_musica else {"pista": None},
            "/musica/espectro": lambda: ui.get_espectro() if ui.get_espectro else {"activo": False, "bandas": [], "beat": 0.0},
            "/clima": lambda: ui.get_clima() if ui.get_clima else {"datos": None, "cargando": False, "error": ""},
            "/sistema": lambda: ui.get_sistema() if ui.get_sistema else {},
            "/dj": lambda: ui.get_dj() if ui.get_dj else {"opciones": {"activo": False}, "estado": "No disponible"},
            "/permisos": lambda: ui.get_permisos() if ui.get_permisos else {"modo": "supervisado", "pendientes": [], "historial": []},
            "/voz": lambda: ui.get_voz_info() if ui.get_voz_info else {},
            "/ajustes": lambda: ui.get_ajustes() if ui.get_ajustes else {"valores": {}, "grupos": []},
            "/panel_datos": lambda: ui.get_panel_datos() if ui.get_panel_datos else {"recordatorios": [], "notas": [], "recuerdos": []},
            "/historial": lambda: {"mensajes": ui.get_historial() if ui.get_historial else []},
        }

    def _construir_rutas_post(self) -> dict[str, _RutaPost]:
        """Tabla declarativa única de rutas POST: modo de cuerpo + validación + controlador.

        Unifica en un solo registro las rutas permitidas y su lógica para evitar
        desincronizaciones entre la lista blanca y el despacho HTTP.
        """
        ui = self

        def _guardar_frame(cam: bool, limpiar: bool):
            def _handle(_req, _data: dict, raw: bytes) -> dict:
                if not limpiar and not raw:
                    raise ValueError("Imagen vacía")
                with ui._lock:
                    setattr(ui, "_cam_bytes" if cam else "_frame_bytes", None if limpiar else raw)
                    setattr(ui, "_cam_ts" if cam else "_frame_ts", 0.0 if limpiar else time.monotonic())
                return {"ok": True}
            return _handle

        def _post_enviar(req, data: dict, _raw: bytes) -> Optional[dict]:
            texto = data.get("texto")
            if not isinstance(texto, str) or not texto.strip() or len(texto) > 20000:
                raise ValueError("Escribe un mensaje válido")
            if not ui._trabajos.acquire(blocking=False):
                req._json({"ok": False, "error": "Hay varias solicitudes pendientes. Espera a que terminen."}, HTTPStatus.TOO_MANY_REQUESTS)
                return None

            def procesar():
                try:
                    ui.on_texto(texto.strip())
                except Exception:
                    ui.publicar("error", jarvis="No pude completar esa solicitud. Puedes intentarlo de nuevo.")
                finally:
                    ui._trabajos.release()

            threading.Thread(target=procesar, daemon=True).start()
            return {"ok": True}

        def _post_escritorio(_req, data: dict, _raw: bytes) -> dict:
            from .escritorio_config import PreferenciasEscritorio
            PreferenciasEscritorio.validar(data)
            return ui.on_escritorio(data) if ui.on_escritorio else {"ok": False}

        def _post_perfil(_req, data: dict, _raw: bytes) -> dict:
            from .personalizacion import PerfilPersonal
            PerfilPersonal.validar(data)
            return ui.on_perfil(data) if ui.on_perfil else {"ok": False}

        def _post_conexiones(_req, data: dict, _raw: bytes) -> dict:
            from .conexiones import ServicioConexiones
            ServicioConexiones.validar(data)
            return ui.on_conexiones(data) if ui.on_conexiones else {"ok": False, "error": "No disponible"}

        def _post_probar_conexiones(_req, data: dict, _raw: bytes) -> dict:
            canal = data.get("canal", "")
            if canal not in ("discord", "telegram"):
                raise ValueError("Elige discord o telegram.")
            return ui.on_probar_conexiones(canal) if ui.on_probar_conexiones else {"ok": False, "mensaje": "No disponible"}

        def _post_extension(_req, data: dict, _raw: bytes) -> dict:
            nav = data.get("navegador", "carpeta")
            if nav not in ("firefox", "chromium", "carpeta"):
                raise ValueError("Navegador no válido")
            return ui.on_extension(nav) if ui.on_extension else {"ok": False, "error": "No disponible"}

        def _post_letras(_req, data: dict, _raw: bytes) -> dict:
            from .letras import ServicioLetras
            ServicioLetras.validar(data)
            return ui.on_letras(data) if ui.on_letras else {"ok": False}

        def _post_musica_control(_req, data: dict, _raw: bytes) -> dict:
            accion = data.get("accion", "")
            if accion not in ("previous", "play-pause", "next"):
                raise ValueError("Acción multimedia no válida")
            return ui.on_musica_control(accion) if ui.on_musica_control else {"ok": False}

        def _post_voz_servicio(attr: str):
            def _handle(_req, data: dict, _raw: bytes) -> dict:
                callback = getattr(ui, attr, None)
                try:
                    return callback(data) if callback else {"ok": False}
                except (ValueError, RuntimeError) as exc:
                    from .voz_config import ErrorConfiguracionVoz
                    from .elevenlabs import ErrorElevenLabs
                    if isinstance(exc, (ValueError, ErrorConfiguracionVoz, ErrorElevenLabs)):
                        raise ValueError(str(exc)) from None
                    raise
            return _handle

        def _post_salir(req, _data: dict, _raw: bytes) -> Optional[dict]:
            # Solo la ventana que inició este motor puede cerrarlo.
            if not acceso.coincide(req.headers.get(acceso.CABECERA), ui._clave_dueno):
                req.send_error(HTTPStatus.FORBIDDEN)
                return None
            if ui.on_salir:
                ui.on_salir()
            return {"ok": True}

        def _post_voz(_req, data: dict, _raw: bytes) -> dict:
            if any(k in data and not isinstance(data[k], str) for k in ("voice", "rate", "pitch")):
                raise ValueError("Configuración de voz no válida")
            return ui.on_cambiar_voz(
                str(data.get("voice", "")).strip(),
                str(data.get("rate", "+5%")).strip(),
                str(data.get("pitch", "-3Hz")).strip(),
                bool(data.get("probar", True)),
            ) if ui.on_cambiar_voz else {}

        def _post_ajustes(_req, data: dict, _raw: bytes) -> dict:
            if any(type(v) is not bool for v in data.values()):
                raise ValueError("Los ajustes deben ser booleanos")
            return ui.on_actualizar_ajustes(data) if ui.on_actualizar_ajustes else {}

        def _post_apariencia(_req, data: dict, _raw: bytes) -> dict:
            Apariencia.validar(data)
            return ui.on_apariencia(data) if ui.on_apariencia else {"ok": False}

        def _post_clima(_req, data: dict, _raw: bytes) -> dict:
            ciudad = validar_ciudad(data)
            return ui.on_clima({"ciudad": ciudad}) if ui.on_clima else {"ok": False, "datos": None, "cargando": False, "error": "Clima no disponible"}

        def _post_dj_comentar(_req, data: dict, _raw: bytes) -> dict:
            if data:
                raise ValueError("La prueba DJ no recibe argumentos")
            return ui.on_dj_comentar() if ui.on_dj_comentar else {"ok": False}

        def _post_permisos(_req, data: dict, _raw: bytes) -> dict:
            if type(data.get("permitir")) is not bool or not isinstance(data.get("id"), str):
                raise ValueError("Decisión de permiso no válida")
            return ui.on_permiso(data) if ui.on_permiso else {"ok": False}

        def _post_callar(_req, _data: dict, _raw: bytes) -> dict:
            ui.on_callar()
            return {"ok": True}

        def _post_cancelar(_req, _data: dict, _raw: bytes) -> dict:
            if ui.on_cancelar:
                ui.on_cancelar()
            return {"ok": True}

        def _post_hotkey(_req, _data: dict, _raw: bytes) -> dict:
            if ui.on_hotkey:
                threading.Thread(target=ui.on_hotkey, daemon=True).start()
            return {"ok": True}

        def _post_nueva_charla(_req, _data: dict, _raw: bytes) -> dict:
            if ui.on_nueva_charla:
                ui.on_nueva_charla()
            ui.publicar("esperando", usuario="", jarvis="Conversación reiniciada. ¿En qué te ayudo?")
            return {"ok": True}

        return {
            # Imagen (capturas de pantalla y cámara)
            "/frame": _RutaPost("image", _guardar_frame(cam=False, limpiar=False)),
            "/cam_frame": _RutaPost("image", _guardar_frame(cam=True, limpiar=False)),
            # Acciones sin cuerpo JSON
            "/frame_clear": _RutaPost("empty", _guardar_frame(cam=False, limpiar=True)),
            "/cam_frame_clear": _RutaPost("empty", _guardar_frame(cam=True, limpiar=True)),
            "/salir": _RutaPost("empty", _post_salir),
            "/callar": _RutaPost("empty", _post_callar),
            "/cancelar": _RutaPost("empty", _post_cancelar),
            "/hotkey": _RutaPost("empty", _post_hotkey),
            "/entrada": _RutaPost("empty", lambda _r, _d, _b: {"ok": True, "enlace": ui.enlace_entrada()}),
            "/nueva_charla": _RutaPost("empty", _post_nueva_charla),
            # Endpoints JSON de conversación, configuración y control
            "/enviar": _RutaPost("json", _post_enviar),
            "/escritorio": _RutaPost("json", _post_escritorio),
            "/perfil": _RutaPost("json", _post_perfil),
            "/ia": _RutaPost("json", lambda _r, data, _b: ui.on_ia(data) if ui.on_ia else {"ok": False, "error": "No disponible"}),
            "/conexiones": _RutaPost("json", _post_conexiones),
            "/conexiones/probar": _RutaPost("json", _post_probar_conexiones),
            "/extension/abrir": _RutaPost("json", _post_extension),
            "/notch": _RutaPost("json", lambda _r, data, _b: ui.on_notch(data) if ui.on_notch else {"ok": False, "error": "Herramientas no disponibles"}),
            "/musica/letras": _RutaPost("json", _post_letras),
            "/musica/control": _RutaPost("json", _post_musica_control),
            "/microfono/probar": _RutaPost("json", lambda _r, data, _b: ui.on_probar_microfono(data) if ui.on_probar_microfono else {"ok": False, "error": "No disponible"}),
            "/voz/configuracion": _RutaPost("json", _post_voz_servicio("on_voz_config")),
            "/voz/voces": _RutaPost("json", _post_voz_servicio("on_voz_voces")),
            "/voz/probar": _RutaPost("json", _post_voz_servicio("on_voz_probar")),
            "/voz": _RutaPost("json", _post_voz),
            "/ajustes": _RutaPost("json", _post_ajustes),
            "/panel_datos": _RutaPost("json", lambda _r, data, _b: ui.on_panel_datos(data) if ui.on_panel_datos else {}),
            "/importar_datos": _RutaPost("json", lambda _r, data, _b: ui.on_importar_datos(data) if ui.on_importar_datos else {"ok": False}),
            "/dj": _RutaPost("json", lambda _r, data, _b: ui.on_dj(data) if ui.on_dj else {"ok": False}),
            "/dj/comentar": _RutaPost("json", _post_dj_comentar),
            "/apariencia": _RutaPost("json", _post_apariencia),
            "/clima": _RutaPost("json", _post_clima),
            "/permisos": _RutaPost("json", _post_permisos),
            "/modo_permisos": _RutaPost("json", lambda _r, data, _b: ui.on_modo_permisos(data) if ui.on_modo_permisos else {"ok": False}),
        }

    def rutas_registradas(self) -> dict[str, dict[str, str] | list[str]]:
        """Devuelve el catálogo introspectable de rutas HTTP registradas (útil para pruebas de contrato)."""
        return {
            "get_json": sorted(self._construir_rutas_get_json().keys()),
            "post": {ruta: spec.modo for ruta, spec in sorted(self._construir_rutas_post().items())},
        }

    def iniciar(self, abrir_ventana: bool = True) -> None:
        ui = self
        rutas_get_json = self._construir_rutas_get_json()
        rutas_post = self._construir_rutas_post()

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                return

            def end_headers(self):
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Cross-Origin-Resource-Policy", "same-origin")
                super().end_headers()

            def _origen_confiable(self) -> bool:
                hosts = self.headers.get_all("Host", [])
                permitidos = {f"127.0.0.1:{ui.puerto}", f"localhost:{ui.puerto}"}
                if len(hosts) != 1 or hosts[0] not in permitidos:
                    self.send_error(HTTPStatus.FORBIDDEN, "Host no autorizado")
                    return False
                origen = self.headers.get("Origin")
                if (origen is not None and origen != f"http://{hosts[0]}") or self.headers.get("Sec-Fetch-Site") == "cross-site":
                    self.send_error(HTTPStatus.FORBIDDEN, "Origen no autorizado")
                    return False
                return True

            def _identificado(self) -> bool:
                """Acepta la clave del motor o la cookie que entrega un enlace de entrada."""
                if acceso.coincide(self.headers.get(acceso.CABECERA), ui.clave):
                    return True
                try:
                    galleta = SimpleCookie(self.headers.get("Cookie", "")).get(ui._cookie)
                except CookieError:
                    galleta = None
                if galleta is not None and acceso.coincide(galleta.value, ui._sesion_navegador):
                    return True
                if self.command == "GET" and self.path.split("?", 1)[0] in ("/", "/isla", "/entrar"):
                    self._html(PAGINA_SIN_ACCESO.encode("utf-8"), HTTPStatus.UNAUTHORIZED)
                else:
                    self._json({"ok": False, "error": "Acceso no autorizado."}, HTTPStatus.UNAUTHORIZED)
                return False

            def _html(self, body: bytes, status=HTTPStatus.OK):
                self.send_response(status)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _publico(self) -> bool:
                """Atiende lo único que no exige identificarse. No contiene datos ni acciones."""
                partes = urlsplit(self.path)
                if partes.path == "/salud":
                    reto = (parse_qs(partes.query).get("reto") or [""])[0]
                    self._json({"taki": True, "prueba": acceso.probar(ui.clave, ui.puerto, reto)})
                    return True
                if partes.path == "/entrar":
                    if not ui._consumir_entrada((parse_qs(partes.query).get("codigo") or [""])[0]) and not self._identificado():
                        return True
                    self.send_response(HTTPStatus.SEE_OTHER)
                    self.send_header("Set-Cookie", f"{ui._cookie}={ui._sesion_navegador}; Path=/; HttpOnly; SameSite=Strict")
                    self.send_header("Location", "/")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Referrer-Policy", "no-referrer")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return True
                return False

            def _json(self, data: dict, status=HTTPStatus.OK):
                body = json.dumps(data, ensure_ascii=False).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                if not self._origen_confiable() or self._publico():
                    return
                # Los archivos de la interfaz son los mismos que publica el repositorio.
                if not self.path.startswith("/assets/") and not self._identificado():
                    return
                get_handler = rutas_get_json.get(self.path)
                if get_handler is not None:
                    self._json(get_handler())
                    return
                if self.path.split("?", 1)[0] == "/musica/portada":
                    art = ui.get_musica_portada() if ui.get_musica_portada else None
                    if not art:
                        self.send_response(HTTPStatus.NO_CONTENT)
                        self.end_headers()
                        return
                    img_bytes, mime, _ = art
                    self.send_response(HTTPStatus.OK)
                    self.send_header("Content-Type", mime)
                    self.send_header("Content-Length", str(len(img_bytes)))
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    self.wfile.write(img_bytes)
                    return
                if self.path == "/estado":
                    with ui._lock:
                        data = dict(ui._estado)
                    body = json.dumps(data, ensure_ascii=False).encode("utf-8")
                    self.send_response(HTTPStatus.OK)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                if self.path == "/isla" or self.path.startswith("/isla?"):
                    body = (ASSETS_DIR / "isla.html").read_bytes()
                    self.send_response(HTTPStatus.OK)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                if self.path == "/" or self.path.startswith("/?"):
                    body = HTML_FILE.read_bytes().replace(b"</body>", b'<script src="/assets/permisos-panel.js" defer></script></body>')
                    self.send_response(HTTPStatus.OK)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
                    self.send_header("Pragma", "no-cache")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return

                if self.path.startswith("/assets/"):
                    nombre = Path(self.path[len("/assets/"):].split("?")[0]).name
                    ruta = ASSETS_DIR / nombre
                    if ruta.exists() and ruta.is_file():
                        data = ruta.read_bytes()
                        if ruta.suffix == ".js":
                            ctype = "application/javascript; charset=utf-8"
                        elif ruta.suffix == ".woff2":
                            ctype = "font/woff2"
                        else:
                            ctype = mimetypes.guess_type(str(ruta))[0] or "application/octet-stream"
                        self.send_response(HTTPStatus.OK)
                        self.send_header("Content-Type", ctype)
                        self.send_header("Content-Length", str(len(data)))
                        self.end_headers()
                        self.wfile.write(data)
                        return
                    self.send_error(HTTPStatus.NOT_FOUND)
                    return

                if self.path == "/events":
                    self.send_response(HTTPStatus.OK)
                    self.send_header("Content-Type", "text/event-stream")
                    self.send_header("Cache-Control", "no-cache")
                    self.send_header("Connection", "keep-alive")
                    self.end_headers()
                    q: queue.Queue[str] = queue.Queue(maxsize=32)
                    with ui._lock:
                        inicial = json.dumps(ui._estado, ensure_ascii=False)
                        ui._clientes.append(q)
                    try:
                        self.wfile.write(f"data: {inicial}\n\n".encode("utf-8"))
                        self.wfile.flush()
                        while True:
                            try:
                                msg = q.get(timeout=15)
                                self.wfile.write(f"data: {msg}\n\n".encode("utf-8"))
                                self.wfile.flush()
                            except queue.Empty:
                                self.wfile.write(b": ping\n\n")
                                self.wfile.flush()
                    except Exception:
                        pass
                    finally:
                        with ui._lock:
                            if q in ui._clientes:
                                ui._clientes.remove(q)
                    return

                if self.path == "/exportar_datos":
                    respaldo = ui.on_exportar_datos() if ui.on_exportar_datos else {}
                    body = json.dumps(respaldo, ensure_ascii=False, indent=2).encode("utf-8")
                    fecha = time.strftime("%Y-%m-%d")
                    self.send_response(HTTPStatus.OK)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_header("Content-Disposition", f'attachment; filename="taki-respaldo-{fecha}.json"')
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return

                self.send_error(HTTPStatus.NOT_FOUND)

            def do_POST(self):
                if not self._origen_confiable() or not self._identificado():
                    return
                ruta = rutas_post.get(self.path)
                if ruta is None:
                    self.send_error(HTTPStatus.NOT_FOUND)
                    return
                try:
                    if self.headers.get("Transfer-Encoding") or len(self.headers.get_all("Content-Length", [])) > 1:
                        raise ValueError("Longitud no válida")
                    length = int(self.headers.get("Content-Length", "0"))
                    if length < 0:
                        raise ValueError("Longitud negativa")
                except ValueError:
                    self.send_error(HTTPStatus.BAD_REQUEST, "Longitud no válida")
                    return
                if length > 8 * 1024 * 1024:
                    self.send_error(HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
                    return
                tipo = self.headers.get_content_type()
                if ruta.modo == "json" and tipo != "application/json":
                    self.send_error(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, "Se requiere application/json")
                    return
                if ruta.modo == "image" and tipo not in {"image/jpeg", "image/png"}:
                    self.send_error(HTTPStatus.UNSUPPORTED_MEDIA_TYPE)
                    return
                try:
                    self.connection.settimeout(5)
                    raw = self.rfile.read(length) if length else b""
                    if len(raw) != length:
                        raise ValueError("Cuerpo incompleto")
                    data = json.loads(raw.decode("utf-8")) if ruta.modo == "json" else {}
                    if not isinstance(data, dict):
                        raise ValueError("Se requiere un objeto JSON")
                except (ValueError, UnicodeError):
                    self.send_error(HTTPStatus.BAD_REQUEST, "JSON o cuerpo no válido")
                    return
                except (TimeoutError, OSError):
                    self.send_error(HTTPStatus.REQUEST_TIMEOUT)
                    return
                try:
                    res = ruta.controlador(self, data, raw)
                    if res is not None:
                        self._json(res)
                except (ValueError, TypeError) as exc:
                    self._json({"ok": False, "error": str(exc)}, HTTPStatus.BAD_REQUEST)
                except Exception:
                    self._json({"ok": False, "error": "No pude completar la operación."}, HTTPStatus.INTERNAL_SERVER_ERROR)

        self._server = ThreadingHTTPServer(("127.0.0.1", self.puerto), Handler)
        guardar_puerto_activo(self.puerto, self.clave)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

        if abrir_ventana:
            self._abrir_app()

    def _abrir_app(self) -> None:
        enlace = self.enlace_entrada()
        if platform.system() == "Windows":
            for exe in (
                shutil.which("msedge"),
                shutil.which("chrome"),
                r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            ):
                if exe and Path(exe).exists():
                    subprocess.Popen(
                        [exe, f"--app={enlace}", "--window-size=1080,680"],
                        stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                    return
            webbrowser.open(enlace)
            return

        for cmd in ("google-chrome", "chromium", "chromium-browser", "brave-browser", "microsoft-edge"):
            exe = shutil.which(cmd)
            if exe:
                subprocess.Popen(
                    [exe, f"--app={enlace}", "--window-size=480,720"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                return
        webbrowser.open(enlace)

    def cerrar(self) -> None:
        limpiar_puerto_activo(self.clave)
        if self._server is not None:
            try:
                self._server.shutdown()
                self._server.server_close()
            except Exception:
                pass
            self._server = None
