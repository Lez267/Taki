"""Preferencias visuales locales compartidas entre Escritorio e Isla."""
import json
import re
from pathlib import Path
import threading
from .persistencia import escribir_json_atomico

ESTILOS_VALIDOS = ('studio', 'apple', 'material3', 'doodles', 'astryx', 'liquid')
DEFAULT = {
    'vista': 'esencial',
    'paleta': 'noche',
    'reloj_24h': False,
    'mostrar_musica': True,
    'estilo': 'astryx',
    'tema': 'dark',
    'color': '#1d74f5',
    'intensidad': 75,
    'opacidad': 100,
    'transparencia_modo': 'fondo',
    'transicion_tarjetas': 'deslizar',
    'transicion_texto': True,
}
_HEX_RE = re.compile(r'^#[0-9a-fA-F]{6}$')


class Apariencia:
    def __init__(self, ruta: Path):
        self.ruta = ruta
        self._lock = threading.RLock()
        self._datos = dict(DEFAULT)
        try:
            datos = json.loads(ruta.read_text(encoding='utf-8'))
            self.validar(datos)
            self._datos.update(datos)
        except (OSError, ValueError, TypeError):
            pass

    @staticmethod
    def validar(datos):
        if not isinstance(datos, dict) or set(datos) - DEFAULT.keys():
            raise ValueError('Opciones visuales desconocidas')
        for clave, valor in datos.items():
            if clave == 'vista' and valor not in ('esencial', 'panorama', 'notch'):
                raise ValueError('Vista inválida')
            if clave == 'paleta' and valor not in ('noche', 'aurora', 'amanecer', 'ocaso'):
                raise ValueError('Paleta inválida')
            if clave in ('reloj_24h', 'mostrar_musica', 'transicion_texto') and type(valor) is not bool:
                raise ValueError('Se requiere un booleano')
            if clave == 'estilo' and valor not in ESTILOS_VALIDOS:
                raise ValueError('Estilo visual inválido')
            if clave == 'tema' and valor not in ('dark', 'light'):
                raise ValueError('Tema inválido')
            if clave == 'color' and (not isinstance(valor, str) or not _HEX_RE.match(valor)):
                raise ValueError('Color hexadecimal inválido')
            if clave == 'intensidad' and (type(valor) is not int or not 0 <= valor <= 100):
                raise ValueError('La intensidad debe estar entre 0 y 100')
            if clave == 'opacidad' and (type(valor) is not int or not 35 <= valor <= 100):
                raise ValueError('La opacidad debe estar entre 35 y 100')
            if clave == 'transparencia_modo' and valor not in ('fondo', 'todo'):
                raise ValueError('Modo de transparencia inválido')
            if clave == 'transicion_tarjetas' and valor not in ('deslizar', 'tarjetas_3d'):
                raise ValueError('Transición de tarjetas inválida')

    def serializar(self):
        with self._lock:
            return dict(self._datos)

    def actualizar(self, datos):
        if isinstance(datos, dict) and 'color' in datos and isinstance(datos['color'], str):
            datos = {**datos, 'color': datos['color'].lower()}
        self.validar(datos)
        with self._lock:
            nuevo = {**self._datos, **datos}
            escribir_json_atomico(self.ruta, nuevo)
            self._datos = nuevo
            return dict(nuevo)
