"""Clima de una ciudad explícita: consultas de solo lectura y caché visual asíncrona."""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime
import json
import math
from pathlib import Path
import threading
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .persistencia import escribir_json_atomico


def validar_ciudad(datos):
    if not isinstance(datos, dict) or set(datos) != {'ciudad'}:
        raise ValueError('Indica únicamente la ciudad')
    ciudad = datos['ciudad']
    if not isinstance(ciudad, str) or not ciudad.strip() or len(ciudad) > 200 or any(ord(c) < 32 for c in ciudad):
        raise ValueError('Escribe una ciudad válida de hasta 200 caracteres')
    return ciudad.strip()


def _get_json(url):
    solicitud = Request(url, headers={'User-Agent': 'Taki/1.0', 'Accept': 'application/json'})
    with urlopen(solicitud, timeout=8) as respuesta:
        raw = respuesta.read(1024 * 1024 + 1)
    if len(raw) > 1024 * 1024:
        raise ValueError('La respuesta del clima es demasiado grande')
    datos = json.loads(raw.decode('utf-8'))
    if not isinstance(datos, dict):
        raise ValueError('Respuesta del clima no válida')
    return datos


def _numero(valor):
    return valor if type(valor) in (int, float) and math.isfinite(valor) else None


def _fecha(valor):
    if not isinstance(valor, str):
        return None
    try:
        return datetime.fromisoformat(valor)
    except ValueError:
        return None


