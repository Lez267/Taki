"""Perfil inicial opcional, separado de memoria, secretos y permisos."""
import json, re, threading
from .persistencia import escribir_json_atomico

TRATOS_VALIDOS = ('neutro', 'femenino', 'masculino')
TONOS_VALIDOS = ('natural', 'cercano', 'formal')
ESTILOS_ACCION_VALIDOS = ('completo', 'breve')

DEFAULT = {
    'nombre_usuario': '',
    'nombre_asistente': 'Taki',
    'trato_usuario': 'neutro',
    'tono': 'natural',
    'respuestas_acciones': 'completo',
    'gustos_musicales': '',
    'intereses': '',
    'saludo_inicio': 'Hola {nombre}. Soy {asistente}, estaré aquí cuando me necesites.',
    'saludar_inicio': True,
}


SALUDOS_PREDEFINIDOS = {
    'cercano': 'Hola {nombre}. Soy {asistente}, estaré aquí cuando me necesites.',
    'breve': 'Hola {nombre}, ¿en qué te ayudo?',
    'discreto': '{asistente} listo.',
}


def detectar_saludo_predefinido(texto: str) -> str:
    limpio = str(texto or '').strip()
    if not limpio:
        return 'cercano'
    for clave, plantilla in SALUDOS_PREDEFINIDOS.items():
        if limpio == plantilla:
            return clave
    if limpio in (
        'Hola {nombre}. Soy {asistente}, aquí cuando me necesites.',
        'Hola {nombre}. Soy {asistente}, estoy aquí cuando me necesites.',
    ):
        return 'cercano'
    return 'personalizado'


def render_saludo(template, nombre, asistente):
    return template.replace('{nombre}', nombre or 'de nuevo').replace('{asistente}', asistente)


class PerfilPersonal:
    def __init__(self, ruta):
        self.ruta = ruta
        self._lock = threading.RLock()
        self._datos = dict(DEFAULT)
        try:
            data = json.loads(ruta.read_text(encoding='utf-8'))
            self.validar(data)
            self._datos.update(data)
        except (OSError, ValueError, TypeError):
            pass

    @staticmethod
    def validar(data):
        if not isinstance(data, dict) or set(data) - set(DEFAULT):
            raise ValueError('Perfil no válido.')
        for key, limit in [
            ('nombre_usuario', 60),
            ('nombre_asistente', 32),
            ('gustos_musicales', 500),
            ('intereses', 400),
            ('saludo_inicio', 300),
        ]:
            if key in data and (not isinstance(data[key], str) or len(data[key]) > limit or any(ord(ch) < 32 for ch in data[key])):
                raise ValueError('Revisa el texto del perfil.')
        if 'nombre_asistente' in data and not re.fullmatch(r'[^\W\d_]+(?: [^\W\d_]+){0,2}', data['nombre_asistente'].strip(), re.UNICODE):
            raise ValueError('El nombre de activación debe tener de una a tres palabras, solo letras.')
        if 'trato_usuario' in data and data['trato_usuario'] not in TRATOS_VALIDOS:
            raise ValueError('Elige un trato válido: neutro, femenino o masculino.')
        if 'tono' in data and data['tono'] not in TONOS_VALIDOS:
            raise ValueError('Elige un tono válido: natural, cercano o formal.')
        if 'respuestas_acciones' in data and data['respuestas_acciones'] not in ESTILOS_ACCION_VALIDOS:
            raise ValueError('Elige respuestas completas o breves al ejecutar acciones.')
        if 'saludar_inicio' in data and type(data['saludar_inicio']) is not bool:
            raise ValueError('Elige si deseas escuchar el saludo.')

    def actualizar(self, data):
        self.validar(data)
        with self._lock:
            nuevo = {**self._datos, **data}
            escribir_json_atomico(self.ruta, nuevo)
            self._datos = nuevo
            return self.serializar()

    def serializar(self):
        with self._lock:
            return dict(self._datos)


