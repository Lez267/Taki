"""Aplicación principal de Taki para Linux y Windows (Isla flotante y Escritorio 3D)."""
from __future__ import annotations

import argparse
import json
import re
import sys
import threading
import time
import unicodedata
from datetime import datetime
from typing import Callable, Optional

from rich.console import Console
from rich.panel import Panel

from .ajustes import Ajustes
from .apariencia import Apariencia
from .atajo import AtajoGlobalWindows
from .cerebro import Cerebro
from .conexiones import ServicioConexiones
from .config import BASE_DIR, Config, cargar_config
from .controladores import (
    aplicar_ajustes,
    aplicar_apariencia,
    aplicar_conexiones,
    aplicar_configuracion_ia,
    aplicar_escritorio,
    aplicar_perfil,
    obtener_estado_ia,
    probar_conexion,
)
from .rutas import ENV_PATH
from .voz_config import ServicioVoz
from .escritorio_config import PreferenciasEscritorio
from .clima_visual import ClienteClima, ServicioClima
from .discord_bot import DiscordBotListener
from .dj import ModoDJ, GeneradorDJ, motivo_bloqueo
from .reproductores import MonitorEspectro, MonitorMusica, Reproductores
from .sistema_monitor import MonitorSistema
from .herramientas import Herramientas
from .memoria import Memoria
from .persistencia import escribir_json_atomico
from .respaldo import validar_respaldo
from .permisos import GestorPermisos
from .oido import (
    Oido,
    aec_disponible,
    listar_microfonos,
    medir_nivel_microfono,
    resolver_perfil_oido,
    sensibilidad_a_umbral,
)
from .telegram_bot import TelegramBotListener
from .ui import TakiUI
from .voz import Voz

console = Console()

VARIANTES_WAKE = (
    "taki", "taqui", "taky", "takki", "tacky",
    "ta ki", "ta qui", "ta ky", "takí", "taquí",
)
FRASES_SALIR = ("salir", "apágate", "apagate", "adiós taki", "adios taki")
FRASES_CIERRE_TURNO = (
    "gracias", "muchas gracias", "mil gracias", "te agradezco",
    "no gracias", "no muchas gracias", "nada gracias", "ya no gracias",
    "asi estoy bien", "asi estoy bien gracias", "no asi estoy bien",
    "no asi estoy bien gracias", "estoy bien gracias", "todo bien",
    "todo bien gracias", "esta bien gracias", "no por ahora", "por ahora no",
    "ok gracias", "okey gracias", "vale gracias", "perfecto gracias",
    "perfecto muchas gracias", "listo gracias", "genial gracias",
    "dale gracias", "va gracias", "ok perfecto",
    "eso es todo", "es todo", "nada mas", "ya seria todo",
    "por ahora nada", "por ahora es todo", "ya esta gracias",
    "perfecto", "listo", "ok", "okey", "entendido", "de acuerdo",
    "nos vemos", "luego hablamos", "hasta pronto", "buenas noches", "descansa",
)
PISTAS_CIERRE_IA = (
    "de nada", "con mucho gusto", "cuando me necesites", "cuando quieras",
    "avisame si necesitas", "cualquier otra cosa", "por si necesitas",
    "por aqui ando", "aqui estoy cuando", "aqui sigo", "al pie del canon",
    "que descanses", "hasta pronto", "nos vemos",
)
_VERBOS_PETICION = {
    "pon", "ponme", "reproduce", "abre", "dime", "busca", "sube", "baja",
    "recuerdame", "crea", "manda", "envia", "cambia", "explica", "haz",
    "hazme", "dame", "muestra", "enciende", "apaga", "que", "como", "cual", "cuanto",
}


def es_cierre_conversacion(mensaje: str, respuesta: str = "") -> bool:
    """Detecta si el usuario cerró la charla (ej. 'así estoy bien, gracias') para no reabrir la escucha."""
    if "?" in (mensaje or "") or "¿" in (mensaje or ""):
        return False
    m = normalizar(mensaje or "")
    palabras = m.split()
    if m in FRASES_CIERRE_TURNO:
        return True
    if len(palabras) <= 6 and not (set(palabras) & _VERBOS_PETICION):
        if any(
            m == f or m.startswith(f + " ") or m.endswith(" " + f) or f" {f} " in f" {m} "
            for f in ("gracias", "asi estoy bien", "estoy bien", "es todo", "nada mas", "por ahora no", "ya no", "buenas noches")
        ):
            return True
    resp = respuesta or ""
    if resp and "?" not in resp and "¿" not in resp:
        r_norm = normalizar(resp)
        if any(p in r_norm for p in PISTAS_CIERRE_IA):
            return True
    return False


def _es_inicio_reproduccion(respuesta: str) -> bool:
    """Si Taki acaba de poner música y no hizo pregunta, no reabrir el micro ni bajar el volumen."""
    resp = respuesta or ""
    if not resp or "?" in resp or "¿" in resp:
        return False
    r = normalizar(resp)
    return any(p in r for p in ("en youtube", "en spotify", "reproduciendo")) and any(
        p in r for p in ("aqui tienes", "reproduciendo", "poniendo", "listo")
    )


def reproducir_chime_cierre() -> None:
    """Tono descendente suave (~120 ms en RAM) para confirmar cierre sin bajar la música."""
    try:
        import numpy as np
        import sounddevice as sd

        sr = 24000
        dur = 0.12
        t = np.linspace(0.0, dur, int(sr * dur), endpoint=False, dtype=np.float32)
        env1 = np.exp(-t * 30.0) * np.minimum(1.0, t / 0.008)
        t2 = np.maximum(0.0, t - 0.045)
        env2 = np.where(t >= 0.045, np.exp(-t2 * 26.0) * np.minimum(1.0, t2 / 0.008), 0.0)
        wave = (0.11 * np.sin(2.0 * np.pi * 659.25 * t) * env1 + 0.12 * np.sin(2.0 * np.pi * 523.25 * t) * env2).astype(np.float32)
        sd.play(wave, sr, blocking=True)
    except Exception:
        pass


def reproducir_chime_activacion() -> None:
    """Tono breve y elegante (~135 ms en RAM, sin red) para confirmar activación instantánea."""
    try:
        import numpy as np
        import sounddevice as sd

        sr = 24000
        dur = 0.135
        t = np.linspace(0.0, dur, int(sr * dur), endpoint=False, dtype=np.float32)
        env1 = np.exp(-t * 28.0) * np.minimum(1.0, t / 0.008)
        t2 = np.maximum(0.0, t - 0.048)
        env2 = np.where(t >= 0.048, np.exp(-t2 * 24.0) * np.minimum(1.0, t2 / 0.008), 0.0)
        wave = (0.14 * np.sin(2.0 * np.pi * 659.25 * t) * env1 + 0.16 * np.sin(2.0 * np.pi * 880.0 * t) * env2).astype(np.float32)
        sd.play(wave, sr, blocking=True)
    except Exception:
        pass


def normalizar(texto: str) -> str:
    nfkd = unicodedata.normalize("NFKD", texto.lower())
    sin_acentos = "".join(c for c in nfkd if not unicodedata.combining(c))
    return re.sub(r"[^\w\s]", " ", sin_acentos).strip()