class ClienteClima:
    def __init__(self, get_json=None):
        self.get_json = get_json or _get_json

    def consultar(self, ciudad):
        ciudad = validar_ciudad({'ciudad': ciudad})
        geo = self.get_json('https://geocoding-api.open-meteo.com/v1/search?' + urlencode({
            'name': ciudad, 'count': 1, 'language': 'es', 'format': 'json'}))
        resultados = geo.get('results') if isinstance(geo, dict) else None
        if not isinstance(resultados, list) or not resultados or not isinstance(resultados[0], dict):
            raise ValueError('Ciudad no encontrada. Prueba con otro nombre de ciudad.')
        lugar = resultados[0]
        latitud, longitud = _numero(lugar.get('latitude')), _numero(lugar.get('longitude'))
        if latitud is None or longitud is None or not -90 <= latitud <= 90 or not -180 <= longitud <= 180:
            raise ValueError('La ciudad no tiene coordenadas válidas')
        calidad_aire = None
        try:
            aire = self.get_json('https://air-quality-api.open-meteo.com/v1/air-quality?' + urlencode({
                'latitude': latitud, 'longitude': longitud, 'timezone': 'auto',
                'current': 'us_aqi,european_aqi,pm2_5,pm10,ozone,nitrogen_dioxide'}))
            ac = aire.get('current') if isinstance(aire, dict) else None
            if isinstance(ac, dict):
                aqi_us = _numero(ac.get('us_aqi'))
                aqi_eu = _numero(ac.get('european_aqi'))
                if aqi_us is not None or aqi_eu is not None:
                    calidad_aire = {
                        'aqi': aqi_us,
                        'aqi_eu': aqi_eu,
                        'pm25': _numero(ac.get('pm2_5')),
                        'pm10': _numero(ac.get('pm10')),
                        'ozono': _numero(ac.get('ozone')),
                        'no2': _numero(ac.get('nitrogen_dioxide')),
                    }
        except Exception:
            calidad_aire = None
        respuesta = self.get_json('https://api.open-meteo.com/v1/forecast?' + urlencode({
            'latitude': latitud, 'longitude': longitud, 'timezone': 'auto', 'forecast_days': 7,
            'current': 'temperature_2m,apparent_temperature,relative_humidity_2m,dew_point_2m,wind_speed_10m,wind_direction_10m,wind_gusts_10m,weather_code,is_day,surface_pressure,cloud_cover,visibility,precipitation',
            'hourly': 'temperature_2m,weather_code,precipitation_probability,is_day,wind_speed_10m',
            'daily': 'weather_code,temperature_2m_max,temperature_2m_min,apparent_temperature_max,apparent_temperature_min,sunrise,sunset,uv_index_max,daylight_duration,precipitation_probability_max,precipitation_sum,wind_speed_10m_max,wind_direction_10m_dominant',
            'temperature_unit': 'celsius', 'wind_speed_unit': 'kmh'}))
        actual = respuesta.get('current') if isinstance(respuesta, dict) else None
        if not isinstance(actual, dict) or _numero(actual.get('temperature_2m')) is None or _fecha(actual.get('time')) is None:
            raise ValueError('El servicio devolvió datos del clima incompletos')
        ahora = _fecha(actual['time'])
        diario = respuesta.get('daily')
        diario = diario if isinstance(diario, dict) else {}
        fechas = diario.get('time')
        indice = 0
        if isinstance(fechas, list):
            try:
                indice = fechas.index(ahora.date().isoformat())
            except ValueError:
                indice = -1

        def dia(clave, es_fecha=False):
            valores = diario.get(clave)
            valor = valores[indice] if isinstance(valores, list) and 0 <= indice < len(valores) else None
            if es_fecha:
                return valor if _fecha(valor) else None
            return _numero(valor)

        horas = []
        horas_por_dia = {}
        horario = respuesta.get('hourly')
        tiene_viento_h = isinstance(horario, dict) and isinstance(horario.get('wind_speed_10m'), list)
        if isinstance(horario, dict) and isinstance(horario.get('time'), list):
            for i, hora in enumerate(horario['time']):
                fecha = _fecha(hora)
                if fecha is None or fecha.tzinfo != ahora.tzinfo:
                    continue
                def valor(clave):
                    valores = horario.get(clave)
                    return _numero(valores[i]) if isinstance(valores, list) and i < len(valores) else None
                valores_dia = horario.get('is_day')
                es_dia = valores_dia[i] if isinstance(valores_dia, list) and i < len(valores_dia) else None
                item_h = {'hora': hora, 'temperatura': valor('temperature_2m'),
                          'codigo': valor('weather_code'), 'lluvia': valor('precipitation_probability'),
                          'es_dia': bool(es_dia) if type(es_dia) in (int, bool) and es_dia in (0, 1) else None}
                if tiene_viento_h:
                    item_h['viento'] = valor('wind_speed_10m')
                horas_por_dia.setdefault(fecha.date().isoformat(), []).append(item_h)
                if fecha > ahora and len(horas) < 24:
                    horas.append(item_h)

        dias = []
        if isinstance(fechas, list):
            inicio_d = max(0, indice) if indice >= 0 else 0
            for j in range(inicio_d, min(len(fechas), inicio_d + 7)):
                def dval(clave):
                    vals = diario.get(clave)
                    return _numero(vals[j]) if isinstance(vals, list) and j < len(vals) else None
                def dfecha(clave):
                    vals = diario.get(clave)
                    v = vals[j] if isinstance(vals, list) and j < len(vals) else None
                    return v if _fecha(v) else None
                fecha_d = fechas[j]
                dias.append({
                    'fecha': fecha_d,
                    'codigo': dval('weather_code'),
                    'maxima': dval('temperature_2m_max'),
                    'minima': dval('temperature_2m_min'),
                    'sensacion_max': dval('apparent_temperature_max'),
                    'sensacion_min': dval('apparent_temperature_min'),
                    'lluvia_prob': dval('precipitation_probability_max'),
                    'lluvia_mm': dval('precipitation_sum'),
                    'viento_max': dval('wind_speed_10m_max'),
                    'viento_dir': dval('wind_direction_10m_dominant'),
                    'uv': dval('uv_index_max'),
                    'amanecer': dfecha('sunrise'),
                    'atardecer': dfecha('sunset'),
                    'duracion_dia': dval('daylight_duration'),
                    'horas': horas_por_dia.get(fecha_d, []),
                })

        vis_m = _numero(actual.get('visibility'))
        nombre = ', '.join(dict.fromkeys(v for k in ('name', 'admin1', 'country')
                                        if isinstance(v := lugar.get(k), str) and v.strip())) or ciudad
        return {'ciudad': nombre, 'temperatura': _numero(actual.get('temperature_2m')),
                'sensacion': _numero(actual.get('apparent_temperature')),
                'humedad': _numero(actual.get('relative_humidity_2m')),
                'punto_rocio': _numero(actual.get('dew_point_2m')),
                'viento': _numero(actual.get('wind_speed_10m')),
                'viento_dir': _numero(actual.get('wind_direction_10m')),
                'rafagas': _numero(actual.get('wind_gusts_10m')),
                'codigo': _numero(actual.get('weather_code')),
                'es_dia': bool(actual['is_day']) if type(actual.get('is_day')) in (int, bool) and actual['is_day'] in (0, 1) else None,
                'maxima': dia('temperature_2m_max'), 'minima': dia('temperature_2m_min'),
                'zona_horaria': respuesta.get('timezone') if isinstance(respuesta.get('timezone'), str) else None,
                'actualizado': actual['time'], 'horas': horas, 'dias': dias,
                'amanecer': dia('sunrise', True), 'atardecer': dia('sunset', True),
                'uv': dia('uv_index_max'), 'presion': _numero(actual.get('surface_pressure')),
                'duracion_dia': dia('daylight_duration'),
                'nubosidad': _numero(actual.get('cloud_cover')),
                'visibilidad_km': round(vis_m / 1000, 1) if vis_m is not None else None,
                'precipitacion': _numero(actual.get('precipitation')),
                'calidad_aire': calidad_aire}