def recopilar_y_validar_personalizacion(perfil_datos: dict, apariencia_datos: dict) -> tuple[dict, dict]:
    """Valida los datos de perfil y apariencia del asistente sin persistir en disco."""
    from .apariencia import Apariencia

    perfil_limpio = dict(perfil_datos)
    apariencia_limpia = dict(apariencia_datos)
    PerfilPersonal.validar(perfil_limpio)
    Apariencia.validar(apariencia_limpia)
    return perfil_limpio, apariencia_limpia


def crear_wizard_personalizacion(
    qt,
    *,
    perfil_inicial: dict,
    apariencia_inicial: dict,
    on_guardar,
    parent=None,
    titulo: str = 'Bienvenido a Taki',
    texto_final: str = 'Guardar y empezar',
):
    """Construye el asistente de personalización separando formulario/validación del guardado.

    `on_guardar(perfil_datos, apariencia_datos, on_done)` recibe los payloads validados
    y un callback `on_done(ok: bool, mensaje: str = '', parcial: bool = False)` que puede
    invocarse de forma síncrona (arranque inicial) o asíncrona (HTTP en vivo desde bandeja).
    """
    from .apariencia import DEFAULT as APARIENCIA_DEFAULT

    data = {**DEFAULT, **(perfil_inicial or {})}
    ap_data = {**APARIENCIA_DEFAULT, **(apariencia_inicial or {})}

    Core, Gui, Widgets, *_ = qt
    wizard = Widgets.QWizard(parent)
    wizard.setWindowTitle(titulo)
    wizard.setMinimumSize(640, 520)
    wizard.setWizardStyle(Widgets.QWizard.WizardStyle.ModernStyle)
    wizard.setOption(Widgets.QWizard.WizardOption.NoBackButtonOnStartPage, True)
    wizard.setButtonText(Widgets.QWizard.WizardButton.NextButton, 'Continuar  →')
    wizard.setButtonText(Widgets.QWizard.WizardButton.BackButton, '←  Atrás')
    wizard.setButtonText(Widgets.QWizard.WizardButton.FinishButton, texto_final)
    wizard.setButtonText(Widgets.QWizard.WizardButton.CancelButton, 'Cancelar')
    wizard.setStyleSheet("""
        QWizard, QWizardPage {
            background: #141518;
            color: #eef1f5;
            font-family: 'Plus Jakarta Sans', 'Segoe UI', system-ui, sans-serif;
            font-size: 13px;
        }
        QLabel { color: #c7cdd6; }
        QLabel#wiz-kicker {
            color: #4d9eff;
            font-size: 11px;
            font-weight: 700;
            letter-spacing: 1.2px;
        }
        QLabel#wiz-title {
            color: #f5f7fa;
            font-size: 21px;
            font-weight: 700;
        }
        QLabel#wiz-sub {
            color: #9ba3af;
            font-size: 12.5px;
            margin-bottom: 6px;
        }
        QLabel#wiz-hint {
            color: #7d8592;
            font-size: 11.5px;
        }
        QLabel#wiz-field {
            color: #dde2ea;
            font-size: 12.5px;
            font-weight: 600;
            margin-top: 6px;
        }
        QLabel#wiz-error {
            background: rgba(239, 68, 68, 0.14);
            color: #fecaca;
            border: 1px solid rgba(248, 113, 113, 0.35);
            border-radius: 10px;
            padding: 9px 12px;
            font-size: 12px;
        }
        QLabel#wiz-error[state="warn"] {
            background: rgba(245, 158, 11, 0.14);
            color: #fde68a;
            border: 1px solid rgba(251, 191, 36, 0.38);
        }
        QLabel#wiz-error[state="info"] {
            background: rgba(59, 130, 246, 0.14);
            color: #bfdbfe;
            border: 1px solid rgba(96, 165, 250, 0.35);
        }
        QFrame#wiz-card {
            background: #1d1f24;
            border: 1px solid rgba(255,255,255,0.09);
            border-radius: 14px;
        }
        QLineEdit, QComboBox {
            background: #1d1f24;
            color: #f5f7fa;
            padding: 10px 13px;
            border: 1px solid rgba(255,255,255,0.13);
            border-radius: 10px;
            font-size: 13px;
        }
        QLineEdit:focus, QComboBox:focus {
            border: 1.5px solid #1d74f5;
            background: #22252c;
        }
        QComboBox QAbstractItemView {
            background: #1d1f24;
            color: #f5f7fa;
            selection-background-color: #1d74f5;
            border: 1px solid rgba(255,255,255,0.12);
        }
        QPushButton {
            background: #252830;
            color: #eef1f5;
            padding: 9px 18px;
            border: 1px solid rgba(255,255,255,0.12);
            border-radius: 10px;
            font-weight: 600;
        }
        QPushButton:hover { background: #2f333d; }
        QPushButton:disabled { opacity: 0.55; }
        QPushButton#pill {
            background: #1d1f24;
            color: #aeb5c0;
            padding: 9px 14px;
            border: 1px solid rgba(255,255,255,0.11);
            border-radius: 10px;
            font-weight: 600;
        }
        QPushButton#pill:checked {
            background: #1d74f5;
            color: #ffffff;
            border-color: #3e9efb;
        }
        QCheckBox {
            color: #dde2ea;
            spacing: 9px;
            font-weight: 500;
            margin-top: 6px;
        }
        QCheckBox::indicator {
            width: 18px; height: 18px; border-radius: 5px;
            border: 1px solid rgba(255,255,255,0.22); background: #1d1f24;
        }
        QCheckBox::indicator:checked {
            background: #1d74f5; border-color: #3e9efb;
        }
        QLabel#wiz-preview {
            color: #e9eef6;
            font-size: 14px;
            font-weight: 500;
            padding: 2px 0;
        }
    """)

    def make_page(step_txt, heading, subtitle):
        p = Widgets.QWizardPage()
        lay = Widgets.QVBoxLayout(p)
        lay.setContentsMargins(24, 18, 24, 14)
        lay.setSpacing(10)
        kicker = Widgets.QLabel(step_txt)
        kicker.setObjectName('wiz-kicker')
        t = Widgets.QLabel(heading)
        t.setObjectName('wiz-title')
        s = Widgets.QLabel(subtitle)
        s.setObjectName('wiz-sub')
        s.setWordWrap(True)
        lay.addWidget(kicker)
        lay.addWidget(t)
        lay.addWidget(s)
        wizard.addPage(p)
        return p, lay

    def field_lbl(txt):
        lbl = Widgets.QLabel(txt)
        lbl.setObjectName('wiz-field')
        return lbl

    def pill_group(options, current_val):
        row = Widgets.QHBoxLayout()
        row.setSpacing(8)
        grp = Widgets.QButtonGroup(wizard)
        grp.setExclusive(True)
        buttons = {}
        for val, label in options:
            btn = Widgets.QPushButton(label)
            btn.setObjectName('pill')
            btn.setCheckable(True)
            btn.setChecked(val == current_val)
            grp.addButton(btn)
            row.addWidget(btn)
            buttons[val] = btn
        return row, buttons

    # ==================== PASO 1: SOBRE TI Y TAKI ====================
    _, p1 = make_page(
        'PASO 1 DE 3  ·  CONOCERNOS',
        'Hagamos Taki realmente tuyo',
        'Cuéntame cómo llamarte y cómo prefieres que conversemos. Todo esto lo puedes ajustar cuando quieras.',
    )
    p1.addWidget(field_lbl('¿Cómo te gustaría que te llame?'))
    user = Widgets.QLineEdit(data['nombre_usuario'])
    user.setMaxLength(60)
    user.setPlaceholderText('Tu nombre o apodo (ej. Alex, Sofía, Lez…)')
    user.setObjectName('profile-user')
    p1.addWidget(user)

    p1.addWidget(field_lbl('¿Cómo prefieres que me dirija a ti?'))
    trato_row, trato_btns = pill_group(
        [('neutro', 'Neutro'), ('femenino', 'Como mujer (ella)'), ('masculino', 'Como hombre (él)')],
        data.get('trato_usuario', 'neutro'),
    )
    p1.addLayout(trato_row)

    p1.addWidget(field_lbl('¿Qué estilo de conversación prefieres?'))
    tono_row, tono_btns = pill_group(
        [('natural', 'Natural'), ('cercano', 'Cercano y amigable'), ('formal', 'Directo y formal')],
        data.get('tono', 'natural'),
    )
    p1.addLayout(tono_row)

    p1.addWidget(field_lbl('¿Con qué palabra me llamarás por voz?'))
    assistant = Widgets.QLineEdit(data['nombre_asistente'])
    assistant.setMaxLength(32)
    assistant.setPlaceholderText('Taki')
    assistant.setObjectName('profile-assistant')
    p1.addWidget(assistant)
    hint1 = Widgets.QLabel('Por defecto dices «Taki» para hablarle por voz, pero puedes escribir el nombre que te resulte más cómodo.')
    hint1.setObjectName('wiz-hint')
    hint1.setWordWrap(True)
    p1.addWidget(hint1)
    p1.addStretch(1)

    # ==================== PASO 2: GUSTOS, INTERESES Y ESTILO ====================
    _, p2 = make_page(
        'PASO 2 DE 3  ·  GUSTOS Y DISEÑO',
        'Tu música y apariencia favorita',
        'Opcional: sirve para que Taki entienda mejor tus artistas y abra con tu diseño favorito. Todo queda guardado solo en tu equipo.',
    )
    p2.addWidget(field_lbl('¿Qué artistas o géneros escuchas más? (opcional)'))
    tastes = Widgets.QLineEdit(data['gustos_musicales'])
    tastes.setMaxLength(500)
    tastes.setPlaceholderText('Ej. Álvaro Díaz, indie, pop, rock…')
    p2.addWidget(tastes)

    p2.addWidget(field_lbl('¿Qué temas o pasatiempos te interesan? (opcional)'))
    interests = Widgets.QLineEdit(data.get('intereses', ''))
    interests.setMaxLength(400)
    interests.setPlaceholderText('Ej. diseño, cine, programación, videojuegos…')
    p2.addWidget(interests)

    p2.addWidget(field_lbl('Elige el diseño visual con el que quieres empezar'))
    estilo_row, estilo_btns = pill_group(
        [('studio', 'Hoshi'), ('astryx', 'Suisei'), ('liquid', 'Kagami'), ('apple', 'Sora'), ('material3', 'Iro'), ('doodles', 'Washi')],
        ap_data.get('estilo', 'astryx'),
    )
    p2.addLayout(estilo_row)

    tema_row, tema_btns = pill_group(
        [('dark', 'Modo oscuro'), ('light', 'Modo claro')],
        ap_data.get('tema', 'dark'),
    )
    p2.addLayout(tema_row)

    note2 = Widgets.QLabel('Podrás cambiar el diseño, los colores y las voces en español en cualquier momento desde Ajustes.')
    note2.setObjectName('wiz-hint')
    note2.setWordWrap(True)
    p2.addWidget(note2)
    p2.addStretch(1)

    # ==================== PASO 3: SALUDO AL ABRIR ====================
    _, p3 = make_page(
        'PASO 3 DE 3  ·  SALUDO AL INICIAR',
        '¿Cómo quieres que te reciba Taki?',
        'Elige un estilo de bienvenida (usará tu nombre automáticamente) o escribe tu propia frase normal.',
    )
    modo_inicial = detectar_saludo_predefinido(data.get('saludo_inicio', ''))
    p3.addWidget(field_lbl('Estilo de saludo'))
    saludo_row, saludo_btns = pill_group(
        [
            ('cercano', 'Amigable'),
            ('breve', 'Breve'),
            ('discreto', 'Muy corto'),
            ('personalizado', 'Mi propia frase'),
        ],
        modo_inicial,
    )
    p3.addLayout(saludo_row)

    custom_lbl = field_lbl('Escribe la frase exacta que quieres escuchar')
    p3.addWidget(custom_lbl)
    text = Widgets.QLineEdit('' if modo_inicial != 'personalizado' else data.get('saludo_inicio', ''))
    text.setMaxLength(300)
    text.setPlaceholderText('Ej. ¿Qué onda? Listo para empezar.')
    text.setObjectName('profile-greeting')
    p3.addWidget(text)

    speak = Widgets.QCheckBox('Escuchar este saludo en voz alta al abrir Taki')
    speak.setChecked(bool(data['saludar_inicio']))
    p3.addWidget(speak)

    card = Widgets.QFrame()
    card.setObjectName('wiz-card')
    card_lay = Widgets.QVBoxLayout(card)
    card_lay.setContentsMargins(16, 14, 16, 14)
    card_lay.setSpacing(4)
    prev_k = Widgets.QLabel('ASÍ TE SALUDARÁ')
    prev_k.setObjectName('wiz-kicker')
    preview = Widgets.QLabel()
    preview.setObjectName('wiz-preview')
    preview.setWordWrap(True)
    card_lay.addWidget(prev_k)
    card_lay.addWidget(preview)
    p3.addWidget(card)

    status_lbl = Widgets.QLabel('')
    status_lbl.setObjectName('wiz-error')
    status_lbl.setWordWrap(True)
    status_lbl.setVisible(False)
    p3.addWidget(status_lbl)
    p3.addStretch(1)

    def picked(btns, fallback):
        return next((k for k, b in btns.items() if b.isChecked()), fallback)

    def saludo_efectivo():
        modo = picked(saludo_btns, 'cercano')
        if modo in SALUDOS_PREDEFINIDOS:
            return SALUDOS_PREDEFINIDOS[modo]
        propio = text.text().strip()
        return propio or SALUDOS_PREDEFINIDOS['cercano']

    def update_preview():
        es_custom = picked(saludo_btns, 'cercano') == 'personalizado'
        custom_lbl.setVisible(es_custom)
        text.setVisible(es_custom)
        preview.setText(f'«{render_saludo(saludo_efectivo(), user.text().strip(), assistant.text().strip() or "Taki")}»')

    def show_status(message: str, state: str = 'error'):
        status_lbl.setProperty('state', state)
        status_lbl.style().unpolish(status_lbl)
        status_lbl.style().polish(status_lbl)
        status_lbl.setText(message)
        status_lbl.setVisible(bool(message))

    for b in saludo_btns.values():
        b.clicked.connect(update_preview)
    text.textChanged.connect(update_preview)
    user.textChanged.connect(update_preview)
    assistant.textChanged.connect(update_preview)
    wizard.currentIdChanged.connect(update_preview)
    update_preview()

    old_accept = wizard.accept
    old_reject = wizard.reject
    old_close_event = wizard.closeEvent
    estado_wizard = {'guardando': False, 'cerrado': False, 'forzar_cierre': False}

    def _marcar_cerrado(*_args):
        estado_wizard['cerrado'] = True

    wizard.finished.connect(_marcar_cerrado)

    def _set_guardando(activo: bool):
        estado_wizard['guardando'] = activo
        for btn_id in (
            Widgets.QWizard.WizardButton.FinishButton,
            Widgets.QWizard.WizardButton.BackButton,
            Widgets.QWizard.WizardButton.CancelButton,
        ):
            btn = wizard.button(btn_id)
            if btn is not None:
                btn.setEnabled(not activo)

    def _reject_seguro():
        if estado_wizard['guardando'] and not estado_wizard['forzar_cierre']:
            show_status(
                'Guardando cambios en Taki… Espera a que termine (los cambios ya enviados no se deshacen).',
                'info',
            )
            return
        estado_wizard['cerrado'] = True
        old_reject()

    def _close_event_seguro(event):
        if estado_wizard['guardando'] and not estado_wizard['forzar_cierre']:
            show_status(
                'Guardando cambios en Taki… Espera a que termine (los cambios ya enviados no se deshacen).',
                'info',
            )
            event.ignore()
            return
        estado_wizard['cerrado'] = True
        old_close_event(event)

    def _forzar_cierre():
        estado_wizard['forzar_cierre'] = True
        estado_wizard['cerrado'] = True
        old_reject()

    wizard.reject = _reject_seguro
    wizard.closeEvent = _close_event_seguro
    wizard.forzar_cierre = _forzar_cierre
    wizard._taki_cerrado = lambda: bool(estado_wizard['cerrado'])

    def _recopilar_formulario():
        perfil_payload = {
            'nombre_usuario': user.text().strip(),
            'nombre_asistente': assistant.text().strip() or 'Taki',
            'trato_usuario': picked(trato_btns, 'neutro'),
            'tono': picked(tono_btns, 'natural'),
            'gustos_musicales': tastes.text().strip(),
            'intereses': interests.text().strip(),
            'saludo_inicio': saludo_efectivo(),
            'saludar_inicio': speak.isChecked(),
        }
        apariencia_payload = {
            'estilo': picked(estilo_btns, 'astryx'),
            'tema': picked(tema_btns, 'dark'),
        }
        return recopilar_y_validar_personalizacion(perfil_payload, apariencia_payload)

    def save():
        if estado_wizard['guardando'] or estado_wizard['cerrado']:
            return
        try:
            perfil_payload, apariencia_payload = _recopilar_formulario()
        except ValueError as exc:
            show_status(str(exc), 'error')
            return

        _set_guardando(True)
        show_status('Guardando cambios…', 'info')

        def on_done(ok: bool, mensaje: str = '', parcial: bool = False):
            if estado_wizard['cerrado']:
                return
            _set_guardando(False)
            if ok:
                show_status('', 'info')
                old_accept()
                return
            show_status(
                mensaje or 'No se pudieron guardar los cambios. Revisa tus datos e inténtalo de nuevo.',
                'warn' if parcial else 'error',
            )

        try:
            on_guardar(perfil_payload, apariencia_payload, on_done)
        except Exception as exc:
            on_done(False, str(exc), False)

    wizard.accept = save
    return wizard


