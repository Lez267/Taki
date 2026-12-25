"""Operaciones de proactividad. La fachada conserva el estado y el contrato público.

Los manejadores usan el contexto recibido en cada llamada; no lo copian ni
importan Herramientas. Las llamadas a otros dominios pasan por su interfaz.
"""
from __future__ import annotations

import sys
import threading
from datetime import datetime
import psutil


def _avisar_proactivo(contexto, mensaje: str, titulo: str = "Taki", celular: bool = True) -> None:
    if celular and contexto.ajustes.activo("celular") and contexto.notificador.esta_configurado():
        threading.Thread(
            target=contexto.notificador.enviar,
            args=(mensaje, titulo),
            daemon=True,
        ).start()
    if not (contexto.modo_no_molestar or contexto.ajustes.activo("modo_no_molestar")):
        contexto.on_aviso(mensaje)


INTERVALO_REPETICION = 300  # 5 minutos entre recordatorios no confirmados
MAX_INTENTOS = 6
MAX_FALLOS_AVISO = 3


def _registrar_fallo(contexto_fallo: str, exc: Exception) -> None:
    print(f"{contexto_fallo} ({type(exc).__name__}): {exc}", file=sys.stderr, flush=True)


def _loop_recordatorios(contexto) -> None:
    """Vigila recordatorios y batería. Un fallo puntual nunca termina el hilo."""
    ticks = 0
    while not contexto._stop_event.wait(5.0):
        ticks += 1
        try:
            _revisar_recordatorios(contexto)
        except Exception as exc:
            _registrar_fallo("No se pudieron revisar los recordatorios", exc)
        # Cada ~60s revisar batería baja (< 15% y desconectada) si proactivo está activo
        if ticks % 12 == 0 and contexto.ajustes.activo("proactivo"):
            _revisar_bateria(contexto)


def _no_molestar(contexto) -> bool:
    return bool(contexto.modo_no_molestar or contexto.ajustes.activo("modo_no_molestar"))


def _avisa_al_celular(contexto, recordatorio: dict) -> bool:
    return (bool(recordatorio.get("avisar_celular", True)) and contexto.ajustes.activo("celular")
            and contexto.notificador.esta_configurado())


def _texto(recordatorio: dict) -> str:
    return str(recordatorio.get("mensaje") or "algo pendiente")


def _reponer_no_avisado(contexto, recordatorio: dict) -> None:
    """Devuelve a la lista un recordatorio que ya se había retirado pero no se pudo avisar."""
    recordatorio["fallos_aviso"] = int(recordatorio.get("fallos_aviso", 0)) + 1
    with contexto._datos_lock:
        items = contexto._leer_json_lista(contexto.cfg.recordatorios_path)
        contexto._guardar_json_lista(contexto.cfg.recordatorios_path, [*items, recordatorio])


