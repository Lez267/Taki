"""Autorización local de herramientas; solo el modo se conserva en disco.

Los argumentos aprobados se copian antes de solicitar permiso. Las decisiones
pertenecen a una solicitud concreta, caducan y nunca se reutilizan.
"""
from __future__ import annotations

import copy
import functools
import inspect
import json
import threading
import time
import uuid
from collections import deque
from pathlib import Path
from typing import Callable

from .persistencia import escribir_json_atomico
from .procedencia import Procedencia


SOLO_LECTURA = frozenset({
    'info_sistema', 'ver_recordatorios', 'ver_temporizadores', 'leer_notas', 'ver_recuerdos',
    'consultar_clima', 'buscar_en_internet', 'leer_enlace', 'investigar_internet', 'buscar_cancion',
    'ver_eventos_calendario', 'tiene_pendientes_confirmacion',
})
COTIDIANAS = SOLO_LECTURA | frozenset({
    'controlar_volumen', 'controlar_musica', 'abrir_sitio_o_app',
    'abrir_aplicacion', 'poner_temporizador', 'pausar_temporizador', 'reanudar_temporizador',
    'cancelar_temporizador', 'crear_recordatorio',
    'confirmar_recordatorio', 'guardar_nota', 'recordar', 'buscar_youtube', 'reproducir_youtube',
})
MODOS = frozenset({'consulta', 'supervisado', 'amplio'})


