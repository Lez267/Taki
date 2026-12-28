"""Aplicación de bandeja: un motor y dos interfaces conectadas (Windows/Linux)."""
from __future__ import annotations
import argparse, hashlib, json, os, sys
from pathlib import Path
from contextlib import ExitStack
from urllib.parse import urlsplit
from .rutas import BASE_DIR, DATOS_DIR
from .escritorio_config import PreferenciasEscritorio
from . import acceso
from .isla import desktop_modules, launch_child, stop_child, run_desktop, DemoServer


def validar_activacion(raw):
    if len(raw)>4096:raise ValueError('Mensaje demasiado grande.')
    try:data=json.loads(raw)
    except (ValueError,UnicodeError) as exc:raise ValueError('Mensaje no válido.') from exc
    if not isinstance(data,dict) or set(data)-{'vista'}:raise ValueError('Mensaje no válido.')
    if data.get('vista') is not None and data['vista'] not in ('escritorio','isla','ambos','fondo'):raise ValueError('Vista no válida.')
    return data


class InstanciaUnica:
    """Lock por perfil y canal local de activación; nunca termina otro proceso."""
    def __init__(self,Core,Network,app,demo=False):
        DATOS_DIR.mkdir(parents=True,exist_ok=True)
        self.Core,self.Network,self.app=Core,Network,app
        suffix='-demo' if demo else ''
        self.name='taki-'+hashlib.sha256(str(DATOS_DIR.resolve()).encode()).hexdigest()[:20]+suffix
        self.lock=Core.QLockFile(str(DATOS_DIR/('desktop'+suffix+'.lock')))
        self.lock.setStaleLockTime(0);self.server=None;self.pending=[];self.on_activate=None
    def acquire(self,view=None):
        N=self.Network
        if not self.lock.tryLock(0):
            socket=N.QLocalSocket()
            # The first instance may still be initializing Qt; let its server appear.
            for _ in range(10):
                socket.abort();socket.connectToServer(self.name)
                if socket.waitForConnected(300):
                    socket.write(json.dumps({'vista':view} if view else {}).encode()+b'\n');socket.flush();socket.waitForBytesWritten(500);socket.disconnectFromServer();return False
                self.Core.QThread.msleep(100)
            raise RuntimeError('Taki ya se está iniciando. Espera un momento y vuelve a abrirlo.')
        self.server=N.QLocalServer(self.app);self.server.setSocketOptions(N.QLocalServer.SocketOption.UserAccessOption)
        N.QLocalServer.removeServer(self.name)
        if not self.server.listen(self.name):self.lock.unlock();raise RuntimeError('No pude crear la conexión local de Taki.')
        def incoming():
            while self.server.hasPendingConnections():
                client=self.server.nextPendingConnection();buffer=bytearray()
                def receive(c=client,b=buffer):
                    b.extend(bytes(c.readAll()))
                    if len(b)>4096:c.abort();return
                    if b'\n' not in b:return
                    try:data=validar_activacion(bytes(b).split(b'\n',1)[0])
                    except ValueError:c.abort();return
                    if self.on_activate:self.on_activate(data)
                    else:self.pending.append(data)
                    c.disconnectFromServer()
                client.readyRead.connect(receive);client.disconnected.connect(client.deleteLater)
                timer=self.Core.QTimer(client);timer.setSingleShot(True);timer.timeout.connect(lambda c=client:c.abort());timer.start(3000)
                receive()
        self.server.newConnection.connect(incoming)
        return True
    def close(self):
        if self.server:self.server.close();self.lock.unlock()


