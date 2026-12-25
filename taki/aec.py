"""Cancelación de eco acústico en tiempo real vía PipeWire WebRTC AEC3 (Linux).

Usa `monitor.mode = true` para seguir automáticamente la salida activa (bocinas de laptop,
monitor HDMI/DisplayPort o bocina Bluetooth) sin modificar la configuración permanente de
PipeWire ni crear salidas virtuales falsas.
"""
from __future__ import annotations

import platform
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Optional

AEC_SOURCE_NAME = "taki_aec_source"
_MODULE_PATHS = (
    "/usr/lib64/pipewire-0.3/libpipewire-module-echo-cancel.so",
    "/usr/lib/pipewire-0.3/libpipewire-module-echo-cancel.so",
    "/usr/lib/x86_64-linux-gnu/pipewire-0.3/libpipewire-module-echo-cancel.so",
    "/usr/lib/aarch64-linux-gnu/pipewire-0.3/libpipewire-module-echo-cancel.so",
)
_WEBRTC_SPA_PATHS = (
    "/usr/lib64/spa-0.2/aec/libspa-aec-webrtc.so",
    "/usr/lib/spa-0.2/aec/libspa-aec-webrtc.so",
    "/usr/lib/x86_64-linux-gnu/spa-0.2/aec/libspa-aec-webrtc.so",
    "/usr/lib/aarch64-linux-gnu/spa-0.2/aec/libspa-aec-webrtc.so",
)

_PIPEWIRE_AEC_CONF = f"""
context.properties = {{
    core.daemon = false
    core.name = "taki-aec"
}}
context.spa-libs = {{
    audio.convert.* = audioconvert/libspa-audioconvert
    support.* = support/libspa-support
}}
context.modules = [
    {{ name = libpipewire-module-rt
      args = {{ rt.prio = 88 }}
      flags = [ ifexists nofail ]
    }}
    {{ name = libpipewire-module-protocol-native }}
    {{ name = libpipewire-module-client-node }}
    {{ name = libpipewire-module-adapter }}
    {{ name = libpipewire-module-echo-cancel
      args = {{
          library.name = "aec/libspa-aec-webrtc"
          monitor.mode = true
          audio.rate = 48000
          aec.args = {{
              webrtc.gain_control = false
              webrtc.extended_filter = false
              webrtc.high_pass_filter = true
              webrtc.noise_suppression = true
              webrtc.voice_detection = false
          }}
          capture.props = {{
              node.name = "taki_aec_capture"
              node.passive = true
          }}
          source.props = {{
              node.name = "{AEC_SOURCE_NAME}"
              node.description = "Taki Cancelación de Eco"
              media.class = Audio/Source
          }}
      }}
    }}
]
"""


def aec_disponible(sistema: Optional[str] = None) -> tuple[bool, str]:
    """Comprueba si el equipo soporta cancelación de eco real con PipeWire WebRTC AEC3."""
    so = sistema or platform.system()
    if so != "Linux":
        return False, "Disponible automáticamente en Linux con PipeWire (WebRTC AEC3)."
    for bin_name in ("pipewire", "parec", "pactl"):
        if not shutil.which(bin_name):
            return False, f"Falta la utilidad de audio '{bin_name}' en el sistema."
    if not any(Path(p).exists() for p in _MODULE_PATHS):
        return False, "No se encontró el módulo echo-cancel de PipeWire en el sistema."
    if not any(Path(p).exists() for p in _WEBRTC_SPA_PATHS):
        return False, "No se encontró el filtro WebRTC AEC3 (libspa-aec-webrtc)."
    return True, "PipeWire WebRTC AEC3 listo (ignora música y videos de tu PC)."


class CanceladorEcoPipeWire:
    """Gestiona un filtro PipeWire WebRTC AEC3 aislado mientras Taki está activo."""

    def __init__(self, sistema: Optional[str] = None):
        self._sistema = sistema or platform.system()
        self._lock = threading.Lock()
        self._proc: Optional[subprocess.Popen] = None
        self._conf_path: Optional[Path] = None
        self._motivo = ""

    @property
    def activo(self) -> bool:
        with self._lock:
            return self._proc is not None and self._proc.poll() is None

    @property
    def fuente(self) -> str:
        return AEC_SOURCE_NAME if self.activo else ""

    def estado(self) -> dict:
        disp, motivo = aec_disponible(self._sistema)
        act = self.activo
        if act:
            msg = "WebRTC AEC3 activo · sigue tu salida actual (laptop, HDMI o Bluetooth)"
        elif self._motivo:
            msg = self._motivo
        else:
            msg = motivo
        return {
            "disponible": disp,
            "activo": act,
            "fuente": AEC_SOURCE_NAME if act else "",
            "motivo": msg,
        }

    @staticmethod
    def _fuente_presente() -> bool:
        try:
            out = subprocess.check_output(
                ["pactl", "list", "short", "sources"],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=1.5,
            )
            return AEC_SOURCE_NAME in out
        except Exception:
            return False

    def activar(self) -> bool:
        with self._lock:
            if self._proc is not None and self._proc.poll() is None:
                return True
            self._limpiar_locked()
            disp, motivo = aec_disponible(self._sistema)
            if not disp:
                self._motivo = motivo
                return False
            try:
                with tempfile.NamedTemporaryFile(
                    "w", encoding="utf-8", prefix="taki-aec-", suffix=".conf", delete=False
                ) as f:
                    f.write(_PIPEWIRE_AEC_CONF)
                    self._conf_path = Path(f.name)
                self._proc = subprocess.Popen(
                    ["pipewire", "-c", str(self._conf_path)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            except Exception as exc:
                self._motivo = f"No se pudo iniciar PipeWire AEC: {exc}"
                self._limpiar_locked()
                return False

        # Esperar brevemente a que PipeWire publique la fuente virtual
        limite = time.monotonic() + 1.8
        while time.monotonic() < limite:
            if not self.activo:
                break
            if self._fuente_presente():
                with self._lock:
                    self._motivo = ""
                return True
            time.sleep(0.1)

        # Si el proceso sigue vivo aunque pactl tardara, darlo por fallido solo si murió
        if self.activo and self._fuente_presente():
            return True
        self.desactivar()
        with self._lock:
            self._motivo = "PipeWire no pudo exponer la fuente de cancelación de eco."
        return False

    def _limpiar_locked(self) -> None:
        proc = self._proc
        self._proc = None
        if proc is not None:
            try:
                proc.terminate()
                proc.wait(timeout=1.5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
        conf = self._conf_path
        self._conf_path = None
        if conf is not None:
            try:
                conf.unlink(missing_ok=True)
            except Exception:
                pass

    def desactivar(self) -> None:
        with self._lock:
            self._limpiar_locked()

    def cerrar(self) -> None:
        self.desactivar()