class GestorPermisos:
    """Controla aprobaciones desde un hilo distinto al de las herramientas."""

    def __init__(self, ruta: Path,
                 on_evento: Callable[[str, dict], None] | None = None,
                 timeout: float = 120):
        self.ruta = Path(ruta)
        self.on_evento = on_evento
        self.timeout = max(0.0, float(timeout))
        self.procedencia = Procedencia()
        self._condicion = threading.Condition(threading.RLock())
        self._pendientes: dict[str, dict] = {}
        self._historial: deque[dict] = deque(maxlen=50)
        self._cancelado = False
        self._cerrado = False
        self._generacion = 0
        self._modo = 'supervisado'
        try:
            datos = json.loads(self.ruta.read_text(encoding='utf-8'))
            modo = datos.get('modo') if isinstance(datos, dict) else None
            if isinstance(modo, str) and modo in MODOS:
                self._modo = modo
        except (OSError, ValueError, UnicodeError):
            pass

    @property
    def version(self) -> int:
        with self._condicion:
            return self._generacion

    def vigente(self, version: int, nombre: str = '') -> bool:
        with self._condicion:
            return self._vigente(version) and (self._modo != 'consulta' or nombre in SOLO_LECTURA)

    @property
    def cancelado(self) -> bool:
        with self._condicion:
            return self._cancelado or self._cerrado

    def _vigente(self, generacion: int) -> bool:
        return not (self._cancelado or self._cerrado) and generacion == self._generacion

    def _emitir(self, evento: str, datos: dict) -> bool:
        if self.on_evento is None:
            return evento != 'permiso'
        try:
            self.on_evento(evento, copy.deepcopy(datos))
            return True
        except Exception:
            # Una interfaz que no pudo mostrar la acción no puede autorizarla.
            return False

    @staticmethod
    def _publico(solicitud: dict) -> dict:
        return {clave: copy.deepcopy(solicitud[clave])
                for clave in ('id', 'nombre', 'descripcion', 'argumentos')}

    def _registrar(self, solicitud: dict, estado: str) -> None:
        self._historial.append({**self._publico(solicitud), 'estado': estado})

    def _resolver(self, solicitud: dict, permitir: bool, estado: str) -> None:
        solicitud['decision'] = permitir
        self._pendientes.pop(solicitud['id'], None)
        self._registrar(solicitud, estado)
        self._condicion.notify_all()

    def envolver(self, funcion: Callable) -> Callable:
        """Conserva la firma del proveedor y ejecuta la copia autorizada."""
        firma = inspect.signature(funcion)

        @functools.wraps(funcion)
        def protegida(*args, **kwargs):
            enlace = firma.bind(*args, **kwargs)
            enlace.apply_defaults()
            try:
                enlace.arguments = copy.deepcopy(enlace.arguments)
            except Exception:
                return f'No ejecuté {funcion.__name__}: permiso denegado; argumentos no verificables.'
            with self._condicion:
                generacion = self._generacion
            nombre = funcion.__name__
            denegado = f'No ejecuté {nombre}: permiso denegado, cancelado o vencido.'
            motivo = self.procedencia.motivo(nombre, enlace.arguments)
            descripcion = motivo or (inspect.getdoc(funcion) or '').split('\n\n', 1)[0]
            if not self.solicitar(nombre, enlace.arguments, descripcion, delicada=bool(motivo)):
                if motivo:
                    return f'{denegado} {motivo}. Si hace falta, la persona puede escribirlo en su mensaje.'
                return denegado
            with self._condicion:
                if not self._vigente(generacion):
                    return denegado
            if not self._emitir('ejecutando', {'nombre': nombre, 'argumentos': enlace.arguments}):
                return denegado
            with self._condicion:
                if not self._vigente(generacion):
                    return denegado
                # Revalidar consulta también cubre cambios mientras se mostraba
                # el evento de ejecución, sin mantener el bloqueo durante red.
                if self._modo == 'consulta' and nombre not in SOLO_LECTURA:
                    return denegado
            salida = funcion(*enlace.args, **enlace.kwargs)
            self.procedencia.registrar_resultado(nombre, salida)
            return salida

        return protegida

    def solicitar(self, nombre: str, argumentos: dict, descripcion: str = '', *, delicada: bool = False) -> bool:
        """Espera una única decisión del propietario sobre esta copia exacta.

        ``delicada`` pide permiso también para una herramienta que normalmente no lo
        necesita. En modo consulta, que nunca pregunta, equivale a denegarla.
        """
        try:
            argumentos = copy.deepcopy(argumentos)
        except Exception:
            return False
        with self._condicion:
            if self._cancelado or self._cerrado:
                return False
            generacion = self._generacion
            solicitud = {
                'id': uuid.uuid4().hex, 'nombre': nombre,
                'descripcion': descripcion, 'argumentos': argumentos,
                'decision': None, 'limite': time.monotonic() + self.timeout,
                'generacion': generacion,
            }
            if self._modo == 'consulta':
                permitido = nombre in SOLO_LECTURA and not delicada
                self._registrar(solicitud, 'permitido' if permitido else 'denegado')
                return permitido
            if self._modo == 'amplio' or (nombre in COTIDIANAS and not delicada):
                self._registrar(solicitud, 'permitido')
                return True
            self._pendientes[solicitud['id']] = solicitud
            publico = self._publico(solicitud)
        # La solicitud ya existe antes del callback: la UI puede decidir aquí.
        publicado = self._emitir('permiso', publico)
        with self._condicion:
            if not publicado:
                if solicitud['decision'] is None:
                    self._resolver(solicitud, False, 'error_interfaz')
                return False
            while solicitud['decision'] is None:
                if not self._vigente(generacion):
                    self._resolver(solicitud, False, 'cancelado')
                    break
                restante = solicitud['limite'] - time.monotonic()
                if restante <= 0:
                    self._resolver(solicitud, False, 'vencido')
                    break
                self._condicion.wait(restante)
            return bool(solicitud['decision']) and self._vigente(generacion)

    def serializar(self) -> dict:
        with self._condicion:
            return {'modo': self._modo,
                    'pendientes': [self._publico(s) for s in self._pendientes.values()],
                    'historial': copy.deepcopy(list(self._historial))}

    def decidir(self, id: str, permitir: bool) -> bool:
        """Consume una decisión; rechaza identificadores vencidos o reutilizados."""
        if not isinstance(id, str) or not isinstance(permitir, bool):
            return False
        with self._condicion:
            solicitud = self._pendientes.get(id)
            if solicitud is None:
                return False
            if not self._vigente(solicitud['generacion']):
                self._resolver(solicitud, False, 'cancelado')
                return False
            if time.monotonic() >= solicitud['limite']:
                self._resolver(solicitud, False, 'vencido')
                return False
            self._resolver(solicitud, permitir, 'aprobado' if permitir else 'denegado')
            return True

    def establecer_modo(self, modo: str) -> dict:
        if not isinstance(modo, str) or modo not in MODOS:
            raise ValueError('Modo de permisos inválido.')
        with self._condicion:
            # Publicar el modo solo después de guardarlo correctamente.
            escribir_json_atomico(self.ruta, {'modo': modo})
            self._modo = modo
            if modo == 'consulta':
                for solicitud in list(self._pendientes.values()):
                    self._resolver(solicitud, False, 'cambio_modo')
            return self.serializar()

    def cancelar(self) -> None:
        with self._condicion:
            self._cancelado = True
            self._generacion += 1
            for solicitud in list(self._pendientes.values()):
                self._resolver(solicitud, False, 'cancelado')
            self._condicion.notify_all()

    def iniciar_turno(self) -> None:
        with self._condicion:
            if not self._cerrado:
                self._cancelado = False

    def cerrar(self) -> None:
        with self._condicion:
            self._cerrado = True
            self.cancelar()
