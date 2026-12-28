"""Optional transparent desktop host. Importing this module needs only Python's stdlib."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import threading
import time
from urllib.parse import urlsplit, urlunsplit
import webbrowser

from . import acceso
from .rutas import BASE_DIR, DATOS_DIR


def island_geometry(available, width, height, placement=None, top_flush=False):
    """Return a top-centered rectangle in a monitor's available logical pixels."""
    x, y, available_width, available_height = map(int, available)
    margin = 0 if top_flush else (12 if available_height >= 76 else 0)
    width = min(max(int(width), 240), 960, available_width)
    min_h = 44 if top_flush else 64
    height = min(max(int(height), min_h), 800, available_height - margin)
    if placement and placement.get('posicion')=='manual':
        return (x+min(max(int(placement.get('posicion_x',0)),0),available_width-width),y+min(max(int(placement.get('posicion_y',12)),0),available_height-height),width,height)
    return (x + (available_width - width) // 2, y + margin, width, height)


def island_url(value: str) -> str:
    """Accept only explicit HTTP loopback origins and the island document."""
    try:
        url = urlsplit(value)
        port = url.port
    except ValueError as exc:
        raise ValueError('URL de isla inválida.') from exc
    if (url.scheme != 'http' or url.hostname not in ('127.0.0.1', 'localhost', '::1')
            or url.username is not None or url.password is not None or not port
            or url.path not in ('', '/', '/isla') or url.fragment
            or url.query not in ('', 'demo=1')):
        raise ValueError('Usa http://127.0.0.1:PUERTO/isla (solo servidor local).')
    host = '[::1]' if url.hostname == '::1' else '127.0.0.1'
    return urlunsplit(('http', f'{host}:{port}', '/isla', url.query, ''))


def panel_url(value: str) -> str:
    url = urlsplit(island_url(value))
    return urlunsplit((url.scheme, url.netloc, '/', '', ''))


# Únicas opciones que la isla puede pasar al motor. La orden se construye con estas
# constantes, nunca con el texto recibido.
ENGINE_FLAGS = ('--unificado', '--silencio', '--bajo-consumo')
ENGINE_PERMISSION_MODES = ('consulta', 'supervisado', 'amplio')


def engine_options(extra: list[str]) -> list[str]:
    """Valida las opciones del motor contra una lista cerrada."""
    options: list[str] = []
    pending = [part for item in extra for part in (item.split('=', 1) if item.startswith('--permisos=') else [item])]
    while pending:
        item = pending.pop(0)
        if item in ENGINE_FLAGS:
            options.append(ENGINE_FLAGS[ENGINE_FLAGS.index(item)])
        elif item == '--permisos' and pending and pending[0] in ENGINE_PERMISSION_MODES:
            options += ['--permisos', ENGINE_PERMISSION_MODES[ENGINE_PERMISSION_MODES.index(pending.pop(0))]]
        else:
            raise ValueError(
                f'Opción no compatible con la isla: {item}. Se admiten {", ".join(ENGINE_FLAGS)} y --permisos '
                f'({", ".join(ENGINE_PERMISSION_MODES)}). La isla administra la ventana y el puerto; para escribir usa su campo de texto.')
    return options


def child_command(port: int, extra: list[str]) -> list[str]:
    if not 1 <= port <= 65535:
        raise ValueError('Puerto fuera de rango.')
    prefix=[sys.executable,'--engine'] if getattr(sys,'frozen',False) else [sys.executable,'-m','taki.app']
    return [*prefix, '--ui', '--sin-ventana', '--puerto', str(port), *engine_options(extra)]


def probe_health(origin: str, token: str) -> bool:
    """Comprueba que responde el motor que conoce la clave, sin revelársela a quien conteste."""
    url = urlsplit(origin)
    challenge = acceso.crear_reto()
    expected = acceso.probar(token, url.port, challenge)
    connection = http.client.HTTPConnection(url.hostname, url.port, timeout=0.5)
    try:
        connection.request('GET', f'/salud?reto={challenge}')
        response = connection.getresponse()
        if response.status != 200:
            return False
        state = json.loads(response.read(4097))
        return (isinstance(state, dict) and isinstance(state.get('prueba'), str)
                and acceso.coincide(state['prueba'], expected))
    except (OSError, http.client.HTTPException, ValueError):
        return False
    finally:
        connection.close()


def entry_link(origin: str, token: str) -> str | None:
    """Pide al motor un enlace de un solo uso para abrir el panel en el navegador."""
    url = urlsplit(origin)
    connection = http.client.HTTPConnection(url.hostname, url.port, timeout=2)
    try:
        connection.request('POST', '/entrada', body=b'', headers={acceso.CABECERA: token})
        response = connection.getresponse()
        if response.status != 200:
            return None
        link = json.loads(response.read(4097)).get('enlace')
        prefix = f'http://127.0.0.1:{url.port}/entrar?codigo='
        return link if isinstance(link, str) and link.startswith(prefix) else None
    except (OSError, http.client.HTTPException, ValueError, AttributeError):
        return None
    finally:
        connection.close()


def stop_child(child):
    """Terminate only the child this launcher owns, never an attached service."""
    if child.poll() is None:
        if getattr(child,'taki_token',None) and getattr(child,'taki_origin',None):
            origin=urlsplit(child.taki_origin)
            conn=http.client.HTTPConnection(origin.hostname,origin.port,timeout=1)
            try:
                conn.request('POST','/salir',body=b'',headers={acceso.CABECERA:child.taki_token})
                conn.getresponse().read(4096);child.wait(timeout=4)
                return
            except (OSError,http.client.HTTPException,subprocess.TimeoutExpired):pass
            finally:conn.close()
        child.terminate()
        try:
            child.wait(timeout=5)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait(timeout=5)


ENGINE_LOG_MAX_BYTES = 1_000_000


def _engine_without_console() -> bool:
    return os.name == 'nt' or bool(getattr(sys, 'frozen', False))


def _engine_log_path() -> Path:
    return DATOS_DIR / 'taki-engine.log'


def _open_engine_log():
    """Abre el registro de errores del motor; conserva una sola copia anterior."""
    path = _engine_log_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            if path.stat().st_size > ENGINE_LOG_MAX_BYTES:
                path.replace(path.with_name(path.name + '.1'))
        except OSError:
            pass  # No existe todavía o Windows lo tiene abierto: se sigue escribiendo al final.
        return open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600), 'ab')
    except OSError:
        return None