class ControlEscritorio:
    def __init__(self,url,prefs,instance=None,demo=False,view=None,background=False):
        self.url=url;self.origin=urlsplit(url);self.token='';self.prefs=prefs;self.instance=instance;self.demo=demo
        self.options=prefs.serializar();self.last_state=None;self.buffer=bytearray();self.pending_settings=False
        if view:self.options['vista']=view
        self.background=background or self.options['iniciar_minimizado'];self.desktop=None;self.closed=False
    def attach(self,app,island,qt,tray,menu):
        Core,Gui,Widgets,Channel,WebCore,WebWidgets=qt
        from PySide6 import QtNetwork as N
        self.app,self.island,self.qt,self.tray=app,island,qt,tray
        self.network=N.QNetworkAccessManager(app);self.network.setProxy(N.QNetworkProxy(N.QNetworkProxy.ProxyType.NoProxy))
        self.N=N
        owner=self
        class Desktop(Widgets.QMainWindow):
            def closeEvent(self,event):
                if island.tray_available:event.ignore();self.hide()
                else:event.accept();app.quit()
            def changeEvent(self,event):
                super().changeEvent(event)
                if event.type()==Core.QEvent.Type.WindowStateChange and self.isMinimized() and island.tray_available:
                    Core.QTimer.singleShot(0,self.hide)
        def abrir_externo(target):
            if target.isValid() and target.scheme()=='https' and target.host():
                Gui.QDesktopServices.openUrl(target)
        class Page(WebCore.QWebEnginePage):
            def __init__(self,*args,**kwargs):
                super().__init__(*args,**kwargs);self._popup_pages=[]
            def acceptNavigationRequest(self,target,kind,main):
                u=urlsplit(target.toString())
                local=u.scheme==owner.origin.scheme and u.netloc==owner.origin.netloc
                if main and local and u.path=='/exportar_datos':
                    Core.QTimer.singleShot(0,owner.export_backup);return False
                if main and kind==WebCore.QWebEnginePage.NavigationType.NavigationTypeLinkClicked and target.scheme()=='https' and target.host():
                    abrir_externo(target);return False
                return main and local and u.path=='/'
            def createWindow(self,_window_type):
                owner_page=self
                class ExternalLinkPage(WebCore.QWebEnginePage):
                    def acceptNavigationRequest(self,target,_kind,_main):
                        abrir_externo(target)
                        if self in owner_page._popup_pages:owner_page._popup_pages.remove(self)
                        self.deleteLater();return False
                popup=ExternalLinkPage(self.profile(),self)
                self._popup_pages.append(popup)
                Core.QTimer.singleShot(5000,lambda p=popup:(owner_page._popup_pages.remove(p) if p in owner_page._popup_pages else None,p.deleteLater()))
                return popup
        self.desktop=Desktop();self.desktop.setWindowTitle('Taki · Escritorio');self.desktop.resize(1060,740)
        self.desktop.setWindowIcon(island.windowIcon())
        web=WebWidgets.QWebEngineView(self.desktop);self.desktop.setCentralWidget(web)
        self.profile=WebCore.QWebEngineProfile(self.desktop)
        # Each window has its own profile but may only contact the shared local origin.
        class Filter(WebCore.QWebEngineUrlRequestInterceptor):
            def interceptRequest(self,info):
                u=info.requestUrl()
                if not (u.scheme()=='qrc' or (u.scheme()=='http' and u.host()==owner.origin.hostname and u.port()==owner.origin.port)):info.block(True)
                elif owner.token and u.scheme()=='http':info.setHttpHeader(acceso.CABECERA.encode(),owner.token.encode())
        self.filter=Filter(self.profile);self.profile.setUrlRequestInterceptor(self.filter)
        self.page=Page(self.profile,web);web.setPage(self.page);self.web=web
        self.page.fullScreenRequested.connect(lambda r:r.reject());self.profile.downloadRequested.connect(lambda r:r.cancel())
        self.profile.setPersistentPermissionsPolicy(WebCore.QWebEngineProfile.PersistentPermissionsPolicy.AskEveryTime)
        self.page.permissionRequested.connect(self.media_permission)
        self.page.desktopMediaRequested.connect(self.select_media)
        self.page.settings().setAttribute(WebCore.QWebEngineSettings.WebAttribute.ScreenCaptureEnabled,not self.demo)
        self.page.settings().setAttribute(WebCore.QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls,False)
        self.page.settings().setAttribute(WebCore.QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls,False)
        web.load(Core.QUrl(f'{self.origin.scheme}://{self.origin.netloc}/'+('?demo=1' if self.demo else '')))
        menu.clear();menu.addAction('Isla al mando (ocultar escritorio)',lambda:self.update({'vista':'isla'}))
        menu.addAction('Escritorio al mando (ocultar isla)',lambda:self.update({'vista':'escritorio'}))
        menu.addAction('Mostrar ambos (1 solo motor)',lambda:self.update({'vista':'ambos'}))
        menu.addAction('Ocultar ambas',self.hide_all)
        views=menu.addMenu('¿Quién tiene el mando?')
        self.view_actions={}
        for key,label in [('isla','Isla al mando (oculta escritorio)'),('escritorio','Escritorio al mando (oculta isla)'),('ambos','Ambos visibles (1 solo motor)'),('fondo','Segundo plano (solo bandeja)')]:
            action=views.addAction(label);action.setCheckable(True);action.triggered.connect(lambda checked=False,v=key:self.update({'vista':v}));self.view_actions[key]=action
        modes=menu.addMenu('Activación del micrófono');self.mode_actions={}
        for key,label in [('voz','Al decir Taki'),('atajo','Solo atajo'),('apagado','Micrófono apagado')]:
            action=modes.addAction(label);action.setCheckable(True);action.triggered.connect(lambda checked=False,v=key:self.update({'activacion':v}));self.mode_actions[key]=action
        menu.addAction('Personalizar Taki…',self.personalize);menu.addAction('Posición de la isla…',self.position_dialog);menu.addAction('Ajustes',self.show_settings);menu.addSeparator();menu.addAction('Salir de Taki',app.quit)
        self.settings_dialog=None
        self._personalize_wizard=None
        self._personalize_loading=False
        self.refresh_actions();self.apply_visibility()
        if not island.tray_available and not island.isVisible() and not self.desktop.isVisible():self.show_desktop()
        if self.instance:
            self.instance.on_activate=self.activate
            for data in self.instance.pending:self.activate(data)
            self.instance.pending.clear()
        self.timer=Core.QTimer(app);self.timer.timeout.connect(self.poll);self.timer.start(1500)
        if not self.demo:
            self.stream=self.network.get(self.request('/events'));self.stream.readyRead.connect(self.read_events)
            self.stream.finished.connect(self.stream_finished)
            self.poll()
        app.aboutToQuit.connect(self.cleanup)
    def request(self,path):
        Core=self.qt[0];req=self.N.QNetworkRequest(Core.QUrl(f'{self.origin.scheme}://{self.origin.netloc}'+path))
        req.setTransferTimeout(5000 if path!='/events' else 0)
        if self.token:req.setRawHeader(acceso.CABECERA.encode(),self.token.encode())
        req.setRawHeader(b'Origin',f'{self.origin.scheme}://{self.origin.netloc}'.encode());return req
    def json_request(self,path,callback,data=None,max_bytes=256000,on_error=None):
        req=self.request(path);req.setHeader(self.N.QNetworkRequest.KnownHeaders.ContentTypeHeader,'application/json')
        reply=self.network.get(req) if data is None else self.network.post(req,json.dumps(data).encode())
        def done():
            try:
                if self.closed:return
                raw=bytes(reply.readAll())
                status=reply.attribute(self.N.QNetworkRequest.Attribute.HttpStatusCodeAttribute)
                has_error=reply.error()!=self.N.QNetworkReply.NetworkError.NoError or (isinstance(status,int) and status>=400)
                if has_error:
                    msg=''
                    if raw and len(raw)<=max_bytes:
                        try:
                            parsed_err=json.loads(raw)
                            if isinstance(parsed_err,dict):msg=str(parsed_err.get('error') or '')
                        except (ValueError,TypeError):pass
                    if not msg:msg=reply.errorString() or 'No se pudo conectar con Taki.'
                    if callable(on_error):on_error(msg)
                    return
                if len(raw)>max_bytes:
                    if callable(on_error):on_error('La respuesta del motor superó el tamaño esperado.')
                    return
                callback(json.loads(raw))
            except (ValueError,TypeError):
                if callable(on_error):on_error('Respuesta inválida del motor de Taki.')
            finally:reply.deleteLater()
        reply.finished.connect(done)
        return reply
    def export_backup(self):
        if self.demo:return
        def save(data):
            Widgets=self.qt[2]
            path,_=Widgets.QFileDialog.getSaveFileName(self.desktop,'Guardar respaldo de Taki','taki-respaldo.json','JSON (*.json)')
            if not path:return
            try:
                from .persistencia import escribir_json_atomico
                escribir_json_atomico(Path(path),data)
            except OSError:Widgets.QMessageBox.warning(self.desktop,'Taki','No pude guardar el respaldo en esa ubicación.')
        self.json_request('/exportar_datos',save,max_bytes=8*1024*1024)
    def media_permission(self,permission):
        WebCore=self.qt[4];Widgets=self.qt[2]
        source=urlsplit(permission.origin().toString())
        allowed={WebCore.QWebEnginePermission.PermissionType.MediaVideoCapture,WebCore.QWebEnginePermission.PermissionType.DesktopVideoCapture}
        if self.demo or source.scheme!=self.origin.scheme or source.netloc!=self.origin.netloc or permission.permissionType() not in allowed:
            permission.deny();return
        camera=permission.permissionType()==WebCore.QWebEnginePermission.PermissionType.MediaVideoCapture
        text=('¿Permitir la cámara para compartir imágenes con Taki?' if camera else '¿Permitir compartir la pantalla que elijas con Taki?')+' El contenido puede enviarse al proveedor de IA cuando pidas analizarlo.'
        answer=Widgets.QMessageBox.question(self.desktop,'Compartir con Taki',text,Widgets.QMessageBox.StandardButton.Yes|Widgets.QMessageBox.StandardButton.No,Widgets.QMessageBox.StandardButton.No)
        if answer==Widgets.QMessageBox.StandardButton.Yes:permission.grant()
        else:permission.deny()
    def select_media(self,request):
        if self.demo:request.cancel();return
        Core,_,Widgets,*_=self.qt
        dialog=Widgets.QDialog(self.desktop);dialog.setWindowTitle('Elige qué compartir con Taki');dialog.resize(500,360)
        layout=Widgets.QVBoxLayout(dialog);layout.addWidget(Widgets.QLabel('Comparte una ventana o pantalla. Puedes detenerlo desde el escritorio.'))
        tabs=Widgets.QTabWidget(dialog);views=[]
        for title,model in [('Ventanas',request.windowsModel()),('Pantallas',request.screensModel())]:
            view=Widgets.QListView(tabs);view.setModel(model);tabs.addTab(view,title);views.append(view)
        layout.addWidget(tabs)
        buttons=Widgets.QDialogButtonBox(Widgets.QDialogButtonBox.StandardButton.Ok|Widgets.QDialogButtonBox.StandardButton.Cancel)
        buttons.button(Widgets.QDialogButtonBox.StandardButton.Ok).setText('Compartir');buttons.button(Widgets.QDialogButtonBox.StandardButton.Cancel).setText('Cancelar')
        buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject);layout.addWidget(buttons)
        if dialog.exec()!=Widgets.QDialog.DialogCode.Accepted:request.cancel();return
        active=tabs.currentIndex();index=views[active].currentIndex()
        if not index.isValid():request.cancel();return
        if active==0:request.selectWindow(index)
        else:request.selectScreen(index)
    def poll(self):
        if self.demo or self.closed:return
        self.json_request('/escritorio',self.receive_options)
    def receive_options(self,options):
        if not isinstance(options,dict) or 'vista' not in options:return
        try:PreferenciasEscritorio.validar(options)
        except (ValueError,TypeError):return
        changed=options['vista']!=self.options['vista'];self.options=options;self.refresh_actions()
        if changed:self.apply_visibility()
        self.island.resize_island(*getattr(self.island,'_visible_size',(self.island.width(),self.island.height())))
    def refresh_actions(self):
        for key,a in self.view_actions.items():a.setChecked(key==self.options['vista'])
        for key,a in self.mode_actions.items():a.setChecked(key==self.options['activacion'])
        mode={'voz':'activación por voz','atajo':'solo atajo','apagado':'micrófono apagado'}[self.options['activacion']]
        self.tray.setToolTip('Taki · '+mode)
    def update(self,data):
        if 'vista' in data:self.background=False
        if self.demo:
            self.options.update(data);self.refresh_actions();self.apply_visibility();return
        self.json_request('/escritorio',self.receive_options,data)
    def read_events(self):
        self.buffer.extend(bytes(self.stream.readAll()))
        if len(self.buffer)>512000:self.buffer.clear();return
        while b'\n\n' in self.buffer:
            block,_,tail=self.buffer.partition(b'\n\n');self.buffer=bytearray(tail)
            for line in block.splitlines():
                if not line.startswith(b'data: '):continue
                try:self.event(json.loads(line[6:]))
                except (ValueError,TypeError):pass
    def stream_finished(self):
        if self.closed:return
        stream=getattr(self,'stream',None);self.stream=None
        if stream is not None:
            try:stream.deleteLater()
            except RuntimeError:pass
        self.qt[0].QTimer.singleShot(1500,self.reconnect)
    def reconnect(self):
        if self.closed:return
        self.buffer.clear();self.stream=self.network.get(self.request('/events'));self.stream.readyRead.connect(self.read_events);self.stream.finished.connect(self.stream_finished)
    def event(self,data):
        state=data.get('estado');changed=state!=self.last_state;self.last_state=state
        resp_target=self.options.get('respuesta_en','ambos')
        if state=='permiso':
            # Pending approval must be reachable even when both surfaces were hidden.
            if self.options['vista']=='ambos' and resp_target=='escritorio':self.show_desktop()
            elif self.options['vista'] in ('isla','ambos'):self.show_island()
            else:self.show_desktop()
        elif changed and state in ('escuchando','hablando') and self.options['mostrar_al_escuchar']:
            if self.options['vista']=='fondo':
                if state=='escuchando':self.show_island()
            elif self.options['vista']=='ambos':
                if resp_target=='isla':self.show_island()
                elif resp_target=='escritorio':self.show_desktop()
                else:self.apply_visibility(force=True)
            elif state=='escuchando':
                self.apply_visibility(force=True)
    def apply_visibility(self,force=False):
        view=self.options['vista']
        if self.background and not force:self.hide_all();return
        want_island=view in ('isla','ambos')
        want_desktop=view in ('escritorio','ambos')
        if want_island:
            self.island.show()
            if view=='isla':self.island.raise_()
        else:
            self.island.hide()
        if want_desktop:
            self.desktop.showNormal()
            if view=='escritorio':self.desktop.raise_();self.desktop.activateWindow()
        else:
            self.desktop.hide()
    def activate(self,data):
        self.background=False
        if data.get('vista'):
            self.options['vista']=data['vista'];self.update({'vista':data['vista']})
        self.apply_visibility(force=True)
        if self.options['vista']=='fondo':self.show_settings()
    def show_desktop(self):
        self.desktop.showNormal();self.desktop.raise_();self.desktop.activateWindow()
    def show_island(self):
        self.island.show();self.island.raise_();self.island.activateWindow()
    def hide_all(self):self.island.hide();self.desktop.hide()
    def _notificar_personalizacion(self,titulo,mensaje,es_error=False):
        try:
            tray=getattr(self,'tray',None)
            if tray is not None and tray.isVisible():
                Widgets=self.qt[2]
                icon=Widgets.QSystemTrayIcon.MessageIcon.Warning if es_error else Widgets.QSystemTrayIcon.MessageIcon.Information
                tray.showMessage(titulo,mensaje,icon,4500)
                return
        except Exception:
            pass
        if es_error:
            try:self.qt[2].QMessageBox.warning(self.desktop,titulo,mensaje)
            except Exception:pass
    def guardar_personalizacion_en_vivo(self,perfil_payload,apariencia_payload,on_done,*,cancelado=None):
        """Aplica perfil y apariencia contra el motor activo mediante HTTP sin escribir en disco desde Qt."""
        def _abortado():
            return bool(self.closed or (callable(cancelado) and cancelado()))
        if _abortado():
            if not (callable(cancelado) and cancelado()):
                on_done(False,'Taki se está cerrando.',False)
            return
        def _tras_perfil(res_perfil):
            if _abortado():return
            if isinstance(res_perfil,dict) and res_perfil.get('ok') is False:
                on_done(False,f"No se pudo guardar tu perfil: {res_perfil.get('error') or 'No disponible'}",False);return
            def _tras_apariencia(res_ap):
                if _abortado():return
                if isinstance(res_ap,dict) and res_ap.get('ok') is False:
                    err=res_ap.get('error') or 'No disponible'
                    on_done(False,f'Tu perfil se guardó y ya está activo en Taki, pero no se pudo aplicar la apariencia: {err}. Puedes reintentar o cambiar el diseño después.',True);return
                on_done(True,'Personalización aplicada en vivo.',False)
            def _error_apariencia(err):
                if _abortado():return
                on_done(False,f'Tu perfil se guardó y ya está activo en Taki, pero no se pudo aplicar la apariencia: {err}. Puedes reintentar o cambiar el diseño después.',True)
            self.json_request('/apariencia',_tras_apariencia,data=apariencia_payload,on_error=_error_apariencia)
        def _error_perfil(err):
            if _abortado():return
            on_done(False,f'No se pudo guardar tu perfil: {err}',False)
        self.json_request('/perfil',_tras_perfil,data=perfil_payload,on_error=_error_perfil)
    def personalize(self):
        from .personalizacion import crear_wizard_personalizacion
        if self.demo or self.closed:return
        if self._personalize_wizard is not None:
            self._personalize_wizard.show();self._personalize_wizard.raise_();self._personalize_wizard.activateWindow();return
        if self._personalize_loading:return
        self._personalize_loading=True
        estado={'perfil':None,'apariencia':None,'error':None,'pendientes':2}
        def _resolver():
            estado['pendientes']-=1
            if estado['pendientes']>0:return
            self._personalize_loading=False
            if self.closed:return
            if estado['error']:
                self._notificar_personalizacion('Taki',f"No pude cargar tu perfil actual: {estado['error']}",es_error=True);return
            wizard_ref=[None]
            def _guardar_si_abierto(perfil_payload,apariencia_payload,on_done):
                def _cerrado():
                    w=wizard_ref[0]
                    return w is None or self._personalize_wizard is not w or bool(getattr(w,'_taki_cerrado',lambda:False)())
                self.guardar_personalizacion_en_vivo(perfil_payload,apariencia_payload,on_done,cancelado=_cerrado)
            wizard=crear_wizard_personalizacion(
                self.qt,
                perfil_inicial=estado['perfil'] if isinstance(estado['perfil'],dict) else {},
                apariencia_inicial=estado['apariencia'] if isinstance(estado['apariencia'],dict) else {},
                on_guardar=_guardar_si_abierto,
                parent=self.desktop,
                titulo='Personalizar Taki',
                texto_final='Guardar cambios',
            )
            wizard_ref[0]=wizard
            self._personalize_wizard=wizard
            def _al_terminar(resultado):
                self._personalize_wizard=None
                if resultado==self.qt[2].QDialog.DialogCode.Accepted:
                    self._notificar_personalizacion('Taki','Personalización guardada y aplicada en vivo.')
                wizard.deleteLater()
            wizard.finished.connect(_al_terminar)
            wizard.open()
        def _ok(clave,datos):
            estado[clave]=datos;_resolver()
        def _err(mensaje):
            if not estado['error']:estado['error']=mensaje
            _resolver()
        self.json_request('/perfil',lambda d:_ok('perfil',d),on_error=_err)
        self.json_request('/apariencia',lambda d:_ok('apariencia',d),on_error=_err)
    def position_dialog(self):
        from .posicion_isla import ajustar_posicion
        ajustar_posicion(self)
    def show_settings(self):
        # The same settings screen, including voice, is available from either surface.
        self.show_desktop()
        self.page.runJavaScript("if(typeof togglePanelAjustes==='function')togglePanelAjustes(true)")
    def cleanup(self):
        self.closed=True;self.timer.stop()
        wizard=getattr(self,'_personalize_wizard',None);self._personalize_wizard=None
        if wizard is not None:
            try:
                if hasattr(wizard,'forzar_cierre'):wizard.forzar_cierre()
                else:wizard.close()
            except RuntimeError:pass
        stream=getattr(self,'stream',None);self.stream=None
        if stream is not None:
            try:stream.abort()
            except RuntimeError:pass
        self.web.setPage(None);self.page.deleteLater();self.desktop.hide()


