"""Utilidades compartidas de normalización, carpetas y persistencia JSON.

Funciones sin contexto del asistente. La detección de plataforma conserva el
comportamiento anterior y no inicia recursos externos.
"""
from __future__ import annotations

import platform
import unicodedata
from pathlib import Path
from ..persistencia import DatosIlegibles, escribir_json_atomico, leer_lista_json

ES_WINDOWS = platform.system() == "Windows"


def _norm(texto: str) -> str:
    nfkd = unicodedata.normalize("NFKD", texto.lower())
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def _leer_json_lista(ruta: Path) -> list[dict]:
    """Lista para mostrar: si el archivo no se puede leer ahora, se ve vacía."""
    try:
        return leer_lista_json(ruta)
    except DatosIlegibles:
        return []


def _leer_json_lista_para_editar(ruta: Path) -> list[dict]:
    """Lista que se va a volver a guardar: falla antes que perder datos existentes."""
    return leer_lista_json(ruta)


def _guardar_json_lista(ruta: Path, items: list[dict]) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    escribir_json_atomico(ruta, items)


def _carpetas_usuario() -> dict[str, Path]:
    home = Path.home()
    candidatos = {
        "descargas": [home / "Descargas", home / "Downloads"],
        "documentos": [home / "Documentos", home / "Documents"],
        "escritorio": [home / "Escritorio", home / "Desktop"],
        "imagenes": [home / "Imágenes", home / "Imagenes", home / "Pictures"],
        "musica": [home / "Música", home / "Musica", home / "Music"],
        "videos": [home / "Vídeos", home / "Videos"],
    }
    encontradas: dict[str, Path] = {}
    for clave, rutas in candidatos.items():
        for p in rutas:
            if p.exists() and p.is_dir():
                encontradas[clave] = p
                break
    return encontradas
