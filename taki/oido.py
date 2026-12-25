"""Captura de micrófono y transcripción local con faster-whisper."""
from __future__ import annotations

import ctypes
import os
import queue
import re
import shutil
import subprocess
import threading
import time
from typing import Optional

import numpy as np
import sounddevice as sd

from .aec import CanceladorEcoPipeWire, aec_disponible

SAMPLE_RATE = 16000
BLOCK_DURATION = 0.1  # 100 ms por bloque
BLOCK_SIZE = int(SAMPLE_RATE * BLOCK_DURATION)
_ALFABETO_AJENO_RE = re.compile(r"[\u0370-\u05ff\u0600-\u06ff\u3000-\u9fff\uac00-\ud7af]")
_IGNORAR_MICS = (
    "speech-dispatcher", "firefox", "chromium", "chrome", "brave", "spotify",
    "monitor of", ".monitor", "alsa capture", "pipewire alsa", "taki_aec",
)
_HARDWARE_CACHE: Optional[dict] = None
_PERFILES_VALIDOS = ("auto", "ligero", "equilibrado", "preciso")


def _cuda_usable() -> bool:
    """Comprueba GPU CUDA con librerías reales (cuBLAS + cuDNN) para evitar fallos en runtime."""
    try:
        import ctranslate2
        if int(ctranslate2.get_cuda_device_count() or 0) <= 0:
            return False
    except Exception:
        return False
    if os.name == "nt":
        cublas = ("cublas64_12.dll", "cublas64_11.dll")
        cudnn = ("cudnn_ops64_9.dll", "cudnn_ops_infer64_8.dll", "cudnn64_9.dll", "cudnn64_8.dll")
    else:
        cublas = ("libcublas.so.12", "libcublas.so.11")
        cudnn = ("libcudnn.so.9", "libcudnn.so.8", "libcudnn_ops.so.9")

    def _hay(candidatas):
        for lib in candidatas:
            try:
                ctypes.CDLL(lib)
                return True
            except OSError:
                continue
        return False

    return _hay(cublas) and _hay(cudnn)


def detectar_hardware_oido() -> dict:
    """Detecta núcleos, RAM y CUDA utilizable una sola vez para recomendar el perfil de Whisper."""
    global _HARDWARE_CACHE
    if _HARDWARE_CACHE is not None:
        return dict(_HARDWARE_CACHE)
    cpus = int(os.cpu_count() or 2)
    ram_gb = 4.0
    try:
        import psutil
        ram_gb = round(psutil.virtual_memory().total / (1024**3), 1)
    except Exception:
        try:
            with open("/proc/meminfo", encoding="utf-8") as f:
                for line in f:
                    if line.startswith("MemTotal:"):
                        kb = int(line.split()[1])
                        ram_gb = round(kb / (1024 * 1024), 1)
                        break
        except Exception:
            pass
    cuda_ok = _cuda_usable()
    _HARDWARE_CACHE = {"cpus": cpus, "ram_gb": ram_gb, "cuda": cuda_ok}
    return dict(_HARDWARE_CACHE)


