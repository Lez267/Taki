"""Configuración inicial de IA, sin claves dentro del instalador ni del JSON."""
import json,re
from pathlib import Path
from .rutas import DATOS_DIR
from .persistencia import escribir_json_atomico

def leer_proveedor():
    try:
        data=json.loads((DATOS_DIR/'proveedor.json').read_text(encoding='utf-8'))
        validar_proveedor(data);return data
    except (OSError,ValueError,TypeError):return {}

def validar_proveedor(data):
    if not isinstance(data,dict) or set(data)-{'ai_provider','gemini_model','ollama_model','ollama_url'}:raise ValueError('Configuración de IA no válida.')
    if data.get('ai_provider') not in ('gemini','ollama'):raise ValueError('Elige Gemini u Ollama.')
    for name in ('gemini_model','ollama_model'):
        if name in data and (not isinstance(data[name],str) or not re.fullmatch(r'[\w.:-]{1,100}',data[name])):raise ValueError('Nombre de modelo no válido.')
    if 'ollama_url' in data:
        from urllib.parse import urlsplit
        try:u=urlsplit(data['ollama_url']);port=u.port
        except (ValueError,TypeError) as exc:raise ValueError('Dirección de Ollama no válida.') from exc
        if u.scheme!='http' or u.hostname not in ('localhost','127.0.0.1','::1') or not port or u.username or u.password or u.path not in ('','/') or u.query or u.fragment:raise ValueError('Usa una dirección local de Ollama con puerto.')

def almacen_ia():
    from .voz_config import AlmacenCredenciales
    class AlmacenIA(AlmacenCredenciales):
        SERVICIO='Taki'
        SERVICIO_ANTERIOR='Omakase'
        CUENTA='gemini_api_key'
    return AlmacenIA()

def cargar_clave_gemini():
    try:
        return almacen_ia().obtener() or ''
    except Exception:return ''


def estado_proveedor(cfg, *, almacen=None):
    """Devuelve el estado público del proveedor de IA (nunca expone la clave API)."""
    disponible = False
    clave_en_almacen = False
    try:
        alm = almacen if almacen is not None else almacen_ia()
        disponible = True
        clave_en_almacen = bool(alm.obtener())
    except Exception:
        disponible = False
    clave_activa = bool(clave_en_almacen or getattr(cfg, 'gemini_api_key', ''))
    return {
        'ai_provider': getattr(cfg, 'ai_provider', 'gemini') or 'gemini',
        'gemini_model': getattr(cfg, 'gemini_model', 'gemini-3.5-flash-lite') or 'gemini-3.5-flash-lite',
        'ollama_model': getattr(cfg, 'ollama_model', 'qwen2.5:7b') or 'qwen2.5:7b',
        'ollama_url': getattr(cfg, 'ollama_url', 'http://localhost:11434') or 'http://localhost:11434',
        'gemini_clave_guardada': clave_activa,
        'gemini_en_almacen': clave_en_almacen,
        'almacen_disponible': disponible,
    }


def _restaurar_archivo(ruta: Path, contenido_previo: bytes | None) -> None:
    """Restaura proveedor.json a su estado previo o propaga OSError si falla la recuperación."""
    if contenido_previo is None:
        ruta.unlink(missing_ok=True)
    else:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        tmp = ruta.with_suffix(ruta.suffix + '.rollback.tmp')
        tmp.write_bytes(contenido_previo)
        tmp.replace(ruta)


