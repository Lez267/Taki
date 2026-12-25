"""Telemetría ligera de hardware en tiempo real (CPU, temperatura, RAM, disco, GPU y batería)."""
from __future__ import annotations

from collections import deque
from datetime import datetime
import os
from pathlib import Path
import platform
import shutil
import subprocess
import threading
import time
from typing import Optional

import psutil


def _leer_texto(ruta: Path) -> str:
    try:
        return ruta.read_text(encoding="utf-8", errors="ignore").strip()
    except OSError:
        return ""


def _ruta_disco_principal() -> str:
    if platform.system() == "Windows":
        unidad, _ = os.path.splitdrive(str(Path.home()))
        return f"{unidad}\\" if unidad else "C:\\"
    return "/"


def _formatear_uptime(segundos: int) -> str:
    segundos = max(0, int(segundos))
    dias, rem = divmod(segundos, 86400)
    horas, rem = divmod(rem, 3600)
    minutos = rem // 60
    if dias > 0:
        return f"{dias}d {horas}h"
    if horas > 0:
        return f"{horas}h {minutos:02d}m"
    return f"{minutos} min"


class MonitorSistema:
    """Consulta métricas del sistema con caché corto (0 % CPU cuando nadie consulta)."""

    def __init__(self, ttl: float = 1.0, max_historial: int = 24) -> None:
        self._ttl = max(0.2, float(ttl))
        self._lock = threading.Lock()
        self._historial_cpu: deque[float] = deque(maxlen=max(6, int(max_historial)))
        self._cache: Optional[dict] = None
        self._cache_ts: float = 0.0
        self._cpu_iniciado: bool = False

        # Caché de nombre de GPU estática y cooldown de nvidia-smi
        self._gpu_nombre_cache: Optional[str] = None
        self._nvidia_disponible: Optional[bool] = None
        self._nvidia_fallos: int = 0
        self._nvidia_cache: Optional[dict] = None
        self._nvidia_ts: float = 0.0

    def _leer_temperaturas(self) -> dict[str, Optional[float]]:
        """Lee temperaturas de CPU, GPU (AMD) y disco (NVMe) si psutil las soporta."""
        res: dict[str, Optional[float]] = {"cpu": None, "gpu": None, "disco": None}
        if not hasattr(psutil, "sensors_temperatures"):
            return res
        try:
            sensores = psutil.sensors_temperatures() or {}
        except Exception:
            return res

        # 1. CPU: prioridad a sensores de CPU dedicados antes que acpitz genérico
        prioridades_cpu = ("coretemp", "k10temp", "zenpower", "cpu_thermal", "soc_thermal", "thinkpad", "acpitz")
        for clave in prioridades_cpu:
            entradas = sensores.get(clave)
            if not entradas:
                continue
            validas = [e for e in entradas if getattr(e, "current", None) is not None and 0 < e.current < 130]
            if not validas:
                continue
            preferida = next(
                (e for e in validas if any(t in (e.label or "").lower() for t in ("package", "tctl", "tdie", "cpu"))),
                None,
            )
            val = preferida.current if preferida is not None else max(e.current for e in validas)
            res["cpu"] = round(float(val), 1)
            break

        # 2. GPU AMD/Nouveau desde sensores Linux
        for clave in ("amdgpu", "nouveau", "radeon"):
            entradas = sensores.get(clave)
            if not entradas:
                continue
            validas = [e for e in entradas if getattr(e, "current", None) is not None and 0 < e.current < 130]
            if validas:
                preferida = next((e for e in validas if "edge" in (e.label or "").lower()), validas[0])
                res["gpu"] = round(float(preferida.current), 1)
                break

        # 3. Disco NVMe / drivetemp
        for clave in ("nvme", "drivetemp"):
            entradas = sensores.get(clave)
            if not entradas:
                continue
            validas = [e for e in entradas if getattr(e, "current", None) is not None and 0 < e.current < 110]
            if validas:
                preferida = next((e for e in validas if "composite" in (e.label or "").lower()), validas[0])
                res["disco"] = round(float(preferida.current), 1)
                break

        return res

    def _detectar_nombre_gpu_estatica(self) -> str:
        """Detecta el nombre de la GPU una sola vez sin llamadas pesadas repetidas."""
        if self._gpu_nombre_cache is not None:
            return self._gpu_nombre_cache

        nombre = ""
        if platform.system() == "Linux" and shutil.which("lspci"):
            try:
                out = subprocess.check_output(
                    ["lspci"],
                    text=True,
                    timeout=1.0,
                    stderr=subprocess.DEVNULL,
                )
                for linea in out.splitlines():
                    low = linea.lower()
                    if "vga compatible controller" in low or "3d controller" in low or "display controller" in low:
                        parte = linea.split(":", 2)[-1].strip()
                        # Acortar ruido típico de lspci ("Intel Corporation Alder Lake-UP3 GT2 [Iris Xe Graphics] (rev 0c)")
                        if "[" in parte and "]" in parte:
                            dentro = parte.split("[", 1)[1].split("]", 1)[0].strip()
                            marca = "Intel" if "intel" in low else "AMD" if ("amd" in low or "ati" in low) else "NVIDIA" if "nvidia" in low else ""
                            nombre = f"{marca} {dentro}".strip() if marca and marca.lower() not in dentro.lower() else dentro
                        else:
                            nombre = parte.split("(rev", 1)[0].strip()
                        if nombre:
                            break
            except Exception:
                pass

        self._gpu_nombre_cache = nombre or "Gráficos integrados"
        return self._gpu_nombre_cache

    def _leer_gpu(self, temp_sensor: Optional[float]) -> dict:
        """Lee uso/temperatura de GPU (NVIDIA via nvidia-smi, AMD via sysfs, o integrada)."""
        ahora = time.monotonic()

        # 1. NVIDIA via nvidia-smi (Linux y Windows)
        if self._nvidia_disponible is None:
            self._nvidia_disponible = shutil.which("nvidia-smi") is not None

        if self._nvidia_disponible and self._nvidia_fallos < 3:
            if self._nvidia_cache is not None and (ahora - self._nvidia_ts) < 2.2:
                return dict(self._nvidia_cache)
            try:
                win_extra = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)} if platform.system() == "Windows" else {}
                out = subprocess.check_output(
                    [
                        "nvidia-smi",
                        "--query-gpu=name,utilization.gpu,temperature.gpu,memory.used,memory.total",
                        "--format=csv,noheader,nounits",
                    ],
                    text=True,
                    timeout=1.0,
                    stdin=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    **win_extra,
                ).strip()
                if out:
                    primera = out.splitlines()[0]
                    partes = [p.strip() for p in primera.split(",")]
                    if len(partes) >= 5:
                        nombre = partes[0] or "NVIDIA GPU"
                        uso = float(partes[1]) if partes[1] not in ("", "N/A", "[N/A]") else None
                        temp = float(partes[2]) if partes[2] not in ("", "N/A", "[N/A]") else temp_sensor
                        vram_u = round(float(partes[3]) / 1024.0, 1) if partes[3] not in ("", "N/A", "[N/A]") else None
                        vram_t = round(float(partes[4]) / 1024.0, 1) if partes[4] not in ("", "N/A", "[N/A]") else None
                        dato = {
                            "disponible": True,
                            "nombre": nombre,
                            "porcentaje": round(uso, 1) if uso is not None else None,
                            "temperatura_c": round(temp, 1) if temp is not None else None,
                            "vram_usada_gb": vram_u,
                            "vram_total_gb": vram_t,
                        }
                        self._nvidia_cache = dato
                        self._nvidia_ts = ahora
                        self._nvidia_fallos = 0
                        return dict(dato)
            except Exception:
                self._nvidia_fallos += 1

        # 2. Linux sysfs (AMD amdgpu / tarjetas con gpu_busy_percent)
        if platform.system() == "Linux":
            drm = Path("/sys/class/drm")
            if drm.is_dir():
                for card in sorted(drm.glob("card[0-9]*")):
                    dev = card / "device"
                    busy_txt = _leer_texto(dev / "gpu_busy_percent")
                    if busy_txt.isdigit():
                        vram_u = None
                        vram_t = None
                        u_txt = _leer_texto(dev / "mem_info_vram_used")
                        t_txt = _leer_texto(dev / "mem_info_vram_total")
                        if u_txt.isdigit() and t_txt.isdigit() and int(t_txt) > 0:
                            vram_u = round(int(u_txt) / (1024**3), 1)
                            vram_t = round(int(t_txt) / (1024**3), 1)
                        return {
                            "disponible": True,
                            "nombre": self._detectar_nombre_gpu_estatica(),
                            "porcentaje": float(int(busy_txt)),
                            "temperatura_c": temp_sensor,
                            "vram_usada_gb": vram_u,
                            "vram_total_gb": vram_t,
                        }

        # 3. Fallback elegante (GPU integrada sin contador de uso)
        return {
            "disponible": False,
            "nombre": self._detectar_nombre_gpu_estatica(),
            "porcentaje": None,
            "temperatura_c": temp_sensor,
            "vram_usada_gb": None,
            "vram_total_gb": None,
        }

    def _muestrear(self) -> dict:
        if not self._cpu_iniciado:
            psutil.cpu_percent(interval=None)
            cpu_pct = psutil.cpu_percent(interval=0.06)
            self._cpu_iniciado = True
        else:
            cpu_pct = psutil.cpu_percent(interval=None)

        cpu_pct = round(max(0.0, min(100.0, float(cpu_pct))), 1)
        self._historial_cpu.append(cpu_pct)

        freq = None
        try:
            f = psutil.cpu_freq()
            if f and f.current:
                freq = int(round(f.current))
        except Exception:
            freq = None

        temps = self._leer_temperaturas()
        ram = psutil.virtual_memory()
        ruta_disco = _ruta_disco_principal()
        disco = psutil.disk_usage(ruta_disco)

        bat_info: dict
        try:
            bat = psutil.sensors_battery()
        except Exception:
            bat = None

        if bat is not None:
            secs = getattr(bat, "secsleft", -1)
            minutos = int(secs // 60) if isinstance(secs, (int, float)) and 0 < secs < 86400 * 7 else None
            bat_info = {
                "presente": True,
                "porcentaje": round(max(0.0, min(100.0, float(bat.percent))), 1),
                "cargando": bool(bat.power_plugged),
                "minutos_restantes": minutos,
                "modo": "portatil",
                "aviso_bajo_pct": 15,
            }
        else:
            bat_info = {
                "presente": False,
                "porcentaje": None,
                "cargando": True,
                "minutos_restantes": None,
                "modo": "escritorio",
                "aviso_bajo_pct": 15,
            }

        try:
            uptime_s = int(max(0.0, time.time() - psutil.boot_time()))
        except Exception:
            uptime_s = 0

        gpu = self._leer_gpu(temps.get("gpu"))

        return {
            "cpu": {
                "porcentaje": cpu_pct,
                "nucleos_logicos": psutil.cpu_count(logical=True) or 1,
                "nucleos_fisicos": psutil.cpu_count(logical=False) or 1,
                "frecuencia_mhz": freq,
                "temperatura_c": temps.get("cpu"),
                "historial": list(self._historial_cpu),
            },
            "ram": {
                "porcentaje": round(float(ram.percent), 1),
                "usado_gb": round(ram.used / (1024**3), 1),
                "total_gb": round(ram.total / (1024**3), 1),
                "disponible_gb": round(ram.available / (1024**3), 1),
            },
            "disco": {
                "porcentaje": round(float(disco.percent), 1),
                "usado_gb": round(disco.used / (1024**3), 1),
                "total_gb": round(disco.total / (1024**3), 1),
                "libre_gb": round(disco.free / (1024**3), 1),
                "ruta": ruta_disco,
                "temperatura_c": temps.get("disco"),
            },
            "gpu": gpu,
            "bateria": bat_info,
            "equipo": {
                "sistema": platform.system(),
                "tiempo_encendido_s": uptime_s,
                "tiempo_encendido": _formatear_uptime(uptime_s),
                "actualizado": datetime.now().strftime("%H:%M:%S"),
            },
        }

    def consultar(self, forzar: bool = False) -> dict:
        """Devuelve un snapshot de hardware, usando caché corto si está vigente."""
        with self._lock:
            ahora = time.monotonic()
            if not forzar and self._cache is not None and (ahora - self._cache_ts) < self._ttl:
                return dict(self._cache)
            dato = self._muestrear()
            self._cache = dato
            self._cache_ts = ahora
            return dict(dato)
