"""Preferencias compartidas por el motor y sus dos interfaces."""
import json, threading
from pathlib import Path
from .persistencia import escribir_json_atomico

DEFAULT={
    'vista':'isla','activacion':'atajo','respuesta_en':'ambos',
    'mostrar_al_escuchar':True,'iniciar_minimizado':False,'cerrar_al_clic_fuera':False,
    'pantalla':0,'posicion':'centrada','posicion_x':0,'posicion_y':12,
    'microfono':'','microfono_ganancia':100,'microfono_sensibilidad':50,
    'oido_perfil':'auto','cancelacion_eco':False,'atenuacion_escucha':20,
    'confirmacion_rapida':'sonido',
}

class PreferenciasEscritorio:
    def __init__(self,ruta: Path):
        self.ruta=ruta;self._lock=threading.RLock();self._opciones=dict(DEFAULT)
        try:
            data=json.loads(ruta.read_text(encoding='utf-8'));self.validar(data);self._opciones.update(data)
        except (OSError,ValueError,TypeError):pass
    @staticmethod
    def validar(data):
        if not isinstance(data,dict) or set(data)-set(DEFAULT):raise ValueError('Preferencias de escritorio no válidas.')
        if 'vista' in data and data['vista'] not in ('escritorio','isla','ambos','fondo'):raise ValueError('Elige escritorio, isla, ambos o segundo plano.')
        if 'activacion' in data and data['activacion'] not in ('voz','atajo','apagado'):raise ValueError('Elige activación por voz, atajo o micrófono apagado.')
        if 'respuesta_en' in data and data['respuesta_en'] not in ('ambos','isla','escritorio'):raise ValueError('Elige dónde mostrar respuestas: ambos, isla o escritorio.')
        if 'posicion' in data and data['posicion'] not in ('centrada','manual'):raise ValueError('Elige posición centrada o manual.')
        for key,limit in [('pantalla',31),('posicion_x',32767),('posicion_y',32767)]:
            if key in data and (type(data[key]) is not int or not 0<=data[key]<=limit):raise ValueError('La posición debe estar dentro de los límites de pantalla.')
        if 'microfono' in data and (not isinstance(data['microfono'],str) or len(data['microfono'])>160):
            raise ValueError('Nombre de micrófono no válido.')
        if 'microfono_ganancia' in data and (type(data['microfono_ganancia']) is not int or not 50<=data['microfono_ganancia']<=250):
            raise ValueError('La ganancia debe estar entre 50% y 250%.')
        if 'microfono_sensibilidad' in data and (type(data['microfono_sensibilidad']) is not int or not 10<=data['microfono_sensibilidad']<=100):
            raise ValueError('La sensibilidad debe estar entre 10% y 100%.')
        if 'oido_perfil' in data and data['oido_perfil'] not in ('auto','ligero','equilibrado','preciso'):
            raise ValueError('Elige perfil de oído automático, ligero, equilibrado o preciso.')
        if 'atenuacion_escucha' in data and (type(data['atenuacion_escucha']) is not int or not 0<=data['atenuacion_escucha']<=100):
            raise ValueError('El volumen al escucharte debe estar entre 0% (pausar) y 100%.')
        if 'confirmacion_rapida' in data and data['confirmacion_rapida'] not in ('sonido','voz','silencio'):
            raise ValueError('Elige cómo confirmar acciones rápidas: sonido, voz o silencio.')
        for key in ('mostrar_al_escuchar','iniciar_minimizado','cerrar_al_clic_fuera','cancelacion_eco'):
            if key in data and type(data[key]) is not bool:raise ValueError('Las opciones deben estar activadas o desactivadas.')
    def actualizar(self,data):
        self.validar(data)
        with self._lock:
            nuevos={**self._opciones,**data};escribir_json_atomico(self.ruta,nuevos);self._opciones=nuevos
            return self.serializar()
    def serializar(self):
        with self._lock:return dict(self._opciones)