def preparar_personalizacion(
    qt,
    force: bool = False,
    *,
    datos_iniciales: dict | None = None,
    apariencia_inicial: dict | None = None,
    on_guardar=None,
    parent=None,
):
    """Asistente de personalización inicial (escritura local antes de arrancar el motor) o con callback inyectado."""
    if on_guardar is not None:
        wizard = crear_wizard_personalizacion(
            qt,
            perfil_inicial=datos_iniciales or dict(DEFAULT),
            apariencia_inicial=apariencia_inicial or {},
            on_guardar=on_guardar,
            parent=parent,
        )
        return wizard.exec() == qt[2].QDialog.DialogCode.Accepted

    from .rutas import DATOS_DIR
    from .config import cargar_config
    from .apariencia import Apariencia

    perfil = PerfilPersonal(DATOS_DIR / 'personalizacion.json')
    if perfil.ruta.exists() and not force:
        return True
    cfg = cargar_config()
    data = perfil.serializar()
    if not perfil.ruta.exists():
        data.update(nombre_usuario=cfg.user_name, nombre_asistente=cfg.wake_word.capitalize())
    apariencia = Apariencia(DATOS_DIR / 'apariencia.json')
    ap_data = apariencia.serializar()

    def guardar_local(perfil_payload, apariencia_payload, on_done):
        try:
            perfil.actualizar(perfil_payload)
        except (ValueError, OSError) as exc:
            on_done(False, str(exc), False)
            return
        try:
            apariencia.actualizar(apariencia_payload)
        except (ValueError, OSError) as exc:
            on_done(
                False,
                f'Tu perfil se guardó, pero no se pudo guardar la apariencia: {exc}. Puedes reintentar o ajustarlo después.',
                True,
            )
            return
        on_done(True, '', False)

    wizard = crear_wizard_personalizacion(
        qt,
        perfil_inicial=data,
        apariencia_inicial=ap_data,
        on_guardar=guardar_local,
        parent=parent,
    )
    return wizard.exec() == qt[2].QDialog.DialogCode.Accepted
