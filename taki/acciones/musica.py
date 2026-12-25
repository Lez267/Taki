"""Operaciones de musica. La fachada conserva el estado y el contrato público.

Los manejadores usan el contexto recibido en cada llamada; no lo copian ni
importan Herramientas. Las llamadas a otros dominios pasan por su interfaz.
"""
from __future__ import annotations

import shutil
import subprocess
import time
from .. import multimedia
from .comun import ES_WINDOWS


def _win_tecla(vk_code: int, veces: int = 1) -> None:
    """Envía una tecla multimedia/volumen en Windows usando ctypes (sin dependencias extra)."""
    import ctypes

    user32 = ctypes.windll.user32
    KEYEVENTF_KEYUP = 0x0002
    for _ in range(max(1, veces)):
        user32.keybd_event(vk_code, 0, 0, 0)
        time.sleep(0.02)
        user32.keybd_event(vk_code, 0, KEYEVENTF_KEYUP, 0)
        time.sleep(0.02)


def controlar_volumen(contexto, accion: str, porcentaje: int = 0) -> str:
    accion = accion.strip().lower()
    paso = max(5, min(50, porcentaje or 10))

    if ES_WINDOWS:
        VK_VOLUME_MUTE, VK_VOLUME_DOWN, VK_VOLUME_UP = 0xAD, 0xAE, 0xAF
        pasos_win = max(1, paso // 2)
        if accion == "subir":
            _win_tecla(VK_VOLUME_UP, pasos_win)
            return f"Volumen subido aproximadamente un {paso}%."
        if accion == "bajar":
            _win_tecla(VK_VOLUME_DOWN, pasos_win)
            return f"Volumen bajado aproximadamente un {paso}%."
        if accion in ("silenciar", "activar_sonido", "desilenciar"):
            _win_tecla(VK_VOLUME_MUTE, 1)
            return "Silencio alternado en Windows."
        if accion == "poner":
            nivel = max(0, min(100, porcentaje))
            _win_tecla(VK_VOLUME_DOWN, 50)
            _win_tecla(VK_VOLUME_UP, nivel // 2)
            return f"Volumen ajustado cerca del {nivel}%."
        return f"Acción de volumen no reconocida: {accion}"

    if not shutil.which("pactl"):
        return "No encontré pactl para controlar el volumen."
    if accion == "subir":
        cmd = ["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"+{paso}%"]
        msg = f"Volumen subido un {paso}%."
    elif accion == "bajar":
        cmd = ["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"-{paso}%"]
        msg = f"Volumen bajado un {paso}%."
    elif accion == "poner":
        nivel = max(0, min(100, porcentaje))
        cmd = ["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{nivel}%"]
        msg = f"Volumen ajustado al {nivel}%."
    elif accion == "silenciar":
        cmd = ["pactl", "set-sink-mute", "@DEFAULT_SINK@", "1"]
        msg = "Audio silenciado."
    elif accion in ("activar_sonido", "desilenciar"):
        cmd = ["pactl", "set-sink-mute", "@DEFAULT_SINK@", "0"]
        msg = "Audio reactivado."
    else:
        return f"Acción de volumen no reconocida: {accion}"
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    return msg


_ALIAS_MUSICA = {
    "pausar": "pausar",
    "pausa": "pausar",
    "pause": "pausar",
    "detener": "pausar",
    "parar": "pausar",
    "stop": "pausar",
    "reproducir": "reproducir",
    "play": "reproducir",
    "reanudar": "reproducir",
    "continuar": "reproducir",
    "alternar": "alternar",
    "play-pause": "alternar",
    "play_pause": "alternar",
    "toggle": "alternar",
    "siguiente": "siguiente",
    "next": "siguiente",
    "saltar": "siguiente",
    "anterior": "anterior",
    "previous": "anterior",
    "prev": "anterior",
    "atras": "anterior",
    "atrás": "anterior",
    "estado": "estado",
}


_ULTIMO_PLAYER_ACTIVO = ""


def _estado_playerctl(player: str = "") -> str:
    cmd = ["playerctl", "--player", player, "status"] if player else ["playerctl", "status"]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    return res.stdout.strip() if res.returncode == 0 else ""


def _listar_reproductores_mpris() -> list[tuple[str, str]]:
    res = subprocess.run(["playerctl", "-l"], capture_output=True, text=True, check=False)
    if res.returncode != 0:
        return []
    salida: list[tuple[str, str]] = []
    for linea in res.stdout.splitlines()[:8]:
        nombre = linea.strip()
        if not nombre:
            continue
        salida.append((nombre, _estado_playerctl(nombre)))
    return salida


def _preferencia_reproductor(nombre: str) -> int:
    low = nombre.casefold()
    if any(app in low for app in ("spotify", "rhythmbox", "tidal", "elisa", "strawberry", "lollypop", "clementine", "vlc")):
        return 0
    if any(nav in low for nav in ("firefox", "brave", "chrome", "edge", "zen", "opera", "vivaldi")):
        return 1
    if "chromium" in low:
        return 3
    return 2


def _elegir_reproductores_objetivo(
    accion_norm: str,
    estados: list[tuple[str, str]],
    ultimo: str = "",
) -> list[str]:
    if not estados:
        return []
    playing = [p for p, st in estados if st == "Playing"]
    paused = [p for p, st in estados if st == "Paused"]
    otros = [p for p, st in estados if st not in ("Playing", "Paused")]

    if accion_norm == "pausar":
        if playing:
            if ultimo in playing:
                return [ultimo, *[p for p in playing if p != ultimo]]
            return playing
        if ultimo and any(p == ultimo for p, _ in estados):
            return [ultimo]
        orden = sorted(paused, key=_preferencia_reproductor) or otros
        return orden[:1]

    if accion_norm == "reproducir":
        if playing:
            return [ultimo] if ultimo in playing else [playing[0]]
        if ultimo and ultimo in paused:
            return [ultimo]
        if paused:
            return [sorted(paused, key=_preferencia_reproductor)[0]]
        if ultimo and any(p == ultimo for p, _ in estados):
            return [ultimo]
        return otros[:1]

    # siguiente, anterior, alternar, estado: priorizar siempre quien esté reproduciendo
    if playing:
        return [ultimo] if ultimo in playing else [playing[0]]
    if ultimo and ultimo in paused:
        return [ultimo]
    if paused:
        return [sorted(paused, key=_preferencia_reproductor)[0]]
    if ultimo and any(p == ultimo for p, _ in estados):
        return [ultimo]
    return otros[:1]


def controlar_musica(contexto, accion: str) -> str:
    global _ULTIMO_PLAYER_ACTIVO
    raw = accion.strip().lower()
    accion_norm = _ALIAS_MUSICA.get(raw, raw)

    if ES_WINDOWS:
        VK_MEDIA_NEXT_TRACK, VK_MEDIA_PREV_TRACK, VK_MEDIA_PLAY_PAUSE = 0xB0, 0xB1, 0xB3
        if accion_norm in ("pausar", "reproducir", "alternar"):
            _win_tecla(VK_MEDIA_PLAY_PAUSE, 1)
            return f"Listo, ejecutado: {accion_norm}."
        if accion_norm == "siguiente":
            _win_tecla(VK_MEDIA_NEXT_TRACK, 1)
            return "Pasando a la siguiente canción."
        if accion_norm == "anterior":
            _win_tecla(VK_MEDIA_PREV_TRACK, 1)
            return "Regresando a la canción anterior."
        if accion_norm == "estado":
            return "En Windows puedo pausar, reanudar y cambiar canción con teclas multimedia."
        return f"Acción multimedia no reconocida: {accion}"

    if not shutil.which("playerctl"):
        return "No encontré playerctl instalado."
    mapa = {
        "pausar": "pause",
        "reproducir": "play",
        "alternar": "play-pause",
        "siguiente": "next",
        "anterior": "previous",
    }

    reprod_ctx = getattr(contexto, "reproductores", None)
    ultimo = getattr(reprod_ctx, "_ultimo_player", "") or _ULTIMO_PLAYER_ACTIVO
    estados = _listar_reproductores_mpris()
    objetivos = _elegir_reproductores_objetivo(accion_norm, estados, ultimo=ultimo)

    if accion_norm == "estado":
        cmd = ["playerctl", "--player", objetivos[0], "metadata", "--format", "{{artist}} - {{title}} ({{status}})"] if objetivos else [
            "playerctl", "metadata", "--format", "{{artist}} - {{title}} ({{status}})"
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, check=False)
        salida = res.stdout.strip()
        return salida if salida else "No hay música reproduciéndose ahora mismo."

    sub = mapa.get(accion_norm)
    if not sub:
        return f"Acción multimedia no reconocida: {accion}"

    if not objetivos:
        res = subprocess.run(["playerctl", sub], capture_output=True, text=True, check=False)
        if res.returncode != 0:
            return "No hay ningún reproductor multimedia activo."
        return f"Listo, ejecutado: {accion_norm}."

    ok_alguno = False
    for objetivo in objetivos:
        res = subprocess.run(["playerctl", "--player", objetivo, sub], capture_output=True, text=True, check=False)
        if res.returncode == 0:
            ok_alguno = True
    if not ok_alguno:
        principal = objetivos[0]
        if accion_norm in ("siguiente", "anterior"):
            es_nav = any(k in principal.casefold() for k in ("firefox", "chrom", "brave", "edge", "opera", "vivaldi", "zen"))
            if es_nav:
                return "El navegador no permite cambiar de video aquí; abre una playlist o activa la extensión Taki YT."
            return "Este reproductor no admite cambiar de pista en este momento."
        return "No hay ningún reproductor multimedia activo."

    principal = objetivos[0]
    _ULTIMO_PLAYER_ACTIVO = principal

    if accion_norm == "pausar":
        time.sleep(0.15)
        if _estado_playerctl(principal) == "Playing":
            subprocess.run(["playerctl", "--player", principal, "play-pause"], capture_output=True, text=True, check=False)
    elif accion_norm == "reproducir":
        time.sleep(0.18)
        estado = _estado_playerctl(principal)
        if estado and estado != "Playing":
            subprocess.run(["playerctl", "--player", principal, "play-pause"], capture_output=True, text=True, check=False)
            time.sleep(0.18)
            estado = _estado_playerctl(principal)
            if estado and estado != "Playing":
                return "Envié la orden de reproducción, pero el reproductor siguió en pausa; pulsa Play una vez en la pestaña."
    return f"Listo, ejecutado: {accion_norm}."


def buscar_youtube(contexto, busqueda: str) -> str:
    return multimedia.buscar_youtube(busqueda)


def reproducir_youtube(contexto, busqueda: str) -> str:
    cfg = getattr(contexto, "cfg", None)
    artistas_fav = getattr(cfg, "gustos_musicales", "") if cfg is not None else ""
    return multimedia.reproducir_youtube(
        busqueda,
        lambda: bool(contexto.permisos and contexto.permisos.cancelado),
        artistas_favoritos=artistas_fav,
    )


def buscar_cancion(contexto, consulta: str) -> str:
    cfg = getattr(contexto, "cfg", None)
    artistas_fav = getattr(cfg, "gustos_musicales", "") if cfg is not None else ""
    return multimedia.formatear_catalogo_musical(consulta, artistas_favoritos=artistas_fav, limite=5)
