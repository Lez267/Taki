"""Operaciones de productividad. La fachada conserva el estado y el contrato público.

Los manejadores usan el contexto recibido en cada llamada; no lo copian ni
importan Herramientas. Las llamadas a otros dominios pasan por su interfaz.
"""
from __future__ import annotations

import re
import time
from datetime import datetime, timedelta
from functools import wraps

from ..persistencia import DatosIlegibles


def _sin_perder_datos(funcion):
    """Si los datos no se pueden leer, lo explica en lugar de sobrescribirlos."""
    @wraps(funcion)
    def protegida(*args, **kwargs):
        try:
            return funcion(*args, **kwargs)
        except DatosIlegibles as exc:
            return f"No hice ningún cambio para no perder tus datos. {exc}"
    return protegida


def recordar(contexto, texto: str, categoria: str = "general") -> str:
    return contexto.memoria.agregar(texto, categoria)


def olvidar(contexto, busqueda: str) -> str:
    return contexto.memoria.olvidar(busqueda)


def ver_recuerdos(contexto) -> str:
    items = contexto.memoria.listar()
    if not items:
        return "Todavía no tengo recuerdos guardados."
    return "\n".join(f"- [{i['categoria']}] {i['texto']}" for i in items)


@_sin_perder_datos
def crear_recordatorio(
    contexto,
    mensaje: str,
    en_minutos: int = 0,
    hora: str = "",
    fecha: str = "",
    avisar_celular: bool = True,
) -> str:
    msg = mensaje.strip()
    if not msg:
        return "Necesito saber qué quieres que te recuerde."

    ahora = datetime.now()
    cuando: datetime | None = None

    if en_minutos and en_minutos > 0:
        cuando = ahora + timedelta(minutes=int(en_minutos))
    elif hora.strip():
        m = re.match(r"^\s*(\d{1,2}):(\d{2})\s*$", hora.strip())
        if not m:
            return f"No entendí la hora '{hora}'. Usa formato 24h como '18:30'."
        hh, mm = int(m.group(1)), int(m.group(2))
        if not (0 <= hh <= 23 and 0 <= mm <= 59):
            return f"Hora inválida: {hora}."
        if fecha.strip():
            try:
                base = datetime.strptime(fecha.strip(), "%Y-%m-%d")
            except ValueError:
                return f"Formato de fecha inválido '{fecha}'. Usa YYYY-MM-DD."
            cuando = base.replace(hour=hh, minute=mm, second=0, microsecond=0)
        else:
            cuando = ahora.replace(hour=hh, minute=mm, second=0, microsecond=0)
            if cuando <= ahora:
                cuando += timedelta(days=1)
    else:
        return "Dime en cuántos minutos o a qué hora quieres el recordatorio."

    nuevo = {
        "id": int(time.time() * 1000),
        "mensaje": msg,
        "cuando": cuando.isoformat(timespec="seconds"),
        "avisar_celular": bool(avisar_celular),
        "preaviso_habilitado": (cuando - ahora).total_seconds() >= 900,
        "preavisado": False,
    }
    with contexto._datos_lock:
        items = contexto._leer_json_lista_para_editar(contexto.cfg.recordatorios_path)
        items.append(nuevo)
        items.sort(key=lambda x: x.get("cuando", ""))
        contexto._guardar_json_lista(contexto.cfg.recordatorios_path, items)

    dia_txt = "hoy" if cuando.date() == ahora.date() else (
        "mañana" if cuando.date() == (ahora + timedelta(days=1)).date() else cuando.strftime("%d/%m/%Y")
    )
    extra_cel = " y te avisaré al celular" if (avisar_celular and contexto.notificador.esta_configurado()) else ""
    return f"Recordatorio guardado para {dia_txt} a las {cuando:%H:%M}: {msg}{extra_cel}."


def ver_recordatorios(contexto) -> str:
    with contexto._datos_lock:
        items = contexto._leer_json_lista(contexto.cfg.recordatorios_path)
    callback = getattr(contexto, "on_agenda_visual", None)
    if callback:
        try:
            callback()
        except Exception:
            pass
    if not items:
        return "No tienes recordatorios pendientes."
    ahora = datetime.now()
    lineas = []
    for r in items:
        try:
            dt = datetime.fromisoformat(r["cuando"])
            dia = "hoy" if dt.date() == ahora.date() else (
                "mañana" if dt.date() == (ahora + timedelta(days=1)).date() else dt.strftime("%d/%m")
            )
            lineas.append(f"- {dia} {dt:%H:%M}: {r['mensaje']}")
        except Exception:
            continue
    return "\n".join(lineas) if lineas else "No tienes recordatorios pendientes."