def main(argv=None):
    p=argparse.ArgumentParser(description='Taki: escritorio, isla y voz en una aplicación.')
    p.add_argument('--demo',action='store_true');p.add_argument('--background',action='store_true')
    p.add_argument('--view',choices=('escritorio','isla','ambos','fondo'));p.add_argument('--initial-view',choices=('escritorio','isla','ambos','fondo'));p.add_argument('--smoke-test',action='store_true')
    args=p.parse_args(argv)
    if args.smoke_test:
        import tempfile
        from .persistencia import escribir_json_atomico
        qt=desktop_modules();app=qt[2].QApplication.instance() or qt[2].QApplication([])
        if not (BASE_DIR/'assets/isla.html').is_file():raise RuntimeError('Faltan recursos de Taki.')
        with tempfile.TemporaryDirectory(prefix='taki_smoke_') as tmp_dir:
            escribir_json_atomico(Path(tmp_dir)/'smoke.json',{'ok':True})
        from .voz import Voz
        from .voz_config import ServicioVoz
        # El detector de voz va dentro del paquete: sin él, Taki no puede transcribir.
        import numpy as np
        from faster_whisper.vad import get_speech_timestamps
        get_speech_timestamps(np.zeros(16000,dtype=np.float32))
        print('Taki: recursos, Qt, persistencia, voz y reconocimiento disponibles.');return 0
    try:
        qt=desktop_modules();Core=qt[0];app=qt[2].QApplication.instance() or qt[2].QApplication([sys.argv[0]])
        app.setStyleSheet('QDialog,QMenu{background:#222c28;color:#f4f1e9} QDialog QLabel,QDialog QCheckBox{color:#d7dfd6} QDialog QLineEdit,QDialog QSpinBox,QDialog QComboBox{background:#303b34;color:#f4f1e9;padding:8px;border:1px solid #63715f;border-radius:7px} QDialog QPushButton{background:#bfd2b9;color:#243323;border-radius:7px;padding:9px 16px} QMenu::item{padding:7px 20px} QMenu::item:selected{background:#48594d}')
        from PySide6 import QtNetwork
        single=InstanciaUnica(Core,QtNetwork,app,args.demo)
        if not single.acquire(args.view):return 0
        with ExitStack() as stack:
            stack.callback(single.close)
            prefs=PreferenciasEscritorio(DATOS_DIR/'escritorio.json')
            if args.initial_view and not (DATOS_DIR/'escritorio.json').exists() and not args.demo:prefs.actualizar({'vista':args.initial_view})
            if args.view and not args.demo:prefs.actualizar({'vista':args.view})
            if args.demo:
                server=stack.enter_context(DemoServer(BASE_DIR/'assets',full=True));url=server.url;child=None
            else:
                from .primer_inicio import preparar_proveedor
                if not preparar_proveedor(qt):return 0
                from .personalizacion import preparar_personalizacion
                if not preparar_personalizacion(qt):return 0
                child,url=launch_child(['--unificado'],90);stack.callback(stop_child,child)
            controller=ControlEscritorio(url,prefs,single,args.demo,args.view,args.background)
            return run_desktop(qt,url,0,child,controller=controller)
    except (RuntimeError,ValueError,OSError) as exc:
        try:
            import traceback
            traceback.print_exc(file=sys.stderr)
        except Exception:
            pass
        try:
            qt[2].QMessageBox.critical(None,'Taki',str(exc))
        except Exception:print(f'Taki: {exc}',file=sys.stderr)
        return 1

if __name__=='__main__':raise SystemExit(main())
