"""Controlador de aplicación para apariencia y difusión SSE entre vistas."""
from __future__ import annotations

from typing import Any, Callable, Optional


def aplicar_apariencia(
    datos: dict,
    apariencia: Any,
    *,
    get_ui: Optional[Callable[[], Any]] = None,
) -> dict:
    """Persiste las preferencias visuales y publica el cambio en SSE sin alterar el estado activo."""
    nuevo = apariencia.actualizar(datos)
    ui = get_ui() if callable(get_ui) else None
    if ui is not None:
        estado_actual = getattr(ui, "_estado", {}).get("estado", "esperando")
        ui.publicar(estado_actual, apariencia=nuevo)
    return nuevo
