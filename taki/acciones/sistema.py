"""Operaciones de sistema. La fachada conserva el estado y el contrato público.

Los manejadores usan el contexto recibido en cada llamada; no lo copian ni
importan Herramientas. Las llamadas a otros dominios pasan por su interfaz.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from datetime import datetime
from pathlib import Path
from .. import multimedia
from .aplicaciones import buscar_aplicacion
from .comun import ES_WINDOWS

URLS_SEGURAS = {
    "youtube": "https://www.youtube.com",
    "google": "https://www.google.com",
    "gmail": "https://mail.google.com",
    "whatsapp": "https://web.whatsapp.com",
    "navegador": "https://www.google.com",
}


def info_sistema(contexto) -> str:
    from ..sistema_monitor import MonitorSistema

    dias = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
    meses = (
        "enero", "febrero", "marzo", "abril", "mayo", "junio",
        "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
    )
    dt = datetime.now()
    ahora = f"{dias[dt.weekday()]} {dt.day} de {meses[dt.month - 1]} de {dt.year}, {dt:%H:%M}"
    if not hasattr(contexto, "_monitor_sistema"):
        contexto._monitor_sistema = MonitorSistema(ttl=0.8)
    snap = contexto._monitor_sistema.consultar()
    cpu = snap["cpu"]
    ram = snap["ram"]
    disco = snap["disco"]
    gpu = snap["gpu"]
    bat = snap["bateria"]
    cpu_txt = f"{cpu['porcentaje']:.0f}%"
    if cpu.get("temperatura_c") is not None:
        cpu_txt += f" ({cpu['temperatura_c']:.0f}°C)"
    equipo = snap["equipo"]
    ram_tipo = f" {ram['tipo']}" if ram.get("tipo") else ""
    disco_modelo = f" ({disco['modelo']})" if disco.get("modelo") else ""
    partes = [
        f"Fecha y hora local: {ahora}",
        f"Sistema: {equipo['sistema']}",
        f"CPU{' (' + cpu['nombre'] + ')' if cpu.get('nombre') else ''}: {cpu_txt}",
        f"RAM{ram_tipo}: {ram['porcentaje']:.0f}% ({ram['usado_gb']:.1f}/{ram['total_gb']:.1f} GB)",
        f"Disco{disco_modelo}: {disco['porcentaje']:.0f}% ({disco['libre_gb']:.0f} GB libres)",
    ]
    if equipo.get("modelo"):
        partes.insert(2, f"Equipo: {equipo['modelo']}")
    if gpu.get("disponible") and gpu.get("porcentaje") is not None:
        gpu_txt = f"{gpu['porcentaje']:.0f}%"
        if gpu.get("temperatura_c") is not None:
            gpu_txt += f" ({gpu['temperatura_c']:.0f}°C)"
        partes.append(f"GPU ({gpu['nombre']}): {gpu_txt}")
    elif gpu.get("nombre"):
        partes.append(f"GPU: {gpu['nombre']}")
    if bat.get("presente"):
        estado = "cargando" if bat.get("cargando") else "en batería"
        partes.append(f"Batería: {bat['porcentaje']:.0f}% ({estado})")
    return " | ".join(partes)


def abrir_sitio_o_app(contexto, destino: str) -> str:
    dest = destino.strip()
    clave = dest.lower()
    try:
        if clave in URLS_SEGURAS:
            multimedia.abrir_url(URLS_SEGURAS[clave], clave)
            return f"Abriendo {dest}."
        if dest.startswith(("https://", "http://")):
            multimedia.abrir_url(dest, urllib.parse.urlsplit(dest).hostname or "")
            return f"Abriendo {dest}."
        if clave == "spotify":
            if not ES_WINDOWS and shutil.which("spotify"):
                subprocess.Popen(["spotify"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                webbrowser.open("https://open.spotify.com")
            return "Abriendo Spotify."
        if clave == "archivos":
            if ES_WINDOWS:
                os.startfile(str(Path.home()))
            elif shutil.which("nautilus"):
                subprocess.Popen(["nautilus"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                subprocess.Popen(["xdg-open", str(Path.home())], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return "Abriendo tus archivos."
        if clave == "calculadora":
            cmd = ["calc.exe"] if ES_WINDOWS else (["gnome-calculator"] if shutil.which("gnome-calculator") else ["bc"])
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return "Abriendo la calculadora."
        if clave == "configuracion":
            if ES_WINDOWS:
                os.startfile("ms-settings:")
            else:
                subprocess.Popen(["gnome-control-center"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return "Abriendo configuración."
        return "Por seguridad solo abro URLs http(s) o apps conocidas (youtube, spotify, google, gmail, whatsapp, archivos, calculadora, configuracion)."
    except Exception as exc:
        return f"No pude abrir {dest}: {exc}"


def controlar_domotica(contexto, dominio: str, servicio: str, entidad_id: str) -> str:
    if not contexto.cfg.ha_url or not contexto.cfg.ha_token:
        return "Home Assistant no está configurado todavía en el archivo .env (HA_URL y HA_TOKEN)."
    url = f"{contexto.cfg.ha_url}/api/services/{dominio}/{servicio}"
    payload = json.dumps({"entity_id": entidad_id}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        headers={
            "Authorization": f"Bearer {contexto.cfg.ha_token}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            if 200 <= resp.status < 300:
                return f"Listo: {dominio}.{servicio} aplicado a {entidad_id}."
            return f"Home Assistant respondió con código {resp.status}."
    except urllib.error.URLError as exc:
        return f"No pude conectar con Home Assistant: {exc}"


def leer_portapapeles(contexto) -> str:
    texto = ""
    try:
        if ES_WINDOWS:
            res = subprocess.run(
                ["powershell", "-NoProfile", "-Command", "Get-Clipboard -Raw"],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=4,
                check=False,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            texto = res.stdout or ""
        else:
            cmds = []
            if shutil.which("wl-paste"):
                cmds.append(["wl-paste", "--no-newline"])
            if shutil.which("xclip"):
                cmds.append(["xclip", "-selection", "clipboard", "-o"])
            if shutil.which("xsel"):
                cmds.append(["xsel", "--clipboard", "--output"])
            for cmd in cmds:
                res = subprocess.run(cmd, capture_output=True, text=True, timeout=4, check=False)
                if res.returncode == 0 and res.stdout:
                    texto = res.stdout
                    break
    except Exception as exc:
        return f"No pude leer el portapapeles ({type(exc).__name__})."

    limpio = texto.strip()
    if not limpio:
        return "El portapapeles está vacío o no contiene texto."
    if len(limpio) > 8000:
        return limpio[:8000] + "\n...[texto recortado a 8000 caracteres]"
    return limpio


def escribir_portapapeles(contexto, texto: str) -> str:
    if not texto:
        return "No hay texto para copiar."
    try:
        if ES_WINDOWS:
            subprocess.run(
                ["powershell", "-NoProfile", "-Command", "Set-Clipboard -Value ([Console]::In.ReadToEnd())"],
                input=texto,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=4,
                check=False,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            return "Texto copiado al portapapeles."
        if shutil.which("wl-copy"):
            subprocess.run(["wl-copy"], input=texto, text=True, timeout=4, check=False)
            return "Texto copiado al portapapeles."
        if shutil.which("xclip"):
            subprocess.run(["xclip", "-selection", "clipboard"], input=texto, text=True, timeout=4, check=False)
            return "Texto copiado al portapapeles."
        if shutil.which("xsel"):
            subprocess.run(["xsel", "--clipboard", "--input"], input=texto, text=True, timeout=4, check=False)
            return "Texto copiado al portapapeles."
        return "No encontré wl-copy ni xclip instalados para escribir al portapapeles."
    except Exception as exc:
        return f"No pude copiar al portapapeles: {exc}"


def abrir_aplicacion(contexto, nombre: str) -> str:
    raw = nombre.strip()
    clave = contexto._norm(raw)
    if not clave:
        return "Dime qué aplicación quieres abrir."

    # Redirigir si coincide con destinos conocidos
    if clave in URLS_SEGURAS or clave in ("spotify", "archivos", "calculadora", "configuracion"):
        return contexto.abrir_sitio_o_app(raw)

    catalogo_linux = {
        "discord": ["discord", "flatpak:com.discordapp.Discord"],
        "steam": ["steam", "flatpak:com.valvesoftware.Steam"],
        "vscode": ["code"],
        "vs code": ["code"],
        "code": ["code"],
        "chrome": ["google-chrome", "chromium", "chromium-browser"],
        "firefox": ["firefox"],
        "brave": ["brave-browser", "brave"],
        "telegram": ["telegram-desktop", "flatpak:org.telegram.desktop"],
        "vlc": ["vlc"],
        "obs": ["obs", "flatpak:com.obsproject.Studio"],
        "obsidian": ["obsidian", "flatpak:md.obsidian.Obsidian"],
        "terminal": ["ptyxis", "gnome-terminal", "konsole", "kitty", "alacritty"],
        "libreoffice": ["libreoffice"],
        "blender": ["blender"],
        "gimp": ["gimp"],
    }
    catalogo_win = {
        "discord": ["Discord.exe", str(Path.home() / "AppData/Local/Discord/Update.exe")],
        "steam": [r"C:\Program Files (x86)\Steam\steam.exe", "steam.exe"],
        "vscode": ["code.cmd", "code"],
        "vs code": ["code.cmd", "code"],
        "code": ["code.cmd", "code"],
        "chrome": ["chrome.exe", r"C:\Program Files\Google\Chrome\Application\chrome.exe"],
        "firefox": ["firefox.exe", r"C:\Program Files\Mozilla Firefox\firefox.exe"],
        "brave": ["brave.exe"],
        "telegram": ["Telegram.exe", str(Path.home() / "AppData/Roaming/Telegram Desktop/Telegram.exe")],
        "vlc": [r"C:\Program Files\VideoLAN\VLC\vlc.exe", "vlc.exe"],
        "obs": [r"C:\Program Files\obs-studio\bin\64bit\obs64.exe"],
        "obsidian": [str(Path.home() / "AppData/Local/Obsidian/Obsidian.exe")],
        "terminal": ["wt.exe", "powershell.exe"],
        "notepad": ["notepad.exe"],
        "bloc de notas": ["notepad.exe"],
    }

    try:
        if ES_WINDOWS:
            candidatos = catalogo_win.get(clave, [])
            for c in candidatos:
                exe = shutil.which(c) or (c if Path(c).exists() else None)
                if exe:
                    if exe.endswith("Update.exe") and "Discord" in exe:
                        subprocess.Popen([exe, "--processStart", "Discord.exe"])
                    else:
                        subprocess.Popen([exe])
                    return f"Abriendo {raw}."
            return f"No encontré la aplicación '{raw}' instalada en Windows."

        candidatos = catalogo_linux.get(clave, [])
        if not candidatos:
            # Fuera del catálogo solo se abren aplicaciones publicadas en el menú del sistema,
            # nunca un binario cualquiera del PATH (evita eludir permisos con «poweroff»).
            orden = buscar_aplicacion(clave, contexto._norm)
            if orden:
                subprocess.Popen(orden, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return f"Abriendo {raw}."

        for c in candidatos:
            if c.startswith("flatpak:"):
                app_id = c.split(":", 1)[1]
                if shutil.which("flatpak"):
                    chk = subprocess.run(["flatpak", "info", app_id], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    if chk.returncode == 0:
                        subprocess.Popen(["flatpak", "run", app_id], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                        return f"Abriendo {raw}."
            else:
                exe = shutil.which(c)
                if exe:
                    subprocess.Popen([exe], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    return f"Abriendo {raw}."
        return f"No encontré la aplicación '{raw}' instalada en tu sistema."
    except Exception as exc:
        return f"No pude abrir {raw}: {exc}"


def controlar_energia(contexto, accion: str, en_minutos: int = 0) -> str:
    act = contexto._norm(accion.strip()).replace(" ", "_")
    mins = max(0, int(en_minutos or 0))

    try:
        if "bloquear" in act or "lock" in act:
            if ES_WINDOWS:
                subprocess.Popen(["rundll32.exe", "user32.dll,LockWorkStation"])
            elif shutil.which("loginctl"):
                subprocess.Popen(["loginctl", "lock-session"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            elif shutil.which("xdg-screensaver"):
                subprocess.Popen(["xdg-screensaver", "lock"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                return "No encontré el comando para bloquear la pantalla."
            return "Bloqueando la pantalla."

        if "cancelar" in act:
            if ES_WINDOWS:
                subprocess.run(
                    ["shutdown", "/a"],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            else:
                subprocess.run(["shutdown", "-c"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
            return "Apagado programado cancelado."

        if "suspender" in act or "dormir" in act or "sleep" in act:
            def _do_suspend():
                if ES_WINDOWS:
                    subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"])
                elif shutil.which("systemctl"):
                    subprocess.Popen(["systemctl", "suspend"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

            if mins > 0:
                t = threading.Timer(mins * 60, _do_suspend)
                t.daemon = True
                t.start()
                contexto._timers.append(t)
                return f"Suspenderé la computadora en {mins} minuto(s)."
            # Pequeño retardo de 3s para que alcance a terminar de hablar
            t = threading.Timer(3.0, _do_suspend)
            t.daemon = True
            t.start()
            contexto._timers.append(t)
            return "Suspendiendo la computadora en unos segundos."

        if "apagar" in act or "shutdown" in act:
            mins_seguro = max(1, mins)
            if ES_WINDOWS:
                subprocess.run(
                    ["shutdown", "/s", "/t", str(mins_seguro * 60)],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            else:
                subprocess.run(["shutdown", "-h", f"+{mins_seguro}"], check=False)
            return f"Apagado programado en {mins_seguro} minuto(s). Si cambias de idea, dime 'cancela el apagado'."

        return "Acciones válidas de energía: 'bloquear', 'suspender', 'apagar' o 'cancelar_apagado'."
    except Exception as exc:
        return f"No pude ejecutar la acción de energía: {exc}"
