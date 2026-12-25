"""Resolución segura de aplicaciones de escritorio en Linux.

Solo se consideran aplicaciones las que el sistema publica en su menú mediante
archivos .desktop. Un binario cualquiera del PATH no es una aplicación: abrirlo
sin aprobación permitiría eludir el control de permisos (por ejemplo, poweroff).
"""
from __future__ import annotations

import configparser
import os
import shlex
from pathlib import Path
from typing import Callable, Iterable, Optional

# Aunque algún entorno publique un lanzador para ellas, estas órdenes cambian la
# energía, la sesión o los privilegios y deben pasar por su herramienta con permiso.
ORDENES_RESERVADAS = frozenset({
    "poweroff", "reboot", "halt", "shutdown", "init", "telinit", "systemctl", "loginctl",
    "gnome-session-quit", "qdbus", "qdbus6", "qdbus-qt5", "qdbus-qt6", "dbus-send", "gdbus", "busctl",
    "sudo", "su", "doas", "run0", "pkexec",
})
# Envoltorios que ejecutan otra orden: se rechazan si alguno de sus argumentos es reservado.
_ENVOLTORIOS = frozenset({"env", "sh", "bash", "dash", "zsh", "fish", "nohup", "setsid", "systemd-run"})


def carpetas_aplicaciones() -> list[Path]:
    datos_usuario = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local/share")
    datos_sistema = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    bases = [datos_usuario, *datos_sistema.split(":"),
             str(Path.home() / ".local/share/flatpak/exports/share"),
             "/var/lib/flatpak/exports/share", "/var/lib/snapd/desktop"]
    return [Path(base) / "applications" for base in dict.fromkeys(b for b in bases if b)]


def _es_reservada(orden: list[str]) -> bool:
    nombre = Path(orden[0]).name
    if nombre in ORDENES_RESERVADAS:
        return True
    if nombre in _ENVOLTORIOS:
        palabras = {Path(p).name for arg in orden[1:] for p in arg.replace(";", " ").replace("&", " ").split()}
        return bool(palabras & ORDENES_RESERVADAS)
    return False


def _orden_exec(valor: str) -> list[str]:
    """Convierte Exec= en argumentos, sin los códigos de campo (%u, %F, …)."""
    orden = []
    for parte in shlex.split(valor):
        if len(parte) == 2 and parte[0] == "%" and parte[1] != "%":
            continue
        orden.append(parte.replace("%%", "%"))
    # Marcadores de reenvío de archivos de Flatpak que quedan vacíos sin %u/%F.
    return [p for p in orden if p not in ("@@", "@@u")]


def buscar_aplicacion(clave: str, normalizar: Callable[[str], str],
                      carpetas: Optional[Iterable[Path]] = None) -> Optional[list[str]]:
    """Devuelve la orden de la aplicación instalada cuyo nombre coincide exactamente."""
    vistos: set[str] = set()
    for carpeta in (carpetas_aplicaciones() if carpetas is None else carpetas):
        try:
            archivos = sorted(Path(carpeta).glob("*.desktop"))
        except OSError:
            continue
        for archivo in archivos:
            if archivo.name in vistos:  # El usuario puede sustituir u ocultar la entrada del sistema.
                continue
            vistos.add(archivo.name)
            datos = configparser.RawConfigParser(strict=False, delimiters=("=",), comment_prefixes=("#",))
            datos.optionxform = str
            try:
                datos.read_string(archivo.read_text(encoding="utf-8"))
                entrada = datos["Desktop Entry"]
                orden = _orden_exec(entrada.get("Exec", ""))
            except (OSError, ValueError, KeyError, configparser.Error):
                continue
            if not orden or entrada.get("Type", "Application") != "Application":
                continue
            if any(entrada.get(k, "false").strip().lower() == "true" for k in ("NoDisplay", "Hidden", "Terminal")):
                continue
            nombres = {valor for k, valor in entrada.items() if k == "Name" or k.startswith("Name[")}
            nombres |= {archivo.stem, archivo.stem.rsplit(".", 1)[-1], Path(orden[0]).name}
            if clave in {normalizar(n).strip() for n in nombres} and not _es_reservada(orden):
                return orden
    return None