def _engine_error_hint() -> str:
    return f'Revisa {_engine_log_path()}.' if _engine_without_console() else 'Revisa la consola.'


def _child_popen_kwargs(env: dict[str, str], error_log=None) -> dict:
    """Construye opciones de subprocess.Popen seguras en ejecutables GUI de Windows y Linux."""
    kwargs: dict = {'cwd': BASE_DIR, 'env': env, 'stdin': subprocess.DEVNULL}
    if _engine_without_console():
        # En Windows sin consola (runw.exe) redirigir solo stdin falla al duplicar stdout/stderr inválidos.
        # La salida normal incluye la conversación, así que solo se registran los errores.
        kwargs['stdout'] = subprocess.DEVNULL
        kwargs['stderr'] = subprocess.DEVNULL if error_log is None else error_log
    if os.name == 'nt':
        kwargs['creationflags'] = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    return kwargs


def launch_child(extra: list[str], timeout: float = 90):
    with socket.socket() as reservation:
        reservation.bind(('127.0.0.1', 0))
        port = reservation.getsockname()[1]
    token = secrets.token_urlsafe(32)
    env = dict(os.environ, **{acceso.VARIABLE: token}, TAKI_PARENT_PID=str(os.getpid()))
    error_log = _open_engine_log() if _engine_without_console() else None
    try:
        child = subprocess.Popen(child_command(port, extra), **_child_popen_kwargs(env, error_log))
    finally:
        if error_log is not None:
            error_log.close()  # El motor conserva su propia copia del descriptor.
    child.taki_token=token
    origin = f'http://127.0.0.1:{port}'
    child.taki_origin=origin
    deadline = time.monotonic() + timeout
    try:
        while time.monotonic() < deadline:
            if child.poll() is not None:
                raise RuntimeError(f'El asistente terminó al iniciar (código {child.returncode}). {_engine_error_hint()}')
            if probe_health(origin, token):
                # Confirm it has not exited while an unrelated process answered.
                if child.poll() is None:
                    return child, origin + '/isla'
            time.sleep(0.1)
        raise RuntimeError('El asistente no respondió a tiempo. Revisa la configuración y la consola.')
    except BaseException:
        stop_child(child)
        raise


