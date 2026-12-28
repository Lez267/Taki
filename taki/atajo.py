"""Atajo global de teclado multiplataforma (Windows nativo ctypes + Linux Wayland/GNOME vía puerto local)."""
from __future__ import annotations

import platform
import threading
from pathlib import Path
from typing import Callable, Optional

from . import acceso
from .config import DATOS_DIR

PUERTO_FILE = DATOS_DIR / "puerto.txt"


def guardar_puerto_activo(puerto: int, clave: str = "") -> None:
    """Publica el puerto y la clave para el atajo global y ``taki.isla --url``."""
    if clave:
        acceso.guardar_clave(clave)
    try:
        PUERTO_FILE.parent.mkdir(parents=True, exist_ok=True)
        PUERTO_FILE.write_text(str(puerto), encoding="utf-8")
    except Exception:
        pass


def limpiar_puerto_activo(clave: str = "") -> None:
    if clave:
        acceso.borrar_clave(clave)
    try:
        if PUERTO_FILE.exists():
            PUERTO_FILE.unlink()
    except Exception:
        pass


class AtajoGlobalWindows:
    """Registra Ctrl + Alt + Espacio de forma nativa en Windows (sin dependencias externas)."""

    def __init__(self, on_trigger: Callable[[], None]):
        self.on_trigger = on_trigger
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def iniciar(self) -> bool:
        if platform.system() != "Windows":
            return False
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        return True

    def detener(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        try:
            import ctypes
            from ctypes import wintypes

            user32 = ctypes.windll.user32
            MOD_ALT = 0x0001
            MOD_CONTROL = 0x0002
            VK_SPACE = 0x20
            WM_HOTKEY = 0x0312
            HOTKEY_ID = 1

            if not user32.RegisterHotKey(None, HOTKEY_ID, MOD_CONTROL | MOD_ALT, VK_SPACE):
                return

            msg = wintypes.MSG()
            try:
                while not self._stop.is_set():
                    if user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                        if msg.message == WM_HOTKEY and msg.wParam == HOTKEY_ID:
                            threading.Thread(target=self.on_trigger, daemon=True).start()
                    else:
                        self._stop.wait(0.05)
            finally:
                user32.UnregisterHotKey(None, HOTKEY_ID)
        except Exception:
            pass
