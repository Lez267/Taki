"""Operaciones de proactividad. La fachada conserva el estado y el contrato público.

Los manejadores usan el contexto recibido en cada llamada; no lo copian ni
importan Herramientas. Las llamadas a otros dominios pasan por su interfaz.
"""
from __future__ import annotations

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


def _loop_recordatorios(contexto) -> None:
    ticks = 0
    INTERVALO_REPETICION = 300  # 5 minutos entre recordatorios no confirmados
    MAX_INTENTOS = 6

    while not contexto._stop_event.wait(5.0):
        ticks += 1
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
                contexto._avisar_proactivo(
                    f"Aviso previo: en 10 minutos tienes tu recordatorio de {r['mensaje']}.",
                    titulo="En 10 minutos · Taki",
                    celular=bool(r.get("avisar_celular", True)),
                )

        for r, intento, pide_conf in disparar:
            if pide_conf:
                if intento == 1:
                    msg_pc = f"Recordatorio: {r['mensaje']}. Dime 'listo' o toca Confirmar cuando lo hayas hecho."
                    msg_cel = f"{r['mensaje']}\n\nRespóndeme `listo` o `!ok` para confirmarlo (te volveré a recordar en 5 min si no confirmas)."
                    tit = "Recordatorio · Taki"
                else:
                    msg_pc = f"Recordatorio pendiente, aviso {intento}: {r['mensaje']}. Confírmame diciendo 'listo'."
                    msg_cel = f"Pendiente (aviso #{intento}): {r['mensaje']}\n\nRespóndeme `listo` o `!ok` para detener los avisos."
                    tit = f"Recordatorio pendiente (#{intento})"
            else:
                msg_pc = f"Recordatorio: {r['mensaje']}"
                msg_cel = r["mensaje"]
                tit = "Recordatorio Taki"

            if bool(r.get("avisar_celular", True)) and contexto.ajustes.activo("celular") and contexto.notificador.esta_configurado():
                threading.Thread(
                    target=contexto.notificador.enviar,
                    args=(msg_cel, tit),
                    daemon=True,
                ).start()
            if not (contexto.modo_no_molestar or contexto.ajustes.activo("modo_no_molestar")):
                contexto.on_aviso(msg_pc)

        # Cada ~60s revisar batería baja (< 15% y desconectada) si proactivo está activo
        if ticks % 12 == 0 and contexto.ajustes.activo("proactivo"):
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
