"""Estado compartido de la isla: temporizadores persistentes y bandeja local.

El callback recibe únicamente el texto de una alarma que ya está en la bandeja.
La integración debe emitir voz sin volver a publicar ese mismo aviso.
"""
from __future__ import annotations

import json
import logging
import math
import platform
import queue
import re
import shutil
import subprocess
import threading
import time
import uuid
from pathlib import Path
from typing import Callable, Iterable, Iterator

from .persistencia import escribir_json_atomico

_LOG = logging.getLogger(__name__)
_OPCIONES = dict(mostrar_logo=True, mostrar_portada=True, notificaciones_taki=True,
                 notificaciones_apps=False, previsualizar=True, privado=False)
_ACTIVOS = {'activo', 'pausado'}


def _cadena_dbus(texto: str) -> str:
    """Decodifica las cadenas entrecomilladas de dbus-monitor, sin eval."""
    escapes = {'n': '\n', 'r': '\r', 't': '\t', 'b': '\b', 'f': '\f',
               'v': '\v', '\\': '\\', '"': '"'}
    salida = []
    i = 0
    while i < len(texto):
        if texto[i] != '\\' or i + 1 == len(texto):
            salida.append(texto[i])
            i += 1
            continue
        i += 1
        c = texto[i]
        if c == 'x' and re.fullmatch('[0-9a-fA-F]{2}', texto[i + 1:i + 3]):
            salida.append(chr(int(texto[i + 1:i + 3], 16)))
            i += 3
        else:
            salida.append(escapes.get(c, '\\' + c))
            i += 1
    return ''.join(salida)


def _notificaciones_dbus(lineas: Iterable[str]) -> Iterator[tuple[str, str, str]]:
    """Lee solo los primeros argumentos de Notify; admite cadenas multilínea.

    El encabezado delimita mensajes; el contenido nunca se interpreta como código.
    Una notificación malformada o excesiva se descarta antes de ocupar memoria.
    """
    argumentos: list[str] = []
    pendiente: str | None = None
    activo = False
    for linea in lineas:
        if pendiente is None and re.match(r'^(method call|signal|method return|error)\b', linea):
            activo = bool(re.search(r'\bmember=Notify\s*$', linea.rstrip()) and
                          'org.freedesktop.Notifications' in linea and linea.startswith('method call'))
            argumentos = []
            continue
        if not activo:
            continue
        if pendiente is None:
            match = re.match(r'^\s+string "', linea)
            if not match:
                continue
            pendiente = linea[match.end():]
        else:
            pendiente += linea
        if len(pendiente) > 65536:
            pendiente, activo = None, False
            continue
        # La última comilla debe no estar escapada y terminar la línea.
        contenido = pendiente.rstrip('\r\n')
        if not contenido.endswith('"'):
            continue
        barras = len(contenido[:-1]) - len(contenido[:-1].rstrip('\\'))
        if barras % 2:
            continue
        argumentos.append(_cadena_dbus(contenido[:-1]))
        pendiente = None
        if len(argumentos) == 4:  # app_name, app_icon, summary, body
            yield argumentos[0], argumentos[2], argumentos[3]
            activo = False