class ServicioClima:
    """Un solo trabajador bajo demanda. Las lecturas nunca acceden a la red."""
    def __init__(self, cliente=None, permitido=lambda: True, ruta: Path | None = None):
        self.cliente = cliente or ClienteClima()
        self.permitido = permitido
        self.ruta = Path(ruta) if ruta is not None else None
        self._lock = threading.Lock()
        self._thread = None
        self._cerrado = False
        self._datos = None
        self._cargando = False
        self._error = ''
        self._ciudad = None
        self._ciudad_guardada = self._leer_ciudad_guardada()
        self._vence = 0.0

    def _leer_ciudad_guardada(self) -> str:
        if self.ruta is None:
            return ''
        try:
            raw = json.loads(self.ruta.read_text(encoding='utf-8'))
            return validar_ciudad({'ciudad': raw.get('ciudad', '')}) if isinstance(raw, dict) else ''
        except (OSError, ValueError, TypeError):
            return ''

    def _guardar_ciudad(self, ciudad: str) -> None:
        self._ciudad_guardada = ciudad
        if self.ruta is None:
            return
        try:
            escribir_json_atomico(self.ruta, {'ciudad': ciudad})
        except OSError:
            pass

    def cargar_guardada(self):
        """Precarga al iniciar la última ciudad guardada explícitamente por el usuario."""
        ciudad = self._ciudad_guardada
        if not ciudad or not self.permitido():
            return None
        try:
            return self.solicitar({'ciudad': ciudad})
        except ValueError:
            return None

    def _estado(self):
        return {
            'datos': deepcopy(self._datos),
            'cargando': self._cargando,
            'error': self._error,
            'ciudad_guardada': self._ciudad_guardada,
        }

    def estado(self):
        with self._lock:
            return self._estado()

    def solicitar(self, datos):
        ciudad = validar_ciudad(datos)
        with self._lock:
            error = ('El servicio del clima está cerrado' if self._cerrado else
                     'Activa Internet en los ajustes para consultar el clima' if not self.permitido() else '')
            if error:
                self._error = error
                return {**self._estado(), 'ok': False}
            if self._cargando:
                return {**self._estado(), 'ok': False, 'error': 'Hay una consulta del clima en curso'}
            if ciudad.casefold() == self._ciudad and self._datos is not None and time.monotonic() < self._vence:
                self._error = ''
                return {**self._estado(), 'ok': True}
            self._cargando, self._error = True, ''
            self._thread = threading.Thread(target=self._consultar, args=(ciudad,), daemon=True, name='taki-clima-visual')
            self._thread.start()
            return {**self._estado(), 'ok': True}

    def _consultar(self, ciudad):
        try:
            # Un cierre o cambio de permiso antes de arrancar el hilo evita la consulta.
            with self._lock:
                if self._cerrado or not self.permitido():
                    self._cargando = False
                    if not self._cerrado:
                        self._error = 'Internet está desactivado'
                    return
            datos = self.cliente.consultar(ciudad)
            error = ''
        except Exception as exc:
            datos, error = None, f'No pude consultar el clima: {exc}'
        with self._lock:
            if not self._cerrado:
                if datos is not None:
                    self._datos, self._ciudad = datos, ciudad.casefold()
                    self._guardar_ciudad(ciudad)
                    self._vence = time.monotonic() + 12 * 60
                self._error, self._cargando = error, False

    def cerrar(self):
        with self._lock:
            self._cerrado = True
            self._cargando = False
