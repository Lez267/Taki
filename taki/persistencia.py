"""Escritura JSON sin dejar archivos parcialmente escritos."""
from __future__ import annotations
import json
import os
import tempfile
from datetime import datetime
from pathlib import Path


class DatosIlegibles(OSError):
    """El archivo existe pero ahora no se puede leer; sobrescribirlo perdería su contenido."""


def leer_lista_json(ruta: Path) -> list:
    """Lee una lista JSON distinguiendo «no existe» de «dañado» y de «ilegible».

    Un archivo dañado se aparta con otro nombre para poder recuperarlo a mano.
    """
    ruta = Path(ruta)
    try:
        contenido = ruta.read_bytes()
    except FileNotFoundError:
        return []
    except OSError as exc:
        raise DatosIlegibles(f"No se pudo leer {ruta.name}: {exc.strerror or exc}") from exc
    try:
        datos = json.loads(contenido.decode('utf-8'))
        if isinstance(datos, list):
            return datos
    except ValueError:
        pass
    if contenido.strip():
        apartar_archivo_danado(ruta)
    return []


def apartar_archivo_danado(ruta: Path) -> Path:
    """Renombra el archivo a «nombre.danado-fecha» sin pisar copias anteriores."""
    base = f"{ruta.name}.danado-{datetime.now():%Y%m%d-%H%M%S}"
    destino, n = ruta.with_name(base), 1
    while destino.exists():
        destino, n = ruta.with_name(f"{base}-{n}"), n + 1
    try:
        ruta.rename(destino)
    except OSError as exc:
        raise DatosIlegibles(f"No se pudo apartar {ruta.name}, que está dañado: {exc.strerror or exc}") from exc
    return destino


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
