"""Operaciones de temporizadores. La fachada conserva el estado y el contrato público.

Los manejadores usan el contexto recibido en cada llamada; no lo copian ni
importan Herramientas. Las llamadas a otros dominios pasan por su interfaz.
"""
from __future__ import annotations

import threading


def poner_temporizador(contexto, segundos: int, etiqueta: str = "Temporizador") -> str:
    servicio = getattr(contexto, "servicio_notch", None)
    if servicio is not None:
        try:
            servicio.accion({"accion": "crear_temporizador", "segundos": segundos, "etiqueta": etiqueta})
        except ValueError as exc:
            return str(exc)
        dur = f"{segundos // 60} minuto(s)" if segundos >= 60 and segundos % 60 == 0 else f"{segundos} segundo(s)"
        return f"Temporizador '{etiqueta}' puesto por {dur}."
    if segundos <= 0 or segundos > 86400:
        return "El temporizador debe durar entre 1 segundo y 24 horas."

    def _disparar():
        if contexto.notificador.esta_configurado():
            threading.Thread(
                target=contexto.notificador.enviar,
                args=(f"Terminó tu temporizador de {etiqueta}.", "Temporizador Taki"),
                daemon=True,
            ).start()
        contexto.on_aviso(f"Atención: terminó tu temporizador de {etiqueta}.")

    timer = threading.Timer(segundos, _disparar)
    timer.daemon = True
    timer.start()
    contexto._timers.append(timer)
    if segundos >= 60:
        mins = segundos // 60
        segs = segundos % 60
        dur = f"{mins} minuto(s)" + (f" y {segs} segundo(s)" if segs else "")
    else:
        dur = f"{segundos} segundo(s)"
    return f"Temporizador '{etiqueta}' puesto por {dur}."


def ver_temporizadores(contexto) -> str:
    servicio = getattr(contexto, "servicio_notch", None)
    if servicio is None:
        return "El control compartido de temporizadores no está disponible."
    timers = [t for t in servicio.estado()["temporizadores"] if t["estado"] in {"activo", "pausado"}]
    if not timers:
        return "No hay temporizadores en curso."
    return "\n".join(f"{t['etiqueta']}: {t['estado']}, {int(t['restante'])} segundos restantes (id: {t['id']})." for t in timers)


def _controlar_temporizador_notch(contexto, identificador: str, accion: str, resultado: str) -> str:
    servicio = getattr(contexto, "servicio_notch", None)
    if servicio is None:
        return "El control compartido de temporizadores no está disponible."
    timers = [t for t in servicio.estado()["temporizadores"] if t["estado"] in {"activo", "pausado"}]
    coincidencias = [t for t in timers if t["id"] == identificador]
    if not coincidencias:
        coincidencias = [t for t in timers if t["etiqueta"].casefold() == identificador.casefold()]
    if not coincidencias:
        return "No se encontró un temporizador en curso con ese identificador o etiqueta."
    if len(coincidencias) > 1:
        return "Hay varios temporizadores con esa etiqueta. Consulta los temporizadores y usa su id."
    timer = coincidencias[0]
    if accion == "pausar_temporizador" and timer["estado"] != "activo":
        return f"El temporizador '{timer['etiqueta']}' ya está pausado."
    if accion == "reanudar_temporizador" and timer["estado"] != "pausado":
        return f"El temporizador '{timer['etiqueta']}' ya está activo."
    try:
        servicio.accion({"accion": accion, "id": timer["id"]})
    except ValueError as exc:
        return str(exc)
    return f"Temporizador '{timer['etiqueta']}' {resultado}."


def pausar_temporizador(contexto, identificador: str) -> str:
    return contexto._controlar_temporizador_notch(identificador, "pausar_temporizador", "pausado")


def reanudar_temporizador(contexto, identificador: str) -> str:
    return contexto._controlar_temporizador_notch(identificador, "reanudar_temporizador", "reanudado")


def cancelar_temporizador(contexto, identificador: str) -> str:
    return contexto._controlar_temporizador_notch(identificador, "cancelar_temporizador", "cancelado")
