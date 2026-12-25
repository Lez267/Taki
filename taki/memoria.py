"""Memoria persistente compartida por voz, interfaz y canales remotos."""
from __future__ import annotations
import threading
from datetime import datetime
from pathlib import Path
from .persistencia import DatosIlegibles, escribir_json_atomico, leer_lista_json


class Memoria:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._ilegible = ''
        self._items: list[dict] = self._cargar()

    def _cargar(self) -> list[dict]:
        try:
            data = leer_lista_json(self.path)
        except DatosIlegibles as exc:
            self._ilegible = str(exc)
            return []
        self._ilegible = ''
        return [dict(i) for i in data if isinstance(i, dict) and isinstance(i.get('texto'), str) and i['texto'].strip()]

    def _no_editable(self) -> str:
        """Reintenta la lectura pendiente; devuelve el motivo si aún no se puede editar."""
        if self._ilegible:
            self._items = self._cargar()
        return f'No hice ningún cambio para no perder tus datos. {self._ilegible}' if self._ilegible else ''

    def reemplazar(self, items: list[dict]) -> None:
        if not isinstance(items, list) or any(not isinstance(i, dict) or not isinstance(i.get('texto'), str) or not i['texto'].strip() for i in items):
            raise ValueError('La memoria debe contener recuerdos con texto.')
        nuevos = [dict(i) for i in items]
        with self._lock:
            escribir_json_atomico(self.path, nuevos)
            self._items = nuevos
            self._ilegible = ''

    def agregar(self, texto: str, categoria: str = 'general') -> str:
        texto = texto.strip()
        if not texto:
            return 'No había nada que recordar.'
        with self._lock:
            if motivo := self._no_editable():
                return motivo
            for item in self._items:
                if item['texto'].lower() == texto.lower():
                    return f'Ya recordaba eso: {texto}'
            self.reemplazar([*self._items, {'categoria':categoria.strip() or 'general', 'texto':texto, 'fecha':datetime.now().strftime('%Y-%m-%d %H:%M')}])
        return f'Guardado en memoria: {texto}'

    def olvidar(self, busqueda: str) -> str:
        q = busqueda.strip().lower()
        if not q:
            return 'Dime qué quieres que olvide.'
        with self._lock:
            if motivo := self._no_editable():
                return motivo
            nuevos = [i for i in self._items if q not in i['texto'].lower()]
            borrados = len(self._items) - len(nuevos)
            if not borrados:
                return f"No encontré ningún recuerdo relacionado con '{busqueda}'."
            self.reemplazar(nuevos)
        return f'Listo, olvidé {borrados} recuerdo(s).'

    def listar(self) -> list[dict]:
        with self._lock:
            return [dict(i) for i in self._items]

    def resumen_para_prompt(self) -> str:
        items = self.listar()
        if not items:
            return ''
        lineas = [f"- [{i.get('categoria', 'general')}] {i['texto']}" for i in items[-30:]]
        return 'Recuerdos guardados sobre el usuario:\n' + '\n'.join(lineas)
