"""Escritura JSON sin dejar archivos parcialmente escritos."""
from __future__ import annotations
import json
import os
import tempfile
from pathlib import Path


def escribir_json_atomico(ruta: Path, datos: object) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    fd, nombre = tempfile.mkstemp(prefix=f'.{ruta.name}.', suffix='.tmp', dir=ruta.parent)
    temporal = Path(nombre)
    try:
        # En Windows os.fsync() exige un descriptor abierto para escritura; con 'rb' falla con EBADF (Errno 9).
        with os.fdopen(fd, 'w', encoding='utf-8') as archivo:
            fd = -1
            json.dump(datos, archivo, ensure_ascii=False, indent=2)
            archivo.flush()
            os.fsync(archivo.fileno())
        temporal.replace(ruta)
    finally:
        if fd >= 0:
            os.close(fd)
        temporal.unlink(missing_ok=True)