def _revisar_recordatorios(contexto) -> None:
    ahora = datetime.now()
    disparar: list[tuple[dict, int, bool]] = []
    preavisos: list[dict] = []
    requiere_conf = contexto.ajustes.activo("confirmar_recordatorios")

    with contexto._datos_lock:
        items = contexto._leer_json_lista(contexto.cfg.recordatorios_path)
        restantes: list[dict] = []
        cambio = False
        for r in items:
            try:
                cuando = datetime.fromisoformat(r["cuando"])
            except Exception:
                cambio = True
                continue
            falta = (cuando - ahora).total_seconds()
            if falta <= 0:
                if not requiere_conf:
                    # Tras varios fallos deja de insistir, pero sigue visible en la agenda.
                    agotado = int(r.get("fallos_aviso", 0)) >= MAX_FALLOS_AVISO
                    # En No molestar espera a que termine, salvo que pueda avisar al celular.
                    en_espera = _no_molestar(contexto) and not _avisa_al_celular(contexto, r)
                    if agotado or en_espera:
                        restantes.append(r)
                        continue
                    disparar.append((r, 1, False))
                    cambio = True
                    continue

                # Modo confirmación activo: insistir cada 5 min hasta confirmar (máx 6 intentos)
                intentos = int(r.get("intentos", 0))
                ultimo_iso = r.get("ultimo_aviso")
                desde_ultimo = 999999.0
                if ultimo_iso:
                    try:
                        desde_ultimo = (ahora - datetime.fromisoformat(ultimo_iso)).total_seconds()
                    except Exception:
                        pass

                if intentos == 0:
                    r["pendiente_confirmacion"] = True
                    r["intentos"] = 1
                    r["ultimo_aviso"] = ahora.isoformat(timespec="seconds")
                    disparar.append((r, 1, True))
                    cambio = True
                elif intentos < MAX_INTENTOS and desde_ultimo >= INTERVALO_REPETICION:
                    r["pendiente_confirmacion"] = True
                    r["intentos"] = intentos + 1
                    r["ultimo_aviso"] = ahora.isoformat(timespec="seconds")
                    disparar.append((r, intentos + 1, True))
                    cambio = True
                restantes.append(r)
            else:
                if 0 < falta <= 600 and r.get("preaviso_habilitado", False) and not r.get("preavisado", False):
                    r["preavisado"] = True
                    preavisos.append(r)
                    cambio = True
                restantes.append(r)
        if cambio:
            contexto._guardar_json_lista(contexto.cfg.recordatorios_path, restantes)

    for r in preavisos:
        if contexto.ajustes.activo("proactivo"):
            try:
                contexto._avisar_proactivo(
                    f"Aviso previo: en 10 minutos tienes tu recordatorio de {_texto(r)}.",
                    titulo="En 10 minutos · Taki",
                    celular=bool(r.get("avisar_celular", True)),
                )
            except Exception as exc:
                _registrar_fallo("No se pudo dar un aviso previo", exc)

    for r, intento, pide_conf in disparar:
        if pide_conf:
            if intento == 1:
                msg_pc = f"Recordatorio: {_texto(r)}. Dime 'listo' o toca Confirmar cuando lo hayas hecho."
                msg_cel = f"{_texto(r)}\n\nRespóndeme `listo` o `!ok` para confirmarlo (te volveré a recordar en 5 min si no confirmas)."
                tit = "Recordatorio · Taki"
            else:
                msg_pc = f"Recordatorio pendiente, aviso {intento}: {_texto(r)}. Confírmame diciendo 'listo'."
                msg_cel = f"Pendiente (aviso #{intento}): {_texto(r)}\n\nRespóndeme `listo` o `!ok` para detener los avisos."
                tit = f"Recordatorio pendiente (#{intento})"
        else:
            msg_pc = f"Recordatorio: {_texto(r)}"
            msg_cel = _texto(r)
            tit = "Recordatorio Taki"

        # En un reintento el celular ya recibió su aviso: solo falta el de la computadora.
        if _avisa_al_celular(contexto, r) and not r.get("fallos_aviso"):
            threading.Thread(
                target=contexto.notificador.enviar,
                args=(msg_cel, tit),
                daemon=True,
            ).start()
        if not _no_molestar(contexto):
            try:
                contexto.on_aviso(msg_pc)
            except Exception as exc:
                _registrar_fallo("No se pudo avisar un recordatorio", exc)
                if not pide_conf:  # Con confirmación sigue en la lista y se repite solo.
                    _reponer_no_avisado(contexto, r)


def _revisar_bateria(contexto) -> None:
    try:
        bat = psutil.sensors_battery()
        if bat is not None:
            if not bat.power_plugged and bat.percent <= 15 and not contexto._bateria_avisada:
                contexto._bateria_avisada = True
                contexto._avisar_proactivo(
                    f"Atención: tu batería bajó al {bat.percent:.0f} por ciento. Conecta el cargador.",
                    titulo="Batería baja · Taki",
                    celular=True,
                )
            elif (bat.power_plugged or bat.percent >= 25) and contexto._bateria_avisada:
                contexto._bateria_avisada = False
    except Exception:
        pass