def actualizar_proveedor(data, cfg, *, datos_dir=None, almacen=None):
    """Valida y guarda proveedor/modelos y clave API de forma atómica con rollback."""
    if not isinstance(data, dict):
        raise ValueError('Configuración de IA no válida.')
    permitidos = {
        'ai_provider', 'gemini_model', 'ollama_model', 'ollama_url',
        'gemini_api_key', 'borrar_gemini_key',
    }
    if set(data) - permitidos:
        raise ValueError('Campos desconocidos en la configuración de IA.')

    if 'borrar_gemini_key' in data and type(data['borrar_gemini_key']) is not bool:
        raise ValueError('Opción de borrado de clave no válida.')
    borrar = data.get('borrar_gemini_key') is True

    nueva_clave = data.get('gemini_api_key')
    limpia = ''
    if nueva_clave is not None:
        if not isinstance(nueva_clave, str):
            raise ValueError('La clave API de Gemini debe ser texto.')
        limpia = nueva_clave.strip()
        if limpia and (len(limpia) > 512 or any(c.isspace() or ord(c) < 32 for c in limpia)):
            raise ValueError('Revisa tu clave API de Gemini: pégala completa sin espacios.')
    if borrar and limpia:
        raise ValueError('No puedes guardar y borrar la clave API al mismo tiempo.')

    provider = str(data.get('ai_provider') or getattr(cfg, 'ai_provider', 'gemini')).strip().lower()
    if provider not in ('gemini', 'ollama'):
        raise ValueError('Elige Gemini u Ollama.')

    payload = {'ai_provider': provider}
    g_model = str(data.get('gemini_model', getattr(cfg, 'gemini_model', 'gemini-3.5-flash-lite'))).strip()
    o_model = str(data.get('ollama_model', getattr(cfg, 'ollama_model', 'qwen2.5:7b'))).strip()
    o_url = str(data.get('ollama_url', getattr(cfg, 'ollama_url', 'http://localhost:11434'))).strip().rstrip('/')
    if g_model:
        payload['gemini_model'] = g_model
    if o_model:
        payload['ollama_model'] = o_model
    if o_url:
        payload['ollama_url'] = o_url
    validar_proveedor(payload)

    base_dir = Path(datos_dir) if datos_dir is not None else DATOS_DIR
    ruta_json = base_dir / 'proveedor.json'
    try:
        prev_json_bytes: bytes | None = ruta_json.read_bytes()
    except FileNotFoundError:
        prev_json_bytes = None
    except OSError as exc:
        raise ValueError('No pude respaldar la configuración actual de IA; no se realizaron cambios.') from exc

    # 1. Escribir preferencias no sensibles en disco ANTES de tocar el llavero o memoria.
    try:
        escribir_json_atomico(ruta_json, payload)
    except OSError as exc:
        raise ValueError('No pude guardar la configuración de IA en disco.') from exc

    # 2. Actualizar el llavero seguro; si falla, revertir proveedor.json e informar si la reversión falló.
    def _revertir_o_informar(mensaje_base: str, causa: Exception) -> None:
        try:
            _restaurar_archivo(ruta_json, prev_json_bytes)
        except OSError as rollback_exc:
            raise ValueError(f'{mensaje_base} Además, no pude restaurar el archivo previo de configuración.') from rollback_exc
        raise ValueError(mensaje_base) from causa

    nueva_clave_cfg = None
    if borrar:
        try:
            alm = almacen if almacen is not None else almacen_ia()
            alm.borrar()
        except Exception as exc:
            _revertir_o_informar('No pude borrar la clave del almacén seguro.', exc)
        nueva_clave_cfg = ''
    elif limpia:
        try:
            alm = almacen if almacen is not None else almacen_ia()
            alm.guardar(limpia)
        except Exception as exc:
            _revertir_o_informar('No pude acceder al almacén de credenciales del sistema.', exc)
        nueva_clave_cfg = limpia

    # 3. Solo tras confirmar disco y llavero, actualizar cfg en memoria.
    cfg.ai_provider = provider
    if 'gemini_model' in payload:
        cfg.gemini_model = payload['gemini_model']
    if 'ollama_model' in payload:
        cfg.ollama_model = payload['ollama_model']
    if 'ollama_url' in payload:
        cfg.ollama_url = payload['ollama_url']
    if nueva_clave_cfg is not None:
        cfg.gemini_api_key = nueva_clave_cfg
    return estado_proveedor(cfg, almacen=almacen)


