"""Controlador de aplicación para conexiones externas (Discord y Telegram)."""
from __future__ import annotations

from typing import Any, Callable, Optional


def aplicar_conexiones(
    datos: dict,
    servicio_conexiones: Any,
    *,
    herramientas: Any = None,
    get_reconectar: Optional[Callable[[], Optional[Callable[[], Any]]]] = None,
) -> dict:
    """Actualiza IDs/tokens en el almacén seguro, limpia caché de DM y solicita reconexión de bots."""
    estado = servicio_conexiones.actualizar(datos)
    notificador = getattr(herramientas, "notificador", None) if herramientas is not None else None
    if notificador is not None:
        notificador._discord_dm_channel_id = None
    reconc = get_reconectar() if callable(get_reconectar) else None
    if callable(reconc):
        try:
            reconc()
        except Exception:
            pass
    return estado


def probar_conexion(canal: str, servicio_conexiones: Any, ajustes: Any) -> dict:
    """Ejecuta una prueba de conectividad de Discord o Telegram respetando el interruptor de internet."""
    if not ajustes.activo("internet"):
        return {"ok": False, "mensaje": "Internet está desactivado en Ajustes."}
    return servicio_conexiones.probar(canal)