def resolver_perfil_oido(
    perfil: str = "auto",
    hardware: Optional[dict] = None,
    modelo_explicit: str = "",
) -> dict:
    """Resuelve (modelo, dispositivo, compute_type) según el perfil elegido y el hardware del PC."""
    hw = hardware if hardware is not None else detectar_hardware_oido()
    p = (perfil or "auto").strip().lower()
    if p not in _PERFILES_VALIDOS:
        p = "auto"
    cpus = int(hw.get("cpus", 2) or 2)
    ram_gb = float(hw.get("ram_gb", 4.0) or 4.0)
    cuda_ok = bool(hw.get("cuda", False))

    if p == "ligero":
        modelo, dev, ct, etiqueta = "base", "cpu", "int8", "Ligero · base (CPU)"
    elif p == "equilibrado":
        if cuda_ok:
            modelo, dev, ct, etiqueta = "small", "cuda", "float16", "Equilibrado · small (GPU)"
        else:
            modelo, dev, ct, etiqueta = "small", "cpu", "int8", "Equilibrado · small (CPU)"
    elif p == "preciso":
        if cuda_ok:
            modelo, dev, ct, etiqueta = "large-v3-turbo", "cuda", "float16", "Alta precisión · turbo (GPU)"
        elif ram_gb >= 12.0 and cpus >= 8:
            modelo, dev, ct, etiqueta = "large-v3-turbo", "cpu", "int8", "Alta precisión · turbo (CPU)"
        else:
            modelo, dev, ct, etiqueta = "small", "cpu", "int8", "Alta precisión · small (CPU)"
    else:  # auto
        if modelo_explicit and modelo_explicit not in ("base", "auto"):
            dev = "cuda" if cuda_ok else "cpu"
            ct = "float16" if cuda_ok else "int8"
            modelo = modelo_explicit
            etiqueta = f"Automático · {modelo} ({'GPU' if cuda_ok else 'CPU'})"
        elif cuda_ok:
            modelo, dev, ct, etiqueta = "large-v3-turbo", "cuda", "float16", "Automático · turbo (GPU)"
        elif ram_gb >= 8.0 and cpus >= 6:
            modelo, dev, ct, etiqueta = "small", "cpu", "int8", "Automático · small (CPU)"
        else:
            modelo, dev, ct, etiqueta = "base", "cpu", "int8", "Automático · base (CPU)"

    resumen_hw = f"{cpus} núcleos · {ram_gb:.0f} GB RAM" + (" · GPU CUDA" if cuda_ok else "")
    return {
        "perfil": p,
        "modelo": modelo,
        "dispositivo": dev,
        "compute_type": ct,
        "etiqueta": etiqueta,
        "resumen_hw": resumen_hw,
    }