def extraer_despues_de_wake(texto: str, wake_word: str) -> tuple[bool, str]:
    """Devuelve (detectado, resto_del_mensaje). Soporta separaciones de Whisper como 'ta ki' o 'taqui'."""
    wake_norm = normalizar(wake_word)
    variantes = {wake_norm, *VARIANTES_WAKE} - {""}
    compactas = {v.replace(" ", "") for v in variantes}
    palabras = list(re.finditer(r"\w+", texto))
    norm_palabras = [normalizar(p.group()) for p in palabras]
    for inicio in range(len(palabras)):
        for variante in sorted(variantes, key=len, reverse=True):
            tokens = variante.split()
            grupo = palabras[inicio:inicio + len(tokens)]
            if len(grupo) == len(tokens) and norm_palabras[inicio:inicio + len(tokens)] == tokens:
                resto = texto[grupo[-1].end():].lstrip(",.:!? \t\n")
                return True, resto.strip()
        if inicio + 1 < len(palabras):
            unidas = norm_palabras[inicio] + norm_palabras[inicio + 1]
            if unidas in compactas:
                resto = texto[palabras[inicio + 1].end():].lstrip(",.:!? \t\n")
                return True, resto.strip()
    return False, ""


def guardar_en_env(cambios: dict[str, str]) -> None:
    """Actualiza claves en .env en vivo sin tocar el resto de configuraciones."""
    env_path = ENV_PATH
    env_path.parent.mkdir(parents=True,exist_ok=True)
    contenido = env_path.read_text(encoding="utf-8") if env_path.exists() else ""
    for clave, valor in cambios.items():
        if re.search(rf"^{re.escape(clave)}=.*$", contenido, flags=re.M):
            contenido = re.sub(rf"^{re.escape(clave)}=.*$", f"{clave}={valor}", contenido, flags=re.M)
        else:
            contenido = contenido.rstrip() + f"\n{clave}={valor}\n"
    env_path.write_text(contenido, encoding="utf-8")


def es_respuesta_error(resp: str) -> bool:
    low = resp.lower()
    return any(k in low for k in ("hubo un error", "no pude", "límite temporal", "saturado", "no es válida"))


def crear_procesador(
    cerebro: Cerebro,
    voz: Voz,
    ui: Optional[TakiUI],
    silenciado: bool,
    estado_rt: dict,
    reproductores: Optional[Reproductores] = None,
    ajustes: Optional[Ajustes] = None,
    on_refrescar_musica: Optional[Callable[[], None]] = None,
):
    from contextlib import nullcontext
    from . import comandos_rapidos

    lock = estado_rt.setdefault("procesamiento_lock", threading.RLock())

    def procesar(mensaje: str, texto_mostrado: str | None = None, silencioso_pc: bool = False) -> str:
        version_solicitud = estado_rt.get("cancelacion", 0)
        with lock:
            if version_solicitud != estado_rt.get("cancelacion", 0):
                return "Solicitud cancelada antes de empezar."
            permisos = getattr(cerebro.herramientas, "permisos", None)
            if permisos is not None:
                permisos.iniciar_turno()
            estado_rt["ocupado"] = True
            rapido = None
            try:
                rapido = comandos_rapidos.intentar_comando_rapido(
                    mensaje,
                    getattr(cerebro, "herramientas", None),
                    ajustes=ajustes,
                    reproductores=reproductores,
                    on_refrescar_musica=on_refrescar_musica,
                )
            except Exception:
                rapido = None

            if rapido is not None:
                estado_rt["ocupado"] = False
                resp = rapido.texto
                if permisos is not None and permisos.cancelado:
                    resp = "Solicitud cancelada. Las acciones que ya terminaron no se deshacen automáticamente."
                console.print(f"[bold green]Taki >[/bold green] {resp}\n")
                error = rapido.es_error or es_respuesta_error(resp)
                modo_conf = str(estado_rt.get("confirmacion_rapida", "sonido") or "sonido")
                debe_hablar = (
                    not silenciado
                    and not silencioso_pc
                    and not (permisos is not None and permisos.cancelado)
                    and (rapido.hablar_siempre or error or modo_conf == "voz")
                )
                debe_sonar = (
                    not debe_hablar
                    and not silenciado
                    and not silencioso_pc
                    and not (permisos is not None and permisos.cancelado)
                    and modo_conf == "sonido"
                )
                if ui:
                    estado_previo = "error" if error else ("pensando" if debe_hablar else "esperando")
                    ui.publicar(estado_previo, usuario=texto_mostrado or mensaje, jarvis=resp)
                if debe_sonar:
                    comandos_rapidos.reproducir_tono_confirmacion("error" if error else "ok")
                elif debe_hablar:
                    estado_rt["hablando"] = True
                    try:
                        pct_voz = int(estado_rt.get("atenuacion_escucha", 20))
                        if hasattr(voz, "preparar"):
                            with voz.preparar(resp) as reproducir:
                                if reproducir:
                                    pista_voz = None
                                    if pct_voz < 100 and reproductores is not None and (ajustes is None or ajustes.activo("pc_control")):
                                        try:
                                            pista_voz = reproductores.actual()
                                        except Exception:
                                            pista_voz = None
                                    ctx_voz = reproductores.atenuar(pista_voz, pct_voz) if (pct_voz < 100 and reproductores is not None and pista_voz) else nullcontext(False)
                                    with ctx_voz:
                                        reproducir()
                        else:
                            voz.hablar(resp)
                    finally:
                        estado_rt["hablando"] = False
                if ui:
                    ui.publicar("error" if error else "esperando")
                return resp

            if ui:
                ui.publicar("pensando", usuario=texto_mostrado or mensaje, etiqueta="Pensando respuesta…")
            with console.status("[cyan]Pensando...[/cyan]"):
                try:
                    resp = cerebro.responder(mensaje)
                except Exception:
                    resp = "Hubo un error al procesar tu solicitud. Puedes volver a intentarlo."
                finally:
                    estado_rt["ocupado"] = False
            if permisos is not None and permisos.cancelado:
                resp = "Solicitud cancelada. Las acciones que ya terminaron no se deshacen automáticamente."
            console.print(f"[bold green]Taki >[/bold green] {resp}\n")
            error = es_respuesta_error(resp)
            if ui:
                # Mostrar el texto sin activar "hablando" todavía: _on_audio_start lo activa al sonar el audio real
                estado_previo = "error" if error else ("esperando" if (silenciado or silencioso_pc) else "pensando")
                ui.publicar(estado_previo, jarvis=resp)
            if not silenciado and not silencioso_pc and not (permisos is not None and permisos.cancelado):
                estado_rt["hablando"] = True
                try:
                    # Sintetizar ANTES de atenuar la música para no bajar el volumen mientras descarga el TTS
                    pct_voz = int(estado_rt.get("atenuacion_escucha", 20))
                    if hasattr(voz, "preparar"):
                        with voz.preparar(resp) as reproducir:
                            if reproducir:
                                pista_voz = None
                                if pct_voz < 100 and reproductores is not None and (ajustes is None or ajustes.activo("pc_control")):
                                    try:
                                        pista_voz = reproductores.actual()
                                    except Exception:
                                        pista_voz = None
                                ctx_voz = reproductores.atenuar(pista_voz, pct_voz) if (pct_voz < 100 and reproductores is not None and pista_voz) else nullcontext(False)
                                with ctx_voz:
                                    reproducir()
                    else:
                        pista_voz = None
                        if pct_voz < 100 and reproductores is not None and (ajustes is None or ajustes.activo("pc_control")):
                            try:
                                pista_voz = reproductores.actual()
                            except Exception:
                                pista_voz = None
                        ctx_voz = reproductores.atenuar(pista_voz, pct_voz) if (pct_voz < 100 and reproductores is not None and pista_voz) else nullcontext(False)
                        with ctx_voz:
                            voz.hablar(resp)
                finally:
                    estado_rt["hablando"] = False
            if ui:
                ui.publicar("error" if error else "esperando")
            return resp

    return procesar


