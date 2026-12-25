"""Captura de pantalla por plataforma y portal Wayland, sin interfaz de IA."""
from __future__ import annotations

import io
import os
import re
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from .comun import ES_WINDOWS


def _capturar_portal_wayland(timeout: float = 12.0) -> bytes | None:
    """Captura pantalla en GNOME/KDE Wayland usando org.freedesktop.portal.Screenshot (gdbus)."""
    if not shutil.which("gdbus"):
        return None
    token = f"taki_{int(time.time() * 1000)}"
    monitor = subprocess.Popen(
        [
            "gdbus",
            "monitor",
            "--session",
            "--dest",
            "org.freedesktop.portal.Desktop",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
    )
    try:
        call = subprocess.run(
            [
                "gdbus",
                "call",
                "--session",
                "--dest",
                "org.freedesktop.portal.Desktop",
                "--object-path",
                "/org/freedesktop/portal/desktop",
                "--method",
                "org.freedesktop.portal.Screenshot.Screenshot",
                "",
                f"{{'handle_token': <'{token}'>, 'interactive': <false>}}",
            ],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if call.returncode != 0:
            return None

        req_path_match = re.search(r"(/org/freedesktop/portal/desktop/request/[^'\"\s,)]+)", call.stdout)
        req_path = req_path_match.group(1) if req_path_match else token

        inicio = time.monotonic()
        uri_encontrada = None
        while time.monotonic() - inicio < timeout:
            line = monitor.stdout.readline() if monitor.stdout else ""
            if not line:
                break
            if req_path in line or token in line or "file://" in line:
                m = re.search(r"file://([^'\"\s}>]+)", line)
                if m:
                    uri_encontrada = urllib.parse.unquote(m.group(1))
                    break
        if uri_encontrada:
            p = Path(uri_encontrada)
            if p.exists() and p.stat().st_size > 0:
                datos = p.read_bytes()
                try:
                    p.unlink()
                except Exception:
                    pass
                return datos
    except Exception:
        return None
    finally:
        try:
            monitor.terminate()
            monitor.wait(timeout=1)
        except Exception:
            pass
    return None


def capturar_pantalla() -> bytes | None:
    """Captura la pantalla en Windows, Linux X11 o Linux Wayland (GNOME/KDE) y devuelve bytes PNG."""
    # 1) Windows o Linux X11: usar mss o PIL.ImageGrab (rápido y nativo)
    es_wayland = os.environ.get("XDG_SESSION_TYPE", "").lower() == "wayland"
    if ES_WINDOWS or not es_wayland:
        try:
            import mss
            from PIL import Image

            with mss.mss() as sct:
                mon = sct.monitors[1] if len(sct.monitors) > 1 else sct.monitors[0]
                shot = sct.grab(mon)
                img = Image.frombytes("RGB", shot.size, shot.rgb)
                buf = io.BytesIO()
                img.save(buf, format="PNG")
                return buf.getvalue()
        except Exception:
            pass

        if ES_WINDOWS:
            try:
                from PIL import ImageGrab

                img = ImageGrab.grab()
                buf = io.BytesIO()
                img.save(buf, format="PNG")
                return buf.getvalue()
            except Exception:
                return None

    # 2) Linux (Wayland o respaldo X11)
    with tempfile.TemporaryDirectory(prefix="taki_screen_") as tmp:
        out = Path(tmp) / "screen.png"
        intentos = []
        if shutil.which("grim"):
            intentos.append(["grim", str(out)])
        if shutil.which("gnome-screenshot"):
            intentos.append(["gnome-screenshot", "-f", str(out)])
        if shutil.which("spectacle"):
            intentos.append(["spectacle", "-b", "-n", "-o", str(out)])
        if not es_wayland and shutil.which("scrot"):
            intentos.append(["scrot", str(out)])

        for cmd in intentos:
            try:
                subprocess.run(
                    cmd,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=5,
                    check=False,
                )
                if out.exists() and out.stat().st_size > 0:
                    return out.read_bytes()
            except Exception:
                continue

    # 3) GNOME / KDE Wayland vía xdg-desktop-portal (muestra diálogo nativo de 1 clic en GNOME)
    if es_wayland:
        return _capturar_portal_wayland()
    return None