@_sin_perder_datos
def confirmar_recordatorio(contexto, busqueda: str = "") -> str:
    q = contexto._norm(busqueda.strip())
    confirmados: list[str] = []
    with contexto._datos_lock:
        items = contexto._leer_json_lista_para_editar(contexto.cfg.recordatorios_path)
        restantes: list[dict] = []
        for r in items:
            es_pend = bool(r.get("pendiente_confirmacion", False))
            coincide = (q in contexto._norm(r.get("mensaje", ""))) if q else es_pend
            if es_pend and coincide:
                confirmados.append(r.get("mensaje", ""))
            elif q and coincide and not confirmados:
                confirmados.append(r.get("mensaje", ""))
            else:
                restantes.append(r)
        if confirmados:
            contexto._guardar_json_lista(contexto.cfg.recordatorios_path, restantes)
    if not confirmados:
        return "No tienes recordatorios pendientes por confirmar ahora mismo."
    if len(confirmados) == 1:
        return f"Confirmado y listo: {confirmados[0]}. Ya no te lo volveré a recordar."
    return f"Confirmé {len(confirmados)} recordatorios: {', '.join(confirmados)}."


def tiene_pendientes_confirmacion(contexto) -> bool:
    with contexto._datos_lock:
        items = contexto._leer_json_lista(contexto.cfg.recordatorios_path)
    return any(bool(r.get("pendiente_confirmacion", False)) for r in items)


@_sin_perder_datos
def eliminar_recordatorio(contexto, busqueda: str) -> str:
    q = contexto._norm(busqueda.strip())
    if not q:
        return "Dime qué recordatorio quieres borrar."
    with contexto._datos_lock:
        items = contexto._leer_json_lista_para_editar(contexto.cfg.recordatorios_path)
        if q in ("todos", "todo"):
            n = len(items)
            contexto._guardar_json_lista(contexto.cfg.recordatorios_path, [])
            return f"Listo, borré {n} recordatorio(s)."
        nuevos = [r for r in items if q not in contexto._norm(r.get("mensaje", ""))]
        borrados = len(items) - len(nuevos)
        if borrados:
            contexto._guardar_json_lista(contexto.cfg.recordatorios_path, nuevos)
            return f"Eliminé {borrados} recordatorio(s) con '{busqueda}'."
    return f"No encontré ningún recordatorio con '{busqueda}'."


@_sin_perder_datos
def guardar_nota(contexto, titulo: str, contenido: str, agregar: bool = False) -> str:
    tit = titulo.strip() or "Nota rápida"
    txt = contenido.strip()
    if not txt:
        return "La nota no puede estar vacía."
    ahora_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    with contexto._datos_lock:
        notas = contexto._leer_json_lista_para_editar(contexto.cfg.notas_path)
        objetivo = None
        for n in notas:
            if contexto._norm(n.get("titulo", "")) == contexto._norm(tit):
                objetivo = n
                break
        if objetivo is not None:
            if agregar:
                objetivo["contenido"] = objetivo["contenido"].rstrip() + "\n" + txt
            else:
                objetivo["contenido"] = txt
            objetivo["actualizada"] = ahora_str
            accion = "actualizada"
        else:
            notas.append({"titulo": tit, "contenido": txt, "actualizada": ahora_str})
            accion = "guardada"
        contexto._guardar_json_lista(contexto.cfg.notas_path, notas)
    return f"Nota '{tit}' {accion}."


def leer_notas(contexto, busqueda: str = "") -> str:
    q = contexto._norm(busqueda.strip())
    with contexto._datos_lock:
        notas = contexto._leer_json_lista(contexto.cfg.notas_path)
    if not notas:
        return "Todavía no tienes notas guardadas."
    filtradas = [
        n for n in notas
        if not q or q in contexto._norm(n.get("titulo", "")) or q in contexto._norm(n.get("contenido", ""))
    ]
    if not filtradas:
        return f"No encontré notas que coincidan con '{busqueda}'."
    return "\n".join(
        f"- {n['titulo']} ({n.get('actualizada', '')}): {n['contenido']}"
        for n in filtradas[:10]
    )


