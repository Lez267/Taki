"""Identificación de quien usa la API local del motor.

Escuchar solo en 127.0.0.1 no basta: cualquier programa del equipo puede
conectarse ahí. Cada motor crea una clave aleatoria al arrancar y solo atiende
a quien la presenta. Este módulo usa únicamente la biblioteca estándar.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
from pathlib import Path
from typing import Optional

from .rutas import DATOS_DIR

CABECERA = "X-Taki-Isla-Token"
VARIABLE = "TAKI_ISLA_TOKEN"
CLAVE_FILE = DATOS_DIR / "acceso.txt"
_RETO = re.compile(r"[0-9a-f]{32,64}\Z")


def recoger_clave_del_dueno() -> str:
    """Toma la clave que entregó la ventana que inició el motor.

    Se quita del entorno para que no la hereden las aplicaciones que abre Taki.
    """
    return os.environ.pop(VARIABLE, "")


def coincide(recibida: str | None, clave: str) -> bool:
    if not recibida or not clave:
        return False
    return hmac.compare_digest(recibida.encode("utf-8", "replace"), clave.encode("utf-8"))


def crear_reto() -> str:
    return secrets.token_hex(16)


def probar(clave: str, puerto: int, reto: str) -> str:
    """Demuestra que se conoce la clave sin enviarla.

    Incluye el puerto para que la respuesta de un motor no sirva para otro.
    """
    if not clave or not _RETO.match(reto):
        return ""
    return hmac.new(clave.encode("utf-8"), f"taki:{puerto}:{reto}".encode("ascii"), hashlib.sha256).hexdigest()


def guardar_clave(clave: str, ruta: Optional[Path] = None) -> None:
    """Deja la clave donde solo la lee este usuario (atajo global y ``--url``)."""
    ruta = ruta or CLAVE_FILE
    temporal = ruta.with_name(f"{ruta.name}.{secrets.token_hex(4)}.tmp")
    try:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        # Se crea ya privada: nunca existe un instante en que otro usuario pueda leerla.
        with open(os.open(temporal, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="ascii") as archivo:
            archivo.write(clave)
        os.replace(temporal, ruta)
    except (OSError, ValueError):
        temporal.unlink(missing_ok=True)


def leer_clave(ruta: Optional[Path] = None) -> str:
    try:
        return (ruta or CLAVE_FILE).read_text(encoding="ascii").strip()
    except (OSError, ValueError):
        return ""


def borrar_clave(clave: str, ruta: Optional[Path] = None) -> None:
    """Quita la clave al cerrar, salvo que ya pertenezca a otro motor."""
    ruta = ruta or CLAVE_FILE
    if coincide(leer_clave(ruta), clave):
        try:
            ruta.unlink(missing_ok=True)
        except OSError:
            pass
