"""Telemetría ligera de hardware en tiempo real (CPU, temperatura, RAM, disco, GPU y batería)."""
from __future__ import annotations

from collections import deque
from datetime import datetime
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import threading
import time
from typing import Optional

import psutil

from . import sistema_windows
from .componentes import leer_componentes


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

        self._componentes: Optional[dict] = None
        self._nvidia_ruta: Optional[str] = None
        self._nvidia_fallos: int = 0
        self._nvidia_pausa: float = 0.0
        self._contador_gpu: Optional[sistema_windows.ContadorRendimiento] = None
        self._contador_zonas: Optional[sistema_windows.ContadorRendimiento] = None
        self._nvidia_cache: Optional[dict] = None
        self._nvidia_ts: float = 0.0

    def _leer_temperaturas(self) -> dict[str, Optional[float]]:
        """Lee temperaturas de CPU, GPU (AMD) y disco (NVMe) si el sistema las comparte."""
        res: dict[str, Optional[float]] = {"cpu": None, "gpu": None, "disco": None}
        if platform.system() == "Windows":
            return self._leer_temperaturas_windows(res)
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

    def _leer_temperaturas_windows(self, res: dict) -> dict:
        """Windows no comparte el sensor del procesador sin administrador; ofrece la zona térmica, aproximada."""
        try:
            if self._contador_zonas is None:
                self._contador_zonas = sistema_windows.ContadorRendimiento(
                    r"\Thermal Zone Information(*)\High Precision Temperature")
            res["cpu"] = sistema_windows.temperatura_zonas(v for _, v in self._contador_zonas.leer())
            res["disco"] = sistema_windows.temperatura_disco(_ruta_disco_principal())
        except Exception:
            pass
        return res

    def _identificar(self) -> dict:
        """Los componentes no cambian con Taki abierto: se identifican una sola vez."""
        if self._componentes is None:
            self._componentes = leer_componentes(_ruta_disco_principal())
        return self._componentes

    def _uso_gpu_windows(self) -> Optional[float]:
        try:
            if self._contador_gpu is None:
                self._contador_gpu = sistema_windows.ContadorRendimiento(r"\GPU Engine(*)\Utilization Percentage")
            return sistema_windows.uso_por_motores(self._contador_gpu.leer())
        except Exception:
            return None

    @staticmethod
    def _buscar_nvidia_smi() -> str:
        """El instalador de NVIDIA no siempre lo deja en el PATH de Windows."""
        encontrado = shutil.which("nvidia-smi")
        if encontrado or platform.system() != "Windows":
            return encontrado or ""
        candidatas = (
            Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/nvidia-smi.exe",
            Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "NVIDIA Corporation/NVSMI/nvidia-smi.exe",
        )
        return next((str(c) for c in candidatas if c.is_file()), "")

    def _leer_nvidia(self, temp_sensor: Optional[float]) -> Optional[dict]:
        ahora = time.monotonic()
        if self._nvidia_ruta is None:
            self._nvidia_ruta = self._buscar_nvidia_smi()
        if not self._nvidia_ruta:
            return None
        if self._nvidia_cache is not None and (ahora - self._nvidia_ts) < 2.2:
            return dict(self._nvidia_cache)
        if ahora < self._nvidia_pausa:
            return None
        win_extra = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)} if platform.system() == "Windows" else {}
        try:
            # Una tarjeta de portátil dormida tarda más de un segundo en despertar.
            salida = subprocess.check_output(
                [
                    self._nvidia_ruta,
                    "--query-gpu=name,utilization.gpu,temperature.gpu,memory.used,memory.total,driver_version,power.draw",
                    "--format=csv,noheader,nounits",
                ],
                text=True,
                timeout=4.0,
                stdin=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                **win_extra,
            ).strip()
            partes = [p.strip() for p in salida.splitlines()[0].split(",")]

            def numero(indice: int) -> Optional[float]:
                try:
                    return float(partes[indice])
                except (IndexError, ValueError):
                    return None  # «[N/A]» o un campo que esta tarjeta no informa.

            uso, temp, usada, total, consumo = (numero(i) for i in (1, 2, 3, 4, 6))
            temp = temp if temp is not None else temp_sensor
            dato = {
                "disponible": True,
                "nombre": partes[0] or "NVIDIA GPU",
                "dedicada": True,
                "porcentaje": round(uso, 1) if uso is not None else None,
                "temperatura_c": round(temp, 1) if temp is not None else None,
                "vram_usada_gb": round(usada / 1024.0, 1) if usada is not None else None,
                "vram_total_gb": round(total / 1024.0, 1) if total is not None else None,
                "controlador": partes[5] if len(partes) > 5 and partes[5][:1].isdigit() else None,
                "consumo_w": round(consumo, 1) if consumo is not None else None,
            }
        except Exception:
            # Se reintenta más tarde: un fallo puntual no significa que no haya tarjeta.
            self._nvidia_fallos += 1
            self._nvidia_pausa = time.monotonic() + min(60.0, 5.0 * self._nvidia_fallos)
            return None
        self._nvidia_cache, self._nvidia_ts, self._nvidia_fallos = dato, time.monotonic(), 0
        return dict(dato)

    def _leer_gpu(self, temp_sensor: Optional[float]) -> dict:
        """Lee uso/temperatura de la GPU principal (NVIDIA, AMD en Linux o el contador de Windows)."""
        # 1. NVIDIA via nvidia-smi (Linux y Windows)
        nvidia = self._leer_nvidia(temp_sensor)
        if nvidia is not None:
            return nvidia

        gpus = self._identificar()["gpus"]
        principal = gpus[0] if gpus else {"nombre": "Gráficos no identificados", "dedicada": False, "vram_total_gb": None}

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
                        amd = next((g for g in gpus if "AMD" in g["nombre"]), principal)
                        return {
                            "disponible": True,
                            "nombre": amd["nombre"],
                            "dedicada": amd["dedicada"],
                            "porcentaje": float(int(busy_txt)),
                            "temperatura_c": temp_sensor,
                            "vram_usada_gb": vram_u,
                            "vram_total_gb": vram_t,
                        }

        # 3. Windows no indica de qué tarjeta es cada motor: solo se usa si hay una.
        uso = self._uso_gpu_windows() if platform.system() == "Windows" and len(gpus) == 1 else None

        # 4. Sin contador de uso se muestra al menos qué tarjeta es
        return {
            "disponible": uso is not None,
            "nombre": principal["nombre"],
            "dedicada": principal["dedicada"],
            "porcentaje": uso,
            "temperatura_c": temp_sensor,
            "vram_usada_gb": None,
            "vram_total_gb": principal["vram_total_gb"],
        }

    @staticmethod
    def _misma_gpu(a: str, b: str) -> bool:
        """«NVIDIA GeForce RTX 5050 Laptop GPU» y «NVIDIA GeForce RTX 5050 Max-Q / Mobile» son la misma."""
        def base(nombre: str) -> str:
            return re.sub(r"\s+(?:Laptop GPU|Max-Q|Mobile)\b.*$", "", nombre, flags=re.I).casefold().strip()
        return base(a) == base(b)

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

        componentes = self._identificar()
        gpu = self._leer_gpu(temps.get("gpu"))
        gpu["otras"] = [g["nombre"] for g in componentes["gpus"] if not self._misma_gpu(g["nombre"], gpu["nombre"])]

        return {
            "cpu": {
                "nombre": componentes["cpu"],
                "porcentaje": cpu_pct,
                "nucleos_logicos": psutil.cpu_count(logical=True) or 1,
                "nucleos_fisicos": psutil.cpu_count(logical=False) or 1,
                "frecuencia_mhz": freq,
                "temperatura_c": temps.get("cpu"),
                "temperatura_aproximada": platform.system() == "Windows" and temps.get("cpu") is not None,
                "historial": list(self._historial_cpu),
            },
            "ram": {
                "porcentaje": round(float(ram.percent), 1),
                "usado_gb": round(ram.used / (1024**3), 1),
                "total_gb": round(ram.total / (1024**3), 1),
                "disponible_gb": round(ram.available / (1024**3), 1),
                **{c: componentes["ram"].get(c) for c in ("tipo", "velocidad_mts", "fabricante", "modulos", "ranuras")},
            },
            "disco": {
                "porcentaje": round(float(disco.percent), 1),
                "usado_gb": round(disco.used / (1024**3), 1),
                "total_gb": round(disco.total / (1024**3), 1),
                "libre_gb": round(disco.free / (1024**3), 1),
                "ruta": ruta_disco,
                "temperatura_c": temps.get("disco"),
                "modelo": componentes["disco"].get("modelo"),
                "tipo": componentes["disco"].get("tipo"),
            },
            "gpu": gpu,
            "bateria": bat_info,
            "equipo": {
                "sistema": componentes["sistema"],
                "modelo": componentes["equipo"],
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