@_sin_perder_datos
def borrar_nota(contexto, busqueda: str) -> str:
    q = contexto._norm(busqueda.strip())
    if not q:
        return "Dime el título de la nota que quieres borrar."
    with contexto._datos_lock:
        notas = contexto._leer_json_lista_para_editar(contexto.cfg.notas_path)
        nuevas = [n for n in notas if q not in contexto._norm(n.get("titulo", ""))]
        borradas = len(notas) - len(nuevas)
        if borradas:
            contexto._guardar_json_lista(contexto.cfg.notas_path, nuevas)
            return f"Borré {borradas} nota(s) con '{busqueda}'."
    return f"No encontré ninguna nota con '{busqueda}'."


def enviar_aviso_celular(contexto, mensaje: str) -> str:
    _, resumen = contexto.notificador.enviar(mensaje, titulo="Taki")
    return resumen


def ver_eventos_calendario(contexto, dias: int = 3) -> str:
    return contexto.calendario.listar_eventos(dias=dias)


def crear_evento_calendario(
    contexto,
    titulo: str,
    fecha: str,
    hora_inicio: str,
    duracion_minutos: int = 60,
    descripcion: str = "",
) -> str:
    return contexto.calendario.crear_evento(
        titulo=titulo,
        fecha=fecha,
        hora_inicio=hora_inicio,
        duracion_minutos=duracion_minutos,
        descripcion=descripcion,
    )


def obtener_panel_datos(contexto) -> dict:
    with contexto._datos_lock:
        recs = contexto._leer_json_lista(contexto.cfg.recordatorios_path)
        notas = contexto._leer_json_lista(contexto.cfg.notas_path)
    recuerdos = contexto.memoria.listar()
    return {
        "recordatorios": recs,
        "notas": notas,
        "recuerdos": recuerdos,
        "calendario_conectado": contexto.calendario.esta_configurado(),
        "calendario_oauth": contexto.calendario.tiene_oauth_listo(),
    }


def accion_panel_datos(contexto, data: dict) -> dict:
    accion = str(data.get("accion", "")).strip()
    if accion == "crear_recordatorio":
        msg = str(data.get("mensaje", "")).strip()
        mins = int(data.get("en_minutos", 0) or 0)
        hora = str(data.get("hora", "")).strip()
        if msg:
            contexto.crear_recordatorio(msg, en_minutos=mins, hora=hora)
    elif accion in ("borrar_recordatorio", "confirmar_recordatorio"):
        rid = data.get("id")
        with contexto._datos_lock:
            items = contexto._leer_json_lista_para_editar(contexto.cfg.recordatorios_path)
            if rid == "todos_pendientes":
                nuevos = [r for r in items if not r.get("pendiente_confirmacion", False)]
            else:
                nuevos = [r for r in items if r.get("id") != rid]
            contexto._guardar_json_lista(contexto.cfg.recordatorios_path, nuevos)
    elif accion == "crear_nota":
        tit = str(data.get("titulo", "")).strip() or "Nota rápida"
        cont = str(data.get("contenido", "")).strip()
        if cont:
            contexto.guardar_nota(tit, cont, agregar=False)
    elif accion == "borrar_nota":
        tit = str(data.get("titulo", "")).strip()
        with contexto._datos_lock:
            notas = contexto._leer_json_lista_para_editar(contexto.cfg.notas_path)
            nuevas = [
                n for n in notas
                if str(n.get("titulo", "")).strip() != tit
            ]
            contexto._guardar_json_lista(contexto.cfg.notas_path, nuevas)
    elif accion == "crear_recuerdo":
        txt = str(data.get("texto", "")).strip()
        cat = str(data.get("categoria", "general")).strip() or "general"
        if txt:
            contexto.memoria.agregar(txt, cat)
    elif accion == "borrar_recuerdo":
        txt = str(data.get("texto", "")).strip()
        if txt:
            contexto.memoria.olvidar(txt)
    return contexto.obtener_panel_datos()
