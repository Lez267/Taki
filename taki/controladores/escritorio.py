"""Controlador de aplicación para preferencias de escritorio, activación y micrófono."""
from __future__ import annotations

from typing import Any, Callable, Optional

_CAMPOS_MICROFONO = (
    "microfono",
    "microfono_ganancia",
    "microfono_sensibilidad",
    "oido_perfil",
    "cancelacion_eco",
)


def aplicar_escritorio(
    data: dict,
    escritorio: Any,
    ajustes: Any,
    estado_rt: dict,
    *,
    get_oido: Optional[Callable[[], Any]] = None,
    on_cancelar: Optional[Callable[[], None]] = None,
    on_despertar: Optional[Callable[[], None]] = None,
) -> dict:
    """Actualiza preferencias de escritorio y sincroniza escucha, atenuación y micrófono."""
    prev = escritorio.serializar()
    opciones = escritorio.actualizar(data)

    if "activacion" in data and opciones.get("activacion") != prev.get("activacion"):
        estado_rt["microfono_apagado"] = opciones["activacion"] == "apagado"
        ajustes.actualizar({"solo_atajo": opciones["activacion"] != "voz"})
        if callable(on_cancelar):
            on_cancelar()
        if callable(on_despertar):
            on_despertar()

    if "atenuacion_escucha" in data:
        estado_rt["atenuacion_escucha"] = int(opciones.get("atenuacion_escucha", 20))
    if "confirmacion_rapida" in data:
        estado_rt["confirmacion_rapida"] = str(opciones.get("confirmacion_rapida", "sonido") or "sonido")

    if any(k in data for k in _CAMPOS_MICROFONO):
        oido = get_oido() if callable(get_oido) else None
        if oido is not None:
            oido.configurar_microfono(
                dispositivo=opciones.get("microfono", ""),
                ganancia_pct=opciones.get("microfono_ganancia", 100),
                sensibilidad=opciones.get("microfono_sensibilidad", 50),
                perfil=opciones.get("oido_perfil", "auto"),
                cancelacion_eco=bool(opciones.get("cancelacion_eco", False)),
            )
            # Si cambió de dispositivo físico o cancelación de eco en espera pasiva, reabrir stream al instante
            cambio_fuente = (
                opciones.get("microfono") != prev.get("microfono")
                or opciones.get("cancelacion_eco") != prev.get("cancelacion_eco")
            )
            if cambio_fuente and not oido.ocupado:
                oido.cancelar()
                if callable(on_despertar):
                    on_despertar()

    return opciones
