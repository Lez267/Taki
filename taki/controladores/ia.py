"""Controlador de aplicación para la configuración del proveedor de IA."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from ..primer_inicio import actualizar_proveedor, estado_proveedor


def obtener_estado_ia(cfg: Any, *, almacen: Any = None) -> dict:
    """Devuelve el estado público del proveedor de IA sin exponer secretos."""
    return estado_proveedor(cfg, almacen=almacen)


def aplicar_configuracion_ia(
    datos: dict,
    cfg: Any,
    cerebro: Any,
    *,
    lock: Any = None,
    datos_dir: Optional[Path] = None,
    almacen: Any = None,
) -> dict:
    """Persiste ajustes de IA (con rollback ante fallos) y reinicia el cliente de Cerebro."""

    def _aplicar() -> dict:
        res = actualizar_proveedor(datos, cfg, datos_dir=datos_dir, almacen=almacen)
        cerebro.reiniciar()
        return res

    if lock is not None:
        with lock:
            return _aplicar()
    return _aplicar()