def preparar_proveedor(qt,force=False):
    from .config import cargar_config
    cfg=cargar_config()
    if not force and (cfg.ai_provider=='ollama' or cfg.gemini_api_key):return True
    Core,Gui,Widgets,*_=qt
    dialog=Widgets.QDialog();dialog.setWindowTitle('Conectar inteligencia artificial · Taki');dialog.setMinimumWidth(540)
    dialog.setStyleSheet("""
        QDialog{background:#141518;color:#eef1f5;font-family:'Plus Jakarta Sans','Segoe UI',system-ui,sans-serif;font-size:13px}
        QLabel,QCheckBox{color:#c7cdd6}
        QLineEdit,QComboBox{background:#1d1f24;color:#f5f7fa;padding:10px 13px;border:1px solid rgba(255,255,255,0.13);border-radius:10px}
        QLineEdit:focus,QComboBox:focus{border:1.5px solid #1d74f5;background:#22252c}
        QComboBox QAbstractItemView{background:#1d1f24;color:#f5f7fa;selection-background-color:#1d74f5}
        QPushButton{background:#1d74f5;color:#ffffff;border:none;border-radius:10px;padding:10px 20px;font-weight:600}
        QPushButton:hover{background:#2d82ff}
        QDialogButtonBox{margin-top:16px}
    """)
    layout=Widgets.QVBoxLayout(dialog);layout.setContentsMargins(28,26,28,24);layout.setSpacing(12)
    title=Widgets.QLabel('Conecta el cerebro de Taki');title.setStyleSheet('font-size:24px;font-weight:650;color:#f5f7fa');layout.addWidget(title)
    intro=Widgets.QLabel('Las voces en español ya vienen listas sin configurar nada. Solo elige qué inteligencia artificial usará Taki (puedes cambiarlo después en Ajustes).');intro.setWordWrap(True);layout.addWidget(intro)
    provider=Widgets.QComboBox();provider.addItem('Gemini · gratis con tu clave de Google AI Studio (recomendado)','gemini');provider.addItem('Ollama · 100% local en tu computadora (sin internet)','ollama');provider.setCurrentIndex(1 if cfg.ai_provider=='ollama' else 0)
    layout.addWidget(Widgets.QLabel('¿Cómo quieres que piense Taki?'));layout.addWidget(provider)
    key=Widgets.QLineEdit();key.setEchoMode(Widgets.QLineEdit.EchoMode.Password);key.setPlaceholderText('Pega aquí tu clave API de Gemini (empieza con AIza...)')
    keyLabel=Widgets.QLabel('Tu clave API de Gemini');layout.addWidget(keyLabel);layout.addWidget(key)
    model=Widgets.QLineEdit(cfg.gemini_model);layout.addWidget(Widgets.QLabel('Modelo (puedes dejar el predeterminado)'));layout.addWidget(model)
    ollama=Widgets.QLineEdit(cfg.ollama_url);ollamaLabel=Widgets.QLabel('Dirección local de Ollama');layout.addWidget(ollamaLabel);layout.addWidget(ollama)
    helptext=Widgets.QLabel()
    helptext.setWordWrap(True)
    helptext.setTextFormat(Core.Qt.TextFormat.RichText)
    helptext.setOpenExternalLinks(True)
    helptext.setStyleSheet('color:#aeb6c4;font-size:12px;line-height:1.45')
    layout.addWidget(helptext)
    error=Widgets.QLabel();error.setWordWrap(True);error.setStyleSheet('color:#efc594');layout.addWidget(error)
    def selected():
        g=provider.currentData()=='gemini';key.setVisible(g);keyLabel.setVisible(g);ollama.setVisible(not g);ollamaLabel.setVisible(not g);model.setText(cfg.gemini_model if g else cfg.ollama_model)
        if g:
            helptext.setText(
                '<b>Cómo conseguir tu clave gratis en 30 segundos:</b><br>'
                '1. Abre <a href="https://aistudio.google.com/apikey" style="color:#6ea8ff;">aistudio.google.com/apikey</a> con tu cuenta de Google.<br>'
                '2. Pulsa <b>Create API key</b>, cópiala y pégala arriba.<br>'
                '3. Se guarda cifrada en el almacén de tu sistema y nunca se comparte.'
            )
        else:
            helptext.setText(
                '<b>Usar IA 100% local sin internet:</b><br>'
                '1. Descarga e instala Ollama en <a href="https://ollama.com/download" style="color:#6ea8ff;">ollama.com/download</a>.<br>'
                '2. Ejecuta <code>ollama pull qwen2.5:7b</code> en tu terminal y guarda arriba.'
            )
    provider.currentIndexChanged.connect(selected);selected()
    buttons=Widgets.QDialogButtonBox(Widgets.QDialogButtonBox.StandardButton.Save|Widgets.QDialogButtonBox.StandardButton.Cancel);buttons.button(Widgets.QDialogButtonBox.StandardButton.Save).setText('Guardar y continuar');buttons.button(Widgets.QDialogButtonBox.StandardButton.Cancel).setText('Cancelar');layout.addWidget(buttons)
    def save():
        data={'ai_provider':provider.currentData()}
        data['gemini_model' if data['ai_provider']=='gemini' else 'ollama_model']=model.text().strip()
        if data['ai_provider']=='ollama':data['ollama_url']=ollama.text().strip()
        if data['ai_provider']=='gemini':
            value=key.text().strip()
            if value:
                data['gemini_api_key']=value
            elif not cfg.gemini_api_key:
                error.setText('Pega tu clave API de Gemini o cambia a Ollama local.')
                return
        try:
            actualizar_proveedor(data, cfg)
            key.clear();dialog.accept()
        except (ValueError,OSError) as exc:error.setText(str(exc))
    buttons.accepted.connect(save);buttons.rejected.connect(dialog.reject)
    return dialog.exec()==Widgets.QDialog.DialogCode.Accepted