class ServicioNotch:
    def __init__(self, ruta: str | Path, on_aviso: Callable[[str], None] | None = None,
                 *, reloj: Callable[[], float] = time.time, iniciar: bool = True):
        self.ruta = Path(ruta)
        self.on_aviso = on_aviso
        self._reloj = reloj
        self._iniciar = iniciar
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._hilo: threading.Thread | None = None
        self._cola_alarmas: queue.Queue[tuple[str, str]] = queue.Queue(maxsize=50)
        self._encolados: set[str] = set()
        self._alarma_actual: str | None = None
        self._despertar_alarmas = threading.Event()
        self._hilo_alarmas: threading.Thread | None = None
        self._monitor: subprocess.Popen | None = None
        self._hilo_monitor: threading.Thread | None = None
        self._monitor_error = ''
        self._opciones = dict(_OPCIONES)
        self._avisos: list[dict] = []
        self._temporizadores: list[dict] = []
        self._cargar()
        self._confirmado = self._datos_persistentes()
        if iniciar:
            self._hilo = threading.Thread(target=self._bucle, name='taki-notch', daemon=True)
            self._hilo.start()
            self._sincronizar_monitor()

    def iniciar(self):
        """Inicia tras conectar las herramientas y los callbacks del asistente."""
        with self._lock:
            if self._iniciar or self._stop.is_set():
                return
            self._iniciar = True
            self._hilo = threading.Thread(target=self._bucle, name='taki-notch', daemon=True)
            self._hilo.start()
        self._sincronizar_monitor()

    def _cargar(self):
        try:
            datos = json.loads(self.ruta.read_text(encoding='utf-8'))
        except (OSError, ValueError, TypeError):
            return
        if not isinstance(datos, dict):
            return
        opciones = datos.get('opciones', {})
        if isinstance(opciones, dict):
            if 'notificaciones_taki' not in opciones and type(opciones.get('notificaciones_omakase')) is bool:
                opciones = {**opciones, 'notificaciones_taki': opciones['notificaciones_omakase']}
            self._opciones.update({k: v for k, v in opciones.items() if k in _OPCIONES and type(v) is bool})
        for aviso in datos.get('avisos', []) if isinstance(datos.get('avisos'), list) else []:
            if isinstance(aviso, dict) and isinstance(aviso.get('id'), str):
                self._avisos.append(dict(id=aviso['id'][:100], titulo=str(aviso.get('titulo', ''))[:256],
                    cuerpo=str(aviso.get('cuerpo', ''))[:16384], origen=str(aviso.get('origen', 'Taki'))[:128],
                    creado=aviso.get('creado', 0)))
        self._avisos = self._avisos[-50:]
        for t in datos.get('temporizadores', []) if isinstance(datos.get('temporizadores'), list) else []:
            try:
                if not isinstance(t, dict) or t.get('estado') not in _ACTIVOS | {'terminado', 'cancelado'}:
                    continue
                restante, fin, duracion = float(t['restante']), float(t['fin']), int(t['segundos'])
                if not (0 <= restante <= 86400 and 1 <= duracion <= 86400 and math.isfinite(fin)):
                    continue
                self._temporizadores.append(dict(id=str(t['id'])[:100], etiqueta=str(t['etiqueta'])[:256],
                    segundos=duracion, restante=restante, fin=fin, estado=t['estado'],
                    aviso_pendiente=t.get('aviso_pendiente') is True))
            except (KeyError, ValueError, TypeError, OverflowError):
                continue
        self._temporizadores = self._temporizadores[-100:]

    def _datos_persistentes(self):
        return dict(version=1, opciones=dict(self._opciones),
                    avisos=[dict(a) for a in self._avisos],
                    temporizadores=[dict(t) for t in self._temporizadores])

    def _guardar(self):
        datos = self._datos_persistentes()
        try:
            escribir_json_atomico(self.ruta, datos)
        except Exception:
            self._opciones = dict(self._confirmado['opciones'])
            self._avisos = [dict(a) for a in self._confirmado['avisos']]
            self._temporizadores = [dict(t) for t in self._confirmado['temporizadores']]
            raise
        self._confirmado = datos

    def _publicar(self, titulo, cuerpo, origen):
        es_taki = origen.casefold() == 'taki'
        if not self._opciones['notificaciones_taki' if es_taki else 'notificaciones_apps']:
            return None
        ident = uuid.uuid4().hex
        self._avisos.append(dict(id=ident, titulo=str(titulo)[:256], cuerpo=str(cuerpo)[:16384],
                                 origen=origen[:128], creado=self._reloj()))
        self._avisos = self._avisos[-50:]
        return ident

    def publicar(self, titulo: str, cuerpo: str, origen: str = 'Taki') -> str | None:
        with self._lock:
            if self._stop.is_set():
                return None
            ident = self._publicar(titulo, cuerpo, str(origen))
            if ident:
                self._guardar()
            return ident

    def _vencer(self):
        with self._lock:
            if self._stop.is_set():
                return
            cambio = False
            for t in self._temporizadores:
                if t['estado'] == 'activo' and t['fin'] <= self._reloj():
                    t.update(estado='terminado', restante=0, aviso_pendiente=bool(self.on_aviso))
                    mensaje = f"Atención: terminó tu temporizador de {t['etiqueta']}."
                    self._publicar('Temporizador terminado', mensaje, 'Taki')
                    cambio = True
            if cambio:
                self._guardar()
            self._encolar_alarmas()

    def _encolar_alarmas(self):
        """Reserva y persiste antes de encolar; el excedente queda en el JSON.

        Todos los productores y el consumidor reservan capacidad bajo _lock, por
        lo que put_nowait nunca necesita esperar a la voz ni descartar alarmas.
        """
        pendientes = sorted((t for t in self._temporizadores if t.get('aviso_pendiente')),
                            key=lambda t: t['fin'])
        if not pendientes or not self.on_aviso or self._stop.is_set():
            return
        seleccion = pendientes[:self._cola_alarmas.maxsize - self._cola_alarmas.qsize()]
        if seleccion:
            for t in seleccion:
                t['aviso_pendiente'] = False
            self._guardar()
            for t in seleccion:
                self._cola_alarmas.put_nowait((t['id'], f"Atención: terminó tu temporizador de {t['etiqueta']}."))
                self._encolados.add(t['id'])
        if self._hilo_alarmas is None:
            self._hilo_alarmas = threading.Thread(target=self._emitir_alarmas,
                                                 name='taki-alarmas', daemon=True)
            self._hilo_alarmas.start()
        self._despertar_alarmas.set()

    def _emitir_alarmas(self):
        while not self._stop.is_set():
            self._despertar_alarmas.wait(.25)
            with self._lock:
                if self._stop.is_set():
                    return
                try:
                    ident, mensaje = self._cola_alarmas.get_nowait()
                except queue.Empty:
                    self._despertar_alarmas.clear()
                    # Un fallo de disco al reservar no pierde los pendientes.
                    try:
                        self._encolar_alarmas()
                    except Exception:
                        _LOG.exception('No se pudo reservar la alarma pendiente')
                        self._despertar_alarmas.clear()
                    continue
                self._encolados.discard(ident)
                self._alarma_actual = ident
                callback = self.on_aviso
                try:
                    self._encolar_alarmas()
                except Exception:
                    _LOG.exception('No se pudo reservar la alarma pendiente')
            try:
                if callback:
                    callback(mensaje)
            except Exception:
                _LOG.exception('No se pudo emitir la alarma del temporizador')
            finally:
                with self._lock:
                    self._alarma_actual = None
                self._cola_alarmas.task_done()

    def _capacidad_apps(self):
        sistema = platform.system()
        if sistema == 'Windows':
            detalle = ('La lectura de notificaciones requiere identidad de paquete de Windows y permiso '
                       'UserNotificationListener; esta aplicación clásica no dispone de ese listener.')
            disponible = False
        elif sistema != 'Linux':
            detalle, disponible = 'La lectura de otras aplicaciones no está disponible en este sistema.', False
        elif not shutil.which('dbus-monitor'):
            detalle, disponible = 'No se encontró dbus-monitor para observar las notificaciones de la sesión.', False
        elif self._monitor_error:
            detalle, disponible = self._monitor_error, False
        elif self._monitor and self._monitor.poll() is None:
            detalle, disponible = 'Escuchando avisos de otras aplicaciones en la sesión D-Bus.', True
        elif not self._opciones['notificaciones_apps']:
            detalle, disponible = 'Disponible mediante D-Bus; requiere activar la opción.', True
        elif not self._iniciar:
            detalle, disponible = 'Listener suspendido en esta instancia.', False
        else:
            detalle, disponible = 'Conectando al monitor D-Bus de la sesión.', False
        return dict(disponible=disponible, activo=bool(self._monitor and self._monitor.poll() is None),
                    mensaje=detalle, detalle=detalle)

    def estado(self) -> dict:
        self._vencer()
        with self._lock:
            temporizadores = []
            for t in self._temporizadores:
                item = dict(t)
                if t['estado'] == 'activo':
                    item['restante'] = max(0, math.ceil(t['fin'] - self._reloj()))
                temporizadores.append(item)
            return dict(opciones=dict(self._opciones), avisos=[dict(a) for a in self._avisos],
                        temporizadores=temporizadores,
                        capacidades={'notificaciones_apps': self._capacidad_apps()})

    def actualizar(self, datos: dict) -> dict:
        if not isinstance(datos, dict):
            raise ValueError('Las opciones deben ser un objeto.')
        if any(k not in _OPCIONES or type(v) is not bool for k, v in datos.items()):
            raise ValueError('Opciones desconocidas o valores que no son booleanos.')
        with self._lock:
            self._abierto()
            anteriores = self._opciones
            self._opciones = {**anteriores, **datos}
            try:
                self._guardar()
            except Exception:
                self._opciones = anteriores
                raise
        self._sincronizar_monitor()
        return self.estado()

    def _abierto(self):
        if self._stop.is_set():
            raise ValueError('El servicio Notch está cerrado.')

    def accion(self, datos: dict) -> dict:
        if not isinstance(datos, dict):
            raise ValueError('La acción debe ser un objeto.')
        accion = datos.get('accion', '')
        if accion == 'opciones':
            return self.actualizar(datos.get('opciones', {k: v for k, v in datos.items() if k != 'accion'}))
        self._vencer()
        ident = None
        with self._lock:
            self._abierto()
            if accion == 'crear_temporizador':
                segundos = datos.get('segundos')
                if (isinstance(segundos, bool) or not isinstance(segundos, (int, float)) or
                        not math.isfinite(segundos) or segundos != int(segundos) or not 1 <= segundos <= 86400):
                    raise ValueError('El temporizador debe durar entre 1 segundo y 24 horas.')
                if sum(t['estado'] in _ACTIVOS for t in self._temporizadores) >= 50:
                    raise ValueError('Ya hay 50 temporizadores en curso.')
                protegidos = self._encolados | {self._alarma_actual}
                descartables = [t for t in self._temporizadores if t['estado'] not in _ACTIVOS
                                and not t.get('aviso_pendiente') and t['id'] not in protegidos]
                if len(self._temporizadores) >= 100:
                    if not descartables:
                        raise ValueError('La cola de alarmas está completa. Espera a que terminen los avisos.')
                    self._temporizadores.remove(descartables[0])
                ident = uuid.uuid4().hex
                self._temporizadores.append(dict(id=ident, etiqueta=str(datos.get('etiqueta') or 'Temporizador')[:256],
                    segundos=int(segundos), restante=int(segundos), fin=self._reloj() + segundos, estado='activo'))
                if len(self._temporizadores) > 100:
                    for viejo in list(self._temporizadores):
                        if (viejo['estado'] not in _ACTIVOS and not viejo.get('aviso_pendiente')
                                and viejo['id'] not in protegidos and len(self._temporizadores) > 100):
                            self._temporizadores.remove(viejo)
            elif accion in {'pausar_temporizador', 'reanudar_temporizador', 'cancelar_temporizador'}:
                timer = next((t for t in self._temporizadores if t['id'] == datos.get('id')), None)
                if timer is None:
                    raise ValueError('No se encontró el temporizador.')
                if accion == 'pausar_temporizador' and timer['estado'] == 'activo':
                    timer.update(estado='pausado', restante=max(0, timer['fin'] - self._reloj()))
                elif accion == 'reanudar_temporizador' and timer['estado'] == 'pausado':
                    timer.update(estado='activo', fin=self._reloj() + timer['restante'])
                elif accion == 'cancelar_temporizador' and timer['estado'] in _ACTIVOS:
                    timer.update(estado='cancelado', restante=0)
            elif accion == 'descartar_aviso':
                self._avisos = [a for a in self._avisos if a['id'] != datos.get('id')]
            elif accion == 'vaciar_avisos':
                self._avisos = []
            else:
                raise ValueError('Acción Notch desconocida.')
            self._guardar()
        resultado = self.estado()
        if ident:
            resultado['temporizador_id'] = ident
        return resultado

    def _bucle(self):
        while not self._stop.wait(.25):
            try:
                self._vencer()
            except Exception:
                _LOG.exception('No se pudo actualizar el temporizador')

    def _sincronizar_monitor(self):
        with self._lock:
            if not self._iniciar or self._stop.is_set():
                return
            if not self._opciones['notificaciones_apps']:
                self._detener_monitor()
                self._monitor_error = ''
                return
            if platform.system() != 'Linux' or not shutil.which('dbus-monitor') or self._monitor:
                return
            try:
                self._monitor = subprocess.Popen(['dbus-monitor', '--session',
                    "type='method_call',interface='org.freedesktop.Notifications',member='Notify'"],
                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding='utf-8', errors='replace')
            except OSError as exc:
                self._monitor_error = f'No se pudo iniciar el monitor D-Bus: {exc}'
                return
            proceso = self._monitor
            self._hilo_monitor = threading.Thread(target=self._leer_monitor, args=(proceso,),
                name='taki-notificaciones', daemon=True)
            self._hilo_monitor.start()

    def _leer_monitor(self, proceso):
        try:
            for app, titulo, cuerpo in _notificaciones_dbus(iter(lambda: proceso.stdout.readline(65537), '')):
                with self._lock:
                    if self._stop.is_set() or proceso is not self._monitor or not self._opciones['notificaciones_apps']:
                        break
                    if app.casefold() not in {'taki', 'jarvis'}:
                        self.publicar(titulo, cuerpo, app or 'Aplicación')
        except Exception:
            _LOG.exception('Se interrumpió la lectura de notificaciones D-Bus')
        finally:
            with self._lock:
                if proceso is self._monitor and not self._stop.is_set() and self._opciones['notificaciones_apps']:
                    self._monitor_error = 'El monitor D-Bus terminó; la sesión puede impedir observar notificaciones.'
            if proceso.stdout:
                proceso.stdout.close()

    def _detener_monitor(self):
        proceso, self._monitor = self._monitor, None
        if proceso:
            try:
                proceso.terminate()
                proceso.wait(timeout=1)
            except subprocess.TimeoutExpired:
                proceso.kill()
                proceso.wait(timeout=1)
            except OSError:
                pass

    def cerrar(self):
        self._stop.set()
        self._despertar_alarmas.set()
        with self._lock:
            self._detener_monitor()
            # Las alarmas todavía no emitidas se recuperan al volver a abrir.
            if self._encolados:
                for timer in self._temporizadores:
                    if timer['id'] in self._encolados:
                        timer['aviso_pendiente'] = True
                self._guardar()
                self._encolados.clear()
                while not self._cola_alarmas.empty():
                    self._cola_alarmas.get_nowait()
                    self._cola_alarmas.task_done()
        for hilo in (self._hilo, self._hilo_monitor):
            if hilo and hilo is not threading.current_thread():
                hilo.join(timeout=2)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.cerrar()