class DemoServer:
    """Serve an allowlist of static assets; no assistant, config or action endpoints."""
    def __init__(self, assets: Path, full=False):
        self.assets = assets
        self.full = full
        self.stopping=threading.Event()
        owner = self
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                path = urlsplit(self.path).path
                if owner.full and path in ('/estado','/voz','/voz/configuracion','/escritorio','/apariencia','/ajustes','/historial','/panel_datos','/permisos','/dj','/musica','/clima','/sistema','/events'):
                    state={'estado':'esperando','meta':'Demostración local · sin voz ni IA','jarvis':'Explora Taki. Esta demostración no ejecuta acciones.'}
                    fixtures={'/estado':state,'/voz':{'voice':'es-MX-JorgeNeural','engine':'edge','rate':'+5%','pitch':'-3Hz'},'/ajustes':{'grupos':[],'valores':{}},'/historial':{'mensajes':[]},'/panel_datos':{'recordatorios':[],'notas':[],'recuerdos':[]},'/permisos':{'modo':'supervisado','pendientes':[],'historial':[]},'/musica':{'pista':None},'/clima':{'datos':None,'cargando':False,'error':''},'/sistema':{'cpu':{'porcentaje':24.0,'nucleos_logicos':8,'nucleos_fisicos':4,'frecuencia_mhz':3200,'temperatura_c':56.0,'historial':[18,22,20,26,24,21,25,24]},'ram':{'porcentaje':48.0,'usado_gb':7.7,'total_gb':16.0,'disponible_gb':8.3},'disco':{'porcentaje':52.0,'usado_gb':260.0,'total_gb':500.0,'libre_gb':240.0,'ruta':'/','temperatura_c':41.0},'gpu':{'disponible':True,'nombre':'Demo GPU','porcentaje':18.0,'temperatura_c':49.0,'vram_usada_gb':1.4,'vram_total_gb':8.0},'bateria':{'presente':True,'porcentaje':82.0,'cargando':True,'minutos_restantes':None,'modo':'portatil','aviso_bajo_pct':15},'equipo':{'sistema':'Linux','tiempo_encendido_s':9420,'tiempo_encendido':'2h 37m','actualizado':'12:00:00'}}}
                    if path=='/events':
                        self.send_response(200);self.send_header('Content-Type','text/event-stream');self.end_headers()
                        try:
                            self.wfile.write(('data: '+json.dumps(state)+'\n\n').encode());self.wfile.flush()
                            while not owner.stopping.wait(1):self.wfile.write(b': ping\n\n');self.wfile.flush()
                        except OSError:pass
                        return
                    content=json.dumps(fixtures.get(path,{})).encode();self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(content)));self.end_headers();self.wfile.write(content);return
                allowed = {'/isla': 'isla.html', '/assets/isla.css': 'isla.css',
                           '/assets/isla.js': 'isla.js', '/assets/isla-widgets.js': 'isla-widgets.js',
                           '/assets/isla-widgets-transporte.js': 'isla-widgets-transporte.js',
                           '/assets/isla-widgets-estado.js': 'isla-widgets-estado.js',
                           '/assets/isla-widgets-clima.js': 'isla-widgets-clima.js',
                           '/assets/isla-widgets-agenda.js': 'isla-widgets-agenda.js',
                           '/assets/isla-widgets-musica.js': 'isla-widgets-musica.js',
                           '/assets/isla-widgets-sistema.js': 'isla-widgets-sistema.js',
                           '/assets/isla-tema.css': 'isla-tema.css', '/assets/isla-tema.js': 'isla-tema.js',
                           '/assets/taki-star.css': 'taki-star.css', '/assets/taki-star.js': 'taki-star.js',
                           '/assets/text-transition.css': 'text-transition.css', '/assets/text-transition.js': 'text-transition.js',
                           '/assets/gsap.min.js': 'gsap.min.js',
                           '/assets/letras.js': 'letras.js', '/assets/letras.css': 'letras.css',
                           '/assets/notch-tools.js': 'notch-tools.js', '/assets/notch-tools.css': 'notch-tools.css',
                           '/assets/liquid-glass.js': 'liquid-glass.js',
                           '/assets/inter-latin-variable.woff2': 'inter-latin-variable.woff2',
                           '/assets/escritorio-preferencias.js': 'escritorio-preferencias.js',
                           '/assets/escritorio-preferencias.css': 'escritorio-preferencias.css',
                           '/assets/perfil-preferencias.js': 'perfil-preferencias.js',
                           '/assets/voz-preferencias.js': 'voz-preferencias.js',
                           '/assets/voz-preferencias.css': 'voz-preferencias.css'}
                if owner.full:
                    allowed.update({'/':'taki3d.html',**{'/assets/'+p.name:p.name for p in owner.assets.iterdir() if p.suffix in ('.js','.css','.png','.svg','.ico','.woff2') and p.is_file()}})
                filename = allowed.get(path)
                if filename is None or not (owner.assets / filename).is_file():
                    self.send_error(404)
                    return
                content = (owner.assets / filename).read_bytes()
                self.send_response(200)
                if filename.endswith('.woff2'):
                    ctype = 'font/woff2'
                elif filename.endswith(('.png', '.ico')):
                    ctype = mimetypes.guess_type(filename)[0] or 'application/octet-stream'
                else:
                    ctype = (mimetypes.guess_type(filename)[0] or 'application/octet-stream') + '; charset=utf-8'
                self.send_header('Content-Type', ctype)
                self.send_header('Content-Length', str(len(content)))
                self.send_header('Cache-Control', 'no-store')
                self.end_headers()
                self.wfile.write(content)
            def do_POST(self):
                self.send_error(405, 'La demostración no ejecuta acciones')
            def log_message(self, *args):
                pass
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.server.daemon_threads = True
        self.port = self.server.server_port
        self.url = f'http://127.0.0.1:{self.port}/isla?demo=1'
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.stopping.set()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)


