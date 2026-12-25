"""Controlador de aplicación para los interruptores funcionales de Ajustes."""
from __future__ import annotations

from typing import Any, Callable, Optional


def aplicar_ajustes(
    cambios: dict,
    ajustes: Any,
    escritorio: Any,
    herramientas: Any,
    cerebro: Any,
    estado_rt: dict,
    *,
    lock: Any = None,
    get_oido: Optional[Callable[[], Any]] = None,
    on_despertar: Optional[Callable[[], None]] = None,
) -> dict:
    """Persiste ajustes booleanos y actualiza activación, No molestar y herramientas del cerebro."""
    if not isinstance(cambios, dict) or any(type(v) is not bool for v in cambios.values()):
        raise ValueError("Los ajustes deben ser booleanos")

    def _aplicar() -> dict:
        res = ajustes.actualizar(cambios)
        if "solo_atajo" in cambios:
            estado_rt["microfono_apagado"] = False
            escritorio.actualizar({"activacion": "atajo" if cambios["solo_atajo"] else "voz"})
            oido = get_oido() if callable(get_oido) else None
            if oido is not None:
                oido.cancelar()
        herramientas.modo_no_molestar = ajustes.activo("modo_no_molestar")
        if callable(on_despertar):
            on_despertar()
        cerebro.recargar_herramientas()
        return res

    if lock is not None:
        with lock:
            return _aplicar()
    return _aplicar()
