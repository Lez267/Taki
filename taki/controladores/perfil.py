"""Controlador de aplicación para el perfil personal y nombre de activación."""
from __future__ import annotations

from typing import Any, Callable, Optional


def aplicar_perfil(
    datos: dict,
    perfil_personal: Any,
    cfg: Any,
    cerebro: Any,
    *,
    lock: Any = None,
    get_oido: Optional[Callable[[], Any]] = None,
) -> dict:
    """Persiste el perfil personal y sincroniza cfg, oído y herramientas del cerebro."""
    nuevo = perfil_personal.actualizar(datos)

    def _sincronizar() -> None:
        cfg.user_name = nuevo.get("nombre_usuario", "")
        cfg.nombre_asistente = nuevo.get("nombre_asistente", "Taki") or "Taki"
        cfg.wake_word = cfg.nombre_asistente.strip().lower()
        cfg.trato_usuario = nuevo.get("trato_usuario", "neutro")
        cfg.tono = nuevo.get("tono", "natural")
        cfg.respuestas_acciones = nuevo.get("respuestas_acciones", "completo")
        cfg.gustos_musicales = nuevo.get("gustos_musicales", "")
        cfg.intereses = nuevo.get("intereses", "")
        cfg.saludo_inicio = nuevo.get("saludo_inicio", "")
        cfg.saludar_inicio = bool(nuevo.get("saludar_inicio", True))
        oido = get_oido() if callable(get_oido) else None
        if oido is not None:
            oido.configurar_microfono(
                contexto_musical=cfg.gustos_musicales,
                nombre_asistente=cfg.nombre_asistente,
            )
        cerebro.recargar_herramientas()

    if lock is not None:
        with lock:
            _sincronizar()
    else:
        _sincronizar()
    return nuevo
