"""Fachada pública de herramientas multiplataforma (Linux y Windows).

Implementaciones en taki.acciones; esta interfaz conserva las firmas para la IA,
el estado compartido, su ciclo de vida y el registro de permisos.
"""
from __future__ import annotations

import threading
import webbrowser
from pathlib import Path
from typing import Callable
import psutil
from .ajustes import Ajustes
from .calendario import GoogleCalendarClient
from .config import Config
from .memoria import Memoria
from .notificaciones import NotificadorCelular
from .acciones import musica, web, sistema, archivos, temporizadores, productividad, proactividad, comun
from .acciones.capturas import capturar_pantalla


class Herramientas:
    """Fachada: construye recursos, conserva el contexto y registra herramientas protegidas."""

    def __init__(
        self,
        cfg: Config,
        memoria: Memoria,
        on_aviso: Callable[[str], None],
        ajustes: Ajustes | None = None,
        on_cambio_ajustes: Callable[[], None] | None = None,
    ):
        self.cfg = cfg
        self.permisos = None
        self.servicio_notch = None
        self.memoria = memoria
        self.on_aviso = on_aviso
        self.on_clima_visual: Callable[[str], None] | None = None
        self.on_agenda_visual: Callable[[], None] | None = None
        self.ajustes = ajustes or Ajustes(cfg.ajustes_path)
        self.on_cambio_ajustes = on_cambio_ajustes
        self.notificador = NotificadorCelular(cfg)
        self.calendario = GoogleCalendarClient(cfg)
        self._timers: list[threading.Timer] = []
        self._ubicacion_cache: tuple[str, float, float] | None = None
        self._datos_lock = threading.Lock()
        self._stop_event = threading.Event()
        self.modo_no_molestar: bool = self.ajustes.activo("modo_no_molestar")
        self._bateria_avisada: bool = False
        self._hilo_recordatorios = threading.Thread(target=self._loop_recordatorios, daemon=True)
        self._hilo_recordatorios.start()

    def cancelar_temporizadores(self) -> None:
        self._stop_event.set()
        for t in self._timers:
            t.cancel()
        self._timers.clear()

    def _avisar_proactivo(self, mensaje: str, titulo: str = "Taki", celular: bool = True) -> None:
        """Emite un aviso proactivo respetando Ajustes (avisos al celular y Modo No Molestar)."""
        return proactividad._avisar_proactivo(self, mensaje, titulo, celular)

    @staticmethod
    def _norm(texto: str) -> str:
        return comun._norm(texto)

    def _leer_json_lista(self, ruta: Path) -> list[dict]:
        return comun._leer_json_lista(ruta)

    def _leer_json_lista_para_editar(self, ruta: Path) -> list[dict]:
        return comun._leer_json_lista_para_editar(ruta)

    def _guardar_json_lista(self, ruta: Path, items: list[dict]) -> None:
        return comun._guardar_json_lista(ruta, items)

    def _loop_recordatorios(self) -> None:
        """Vigila recordatorios (pre-aviso 10 min, insistencia cada 5 min hasta confirmar) y batería baja."""
        return proactividad._loop_recordatorios(self)

    @staticmethod
    def _carpetas_usuario() -> dict[str, Path]:
        return comun._carpetas_usuario()

    def info_sistema(self) -> str:
        """Devuelve la fecha y hora actual, uso de CPU, temperatura, memoria RAM, disco, GPU y batería."""
        return sistema.info_sistema(self)

    def controlar_volumen(self, accion: str, porcentaje: int = 0) -> str:
        """Controla el volumen del sistema (Linux o Windows).

        Args:
            accion: 'subir', 'bajar', 'poner', 'silenciar' o 'activar_sonido'.
            porcentaje: Nivel de volumen (0 a 100) cuando accion='poner', o incremento/decremento (default 10).
        """
        return musica.controlar_volumen(self, accion, porcentaje)

    def controlar_musica(self, accion: str) -> str:
        """Controla la reproducción multimedia (Spotify, navegador, reproductores) en Linux o Windows.

        Args:
            accion: 'pausar', 'reproducir', 'alternar', 'siguiente', 'anterior' o 'estado'.
        """
        return musica.controlar_musica(self, accion)

    def abrir_sitio_o_app(self, destino: str) -> str:
        """Abre una aplicación conocida o una URL en el navegador (Linux o Windows).

        Args:
            destino: Nombre ('youtube', 'spotify', 'google', 'gmail', 'whatsapp', 'archivos', 'calculadora', 'configuracion') o una URL que empiece con https://.
        """
        return sistema.abrir_sitio_o_app(self, destino)

    def buscar_youtube(self, busqueda: str) -> str:
        """Busca en YouTube un nombre o título en texto normal, sin codificar URLs.

        Args:
            busqueda: Artista, canción o consulta con sus acentos originales.
        """
        return musica.buscar_youtube(self, busqueda)

    def reproducir_youtube(self, busqueda: str) -> str:
        """Busca un video oficial real (verificando catálogo musical si es canción) y pide reproducirlo en YouTube. Solo confirma reproducción si pudo comprobarla.

        Args:
            busqueda: Canción, artista (idealmente 'Artista - Canción') o enlace de YouTube, nunca una URL codificada.
        """
        return musica.reproducir_youtube(self, busqueda)

    def buscar_cancion(self, consulta: str) -> str:
        """Verifica en catálogos musicales reales (Deezer / iTunes) el nombre exacto de una canción, artista, álbum y duración.

        Úsala cuando quieras confirmar datos de una canción o artista, o cuando el dictado de voz llegue con errores fonéticos o solo un fragmento del título antes de reproducirla.

        Args:
            consulta: Nombre aproximado de la canción, artista o colaboración.
        """
        return musica.buscar_cancion(self, consulta)

    def poner_temporizador(self, segundos: int, etiqueta: str = "Temporizador") -> str:
        """Programa un temporizador en segundo plano y avisa con voz al terminar.

        Args:
            segundos: Duración total en segundos (debe ser mayor a 0).
            etiqueta: Nombre o motivo del temporizador (por ejemplo 'café' o 'descanso').
        """
        return temporizadores.poner_temporizador(self, segundos, etiqueta)

    def ver_temporizadores(self) -> str:
        """Lista temporizadores en curso con su identificador y tiempo restante."""
        return temporizadores.ver_temporizadores(self)

    def _controlar_temporizador_notch(self, identificador: str, accion: str, resultado: str) -> str:
        return temporizadores._controlar_temporizador_notch(self, identificador, accion, resultado)

    def pausar_temporizador(self, identificador: str) -> str:
        """Pausa un temporizador por su id o por una etiqueta única.

        Args:
            identificador: Id o etiqueta del temporizador que se desea pausar.
        """
        return temporizadores.pausar_temporizador(self, identificador)

    def reanudar_temporizador(self, identificador: str) -> str:
        """Reanuda un temporizador pausado por su id o por una etiqueta única.

        Args:
            identificador: Id o etiqueta del temporizador que se desea reanudar.
        """
        return temporizadores.reanudar_temporizador(self, identificador)

    def cancelar_temporizador(self, identificador: str) -> str:
        """Cancela un temporizador por su id o por una etiqueta única.

        Args:
            identificador: Id o etiqueta del temporizador que se desea cancelar.
        """
        return temporizadores.cancelar_temporizador(self, identificador)

    def recordar(self, texto: str, categoria: str = "general") -> str:
        """Guarda un dato o preferencia importante sobre el usuario en la memoria permanente.

        Args:
            texto: Dato a recordar en una frase corta.
            categoria: Categoría como 'preferencia', 'proyecto', 'nota' o 'general'.
        """
        return productividad.recordar(self, texto, categoria)

    def olvidar(self, busqueda: str) -> str:
        """Borra recuerdos guardados que coincidan con una palabra clave.

        Args:
            busqueda: Palabra o frase del recuerdo a eliminar.
        """
        return productividad.olvidar(self, busqueda)

    def ver_recuerdos(self) -> str:
        """Muestra todos los recuerdos guardados sobre el usuario."""
        return productividad.ver_recuerdos(self)

    def controlar_domotica(self, dominio: str, servicio: str, entidad_id: str) -> str:
        """Controla un dispositivo inteligente mediante Home Assistant (si está configurado en .env).

        Args:
            dominio: Por ejemplo 'light', 'switch', 'fan', 'climate', 'scene'.
            servicio: Por ejemplo 'turn_on', 'turn_off', 'toggle'.
            entidad_id: Identificador del dispositivo en Home Assistant, por ejemplo 'light.cuarto'.
        """
        return sistema.controlar_domotica(self, dominio, servicio, entidad_id)

    def consultar_clima(self, ciudad: str = "") -> str:
        """Consulta el clima actual y el pronóstico de hoy en tiempo real.

        Args:
            ciudad: Nombre de la ciudad (por ejemplo 'Ciudad de México' o 'Madrid'). Si se deja vacío, detecta automáticamente la ubicación aproximada del usuario.
        """
        return web.consultar_clima(self, ciudad)

    def buscar_en_internet(self, consulta: str) -> str:
        """Busca información actualizada en internet devolviendo títulos, resúmenes y URLs reales.

        Args:
            consulta: Texto de búsqueda en español o inglés.
        """
        return web.buscar_en_internet(self, consulta)

    def leer_enlace(self, url: str) -> str:
        """Lee el contenido real de cualquier enlace web o video de YouTube (título, canal/artista, duración, descripción, subtítulos o texto del artículo).

        Úsala siempre que el usuario comparta una URL o cuando quieras leer en detalle un enlace encontrado en búsqueda.

        Args:
            url: Enlace completo que empiece por http:// o https://.
        """
        return web.leer_enlace(self, url)

    def investigar_internet(self, tema: str) -> str:
        """Realiza una investigación profunda y verificada en internet usando Google Search en vivo y/o lectura real de múltiples fuentes.

        Úsala para preguntas complejas, noticias recientes, comparativas, lanzamientos, datos técnicos, letras o cualquier tema donde necesites precisión y contexto actualizado.

        Args:
            tema: Pregunta o tema completo a investigar.
        """
        return web.investigar_internet(self, tema)

    def crear_recordatorio(
        self,
        mensaje: str,
        en_minutos: int = 0,
        hora: str = "",
        fecha: str = "",
        avisar_celular: bool = True,
    ) -> str:
        """Crea un recordatorio persistente (sobrevive reinicios) con aviso por voz y opcionalmente al celular.

        Args:
            mensaje: Qué recordar (por ejemplo 'sacar la ropa' o 'llamar al dentista').
            en_minutos: Minutos a partir de ahora (por ejemplo 30). Úsalo si el usuario dijo 'en X minutos' o 'en X horas'.
            hora: Hora exacta en formato 24h 'HH:MM' (por ejemplo '20:30' o '09:00'). Úsalo si dio una hora concreta.
            fecha: Fecha opcional 'YYYY-MM-DD'. Si se omite y la hora ya pasó hoy, se programa para mañana.
            avisar_celular: Si True, también envía mensaje al celular (WhatsApp/Telegram/ntfy si está configurado).
        """
        return productividad.crear_recordatorio(self, mensaje, en_minutos, hora, fecha, avisar_celular)

    def ver_recordatorios(self) -> str:
        """Lista todos los recordatorios pendientes."""
        return productividad.ver_recordatorios(self)

    def confirmar_recordatorio(self, busqueda: str = "") -> str:
        """Confirma y marca como completado(s) el o los recordatorios vencidos que estén esperando confirmación.
        Úsalo cuando el usuario diga 'listo', 'ya lo hice', 'confirmado', 'ok', o 'confirma el recordatorio de...'.

        Args:
            busqueda: Palabra clave opcional si quiere confirmar uno específico; si se deja vacío confirma los pendientes vencidos.
        """
        return productividad.confirmar_recordatorio(self, busqueda)

    def tiene_pendientes_confirmacion(self) -> bool:
        return productividad.tiene_pendientes_confirmacion(self)

    def eliminar_recordatorio(self, busqueda: str) -> str:
        """Elimina recordatorios pendientes que coincidan con una palabra clave (o 'todos').

        Args:
            busqueda: Palabra clave del recordatorio a borrar, o 'todos' para limpiar la lista.
        """
        return productividad.eliminar_recordatorio(self, busqueda)

    def guardar_nota(self, titulo: str, contenido: str, agregar: bool = False) -> str:
        """Crea o actualiza una nota rápida guardada en local.

        Args:
            titulo: Título corto de la nota (por ejemplo 'lista del súper' o 'ideas proyecto').
            contenido: Texto de la nota.
            agregar: Si True y la nota ya existe, añade el contenido al final en lugar de reemplazarlo.
        """
        return productividad.guardar_nota(self, titulo, contenido, agregar)

    def leer_notas(self, busqueda: str = "") -> str:
        """Muestra las notas guardadas en local o busca por título o contenido.

        Args:
            busqueda: Palabra clave opcional para filtrar notas. Si se deja vacío lista todas.
        """
        return productividad.leer_notas(self, busqueda)

    def borrar_nota(self, busqueda: str) -> str:
        """Elimina una nota local por título o palabra clave.

        Args:
            busqueda: Título o palabra clave de la nota a borrar.
        """
        return productividad.borrar_nota(self, busqueda)

    def buscar_archivos(self, nombre: str, carpeta: str = "todas", maximo: int = 8) -> str:
        """Busca archivos o carpetas en el equipo del usuario (Descargas, Documentos, Escritorio, etc.).

        Args:
            nombre: Parte del nombre del archivo o extensión (por ejemplo 'factura', '.pdf', 'alvaro').
            carpeta: 'todas', 'descargas', 'documentos', 'escritorio', 'imagenes', 'musica' o 'videos'.
            maximo: Número máximo de resultados a devolver (entre 1 y 15).
        """
        return archivos.buscar_archivos(self, nombre, carpeta, maximo)

    def abrir_en_explorador(self, ruta_o_nombre: str, mostrar_carpeta: bool = False) -> str:
        """Abre un archivo o muestra su carpeta en el explorador de archivos (Linux o Windows).

        Args:
            ruta_o_nombre: Ruta completa dentro del usuario o nombre corto de carpeta ('descargas', 'documentos', 'escritorio') o archivo a buscar.
            mostrar_carpeta: Si True abre la carpeta contenedora y selecciona el archivo en el explorador.
        """
        return archivos.abrir_en_explorador(self, ruta_o_nombre, mostrar_carpeta)

    def enviar_aviso_celular(self, mensaje: str) -> str:
        """Envía un mensaje directo al celular del usuario (WhatsApp, Telegram o ntfy según .env).

        Args:
            mensaje: Texto del aviso a enviar al teléfono.
        """
        return productividad.enviar_aviso_celular(self, mensaje)

    def vigilar_descargas(self, etiqueta: str = "descarga") -> str:
        """Vigila la carpeta de Descargas en segundo plano y avisa por voz y al celular cuando termine la descarga activa.

        Args:
            etiqueta: Nombre opcional de lo que se está descargando (por ejemplo 'el juego' o 'el video').
        """
        return archivos.vigilar_descargas(self, etiqueta)

    def leer_portapapeles(self) -> str:
        """Lee el texto que el usuario acaba de copiar al portapapeles (Linux o Windows).
        Úsalo cuando diga 'traduce lo que copié', 'resume el portapapeles', 'revisa lo que copié', etc.
        """
        return sistema.leer_portapapeles(self)

    def escribir_portapapeles(self, texto: str) -> str:
        """Copia un texto al portapapeles del sistema para que el usuario pueda pegarlo con Ctrl+V.

        Args:
            texto: Texto exacto a copiar al portapapeles.
        """
        return sistema.escribir_portapapeles(self, texto)

    def ejecutar_rutina(self, rutina: str) -> str:
        """Ejecuta una rutina o modo preconfigurado con varias acciones a la vez.

        Args:
            rutina: 'buenos_dias' (resumen completo: clima + recordatorios + notas + batería),
                    'estudio' (volumen 35% + música lo-fi + Pomodoro 25 min),
                    'juego' (pausa música + modo no molestar + estado CPU/RAM),
                    'bajo_consumo' (apaga el micrófono continuo para gastar ~0% CPU y quedar solo por Discord / Ctrl+Alt+Espacio),
                    o 'normal' (reactiva el micrófono continuo y los avisos normales).
        """
        clave = self._norm(rutina.strip()).replace(" ", "_")
        if any(k in clave for k in ("buenos_dias", "resumen", "briefing", "dia")):
            clima = self.consultar_clima()
            recs = self.ver_recordatorios()
            notas = self.leer_notas()
            sys_info = self.info_sistema()
            cal_bloque = ""
            if self.ajustes.activo("calendario") and self.calendario.esta_configurado():
                cal_bloque = f"\nGoogle Calendar (hoy):\n{self.calendario.listar_eventos(1)}"
            return (
                f"=== RESUMEN DEL DÍA ===\n"
                f"Sistema: {sys_info}\n"
                f"Clima: {clima}\n"
                f"Recordatorios:\n{recs}{cal_bloque}\n"
                f"Notas:\n{notas}"
            )

        if any(k in clave for k in ("estudio", "estudiar", "pomodoro", "enfoque", "focus")):
            self.modo_no_molestar = False
            self.ajustes.actualizar({"modo_no_molestar": False})
            vol = self.controlar_volumen("poner", 35)
            try:
                webbrowser.open("https://www.youtube.com/watch?v=jfKfPfyJRdk")
            except Exception:
                pass
            pomo = self.poner_temporizador(25 * 60, etiqueta="Pomodoro de estudio")
            return f"Modo estudio activado. {vol} Abrí música lo-fi y {pomo}"

        if any(k in clave for k in ("bajo_consumo", "solo_discord", "solo_atajo", "apagar_micro", "ahorro")):
            self.ajustes.actualizar({"solo_atajo": True})
            if self.on_cambio_ajustes:
                self.on_cambio_ajustes()
            return (
                "Modo bajo consumo activado: apagué el micrófono continuo para gastar casi 0% de CPU. "
                "Seguiré activo por Discord, por la ventana y con el atajo Ctrl+Alt+Espacio."
            )

        if any(k in clave for k in ("juego", "jugar", "gaming", "gamer", "no_molestar")):
            self.modo_no_molestar = True
            self.ajustes.actualizar({"modo_no_molestar": True, "solo_atajo": True})
            if self.on_cambio_ajustes:
                self.on_cambio_ajustes()
            mus = self.controlar_musica("pausar")
            cpu = psutil.cpu_percent(interval=0.2)
            ram = psutil.virtual_memory()
            return (
                f"Modo juego activado: apagué el micrófono continuo y los avisos por voz para no afectar tus FPS "
                f"(seguiré disponible por Discord y con Ctrl+Alt+Espacio). Música: {mus} "
                f"CPU al {cpu:.0f}%, RAM al {ram.percent:.0f}%."
            )

        if any(k in clave for k in ("normal", "desactivar", "salir", "activar_micro", "escucha")):
            self.modo_no_molestar = False
            self.ajustes.actualizar({"modo_no_molestar": False, "solo_atajo": False})
            if self.on_cambio_ajustes:
                self.on_cambio_ajustes()
            return "Modo normal reactivado: volví a encender la escucha continua y los avisos por voz."

        return "Rutinas disponibles: 'buenos_dias', 'estudio', 'juego', 'bajo_consumo' y 'normal'."

    def leer_documento(self, archivo: str, max_paginas: int = 8) -> str:
        """Lee el contenido de un documento local (.pdf, .docx, .txt, .md, código, .csv, .json) dentro de la carpeta del usuario para resumirlo o responder preguntas sobre él.

        Args:
            archivo: Nombre parcial (por ejemplo 'tarea.pdf' o 'apuntes') o ruta completa dentro de tu carpeta de usuario.
            max_paginas: Máximo de páginas a leer si es un PDF (por defecto 8).
        """
        return archivos.leer_documento(self, archivo, max_paginas)

    def abrir_aplicacion(self, nombre: str) -> str:
        """Abre cualquier aplicación instalada común en Linux o Windows (Discord, Steam, VS Code, Chrome, Firefox, OBS, VLC, Telegram, Terminal, etc.).

        Args:
            nombre: Nombre de la aplicación a abrir (por ejemplo 'discord', 'steam', 'code', 'firefox', 'chrome', 'telegram', 'vlc', 'obsidian', 'terminal').
        """
        return sistema.abrir_aplicacion(self, nombre)

    def controlar_energia(self, accion: str, en_minutos: int = 0) -> str:
        """Controla de forma segura el bloqueo, suspensión o apagado programado de la computadora (Linux o Windows).

        Args:
            accion: 'bloquear' (bloquea pantalla), 'suspender' (inmediato o en X minutos),
                    'apagar' (programado en X minutos, mínimo 1 min por seguridad) o 'cancelar_apagado'.
            en_minutos: Minutos de espera antes de apagar o suspender (0 = inmediato para bloquear/suspender).
        """
        return sistema.controlar_energia(self, accion, en_minutos)

    def ver_eventos_calendario(self, dias: int = 3) -> str:
        """Consulta tus eventos reales en Google Calendar (sincronizados con celular y reloj).

        Args:
            dias: Cantidad de días hacia adelante a consultar (por defecto 3; usa 1 para solo hoy).
        """
        return productividad.ver_eventos_calendario(self, dias)

    def crear_evento_calendario(
        self,
        titulo: str,
        fecha: str,
        hora_inicio: str,
        duracion_minutos: int = 60,
        descripcion: str = "",
    ) -> str:
        """Crea una cita real en Google Calendar que se sincroniza con tu celular y reloj.

        Args:
            titulo: Nombre del evento o cita (por ejemplo 'Dentista' o 'Junta de proyecto').
            fecha: Fecha exacta en formato YYYY-MM-DD (usa info_sistema si necesitas saber la fecha de hoy).
            hora_inicio: Hora de inicio en formato 24h HH:MM (por ejemplo '16:30').
            duracion_minutos: Duración en minutos (por defecto 60).
            descripcion: Notas opcionales para la cita.
        """
        return productividad.crear_evento_calendario(self, titulo, fecha, hora_inicio, duracion_minutos, descripcion)

    def obtener_panel_datos(self) -> dict:
        return productividad.obtener_panel_datos(self)

    def accion_panel_datos(self, data: dict) -> dict:
        return productividad.accion_panel_datos(self, data)

    def lista_funciones(self) -> list[Callable]:
        funcs: list[Callable] = [self.info_sistema]
        if self.ajustes.activo("internet"):
            funcs.extend([
                self.consultar_clima,
                self.buscar_en_internet,
                self.leer_enlace,
                self.investigar_internet,
                self.buscar_cancion,
            ])
        if self.ajustes.activo("pc_control"):
            funcs.extend([
                self.controlar_volumen,
                self.controlar_musica,
                self.abrir_sitio_o_app,
                self.abrir_aplicacion,
            ])
        if self.ajustes.activo("pc_control") and self.ajustes.activo("internet"):
            funcs.extend([self.buscar_youtube, self.reproducir_youtube])
        if self.ajustes.activo("energia"):
            funcs.append(self.controlar_energia)
        if self.ajustes.activo("portapapeles"):
            funcs.extend([self.leer_portapapeles, self.escribir_portapapeles])
        if self.ajustes.activo("rutinas"):
            funcs.append(self.ejecutar_rutina)
        if self.ajustes.activo("archivos"):
            funcs.extend([
                self.buscar_archivos,
                self.abrir_en_explorador,
                self.leer_documento,
                self.vigilar_descargas,
            ])
        if self.ajustes.activo("agenda"):
            funcs.extend([
                self.poner_temporizador,
                self.ver_temporizadores,
                self.pausar_temporizador,
                self.reanudar_temporizador,
                self.cancelar_temporizador,
                self.crear_recordatorio,
                self.ver_recordatorios,
                self.confirmar_recordatorio,
                self.eliminar_recordatorio,
                self.guardar_nota,
                self.leer_notas,
                self.borrar_nota,
            ])
        if self.ajustes.activo("calendario") and self.calendario.esta_configurado():
            funcs.extend([
                self.ver_eventos_calendario,
                self.crear_evento_calendario,
            ])
        if self.ajustes.activo("celular"):
            funcs.append(self.enviar_aviso_celular)
        if self.ajustes.activo("memoria"):
            funcs.extend([self.recordar, self.olvidar, self.ver_recuerdos])
        if self.cfg.ha_url and self.cfg.ha_token:
            funcs.append(self.controlar_domotica)
        return [self.permisos.envolver(f) for f in funcs] if self.permisos else funcs
