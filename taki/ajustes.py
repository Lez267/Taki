"""Gestión persistente de ajustes y módulos activables/desactivables de Taki."""
from __future__ import annotations

import json
import threading
from pathlib import Path
from .persistencia import escribir_json_atomico

GRUPOS_AJUSTES: list[dict] = [
    {
        "id": "internet",
        "seccion": "Conocimiento",
        "titulo": "Clima y búsqueda web",
        "desc": "Pronóstico en tiempo real y búsquedas en internet",
        "default": True,
    },
    {
        "id": "agenda",
        "seccion": "Productividad",
        "titulo": "Recordatorios, notas y timers",
        "desc": "Agenda persistente, notas locales y temporizadores",
        "default": True,
    },
    {
        "id": "calendario",
        "seccion": "Productividad",
        "titulo": "Google Calendar",
        "desc": "Leer y crear citas sincronizadas con celular y reloj",
        "default": True,
    },
    {
        "id": "memoria",
        "seccion": "Productividad",
        "titulo": "Memoria personal",
        "desc": "Recordar y olvidar datos tuyos en local",
        "default": True,
    },
    {
        "id": "recordar_chat",
        "seccion": "Productividad",
        "titulo": "Recordar conversación",
        "desc": "Guarda la plática reciente para continuarla otro día",
        "default": True,
    },
    {
        "id": "rutinas",
        "seccion": "Productividad",
        "titulo": "Rutinas rápidas",
        "desc": "Buenos días, Modo estudio y Modo juego",
        "default": True,
    },
    {
        "id": "pc_control",
        "seccion": "Computadora",
        "titulo": "Volumen, música y apps",
        "desc": "Subir/bajar volumen, Spotify y abrir programas",
        "default": True,
    },
    {
        "id": "archivos",
        "seccion": "Computadora",
        "titulo": "Archivos, PDFs y descargas",
        "desc": "Buscar en explorador, leer PDF/DOCX y vigilar descargas",
        "default": True,
    },
    {
        "id": "portapapeles",
        "seccion": "Computadora",
        "titulo": "Portapapeles inteligente",
        "desc": "Leer o copiar texto del portapapeles",
        "default": True,
    },
    {
        "id": "energia",
        "seccion": "Computadora",
        "titulo": "Energía y bloqueo",
        "desc": "Bloquear pantalla, suspender o apagar programado",
        "default": True,
    },
    {
        "id": "celular",
        "seccion": "Avisos",
        "titulo": "Avisos al celular",
        "desc": "Enviar mensajes por Discord, Telegram, WhatsApp o ntfy",
        "default": True,
    },
    {
        "id": "proactivo",
        "seccion": "Avisos",
        "titulo": "Alertas proactivas",
        "desc": "Batería menor al 15% y aviso 10 min antes",
        "default": True,
    },
    {
        "id": "confirmar_recordatorios",
        "seccion": "Avisos",
        "titulo": "Insistir hasta confirmar",
        "desc": "Repite recordatorios cada 5 min en PC y Discord hasta que digas 'listo'",
        "default": True,
    },
    {
        "id": "modo_no_molestar",
        "seccion": "Avisos",
        "titulo": "Modo No Molestar",
        "desc": "Silencia avisos automáticos por voz en la PC",
        "default": False,
    },
    {
        "id": "solo_atajo",
        "seccion": "Rendimiento",
        "titulo": "Bajo consumo (Solo atajo / Discord)",
        "desc": "Apaga micrófono continuo (~0% CPU al jugar); usa Ctrl+Alt+Espacio",
        "default": False,
    },
]


class Ajustes:
    def __init__(self, ruta: Path):
        self.ruta = ruta
        self._lock = threading.Lock()
        self._valores: dict[str, bool] = {g["id"]: bool(g["default"]) for g in GRUPOS_AJUSTES}
        self._cargar()

    def _cargar(self) -> None:
        if not self.ruta.exists():
            return
        try:
            data = json.loads(self.ruta.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                for g in GRUPOS_AJUSTES:
                    k = g["id"]
                    if k in data:
                        self._valores[k] = bool(data[k])
        except Exception:
            pass

    def _guardar(self) -> None:
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        escribir_json_atomico(self.ruta, self._valores)

    def activo(self, clave: str) -> bool:
        with self._lock:
            return bool(self._valores.get(clave, True))

    def actualizar(self, cambios: dict[str, bool]) -> dict:
        validas = {g["id"] for g in GRUPOS_AJUSTES}
        with self._lock:
            for k, v in cambios.items():
                if k in validas:
                    self._valores[k] = bool(v)
            self._guardar()
        return self.serializar()

    def serializar(self) -> dict:
        with self._lock:
            valores = dict(self._valores)
        return {
            "valores": valores,
            "grupos": [
                {
                    "id": g["id"],
                    "seccion": g["seccion"],
                    "titulo": g["titulo"],
                    "desc": g["desc"],
                    "activo": valores[g["id"]],
                }
                for g in GRUPOS_AJUSTES
            ],
        }