def _prefer_positioned_platform() -> None:
    """En Wayland (ej. Fedora GNOME), xdg-toplevel ignora move()/always-on-top y centra la ventana.
    Si XWayland (DISPLAY) está disponible y el usuario no forzó QT_QPA_PLATFORM, usar xcb."""
    if (sys.platform.startswith('linux')
            and not os.environ.get('QT_QPA_PLATFORM')
            and os.environ.get('WAYLAND_DISPLAY')
            and os.environ.get('DISPLAY')):
        os.environ['QT_QPA_PLATFORM'] = 'xcb'


def desktop_modules():
    """Keep --help and non-UI tooling usable without the optional Qt dependency."""
    _prefer_positioned_platform()
    try:
        from PySide6 import QtCore, QtGui, QtWidgets, QtWebChannel, QtWebEngineCore, QtWebEngineWidgets
    except ImportError as exc:
        raise RuntimeError('Falta la interfaz de escritorio. Instala: python -m pip install -r requirements-desktop.txt') from exc
    return QtCore, QtGui, QtWidgets, QtWebChannel, QtWebEngineCore, QtWebEngineWidgets


def run_desktop(qt, url: str, screen_index: int, child=None, controller=None, token: str = '') -> int:
    token = token or getattr(child, 'taki_token', '') or ''
    if controller is not None:
        controller.token = token
    Core, Gui, Widgets, Channel, WebCore, WebWidgets = qt
    app = Widgets.QApplication.instance() or Widgets.QApplication([sys.argv[0]])
    app.setApplicationName('Taki · Isla')
    app.setQuitOnLastWindowClosed(False)
    screens = app.screens()
    if screen_index >= len(screens):
        raise ValueError(f'Pantalla {screen_index} inexistente; hay {len(screens)} pantalla(s).')
    screen = screens[screen_index]
    trusted = urlsplit(url)

    class RequestFilter(WebCore.QWebEngineUrlRequestInterceptor):
        def interceptRequest(self, info):
            target = info.requestUrl()
            # qrc is Qt's bundled WebChannel script; no remote assets or file access.
            allowed = (target.scheme() == 'qrc' or
                       (target.scheme() == 'http' and target.host() == trusted.hostname
                        and target.port() == trusted.port))
            if not allowed:
                info.block(True)
            elif token and target.scheme() == 'http':
                # La página nunca ve la clave: la añade la ventana, y solo hacia el motor propio.
                info.setHttpHeader(acceso.CABECERA.encode(), token.encode())

    def abrir_externo(target):
        if target.isValid() and target.scheme() == 'https' and target.host():
            Gui.QDesktopServices.openUrl(target)

    class Page(WebCore.QWebEnginePage):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._popup_pages = []

        def acceptNavigationRequest(self, target, navigation_type, main_frame):
            if not main_frame:
                return False
            if (navigation_type == WebCore.QWebEnginePage.NavigationType.NavigationTypeLinkClicked
                    and target.scheme() == 'https' and target.host()):
                abrir_externo(target)
                return False
            try:
                return island_url(target.toString()) == url
            except ValueError:
                return False

        def createWindow(self, _window_type):
            owner_page = self

            class ExternalLinkPage(WebCore.QWebEnginePage):
                def acceptNavigationRequest(self, target, _navigation_type, _main_frame):
                    abrir_externo(target)
                    if self in owner_page._popup_pages:
                        owner_page._popup_pages.remove(self)
                    self.deleteLater()
                    return False

            popup = ExternalLinkPage(self.profile(), self)
            self._popup_pages.append(popup)
            Core.QTimer.singleShot(5000, lambda p=popup: (
                owner_page._popup_pages.remove(p) if p in owner_page._popup_pages else None,
                p.deleteLater(),
            ))
            return popup

    class Island(Widgets.QWidget):
        def __init__(self):
            super().__init__()
            self.setWindowTitle('Taki · Isla')
            self.setWindowFlags(Core.Qt.WindowType.FramelessWindowHint |
                                Core.Qt.WindowType.WindowStaysOnTopHint | Core.Qt.WindowType.Tool)
            self.setAttribute(Core.Qt.WidgetAttribute.WA_TranslucentBackground)
            self.setAttribute(Core.Qt.WidgetAttribute.WA_NoSystemBackground, True)
            layout = Widgets.QVBoxLayout(self)
            layout.setContentsMargins(0, 0, 0, 0)
            self.web = WebWidgets.QWebEngineView(self)
            self.web.setAttribute(Core.Qt.WidgetAttribute.WA_TranslucentBackground)
            self.web.setStyleSheet('background:transparent;')
            self.web.setContextMenuPolicy(Core.Qt.ContextMenuPolicy.NoContextMenu)
            layout.addWidget(self.web)
            self.profile = WebCore.QWebEngineProfile(self)
            self.interceptor = RequestFilter(self.profile)
            self.profile.setUrlRequestInterceptor(self.interceptor)
            self.page = Page(self.profile, self.web)
            self.page.setBackgroundColor(Gui.QColor(0, 0, 0, 0))
            self.web.setPage(self.page)
            settings = self.page.settings()
            settings.setAttribute(WebCore.QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, False)
            settings.setAttribute(WebCore.QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, False)
            if hasattr(WebCore.QWebEngineSettings.WebAttribute, 'ShowScrollBars'):
                settings.setAttribute(WebCore.QWebEngineSettings.WebAttribute.ShowScrollBars, False)
            self.page.fullScreenRequested.connect(lambda request: request.reject())
            self.profile.downloadRequested.connect(lambda download: download.cancel())
            self.bridge = Bridge(self)
            self.channel = Channel.QWebChannel(self.page)
            self.channel.registerObject('taki', self.bridge)
            self.page.setWebChannel(self.channel)
            self.page.loadFinished.connect(self.loaded)
            self.resize_island(420, 204)
            self.web.load(Core.QUrl(url))
            self.shortcuts = []
            # Escape se entrega a la isla para cerrar menús o contraer el panel sin ocultar ni salir de la app.
            for key, callback in [('Ctrl+Q', app.quit), ('Ctrl+Shift+O', self.open_panel)]:
                shortcut = Gui.QShortcut(Gui.QKeySequence(key), self)
                shortcut.activated.connect(callback)
                self.shortcuts.append(shortcut)
            for display in app.screens():display.availableGeometryChanged.connect(lambda *_: self.resize_island(*getattr(self, '_visible_size', (420, 204))))
            app.screenRemoved.connect(lambda *_: self.resize_island(*getattr(self, '_visible_size', (420, 204))))

        def set_top_flush(self, enabled):
            flag = bool(enabled)
            if getattr(self, '_top_flush', False) == flag:
                return
            self._top_flush = flag
            self.resize_island(*getattr(self, '_visible_size', (420, 204)))

        def resize_island(self, width, height):
            options=getattr(self,'placement_preview',None) or (controller.options if controller is not None else {})
            current_screens=app.screens();selected=options.get('pantalla',screen_index)
            target_screen=current_screens[selected] if 0<=selected<len(current_screens) else current_screens[0]
            rect = target_screen.availableGeometry()
            avail = (rect.x(), rect.y(), rect.width(), rect.height())
            top_flush = bool(getattr(self, '_top_flush', False))
            if options.get('posicion') == 'manual':
                self.clearMask()
                target = Core.QRect(*island_geometry(avail, width, height, options, top_flush=top_flush))
                self._visible_size = (target.width(), target.height())
                if self.geometry() != target:
                    self.setGeometry(target)
                return
            # En modo centrado mantenemos un lienzo fijo de 624×680 px y recortamos el área activa
            # con setMask(QRegion): así XWayland/X11/Windows NUNCA desplaza la ventana al abrir/cerrar
            # (cero saltos laterales a la derecha/izquierda y cero barras negras) y el resto queda 100% click-through.
            canvas_x, canvas_y, canvas_w, canvas_h = island_geometry(avail, 624, 680, options, top_flush=top_flush)
            canvas_rect = Core.QRect(canvas_x, canvas_y, canvas_w, canvas_h)
            if self.geometry() != canvas_rect:
                self.setGeometry(canvas_rect)
            mw = min(max(int(width), 240), canvas_w)
            mh = min(max(int(height), 44 if top_flush else 64), canvas_h)
            mx = max(0, (canvas_w - mw) // 2)
            self._visible_size = (mw, mh)
            if mw >= canvas_w and mh >= canvas_h:
                self.clearMask()
            else:
                self.setMask(Gui.QRegion(mx, 0, mw, mh))

        def dismiss(self):
            if self.tray_available:
                self.hide()
            else:
                app.quit()

        def open_panel(self):
            # Preview has no assistant panel and must never start one.
            if controller is not None:
                controller.show_desktop()
            elif trusted.query != 'demo=1':
                webbrowser.open(entry_link(url, token) or panel_url(url))

        def loaded(self, ok):
            if not ok:
                Widgets.QMessageBox.warning(self, 'Taki', 'No se pudo cargar la isla. Revisa el servidor local.')
                return
            resource = Core.QFile(':/qtwebchannel/qwebchannel.js')
            if not resource.open(Core.QIODevice.OpenModeFlag.ReadOnly):
                Widgets.QMessageBox.warning(self, 'Taki', 'No se pudo inicializar la conexión de la isla.')
                return
            channel_source = bytes(resource.readAll()).decode('utf-8')
            resource.close()
            self.page.runJavaScript(channel_source + """
                new QWebChannel(qt.webChannelTransport, channel => {
                    const bridge = channel.objects.taki;
                    window.TakiNative = Object.freeze({
                        resize: (width, height) => {
                            if (Number.isFinite(width) && Number.isFinite(height))
                                bridge.resize(Math.round(width), Math.round(height));
                        },
                        setTopFlush: (flag) => bridge.setTopFlush(Boolean(flag)),
                        openPanel: () => bridge.openPanel(), hide: () => bridge.hide()
                    });
                    // En ventanas translúcidas de QtWebEngine sobre XWayland/X11, los tooltips nativos (title="...")
                    // se renderizan como barras negras opacas (#000) que sobresalen de la Isla; migrar a data-tooltip.
                    const stripTitles = (root) => {
                        if (!root) return;
                        if (root.nodeType === 1 && root.hasAttribute && root.hasAttribute('title')) {
                            const txt = root.getAttribute('title') || '';
                            if (txt && !root.hasAttribute('aria-label')) root.setAttribute('aria-label', txt);
                            root.setAttribute('data-tooltip', txt);
                            root.removeAttribute('title');
                        }
                        if (root.querySelectorAll) {
                            root.querySelectorAll('[title]').forEach(el => {
                                const txt = el.getAttribute('title') || '';
                                if (txt && !el.hasAttribute('aria-label')) el.setAttribute('aria-label', txt);
                                el.setAttribute('data-tooltip', txt);
                                el.removeAttribute('title');
                            });
                        }
                    };
                    stripTitles(document.documentElement);
                    new MutationObserver(muts => {
                        for (const m of muts) {
                            if (m.type === 'attributes' && m.attributeName === 'title') stripTitles(m.target);
                            else if (m.type === 'childList') m.addedNodes.forEach(stripTitles);
                        }
                    }).observe(document.documentElement, { subtree: true, childList: true, attributes: true, attributeFilter: ['title'] });
                    window.dispatchEvent(new Event('taki-native-ready'));
                });
            """)

        def changeEvent(self, event):
            super().changeEvent(event)
            if event.type() in (Core.QEvent.Type.ActivationChange, Core.QEvent.Type.WindowDeactivate) and not self.isActiveWindow():
                Core.QTimer.singleShot(70, self._check_auto_collapse)

        def _check_auto_collapse(self):
            if not self.isVisible() or self.isActiveWindow():
                return
            if controller is not None and not controller.options.get('cerrar_al_clic_fuera', False):
                return
            force = 'true' if (controller is not None and controller.options.get('cerrar_al_clic_fuera')) else 'false'
            try:
                self.page.runJavaScript(f'window.TakiAutoCollapse && window.TakiAutoCollapse({force});')
            except RuntimeError:
                pass

        def closeEvent(self, event):
            if self.tray_available:
                event.ignore()
                self.hide()
            else:
                event.accept()
                app.quit()

    class Bridge(Core.QObject):
        def __init__(self, window):
            super().__init__(window)
            self.window = window
        @Core.Slot(int, int)
        def resize(self, width, height):
            self.window.resize_island(width, height)
        @Core.Slot(bool)
        def setTopFlush(self, enabled):
            self.window.set_top_flush(enabled)
        @Core.Slot()
        def openPanel(self):
            self.window.open_panel()
        @Core.Slot()
        def hide(self):
            self.window.dismiss()

    window = Island()
    # Contraer suavemente también al hacer Alt+Tab, Super o cambiar de ventana/escritorio en el SO
    app.applicationStateChanged.connect(
        lambda st: Core.QTimer.singleShot(60, window._check_auto_collapse)
        if st != Core.Qt.ApplicationState.ApplicationActive else None
    )
    icon = Gui.QIcon(str(BASE_DIR/'taki.ico' if getattr(sys,'frozen',False) else BASE_DIR/'packaging/windows/artwork/taki.ico'))
    if icon.isNull():
        icon = Gui.QIcon.fromTheme('audio-input-microphone')
    if icon.isNull():
        icon = app.style().standardIcon(Widgets.QStyle.StandardPixmap.SP_ComputerIcon)
    window.setWindowIcon(icon)
    window.tray_available = Widgets.QSystemTrayIcon.isSystemTrayAvailable()
    tray = Widgets.QSystemTrayIcon(icon, app)
    tray.setToolTip('Taki · Isla')
    menu = Widgets.QMenu()
    show_action = menu.addAction('Mostrar isla')
    show_action.triggered.connect(lambda: (window.show(), window.raise_(), window.activateWindow()))
    menu.addAction('Ocultar isla', window.hide)
    panel_action = menu.addAction('Abrir panel completo', window.open_panel)
    panel_action.setEnabled(trusted.query != 'demo=1')
    menu.addSeparator()
    menu.addAction('Salir', app.quit)
    tray.setContextMenu(menu)
    tray.activated.connect(lambda reason: (controller.show_desktop() if controller is not None else show_action.trigger()) if reason == Widgets.QSystemTrayIcon.ActivationReason.Trigger else None)
    if window.tray_available:
        tray.show()
    window.show()
    if controller is not None:
        controller.attach(app,window,qt,tray,menu)
    timer = Core.QTimer(app)
    if child is not None:
        def check_child():
            if child.poll() is not None:
                timer.stop()
                if child.returncode:
                    Widgets.QMessageBox.warning(window, 'Taki', f'El asistente se cerró. {_engine_error_hint()}')
                app.quit()
        timer.timeout.connect(check_child)
        timer.start(1000)
    try:
        return app.exec()
    finally:
        tray.hide()
        # Delete the page before its profile to avoid Qt shutdown warnings.
        window.web.setPage(None)
        window.page.deleteLater()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description='Isla de escritorio opcional de Taki (Windows/Linux).')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--demo', action='store_true', help='Vista local sin micrófono, modelos ni herramientas.')
    mode.add_argument('--url', help='Conectar explícitamente a http://127.0.0.1:PUERTO/isla ya activo.')
    parser.add_argument('--screen', type=int, default=0, help='Índice de pantalla (0 por defecto).')
    parser.add_argument('--timeout', type=float, default=90, help='Segundos máximos para iniciar el asistente.')
    parser.add_argument('assistant_args', nargs=argparse.REMAINDER, help='Opciones del asistente después de --.')
    args = parser.parse_args(argv)
    extra = args.assistant_args
    if extra[:1] == ['--']:
        extra = extra[1:]
    if args.screen < 0 or not 0 < args.timeout <= 600:
        parser.error('--screen debe ser >= 0 y --timeout entre 0 y 600.')
    if (args.demo or args.url) and extra:
        parser.error('--demo y --url no aceptan opciones del asistente.')
    try:
        explicit_url = island_url(args.url) if args.url else None
        if not args.demo and not args.url:
            child_command(1, extra)  # Validate options before loading Qt or starting anything.
        qt = desktop_modules()
        with ExitStack() as stack:
            child, token = None, ''
            if args.demo:
                demo = stack.enter_context(DemoServer(BASE_DIR / 'assets'))
                url = demo.url
            elif explicit_url:
                url, token = explicit_url, acceso.leer_clave()
                if not probe_health(url, token):
                    raise RuntimeError('No encontré tu Taki en esa dirección. Comprueba que esté abierto, '
                                       'el puerto y que use la misma carpeta de datos.')
            else:
                child, url = launch_child(extra, args.timeout)
                stack.callback(stop_child, child)
            return run_desktop(qt, url, args.screen, child, token=token)
    except (RuntimeError, ValueError, OSError) as exc:
        print(f'Isla: {exc}', file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == '__main__':
    raise SystemExit(main())