def modo_texto(procesar, ui: Optional[TakiUI]) -> None:
    console.print("[bold cyan]Modo texto activo.[/bold cyan] Escribe tu mensaje (o 'salir' para terminar).\n")
    while True:
        try:
            entrada = input("Tú > ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not entrada:
            continue
        if entrada.lower() in ("salir", "exit", "quit"):
            break
        procesar(entrada, entrada)


def modo_pulsar(procesar, voz: Voz, oido: Oido, ui: Optional[TakiUI], silenciado: bool) -> None:
    console.print("[cyan]Cargando reconocimiento de voz local (Whisper)...[/cyan]")
    oido.cargar_modelo()
    console.print("[bold green]Listo.[/bold green] Presiona ENTER para hablar (Ctrl+C para salir).\n")
    while True:
        try:
            input("Presiona ENTER para empezar a hablar... ")
            if ui:
                ui.publicar("escuchando")
            audio = oido.grabar_manual()
        except (EOFError, KeyboardInterrupt):
            break
        if audio is None:
            if ui:
                ui.publicar("esperando")
            console.print("[dim]No escuché audio suficiente.[/dim]")
            continue
        with console.status("[cyan]Transcribiendo...[/cyan]"):
            texto = oido.transcribir(audio)
        if not texto:
            if ui:
                ui.publicar("esperando")
            console.print("[dim]No entendí nada, intenta de nuevo.[/dim]")
            continue
        console.print(f"[bold white]Tú >[/bold white] {texto}")
        if normalizar(texto) in ("salir", "apagate", "adios", "chao"):
            if ui:
                ui.publicar("hablando", usuario=texto, jarvis="Hasta luego.")
            if not silenciado:
                voz.hablar("Hasta luego.")
            break
        procesar(texto, texto)


MENSAJE_FALLO_ESCUCHA = (
    "No puedo escucharte ahora: revisa que haya un micrófono conectado y, si es la primera vez, "
    "que tengas internet para descargar el modelo de voz. Puedes seguir escribiéndome."
)
MENSAJE_INSTALACION_INCOMPLETA = (
    "A esta instalación le falta un archivo necesario para reconocer tu voz. "
    "Vuelve a instalar Taki; mientras tanto, puedes seguir escribiéndome."
)
ESPERAS_REINTENTO_ESCUCHA = (2.0, 5.0, 15.0, 30.0)


def _mensaje_fallo_escucha(exc: Exception) -> str:
    # ONNX Runtime no usa FileNotFoundError: se reconoce por el archivo del detector de voz.
    return MENSAJE_INSTALACION_INCOMPLETA if "silero_" in str(exc) else MENSAJE_FALLO_ESCUCHA


def _registrar_fallo_escucha(exc: Exception) -> None:
    print(f"Escucha no disponible ({type(exc).__name__}): {exc}", file=sys.stderr, flush=True)


def modo_continuo(
    cfg: Config,
    procesar,
    voz: Voz,
    oido: Oido,
    ui: Optional[TakiUI],
    silenciado: bool,
    estado_rt: dict,
    ajustes: Ajustes,
    despertar_ev: threading.Event,
    reproductores: Optional[Reproductores] = None,
) -> None:
    from contextlib import nullcontext
    if not ajustes.activo("solo_atajo"):
        console.print("[cyan]Cargando reconocimiento de voz local (Whisper)...[/cyan]")
        try:
            oido.cargar_modelo()
        except Exception as exc:
            # El bucle lo reintentará; el chat escrito y los avisos siguen disponibles.
            _registrar_fallo_escucha(exc)
    else:
        console.print("[bold green]Modo bajo consumo activo (Solo atajo / Discord, ~0% CPU).[/bold green]")
    listo_txt = "Taki lista." if voz.es_femenina else "Taki listo."
    console.print(
        f"[bold green]{listo_txt}[/bold green] Di [bold]'{cfg.wake_word.capitalize()}, ...'[/bold] "
        "o usa [bold]Ctrl+Alt+Espacio[/bold] (Ctrl+C para salir).\n"
    )
    from .personalizacion import render_saludo
    saludo=render_saludo(getattr(cfg,'saludo_inicio','Taki en línea. Cuando me necesites, solo llámame.'),getattr(cfg,'user_name',''),getattr(cfg,'nombre_asistente','Taki'))
    if ui:
        ui.publicar("esperando", jarvis=saludo or 'Taki en línea.')
    if not silenciado and getattr(cfg,'saludar_inicio',True) and saludo:
        estado_rt["hablando"] = True
        try:
            voz.hablar(saludo)
        finally:
            estado_rt["hablando"] = False
        time.sleep(0.25)
    if ui:
        ui.publicar("esperando")

    seguir_hasta = 0.0
    fallos_escucha = 0
    while not estado_rt.get("salir"):
        try:
            if estado_rt.get("microfono_apagado"):
                despertar_ev.wait(timeout=0.5);despertar_ev.clear();continue
            if estado_rt.get("ocupado") or estado_rt.get("hablando"):
                despertar_ev.wait(timeout=0.15)
                despertar_ev.clear()
                continue
            ahora = time.monotonic()
            solo_atajo = ajustes.activo("solo_atajo")
            forzado = ahora < estado_rt.get("forzar_hasta", 0.0)

            # En modo bajo consumo: 0% CPU esperando atajo global o cambio en Ajustes
            if solo_atajo and not forzado:
                if ui:
                    ui.publicar("esperando")
                despertar_ev.wait(timeout=1.0)
                despertar_ev.clear()
                continue

            if oido._whisper is None:
                console.print("[cyan]Cargando Whisper local bajo demanda...[/cyan]")
                oido.cargar_modelo()

            estado_rt["seguir_hasta"] = seguir_hasta
            forzado_pendiente = bool(estado_rt.pop("forzado_pendiente", False))
            activacion_directa = forzado or forzado_pendiente
            en_seguimiento = (ahora < seguir_hasta) or activacion_directa
            if ui:
                ui.publicar("escuchando" if en_seguimiento else "esperando")
            version_escucha = estado_rt.get("cancelacion", 0)
            pista_escucha = None
            pct_escucha = int(estado_rt.get("atenuacion_escucha", 20))
            if en_seguimiento and pct_escucha < 100 and reproductores is not None and ajustes.activo("pc_control"):
                try:
                    pista_escucha = reproductores.actual()
                except Exception:
                    pista_escucha = None
            ctx_escucha = reproductores.atenuar(pista_escucha, pct_escucha) if (pct_escucha < 100 and reproductores is not None and pista_escucha) else nullcontext(False)
            # Espera corta estilo Alexa: devuelve el volumen/música rápido si no respondes (2.4 s seguimiento, 5 s botón/wake)
            espera_activa = 5.0 if activacion_directa else min(cfg.follow_up_seconds, 2.4)
            with ctx_escucha as atenuado:
                if atenuado:
                    time.sleep(0.06)
                    if hasattr(oido, "reiniciar_calibracion"):
                        try:
                            oido.reiniciar_calibracion((pct_escucha / 100.0) if pct_escucha > 0 else 0.15)
                        except TypeError:
                            oido.reiniciar_calibracion()
                audio = oido.grabar_frase(
                    max_segundos=14.0 if en_seguimiento else 12.0,
                    espera_inicial=espera_activa if en_seguimiento else 30.0,
                    duracion_silencio=0.70 if en_seguimiento else 0.65,
                )
            fallos_escucha = 0
            if version_escucha != estado_rt.get("cancelacion", 0):
                seguir_hasta = 0.0
                estado_rt["forzado_pendiente"] = False
                continue
            if audio is None:
                # Si se despertó con atajo/botón mientras estaba en espera pasiva, re-entrar inmediatamente en escucha activa
                if estado_rt.get("forzado_pendiente") or (time.monotonic() < estado_rt.get("forzar_hasta", 0.0) and not en_seguimiento):
                    continue
                # Si venció la espera sin respuesta (estilo Alexa), salir de escucha activa y devolver el volumen
                seguir_hasta = 0.0
                estado_rt["forzar_hasta"] = 0.0
                estado_rt["forzado_pendiente"] = False
                if ui and en_seguimiento:
                    ui.publicar("esperando")
                continue

            if ui and en_seguimiento:
                ui.publicar("pensando", etiqueta="Entendiendo tu voz…")
            estado_rt["transcribiendo"] = True
            try:
                texto = oido.transcribir(audio)
            finally:
                estado_rt["transcribiendo"] = False
            if version_escucha != estado_rt.get("cancelacion", 0):
                seguir_hasta = 0.0
                continue
            if not texto:
                if ui and en_seguimiento:
                    ui.publicar("escuchando", etiqueta="No alcancé a escucharte bien")
                continue

            norm = normalizar(texto)
            detectado, orden = extraer_despues_de_wake(texto, cfg.wake_word)
            # Conservar el modo directo si la escucha comenzó con atajo/botón o seguimiento (no expirar mientras el usuario hablaba)
            en_seguimiento = en_seguimiento or (time.monotonic() < seguir_hasta) or (time.monotonic() < estado_rt.get("forzar_hasta", 0.0))

            if not en_seguimiento and not detectado:
                continue

            estado_rt["forzar_hasta"] = 0.0
            mensaje = orden if detectado else texto
            if ui and detectado and mensaje:
                ui.publicar("pensando", usuario=texto, etiqueta="Pensando respuesta…")
            elif ui and detectado:
                ui.publicar("escuchando")
            if detectado and not mensaje:
                console.print(f"[bold white]Tú >[/bold white] {texto}")
                console.print("[bold green]Taki >[/bold green] Te escucho.\n")
                if ui:
                    ui.publicar("escuchando", etiqueta="Dime qué necesitas")
                if not silenciado:
                    reproducir_chime_activacion()
                estado_rt["forzar_hasta"] = time.monotonic() + 6.0
                estado_rt["forzado_pendiente"] = True
                seguir_hasta = time.monotonic() + 6.0
                continue

            console.print(f"[bold white]Tú >[/bold white] {texto}")
            if normalizar(mensaje) in {normalizar(f) for f in FRASES_SALIR}:
                console.print("[bold green]Taki >[/bold green] Hasta luego.\n")
                if ui:
                    ui.publicar("esperando", usuario=texto, jarvis="Hasta luego.")
                if not silenciado:
                    estado_rt["hablando"] = True
                    try:
                        voz.hablar("Hasta luego.")
                    finally:
                        estado_rt["hablando"] = False
                break

            # Cierre inmediato local en seguimiento (ej. "Así estoy bien, gracias"):
            # sin esperar a Gemini ni bajar la música de nuevo.
            if en_seguimiento and not detectado and es_cierre_conversacion(mensaje):
                nombre = (getattr(cfg, "user_name", "") or "").strip()
                saludo_cierre = f"Con gusto{', ' + nombre if nombre else ''}." if "gracias" in normalizar(mensaje) else f"Listo{', ' + nombre if nombre else ''}."
                console.print(f"[bold green]Taki >[/bold green] {saludo_cierre}\n")
                seguir_hasta = 0.0
                estado_rt["forzar_hasta"] = 0.0
                estado_rt["forzado_pendiente"] = False
                if ui:
                    ui.publicar("esperando", usuario=texto, jarvis=saludo_cierre)
                if not silenciado:
                    reproducir_chime_cierre()
                continue

            try:
                resp = procesar(mensaje, texto)
            except Exception as exc:
                # Se escuchó bien; falló la orden. No es un problema del micrófono.
                print(f"Orden de voz fallida ({type(exc).__name__}): {exc}", file=sys.stderr, flush=True)
                seguir_hasta = 0.0
                if ui:
                    ui.publicar("error", jarvis="No pude completar esa solicitud. Puedes intentarlo de nuevo.")
                continue
            resp_str = resp if isinstance(resp, str) else ""
            es_accion_breve = (
                getattr(cfg, "respuestas_acciones", "completo") == "breve"
                and bool(resp_str.strip())
                and "?" not in resp_str
                and len(resp_str.split()) <= 7
            )
            if es_cierre_conversacion(mensaje, resp_str) or _es_inicio_reproduccion(resp_str) or es_accion_breve:
                seguir_hasta = 0.0
                estado_rt["forzar_hasta"] = 0.0
                estado_rt["forzado_pendiente"] = False
                if ui:
                    ui.publicar("esperando")
            else:
                seguir_hasta = time.monotonic() + cfg.follow_up_seconds

        except KeyboardInterrupt:
            break
        except Exception as exc:
            # Sin micrófono, sin modelo o sin red: Taki sigue vivo y vuelve a intentarlo.
            pedido_directo = (
                time.monotonic() < estado_rt.get("forzar_hasta", 0.0) or bool(estado_rt.get("forzado_pendiente"))
            )
            fallos_escucha += 1
            seguir_hasta = 0.0
            estado_rt["forzar_hasta"] = 0.0
            estado_rt["forzado_pendiente"] = False
            _registrar_fallo_escucha(exc)
            if ui and (fallos_escucha == 1 or pedido_directo):
                ui.publicar("error", jarvis=_mensaje_fallo_escucha(exc))
            # El atajo o un cambio en Ajustes despiertan el evento y reintentan de inmediato.
            despertar_ev.clear()
            despertar_ev.wait(timeout=ESPERAS_REINTENTO_ESCUCHA[min(fallos_escucha, len(ESPERAS_REINTENTO_ESCUCHA)) - 1])


def main() -> None:
    parser = argparse.ArgumentParser(description="Taki — Asistente personal de voz en español (Linux y Windows).")
    parser.add_argument("--unificado", action="store_true", help="Motor administrado por la aplicación de bandeja.")
    parser.add_argument("--texto", action="store_true", help="Escribir mensajes en vez de usar el micrófono.")
    parser.add_argument("--pulsar", action="store_true", help="Presionar ENTER para hablar (push-to-talk).")
    parser.add_argument("--silencio", action="store_true", help="No reproducir voz (solo texto en consola).")
    parser.add_argument("--ui", action="store_true", help="Abrir la ventana visual de Taki.")
    parser.add_argument("--sin-ventana", action="store_true", help="Inicia el servidor visual sin abrir navegador.")
    parser.add_argument("--bajo-consumo", action="store_true", help="Modo solo atajo (Ctrl+Alt+Espacio) / Discord sin micrófono continuo.")
    parser.add_argument("--puerto", type=int, default=None, help="Puerto HTTP local exacto (1 a 65535).")
    parser.add_argument("--permisos", choices=("consulta", "supervisado", "amplio"), default=None, help="Selecciona y guarda el modo de permisos.")
    args = parser.parse_args()
    if args.puerto is not None and not 1 <= args.puerto <= 65535:
        parser.error("--puerto debe estar entre 1 y 65535")

    cfg = cargar_config()
    ui: Optional[TakiUI] = None

    def _on_audio_start(env: list[float], fps: int) -> None:
        if ui:
            ui.publicar("musica" if estado_rt.get("dj") else "hablando", envelope=env, fps=fps)

    voz = Voz(
        voice=cfg.tts_voice,
        rate=cfg.tts_rate,
        pitch=cfg.tts_pitch,
        engine=cfg.tts_engine,
        on_audio_start=_on_audio_start,
    )
    servicio_voz=ServicioVoz(voz,cfg.ajustes_path.with_name("voz.json"))
    escritorio=PreferenciasEscritorio(cfg.ajustes_path.with_name("escritorio.json"))
    from .personalizacion import PerfilPersonal
    perfil_personal = PerfilPersonal(cfg.ajustes_path.with_name("personalizacion.json"))
    servicio_conexiones = ServicioConexiones(cfg.ajustes_path.with_name("conexiones.json"), cfg=cfg)
    bots_ref: dict[str, object] = {"dc": None, "tg": None, "reconectar": None}
    memoria = Memoria(cfg.memoria_path)
    ajustes = Ajustes(cfg.ajustes_path)
    apariencia = Apariencia(cfg.ajustes_path.with_name("apariencia.json"))
    reproductores_pc = Reproductores(permitir_api_portada=lambda: ajustes.activo("internet"))
    musica_visual = MonitorMusica(reproductores_pc)
    from .letras import ServicioLetras
    letras_visual = ServicioLetras(cfg.ajustes_path.with_name("letras.json"), musica_visual.consultar,
                                   permitido=lambda: ajustes.activo("internet"))
    espectro_visual = MonitorEspectro()
    monitor_sistema = MonitorSistema()
    clima_visual = ServicioClima(
        ClienteClima(),
        permitido=lambda: ajustes.activo("internet"),
        ruta=cfg.ajustes_path.with_name("clima.json"),
    )
    clima_visual.cargar_guardada()
    if args.bajo_consumo:
        ajustes._valores["solo_atajo"] = True
    despertar_ev = threading.Event()

    def avisar(msg: str, *, guardar_aviso=True) -> None:
        if guardar_aviso:
            servicio_notch.publicar("Taki", msg)
        console.print(f"\n[bold yellow]⏰ Taki >[/bold yellow] {msg}")
        if ui:
            ui.publicar("recordatorio", jarvis=msg)
        if not args.silencio:
            voz.hablar(msg)
        if ui:
            ui.publicar("esperando")

    from .notch import ServicioNotch
    def _alarma_notch(msg):
        if ajustes.activo("modo_no_molestar"):
            return
        if herramientas.notificador.esta_configurado():
            threading.Thread(target=herramientas.notificador.enviar, args=(msg,"Temporizador Taki"), daemon=True).start()
        avisar(msg, guardar_aviso=False)

    servicio_notch = ServicioNotch(cfg.ajustes_path.with_name("notch.json"), on_aviso=_alarma_notch, iniciar=False)

    permisos_ref = [None]

    def _mostrar_clima(lugar):
        if ui:
            resultado = clima_visual.solicitar({"ciudad": lugar})
            if resultado.get("ok"):
                ui.publicar("clima", etiqueta=lugar)

    herramientas = Herramientas(
        cfg,
        memoria,
        on_aviso=avisar,
        ajustes=ajustes,
        on_cambio_ajustes=despertar_ev.set,
    )
    herramientas.servicio_notch = servicio_notch
    servicio_notch.iniciar()
    herramientas.on_clima_visual = _mostrar_clima
    herramientas.on_agenda_visual = lambda: ui.publicar("agenda") if ui else None
    herramientas._monitor_sistema = monitor_sistema
    herramientas.reproductores = reproductores_pc
    cerebro = Cerebro(
        cfg,
        memoria,
        herramientas,
        on_estado=lambda est: ui.publicar(est) if ui else None,
        get_live_frame=lambda: ui.ultimo_frame() if ui else None,
        get_cam_frame=lambda: ui.ultimo_frame_camara() if ui else None,
    )

    def _evento_permiso(estado: str, data: dict) -> None:
        if ui:
            if estado == "permiso":
                ui.publicar("permiso", permiso=data)
            else:
                ui.publicar("ejecutando", accion=data.get("nombre", ""))
        elif estado == "permiso":
            console.print("[yellow]Esta acción requiere aprobación en la ventana. Inicia con --ui o start_isla.[/yellow]")
            if permisos_ref[0]:
                permisos_ref[0].decidir(data["id"], False)

    permisos = GestorPermisos(cfg.ajustes_path.with_name("permisos.json"), on_evento=_evento_permiso)
    permisos_ref[0] = permisos
    if args.permisos:
        permisos.establecer_modo(args.permisos)
    herramientas.permisos = permisos

    proveedor = f"Gemini ({cfg.gemini_model})" if cfg.ai_provider == "gemini" else f"Ollama ({cfg.ollama_model})"
    voz_info = cfg.tts_voice
    canales_cel = ", ".join(herramientas.notificador.canales_activos()) or "Opcional"
    console.print(
        Panel.fit(
            f"[bold cyan]TAKI 3D[/bold cyan]\n"
            f"IA: [green]{proveedor}[/green] | Voz: [yellow]{voz_info}[/yellow] | "
            f"Celular: [blue]{canales_cel}[/blue] | "
            f"Domótica HA: [magenta]{'Activa' if (cfg.ha_url and cfg.ha_token) else 'Opcional'}[/magenta]",
            border_style="cyan",
        )
    )

    if cfg.ai_provider == "gemini" and not cfg.gemini_api_key:
        console.print(
            "[bold yellow]Aviso:[/bold yellow] Aún no pusiste tu [bold]GEMINI_API_KEY[/bold] en el archivo [bold].env[/bold].\n"
            "Consíguela gratis en: [underline]https://aistudio.google.com/apikey[/underline]\n"
            "Luego abre [bold].env[/bold] y pega tu clave en [bold]GEMINI_API_KEY=...[/bold].\n"
        )
        return

    procesar_ref = [None]
    estado_rt = {
        "hablando": False,
        "forzar_hasta": 0.0,
        "procesamiento_lock": threading.RLock(),
        "atenuacion_escucha": int(escritorio.serializar().get("atenuacion_escucha", 20)),
        "confirmacion_rapida": str(escritorio.serializar().get("confirmacion_rapida", "sonido") or "sonido"),
    }
    if args.unificado:
        initial=escritorio.serializar()['activacion']
        ajustes._valores['solo_atajo']=initial!='voz'
        estado_rt['microfono_apagado']=initial=='apagado'
    oido_ref: list[Optional[Oido]] = [None]

    def _callar() -> None:
        voz.detener()
        estado_rt["hablando"] = False
        if ui:
            ui.publicar("esperando")

    def _on_hotkey() -> None:
        if estado_rt.get("microfono_apagado"):
            return
        """Atajo global (Ctrl+Alt+Espacio) o botón de micrófono: si habla lo calla; si espera, activa escucha directa."""
        if estado_rt.get("hablando"):
            console.print("[dim]Atajo global: silenciado.[/dim]")
            _callar()
        else:
            estado_rt["forzar_hasta"] = time.monotonic() + max(18.0, cfg.follow_up_seconds)
            estado_rt["forzado_pendiente"] = True
            # Si el oído estaba en espera pasiva silenciosa (sin grabar voz), despertarlo al instante sin cancelar la intención
            if oido_ref[0] is not None and not oido_ref[0].ocupado:
                oido_ref[0].cancelar()
            despertar_ev.set()
            console.print("[bold cyan]Atajo global: escuchando directo (sin wake-word)...[/bold cyan]")
            if ui:
                ui.publicar("escuchando")

    def _cancelar() -> None:
        estado_rt["cancelacion"] = estado_rt.get("cancelacion", 0) + 1
        estado_rt["forzar_hasta"] = 0.0
        estado_rt["forzado_pendiente"] = False
        if oido_ref[0] is not None:
            oido_ref[0].cancelar()
        permisos.cancelar()
        _callar()
        if ui:
            ui.publicar("esperando", jarvis="Solicitud cancelada. Puedes iniciar otra cuando quieras.")

    def _emitir_dj(reproducir):
        # Cerrar una captura de wake-word antes de que el asistente pueda oírse a sí mismo.
        estado_rt["dj"] = estado_rt["hablando"] = True
        if oido_ref[0] is not None:
            oido_ref[0].cancelar()
        try:
            return reproducir()
        finally:
            estado_rt["dj"] = estado_rt["hablando"] = False
            despertar_ev.set()

    def _bloqueo_dj():
        if args.pulsar:
            return "DJ en pausa durante el modo pulsar"
        if ui and ui._estado.get("estado") == "escuchando" and not estado_rt.get("dj"):
            return "Escucha activa; el DJ espera"
        estado = {**estado_rt, "hablando":False} if estado_rt.get("dj") else estado_rt
        return motivo_bloqueo(estado, ajustes, permisos, oido=None if estado_rt.get("dj") else oido_ref[0],
                             silencio=args.silencio, proveedor=cfg.ai_provider)

    dj = ModoDJ(cfg.ajustes_path.with_name("dj.json"), Reproductores(), GeneradorDJ(cfg, internet=lambda:ajustes.activo("internet")), voz.hablar,
                bloqueado=_bloqueo_dj, version=lambda:estado_rt.get("cancelacion", 0),
                lock=estado_rt["procesamiento_lock"], detener_voz=voz.detener,
                preparar=voz.preparar, emitir=_emitir_dj,
                publicar=lambda estado, texto:ui.publicar(estado, jarvis=texto) if ui else None)

    if args.ui:
        def _desde_ui(texto: str) -> None:
            console.print(f"[bold white]Tú (UI) >[/bold white] {texto}")
            if procesar_ref[0]:
                procesar_ref[0](texto, texto)

        def _get_voz_info() -> dict:
            return {
                "voice": voz.voice,
                "rate": voz.rate,
                "pitch": voz.pitch,
                "engine": voz.engine,
                "genero": voz.genero,
            }

        def _cambiar_voz(voice: str, rate: str, pitch: str, probar: bool) -> dict:
            cambios={"engine":"edge"}
            if voice:cambios["voice"]=voice
            if rate:cambios["rate"]=rate
            if pitch:cambios["pitch"]=pitch
            servicio_voz.actualizar(cambios)
            with estado_rt["procesamiento_lock"]:
                cerebro.actualizar_genero_voz(voz.voice)
            nuevo_meta = f"{cfg.gemini_model} · {voz.voice}"
            if ui:
                ui.publicar("esperando", meta=nuevo_meta)
            if probar and not args.silencio:
                def _hablar_prueba():
                    voz.detener()
                    msg = (
                        "Hola, esta es mi nueva voz. Ya estoy lista para ayudarte."
                        if voz.es_femenina
                        else "Hola, esta es mi nueva voz. Ya estoy listo para ayudarte."
                    )
                    if ui:
                        ui.publicar("pensando", jarvis=msg, meta=nuevo_meta)
                    estado_rt["hablando"] = True
                    try:
                        voz.hablar(msg)
                    finally:
                        estado_rt["hablando"] = False
                    if ui:
                        ui.publicar("esperando")
                threading.Thread(target=_hablar_prueba, daemon=True).start()
            return _get_voz_info()

        def _actualizar_escritorio(data):
            return aplicar_escritorio(
                data,
                escritorio,
                ajustes,
                estado_rt,
                get_oido=lambda: oido_ref[0],
                on_cancelar=_cancelar,
                on_despertar=despertar_ev.set,
            )

        def _listar_microfonos() -> dict:
            ops = escritorio.serializar()
            perfil_cfg = ops.get("oido_perfil", "auto")
            aec_cfg = bool(ops.get("cancelacion_eco", False))
            if oido_ref[0] is not None:
                info_oido = oido_ref[0].estado_oido()
            else:
                res_p = resolver_perfil_oido(perfil_cfg, modelo_explicit=cfg.whisper_model)
                disp_aec, mot_aec = aec_disponible()
                info_oido = {
                    "perfil": perfil_cfg,
                    "modelo": res_p["modelo"],
                    "dispositivo_ia": res_p["dispositivo"],
                    "compute_type": res_p["compute_type"],
                    "etiqueta": res_p["etiqueta"],
                    "resumen_hw": res_p["resumen_hw"],
                    "cancelacion_eco": aec_cfg,
                    "aec_disponible": disp_aec,
                    "aec_activo": False,
                    "aec_motivo": mot_aec,
                }
            return {
                "dispositivos": listar_microfonos(),
                "actual": ops.get("microfono", ""),
                "ganancia": ops.get("microfono_ganancia", 100),
                "sensibilidad": ops.get("microfono_sensibilidad", 50),
                "oido_perfil": perfil_cfg,
                "oido_info": info_oido,
                "cancelacion_eco": aec_cfg,
            }

        def _probar_microfono(data: dict) -> dict:
            ops = escritorio.serializar()
            disp = data.get("microfono", ops.get("microfono", ""))
            gan = data.get("microfono_ganancia", ops.get("microfono_ganancia", 100))
            if not isinstance(disp, str) or len(disp) > 160:
                raise ValueError("Micrófono no válido.")
            try:
                gan_int = max(50, min(250, int(gan)))
            except (TypeError, ValueError):
                raise ValueError("Ganancia no válida.") from None
            fuente_aec = oido_ref[0].fuente_aec_activa() if oido_ref[0] is not None else ""
            return medir_nivel_microfono(dispositivo=disp, ganancia_pct=gan_int, fuente_aec=fuente_aec)

        def _salir():
            estado_rt['salir']=True;_cancelar();despertar_ev.set()

        # Si el proceso padre (La Isla / Escritorio) muere inesperadamente, cerrar este motor para no dejar instancias duplicadas.
        import os as _os
        _parent_pid_raw = _os.environ.get("TAKI_PARENT_PID", "").strip()
        if _parent_pid_raw.isdigit():
            _parent_pid = int(_parent_pid_raw)
            def _vigilar_padre() -> None:
                import psutil as _psutil
                while not estado_rt.get("salir"):
                    time.sleep(1.0)
                    huerfano = (hasattr(_os, "getppid") and _os.getppid() != _parent_pid) or not _psutil.pid_exists(_parent_pid)
                    if huerfano:
                        _salir()
                        return
            threading.Thread(target=_vigilar_padre, daemon=True, name="taki-parent-watch").start()

        def _probar_voz(data):
            if not estado_rt['procesamiento_lock'].acquire(blocking=False):
                raise ValueError('Espera a que termine la conversación para probar la voz.')
            try:
                estado_rt['hablando']=True
                if oido_ref[0] is not None:oido_ref[0].cancelar()
                return servicio_voz.probar(data)
            finally:
                estado_rt['hablando']=False;estado_rt['procesamiento_lock'].release()
                if ui:ui.publicar('esperando')

        def _get_ajustes() -> dict:
            return ajustes.serializar()

        def _actualizar_ajustes(cambios: dict) -> dict:
            return aplicar_ajustes(
                cambios,
                ajustes,
                escritorio,
                herramientas,
                cerebro,
                estado_rt,
                lock=estado_rt["procesamiento_lock"],
                get_oido=lambda: oido_ref[0],
                on_despertar=despertar_ev.set,
            )

        def _exportar_datos() -> dict:
            """Empaqueta memoria, notas, recordatorios, ajustes e historial (SIN claves privadas .env)."""
            panel = herramientas.obtener_panel_datos()
            return {
                "version": 1,
                "exportado_en": datetime.now().isoformat(timespec="seconds"),
                "memoria": panel.get("recuerdos", []),
                "notas": panel.get("notas", []),
                "recordatorios": panel.get("recordatorios", []),
                "ajustes": ajustes.serializar().get("valores", {}),
                "historial": cerebro.obtener_historial(),
            }

        def _importar_datos(respaldo: dict) -> dict:
            """Restaura un archivo de respaldo JSON generado por Taki."""
            try:
                validar_respaldo(respaldo)
                with estado_rt["procesamiento_lock"], herramientas._datos_lock:
                    # La instancia compartida cambia sólo después de persistir la memoria.
                    if "memoria" in respaldo:
                        memoria.reemplazar(respaldo["memoria"])
                    if "notas" in respaldo:
                        escribir_json_atomico(cfg.notas_path, respaldo["notas"])
                    if "recordatorios" in respaldo:
                        escribir_json_atomico(cfg.recordatorios_path, respaldo["recordatorios"])
                    if "ajustes" in respaldo:
                        ajustes.actualizar(respaldo["ajustes"])
                        herramientas.modo_no_molestar = ajustes.activo("modo_no_molestar")
                        despertar_ev.set()
                    if "historial" in respaldo:
                        escribir_json_atomico(cfg.historial_path, respaldo["historial"][-40:])
                    cerebro.recargar_historial_desde_disco()
                    cerebro.recargar_herramientas()
                return {"ok": True}
            except (ValueError, TypeError, OSError) as exc:
                return {"ok": False, "error": str(exc)}

        def _actualizar_apariencia(datos: dict) -> dict:
            return aplicar_apariencia(datos, apariencia, get_ui=lambda: ui)

        def _actualizar_perfil(datos: dict) -> dict:
            return aplicar_perfil(
                datos,
                perfil_personal,
                cfg,
                cerebro,
                lock=estado_rt["procesamiento_lock"],
                get_oido=lambda: oido_ref[0],
            )

        def _get_ia() -> dict:
            return obtener_estado_ia(cfg)

        def _actualizar_ia(datos: dict) -> dict:
            return aplicar_configuracion_ia(
                datos,
                cfg,
                cerebro,
                lock=estado_rt["procesamiento_lock"],
            )

        def _actualizar_conexiones(datos: dict) -> dict:
            return aplicar_conexiones(
                datos,
                servicio_conexiones,
                herramientas=herramientas,
                get_reconectar=lambda: bots_ref.get("reconectar"),
            )

        def _probar_conexiones(canal: str) -> dict:
            return probar_conexion(canal, servicio_conexiones, ajustes)

        def _abrir_extension(navegador: str) -> dict:
            import platform as _plat
            import shutil as _shutil
            import subprocess as _sub
            import os as _os

            ext_dir = (BASE_DIR / "extension" / "taki-yt").resolve()
            if not (ext_dir / "manifest.json").is_file():
                return {"ok": False, "error": "No encontré la carpeta de la extensión taki-yt."}
            sistema = _plat.system()
            try:
                if sistema == "Windows":
                    _os.startfile(str(ext_dir))  # type: ignore[attr-defined]
                elif sistema == "Darwin":
                    _sub.Popen(["open", str(ext_dir)], stdout=_sub.DEVNULL, stderr=_sub.DEVNULL)
                elif _shutil.which("xdg-open"):
                    _sub.Popen(["xdg-open", str(ext_dir)], stdout=_sub.DEVNULL, stderr=_sub.DEVNULL)
            except Exception:
                pass
            if navegador == "firefox":
                ff = _shutil.which("firefox")
                dist_dir = (BASE_DIR / "extension" / "dist").resolve()
                xpis = sorted(dist_dir.glob("*.xpi")) if dist_dir.is_dir() else []
                if xpis:
                    xpi = xpis[-1]
                    if ff:
                        try:
                            _sub.Popen([ff, str(xpi)], stdout=_sub.DEVNULL, stderr=_sub.DEVNULL)
                        except Exception:
                            pass
                    return {
                        "ok": True,
                        "ruta": str(xpi),
                        "mensaje": f"Se abrió {xpi.name} en Firefox. Haz clic en «Añadir» para instalarla de forma permanente.",
                    }
                if ff:
                    try:
                        _sub.Popen([ff, "about:debugging#/runtime/this-firefox"], stdout=_sub.DEVNULL, stderr=_sub.DEVNULL)
                    except Exception:
                        pass
                return {
                    "ok": True,
                    "ruta": str(ext_dir),
                    "mensaje": "En Firefox: entra a «Este Firefox» (menú izquierdo) → «Cargar complemento temporal…» y elige manifest.json.",
                }
            if navegador == "chromium":
                return {
                    "ok": True,
                    "ruta": str(ext_dir),
                    "mensaje": "Abre chrome://extensions (o edge://extensions), activa «Modo desarrollador» → «Cargar descomprimida» y elige la carpeta taki-yt.",
                }
            return {"ok": True, "ruta": str(ext_dir), "mensaje": f"Carpeta abierta: {ext_dir}"}

        def _controlar_musica(accion: str) -> dict:
            if not ajustes.activo("pc_control"):
                return {"ok": False, "error": "Control multimedia desactivado."}
            res = reproductores_pc.controlar_detallado(accion)
            if res.get("ok"):
                musica_visual.forzar_refresco()
            return res

        def _reiniciar_charla() -> None:
            with estado_rt["procesamiento_lock"]:
                cerebro.limpiar_historial()

        ui = TakiUI(
            meta=f"{cfg.gemini_model} · {voz_info}",
            on_texto=_desde_ui,
            on_callar=_callar,
            on_cambiar_voz=_cambiar_voz,
            get_voz_info=_get_voz_info,
            get_voz_config=servicio_voz.configuracion,
            on_voz_config=servicio_voz.actualizar,
            on_voz_voces=servicio_voz.listar_voces,
            on_voz_probar=_probar_voz,
            get_escritorio=escritorio.serializar,
            on_escritorio=_actualizar_escritorio,
            get_perfil=perfil_personal.serializar,
            on_perfil=_actualizar_perfil,
            get_ia=_get_ia,
            on_ia=_actualizar_ia,
            get_conexiones=servicio_conexiones.estado,
            on_conexiones=_actualizar_conexiones,
            on_probar_conexiones=_probar_conexiones,
            get_microfonos=_listar_microfonos,
            on_probar_microfono=_probar_microfono,
            on_extension=_abrir_extension,
            on_salir=_salir,
            on_hotkey=_on_hotkey,
            get_ajustes=_get_ajustes,
            on_actualizar_ajustes=_actualizar_ajustes,
            get_panel_datos=herramientas.obtener_panel_datos,
            on_panel_datos=herramientas.accion_panel_datos,
            get_historial=cerebro.obtener_historial,
            on_nueva_charla=lambda: _reiniciar_charla(),
            get_permisos=permisos.serializar,
            on_permiso=lambda d: {"ok": permisos.decidir(d["id"], d["permitir"])},
            on_modo_permisos=lambda d: permisos.establecer_modo(d.get("modo", "")),
            on_cancelar=_cancelar,
            get_dj=dj.serializar,
            on_dj=dj.actualizar,
            on_dj_comentar=dj.solicitar,
            get_apariencia=apariencia.serializar,
            on_apariencia=_actualizar_apariencia,
            get_musica=musica_visual.consultar,
            get_letras=letras_visual.estado, on_letras=letras_visual.actualizar,
            get_notch=servicio_notch.estado, on_notch=servicio_notch.accion,
            get_espectro=espectro_visual.consultar,
            get_musica_portada=reproductores_pc.portada_local,
            on_musica_control=_controlar_musica,
            get_clima=clima_visual.estado,
            on_clima=clima_visual.solicitar,
            get_sistema=monitor_sistema.consultar,
            puerto=args.puerto if args.puerto is not None else 8765,
            puerto_exacto=args.puerto is not None,
            on_exportar_datos=_exportar_datos,
            on_importar_datos=_importar_datos,
        )
        ui.iniciar(abrir_ventana=not args.sin_ventana)
        console.print(f"[bold magenta]Taki visual activo en:[/bold magenta] {ui.url}\n")
        if args.sin_ventana and not ui.tiene_ventana:
            console.print(f"Para abrirlo en un navegador (una sola vez, durante 10 minutos): {ui.enlace_entrada()}\n", soft_wrap=True)

    procesar = crear_procesador(
        cerebro,
        voz,
        ui,
        args.silencio,
        estado_rt,
        reproductores=reproductores_pc,
        ajustes=ajustes,
        on_refrescar_musica=musica_visual.forzar_refresco,
    )
    procesar_ref[0] = procesar
    # Precalentar cliente Gemini/esquemas en segundo plano para evitar latencia extra en el primer turno
    if cfg.ai_provider == "gemini" and cfg.gemini_api_key:
        def _precalentar_ia():
            try:
                with cerebro._sesion_lock:
                    if cerebro._chat is None:
                        cerebro._iniciar_gemini()
            except Exception:
                pass
        threading.Thread(target=_precalentar_ia, daemon=True, name="taki-warmup").start()
    dj.iniciar()

    # Atajo global nativo en Windows (en Linux GNOME Wayland usa instalar_atajo_gnome.sh -> /hotkey)
    atajo_win = AtajoGlobalWindows(_on_hotkey)
    if atajo_win.iniciar():
        console.print("[dim]Atajo global activo: Ctrl + Alt + Espacio[/dim]")

    # Bot bidireccional de Telegram (texto y notas de voz desde celular / Galaxy Watch)
    def _transcribir_tg(audio_np) -> str:
        if oido_ref[0] is None:
            mic_ops = escritorio.serializar()
            oido_ref[0] = Oido(
                modelo=cfg.whisper_model,
                idioma=cfg.language,
                umbral_silencio=cfg.silence_threshold,
                duracion_silencio=cfg.silence_duration,
                perfil=mic_ops.get("oido_perfil", "auto"),
                contexto_musical=cfg.gustos_musicales,
                nombre_asistente=cfg.nombre_asistente,
            )
            oido_ref[0].cargar_modelo()
        return oido_ref[0].transcribir(audio_np)

    def _crear_tg_bot():
        return TelegramBotListener(
            cfg=cfg,
            on_mensaje=lambda txt: procesar(txt, f"[Telegram] {txt}", silencioso_pc=True),
            on_silenciar=_callar,
            transcribir_audio=_transcribir_tg,
            get_voz_cfg=lambda: (voz.voice, voz.rate, voz.pitch),
            on_log=lambda m: console.print(f"[bold blue]{m}[/bold blue]"),
        )

    def _confirmar_rapido_remoto() -> Optional[str]:
        if herramientas.tiene_pendientes_confirmacion():
            res = herramientas.confirmar_recordatorio("")
            if ui:
                ui.publicar("esperando")
            return res
        return None

    def _crear_dc_bot():
        return DiscordBotListener(
            cfg=cfg,
            on_mensaje=lambda txt: procesar(txt, f"[Discord] {txt}", silencioso_pc=True),
            on_silenciar=_callar,
            transcribir_audio=_transcribir_tg,
            get_voz_cfg=lambda: (voz.voice, voz.rate, voz.pitch),
            on_log=lambda m: console.print(f"[bold magenta]{m}[/bold magenta]"),
            on_confirmar_rapido=_confirmar_rapido_remoto,
        )

    tg_bot = _crear_tg_bot()
    bots_ref["tg"] = tg_bot
    if tg_bot.iniciar():
        console.print("[bold blue]Telegram bidireccional activo[/bold blue] (texto y notas de voz desde tu cel/reloj).\n")

    dc_bot = _crear_dc_bot()
    bots_ref["dc"] = dc_bot
    if dc_bot.iniciar():
        console.print("[bold magenta]Discord bidireccional activo[/bold magenta] (DM privado con texto y notas de voz).\n")

    def _reconectar_bots() -> None:
        old_tg = bots_ref.get("tg")
        if old_tg is not None:
            try:
                old_tg.detener()
            except Exception:
                pass
        nuevo_tg = _crear_tg_bot()
        bots_ref["tg"] = nuevo_tg
        nuevo_tg.iniciar()

        old_dc = bots_ref.get("dc")
        if old_dc is not None:
            try:
                old_dc.detener()
            except Exception:
                pass
        nuevo_dc = _crear_dc_bot()
        bots_ref["dc"] = nuevo_dc
        nuevo_dc.iniciar()

    bots_ref["reconectar"] = _reconectar_bots

    try:
        if args.texto:
            modo_texto(procesar, ui)
        else:
            mic_ops = escritorio.serializar()
            perfil_inicial = "ligero" if args.bajo_consumo else mic_ops.get("oido_perfil", "auto")
            oido = Oido(
                modelo=cfg.whisper_model,
                idioma=cfg.language,
                umbral_silencio=sensibilidad_a_umbral(mic_ops.get("microfono_sensibilidad", 50)),
                duracion_silencio=min(cfg.silence_duration, 0.72),
                dispositivo=mic_ops.get("microfono", ""),
                ganancia=float(mic_ops.get("microfono_ganancia", 100)) / 100.0,
                perfil=perfil_inicial,
                cancelacion_eco=bool(mic_ops.get("cancelacion_eco", False)),
                contexto_musical=cfg.gustos_musicales,
                nombre_asistente=cfg.nombre_asistente,
            )
            oido_ref[0] = oido
            if args.pulsar:
                modo_pulsar(procesar, voz, oido, ui, args.silencio)
            else:
                modo_continuo(cfg, procesar, voz, oido, ui, args.silencio, estado_rt, ajustes, despertar_ev, reproductores=reproductores_pc)
    finally:
        if oido_ref[0] is not None:
            oido_ref[0].cerrar()
        servicio_notch.cerrar()
        letras_visual.cerrar()
        espectro_visual.cerrar()
        musica_visual.cerrar()
        clima_visual.cerrar()
        dj.cerrar()
        if bots_ref.get("dc") is not None:
            bots_ref["dc"].detener()
        if bots_ref.get("tg") is not None:
            bots_ref["tg"].detener()
        atajo_win.detener()
        permisos.cerrar()
        herramientas.cancelar_temporizadores()
        cerebro.cerrar()
        voz.detener()
        if ui:
            ui.cerrar()
        console.print("\n[dim]Taki apagado.[/dim]")


if __name__ == "__main__":
    main()