class _ParecStream:
    """Context manager que captura bloques float32 16 kHz desde una fuente PipeWire/PulseAudio."""

    def __init__(self, device: str, q: "queue.Queue[np.ndarray]", blocksize: int = BLOCK_SIZE):
        self._device = device
        self._q = q
        self._blocksize = blocksize
        self._proc: Optional[subprocess.Popen] = None
        self._stop = threading.Event()
        self._reader: Optional[threading.Thread] = None

    def __enter__(self):
        self._proc = subprocess.Popen(
            [
                "parec",
                f"--device={self._device}",
                "--format=float32le",
                f"--rate={SAMPLE_RATE}",
                "--channels=1",
                "--latency-msec=20",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
        self._reader = threading.Thread(target=self._loop, daemon=True, name="taki-parec-mic")
        self._reader.start()
        return self

    def _loop(self) -> None:
        chunk_bytes = self._blocksize * 4
        stdout = self._proc.stdout if self._proc else None
        if stdout is None:
            return
        buf = bytearray()
        while not self._stop.is_set():
            data = stdout.read(chunk_bytes - len(buf))
            if not data:
                break
            buf.extend(data)
            if len(buf) >= chunk_bytes:
                arr = np.frombuffer(bytes(buf[:chunk_bytes]), dtype=np.float32).copy()
                del buf[:chunk_bytes]
                self._q.put(arr)

    def __exit__(self, exc_type, exc, tb):
        self._stop.set()
        proc = self._proc
        self._proc = None
        if proc is not None:
            try:
                proc.terminate()
                proc.wait(timeout=1.0)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
        if self._reader is not None:
            self._reader.join(timeout=0.5)
        return False


def sensibilidad_a_umbral(sensibilidad: int) -> float:
    """Convierte sensibilidad 10..100 a umbral RMS (50 -> 0.015, 100 -> 0.005, 10 -> 0.035)."""
    s = max(10, min(100, int(sensibilidad)))
    if s <= 50:
        return round(0.035 - (s - 10) / 40.0 * 0.020, 4)
    return round(0.015 - (s - 50) / 50.0 * 0.010, 4)


def listar_microfonos() -> list[dict]:
    """Devuelve los dispositivos de entrada de audio disponibles (Linux/Windows)."""
    resultado = [{"id": "", "nombre": "Predeterminado del sistema", "predeterminado": True}]
    vistos: set[str] = set()
    try:
        devs = sd.query_devices()
        for idx, d in enumerate(devs):
            if int(d.get("max_input_channels", 0) or 0) <= 0:
                continue
            nombre = str(d.get("name", "") or "").strip()
            if not nombre:
                continue
            low = nombre.casefold()
            if low in ("default", "sysdefault") or any(k in low for k in _IGNORAR_MICS):
                continue
            if low in vistos:
                continue
            vistos.add(low)
            resultado.append({"id": nombre, "nombre": nombre, "indice": idx, "predeterminado": False})
    except Exception:
        pass
    return resultado


def resolver_dispositivo(nombre: str) -> Optional[int]:
    """Resuelve el nombre guardado de un micrófono al índice actual de sounddevice (o None si es predeterminado)."""
    objetivo = (nombre or "").strip()
    if not objetivo:
        return None
    try:
        devs = sd.query_devices()
        obj_low = objetivo.casefold()
        parcial: Optional[int] = None
        for idx, d in enumerate(devs):
            if int(d.get("max_input_channels", 0) or 0) <= 0:
                continue
            n = str(d.get("name", "") or "").strip()
            if n == objetivo or n.casefold() == obj_low:
                return idx
            if parcial is None and obj_low in n.casefold():
                parcial = idx
        return parcial
    except Exception:
        return None


def medir_nivel_microfono(
    dispositivo: str = "",
    ganancia_pct: int = 100,
    duracion: float = 0.65,
    fuente_aec: str = "",
) -> dict:
    """Muestra breve (~0.65 s) del micrófono seleccionado para verificar señal y ganancia."""
    ganancia = max(0.5, min(2.5, float(ganancia_pct) / 100.0))
    bloques: list[float] = []
    q: queue.Queue[np.ndarray] = queue.Queue()

    def _cb(indata, frames, time_info, status):
        q.put(indata[:, 0].copy())

    try:
        if fuente_aec and shutil.which("parec"):
            stream_cm = _ParecStream(fuente_aec, q, BLOCK_SIZE)
        else:
            dev_idx = resolver_dispositivo(dispositivo)
            kwargs: dict = {"samplerate": SAMPLE_RATE, "channels": 1, "dtype": "float32", "blocksize": BLOCK_SIZE}
            if dev_idx is not None:
                kwargs["device"] = dev_idx
            try:
                stream_cm = sd.InputStream(callback=_cb, **kwargs)
            except Exception:
                kwargs.pop("device", None)
                stream_cm = sd.InputStream(callback=_cb, **kwargs)
        with stream_cm:
            fin = time.monotonic() + max(0.25, min(1.5, duracion))
            while time.monotonic() < fin:
                try:
                    b = q.get(timeout=0.15)
                    if ganancia != 1.0:
                        b = np.clip(b * ganancia, -1.0, 1.0)
                    bloques.append(float(np.sqrt(np.mean(b**2))))
                except queue.Empty:
                    continue
    except Exception as exc:
        return {"ok": False, "error": f"No pude abrir el micrófono: {exc}"}

    pico_rms = max(bloques) if bloques else 0.0
    prom_rms = float(np.mean(bloques)) if bloques else 0.0
    # Escala visual intuitiva 0..100 (RMS ~0.12 -> ~100%)
    nivel = int(round(min(100.0, (pico_rms / 0.12) * 100.0)))
    if nivel < 8:
        estado = "Muy bajo — habla más cerca o sube la ganancia"
    elif nivel > 92:
        estado = "Muy fuerte — baja un poco la ganancia"
    else:
        estado = "Señal clara y lista"
    return {
        "ok": True,
        "nivel": nivel,
        "rms": round(prom_rms, 4),
        "pico_rms": round(pico_rms, 4),
        "estado": estado,
    }


class Oido:
    def __init__(
        self,
        modelo: str = "base",
        idioma: str = "es",
        umbral_silencio: float = 0.015,
        duracion_silencio: float = 0.95,
        dispositivo: str = "",
        ganancia: float = 1.0,
        perfil: Optional[str] = None,
        cancelacion_eco: bool = False,
        contexto_musical: str = "",
        nombre_asistente: str = "Taki",
        aec: Optional[CanceladorEcoPipeWire] = None,
    ):
        self._modelo_explicit = str(modelo or "base").strip()
        self.perfil = perfil if perfil in _PERFILES_VALIDOS else None
        if self.perfil is not None:
            res = resolver_perfil_oido(self.perfil, modelo_explicit=self._modelo_explicit)
            self.modelo_nombre = res["modelo"]
            self.dispositivo_ia = res["dispositivo"]
            self.compute_type = res["compute_type"]
            self._resuelto = res
        else:
            self.modelo_nombre = self._modelo_explicit
            self.dispositivo_ia = "cpu"
            self.compute_type = "int8"
            self._resuelto = {
                "perfil": "ligero",
                "modelo": self.modelo_nombre,
                "dispositivo": "cpu",
                "compute_type": "int8",
                "etiqueta": f"{self.modelo_nombre} (CPU)",
                "resumen_hw": "",
            }
        self.idioma = idioma
        self.umbral_silencio = umbral_silencio
        self.duracion_silencio = duracion_silencio
        self.dispositivo = dispositivo
        self.ganancia = max(0.5, min(2.5, float(ganancia)))
        self.contexto_musical = str(contexto_musical or "").strip()[:240]
        self.nombre_asistente = str(nombre_asistente or "Taki").strip()[:60] or "Taki"
        self.cancelacion_eco = bool(cancelacion_eco)
        self._aec = aec if aec is not None else CanceladorEcoPipeWire()
        self._modelo_lock = threading.Lock()
        self._whisper = None
        self._cancelar_grabacion = threading.Event()
        self._actividad = threading.Event()
        self._ruido_ambiente: Optional[float] = None
        self._historial_ruido: list[float] = []
        if self.cancelacion_eco:
            self._aec.activar()

    def estado_oido(self) -> dict:
        """Resumen del perfil Whisper activo y estado de cancelación de eco."""
        aec_info = self._aec.estado()
        return {
            "perfil": self.perfil or "auto",
            "modelo": self.modelo_nombre,
            "dispositivo_ia": self.dispositivo_ia,
            "compute_type": self.compute_type,
            "etiqueta": self._resuelto.get("etiqueta", self.modelo_nombre),
            "resumen_hw": self._resuelto.get("resumen_hw") or detectar_hardware_oido().get("resumen", ""),
            "cancelacion_eco": self.cancelacion_eco,
            "aec_disponible": aec_info["disponible"],
            "aec_activo": aec_info["activo"],
            "aec_motivo": aec_info["motivo"],
        }

    def fuente_aec_activa(self) -> str:
        return self._aec.fuente if self.cancelacion_eco else ""

    def configurar_microfono(
        self,
        dispositivo: Optional[str] = None,
        ganancia_pct: Optional[int] = None,
        sensibilidad: Optional[int] = None,
        perfil: Optional[str] = None,
        cancelacion_eco: Optional[bool] = None,
        contexto_musical: Optional[str] = None,
        nombre_asistente: Optional[str] = None,
    ) -> None:
        """Actualiza en caliente micrófono, ganancia, sensibilidad, perfil Whisper y cancelación de eco."""
        reiniciar = False
        if dispositivo is not None and dispositivo != self.dispositivo:
            self.dispositivo = dispositivo
            reiniciar = True
        if ganancia_pct is not None:
            nueva = max(0.5, min(2.5, float(ganancia_pct) / 100.0))
            if abs(nueva - self.ganancia) > 0.001:
                self.ganancia = nueva
                reiniciar = True
        if sensibilidad is not None:
            self.umbral_silencio = sensibilidad_a_umbral(sensibilidad)
        if contexto_musical is not None:
            self.contexto_musical = str(contexto_musical).strip()[:240]
        if nombre_asistente is not None:
            self.nombre_asistente = str(nombre_asistente).strip()[:60] or "Taki"
        if perfil is not None and perfil in _PERFILES_VALIDOS:
            res = resolver_perfil_oido(perfil, modelo_explicit=self._modelo_explicit)
            cambio_modelo = (
                res["modelo"] != self.modelo_nombre
                or res["dispositivo"] != self.dispositivo_ia
                or res["compute_type"] != self.compute_type
            )
            self.perfil = perfil
            self._resuelto = res
            self.modelo_nombre = res["modelo"]
            self.dispositivo_ia = res["dispositivo"]
            self.compute_type = res["compute_type"]
            if cambio_modelo:
                with self._modelo_lock:
                    self._whisper = None
        if cancelacion_eco is not None:
            deseado = bool(cancelacion_eco)
            if deseado != self.cancelacion_eco:
                self.cancelacion_eco = deseado
                reiniciar = True
            if deseado:
                self._aec.activar()
            else:
                self._aec.desactivar()
        if reiniciar:
            self.reiniciar_calibracion()

    def cerrar(self) -> None:
        """Libera el filtro de cancelación de eco al cerrar Taki."""
        self.cancelar()
        try:
            self._aec.cerrar()
        except Exception:
            pass

    @property
    def ocupado(self) -> bool:
        return self._actividad.is_set()

    def cancelar(self) -> None:
        """Descarta la captura activa; el bucle cierra el stream al despertar."""
        self._cancelar_grabacion.set()

    def reiniciar_calibracion(self, factor: Optional[float] = None) -> None:
        """Ajusta o reinicia el piso de ruido ambiental (ej. tras atenuar música al activar el micrófono)."""
        if factor is not None and self._ruido_ambiente is not None and 0.0 < factor <= 1.0:
            self._ruido_ambiente = max(0.002, self._ruido_ambiente * factor)
            self._historial_ruido = [max(0.002, v * factor) for v in self._historial_ruido]
        else:
            self._ruido_ambiente = None
            self._historial_ruido.clear()

    def cargar_modelo(self) -> None:
        with self._modelo_lock:
            if self._whisper is not None:
                return
            from faster_whisper import WhisperModel

            try:
                self._whisper = WhisperModel(
                    self.modelo_nombre,
                    device=self.dispositivo_ia,
                    compute_type=self.compute_type,
                )
            except Exception:
                if self.dispositivo_ia != "cpu":
                    # Respaldo seguro a CPU int8 si CUDA falla en el sistema del usuario
                    self.dispositivo_ia = "cpu"
                    self.compute_type = "int8"
                    if self.modelo_nombre == "large-v3-turbo":
                        self.modelo_nombre = "small"
                    self._whisper = WhisperModel(
                        self.modelo_nombre,
                        device="cpu",
                        compute_type="int8",
                    )
                else:
                    raise

    def grabar_frase(
        self,
        max_segundos: float = 15.0,
        espera_inicial: float = 10.0,
        duracion_silencio: Optional[float] = None,
    ) -> Optional[np.ndarray]:
        try:
            return self._grabar_frase(max_segundos, espera_inicial, duracion_silencio)
        finally:
            self._actividad.clear()

    def _umbrales_dinamicos(self, en_aec: bool = False) -> tuple[float, float]:
        """Calcula (umbral_inicio, umbral_fin) adaptados al piso de ruido ambiental."""
        ruido = self._ruido_ambiente if self._ruido_ambiente is not None else 0.0
        base = max(0.006, self.umbral_silencio * 0.60) if en_aec else self.umbral_silencio
        umbral_inicio = max(base, ruido * (1.75 if en_aec else 1.6) + (0.005 if en_aec else 0.008))
        umbral_fin = max(base * 0.85, ruido * (1.30 if en_aec else 1.25) + (0.003 if en_aec else 0.005))
        return umbral_inicio, umbral_fin

    def _registrar_ruido(self, energia: float) -> None:
        self._historial_ruido.append(float(energia))
        if len(self._historial_ruido) > 15:
            self._historial_ruido.pop(0)
        mediana = float(np.median(self._historial_ruido))
        # Acotar para que un pico aislado nunca bloquee el micrófono
        self._ruido_ambiente = max(0.002, min(0.12, mediana))

    def _grabar_frase(
        self,
        max_segundos: float,
        espera_inicial: float,
        duracion_silencio: Optional[float] = None,
    ) -> Optional[np.ndarray]:
        """Graba desde el micrófono con piso de ruido adaptativo hasta detectar silencio."""
        self._cancelar_grabacion.clear()
        corte_silencio = self.duracion_silencio if duracion_silencio is None else duracion_silencio
        q: queue.Queue[np.ndarray] = queue.Queue()

        def _callback(indata, frames, time_info, status):
            q.put(indata[:, 0].copy())

        pre_buffer: list[np.ndarray] = []
        grabado: list[np.ndarray] = []
        hablando = False
        bloques_activos = 0
        pico_voz = 0.0
        bloques_reactivacion = 0
        silencio_actual = 0.0
        inicio = time.monotonic()

        aec_src = self.fuente_aec_activa()
        en_aec = bool(aec_src and shutil.which("parec"))
        if en_aec:
            stream_cm = _ParecStream(aec_src, q, BLOCK_SIZE)
        else:
            stream_kwargs: dict = {
                "samplerate": SAMPLE_RATE,
                "channels": 1,
                "dtype": "float32",
                "blocksize": BLOCK_SIZE,
                "callback": _callback,
            }
            dev_idx = resolver_dispositivo(self.dispositivo)
            if dev_idx is not None:
                stream_kwargs["device"] = dev_idx

            try:
                stream_cm = sd.InputStream(**stream_kwargs)
            except Exception:
                if "device" not in stream_kwargs:
                    raise
                stream_kwargs.pop("device", None)
                stream_cm = sd.InputStream(**stream_kwargs)

        with stream_cm:
            while not self._cancelar_grabacion.is_set():
                try:
                    bloque = q.get(timeout=0.5)
                except queue.Empty:
                    limite = max_segundos if hablando else espera_inicial
                    if time.monotonic() - inicio >= limite:
                        return None
                    continue

                if self.ganancia != 1.0:
                    bloque = np.clip(bloque * self.ganancia, -1.0, 1.0)
                energia = float(np.sqrt(np.mean(bloque**2)))
                ahora = time.monotonic()

                if not hablando:
                    pre_buffer.append(bloque)
                    if len(pre_buffer) > 9:  # ~0.9 s de contexto previo para no cortar la primera sílaba
                        pre_buffer.pop(0)

                    umbral_inicio, _ = self._umbrales_dinamicos(en_aec=en_aec)
                    if energia >= umbral_inicio:
                        bloques_activos += 1
                        # Requerir 2 bloques seguidos (~0.2 s) evita disparar con golpes/clics/bajos de música
                        if bloques_activos >= 2:
                            hablando = True
                            self._actividad.set()
                            grabado.extend(pre_buffer)
                            pico_voz = energia
                            bloques_reactivacion = 0
                            silencio_actual = 0.0
                            inicio = ahora
                    else:
                        bloques_activos = 0
                        self._registrar_ruido(energia)
                        if ahora - inicio >= espera_inicial:
                            return None
                else:
                    grabado.append(bloque)
                    if energia > pico_voz:
                        pico_voz = energia
                    _, umbral_fin_base = self._umbrales_dinamicos(en_aec=en_aec)
                    if self._ruido_ambiente is not None:
                        ruido = self._ruido_ambiente
                        umbral_fin = max(umbral_fin_base, min(pico_voz * 0.30, ruido * 2.4 + 0.015))
                    else:
                        # Sin calibración previa todavía: usar fracción del pico de voz acotada para cortar aunque haya música
                        umbral_fin = max(umbral_fin_base, min(pico_voz * 0.30, 0.06))
                    if energia < umbral_fin:
                        silencio_actual += BLOCK_DURATION
                        bloques_reactivacion = 0
                        if silencio_actual >= BLOCK_DURATION * 2:
                            self._registrar_ruido(energia)
                    else:
                        bloques_reactivacion += 1
                        # Exigir 2 bloques seguidos de voz (>0.2 s) para reiniciar el silencio;
                        # un golpe aislado de batería o tecla ya no reinicia el corte de frase.
                        if bloques_reactivacion >= 2 or silencio_actual == 0.0:
                            silencio_actual = 0.0
                        else:
                            silencio_actual += BLOCK_DURATION * 0.5

                    if silencio_actual >= corte_silencio:
                        break
                    if ahora - inicio >= max_segundos:
                        # Si se agotó max_segundos sin pausa (ej. subió la música), re-calibrar suavemente
                        if grabado:
                            energias_fin = [float(np.sqrt(np.mean(b**2))) for b in grabado[-10:]]
                            self._registrar_ruido(float(np.median(energias_fin)))
                        break

        if self._cancelar_grabacion.is_set() or not grabado:
            return None
        audio = np.concatenate(grabado)
        # Ignorar ruidos demasiado cortos (< 0.35 s)
        if len(audio) < int(SAMPLE_RATE * 0.35):
            return None
        return audio

    def grabar_manual(self) -> Optional[np.ndarray]:
        """Modo pulsar Enter para iniciar y Enter para terminar."""
        q: queue.Queue[np.ndarray] = queue.Queue()
        grabado: list[np.ndarray] = []

        def _callback(indata, frames, time_info, status):
            q.put(indata[:, 0].copy())

        with sd.InputStream(
            samplerate=SAMPLE_RATE,
            channels=1,
            dtype="float32",
            blocksize=BLOCK_SIZE,
            callback=_callback,
        ):
            input("   [Habla ahora y presiona ENTER al terminar...] ")
            while not q.empty():
                grabado.append(q.get_nowait())

        if not grabado:
            return None
        audio = np.concatenate(grabado)
        if len(audio) < int(SAMPLE_RATE * 0.25):
            return None
        return audio

    def transcribir(self, audio: np.ndarray) -> str:
        self._actividad.set()
        try:
            return self._transcribir(audio)
        finally:
            self._actividad.clear()

    def _construir_prompt(self) -> str:
        # Ancla el decodificador en español natural con el nombre del asistente y
        # órdenes generales cotidianas. Evita listas de artistas o nombres de apps
        # (Spotify/YouTube) que sesgan órdenes cortas («pausa» -> artista, «play» -> «playlist»).
        return (
            f"Conversación en español con {self.nombre_asistente}. "
            "Órdenes cotidianas: qué hora es, clima, pausa, pausar, play, volumen, siguiente, anterior, recordatorios."
        )

    @staticmethod
    def _normalizar_audio(audio: np.ndarray) -> np.ndarray:
        """Elimina offset DC y amplifica voces suaves sin amplificar silencio muerto."""
        if not isinstance(audio, np.ndarray) or not audio.size:
            return audio
        centrado = audio.astype(np.float32, copy=False) - float(np.mean(audio))
        pico = float(np.max(np.abs(centrado)))
        rms = float(np.sqrt(np.mean(centrado**2)))
        if rms > 0.0012 and 0.006 < pico < 0.45:
            ganancia = min(6.0, 0.65 / pico)
            return np.clip(centrado * ganancia, -1.0, 1.0).astype(np.float32)
        return centrado

    @staticmethod
    def _es_eco_de_prompt(texto: str, prompt: str) -> bool:
        """Detecta si Whisper regurgitó literalmente el initial_prompt o su lista en ruido."""
        limpio = re.sub(r"\s+", " ", (texto or "").strip()).lower().strip(". ")
        if not limpio:
            return False
        prompt_low = re.sub(r"\s+", " ", (prompt or "").strip()).lower()
        if limpio.startswith("conversación en español con") or limpio.startswith("órdenes cotidianas"):
            return True
        if limpio.count(",") >= 2:
            items = [it.strip(" .:;!?¿¡") for it in limpio.split(",") if it.strip(" .:;!?¿¡")]
            if len(items) >= 3 and all(it in prompt_low for it in items):
                return True
        return False

    def _transcribir(self, audio: np.ndarray) -> str:
        self.cargar_modelo()
        audio_norm = self._normalizar_audio(audio)

        prompt = self._construir_prompt()
        segmentos, _ = self._whisper.transcribe(
            audio_norm,
            language=self.idioma,
            beam_size=5,
            best_of=1,
            temperature=[0.0, 0.2],
            no_speech_threshold=0.58,
            log_prob_threshold=-1.00,
            compression_ratio_threshold=2.2,
            repetition_penalty=1.05,
            condition_on_previous_text=False,
            vad_filter=True,
            vad_parameters={
                "threshold": 0.38,
                "min_speech_duration_ms": 180,
                "min_silence_duration_ms": 600,
                "speech_pad_ms": 380,
            },
            initial_prompt=prompt,
        )
        partes = []
        for s in segmentos:
            txt = (getattr(s, "text", "") or "").strip()
            if not txt:
                continue
            no_speech = float(getattr(s, "no_speech_prob", 0.0) or 0.0)
            avg_lp = float(getattr(s, "avg_logprob", 0.0) or 0.0)
            if no_speech > 0.55 or avg_lp < -1.05:
                continue
            if _ALFABETO_AJENO_RE.search(txt):
                continue
            partes.append(txt)
        texto = " ".join(partes).strip()
        if self._es_eco_de_prompt(texto, prompt):
            return ""
        return texto
