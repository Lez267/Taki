"""Síntesis de voz Edge y ElevenLabs con reproducción y cancelación compartidas."""
from __future__ import annotations

import asyncio
from contextlib import contextmanager
from dataclasses import dataclass, field
import platform
import re
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

import edge_tts

# Voces femeninas en español (Edge Neural Voices) para adaptar género gramatical automáticamente
VOCES_FEMENINAS = {
    "es-ar-elenaneural", "es-bo-sofianeural", "es-cl-catalinaneural",
    "es-co-salomeneural", "es-cr-marianeural", "es-cu-belkysneural",
    "es-do-ramonaneural", "es-ec-andreaneural", "es-es-elviraneural",
    "es-es-ximenaneural", "es-gq-teresaneural", "es-gt-martaneural",
    "es-hn-karlaneural", "es-mx-dalianeural", "es-ni-yolandaneural",
    "es-pa-margaritaneural", "es-pe-camilaneural", "es-pr-karinaneural",
    "es-py-tanianeural", "es-sv-lorenaneural", "es-us-palomaneural",
    "es-uy-valentinaneural", "es-ve-paolaneural",
}

_PISTAS_FEMENINAS = (
    "dalia", "salome", "elvira", "paloma", "elena", "ximena", "catalina",
    "karina", "camila", "paola", "maria", "valentina", "andrea", "marta",
    "margarita", "ramona", "belkys", "sofia", "karla", "lorena", "tania",
    "yolanda", "teresa", "daniela", "female", "mujer",
)


def es_voz_femenina(voice: str) -> bool:
    """Detecta si el identificador de voz corresponde a una voz femenina."""
    v = (voice or "").strip().lower()
    if not v:
        return False
    if v in VOCES_FEMENINAS:
        return True
    return any(p in v for p in _PISTAS_FEMENINAS)


# Mejores voces masculinas y femeninas en español (Edge Neural Voices)
VOCES_RECOMENDADAS = {
    "1": ("es-MX-JorgeNeural", "Jorge (México) — natural, clara y cálida [Recomendada]"),
    "2": ("es-ES-AlvaroNeural", "Álvaro (España) — elegante, clara y sobria"),
    "3": ("es-CO-GonzaloNeural", "Gonzalo (Colombia) — grave, pausada y muy limpia"),
    "4": ("es-AR-TomasNeural", "Tomás (Argentina) — natural y expresiva"),
    "5": ("es-MX-DaliaNeural", "Dalia (México, femenina) — súper natural"),
    "6": ("es-ES-ElviraNeural", "Elvira (España, femenina) — clara y formal"),
}


def limpiar_para_voz(texto: str) -> str:
    """Elimina markdown y símbolos que suenan raro al leerse en voz alta."""
    texto = re.sub(r"```.*?```", " código omitido. ", texto, flags=re.S)
    texto = re.sub(r"`([^`]+)`", r"\1", texto)
    texto = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", texto)
    texto = re.sub(r"[*_#~>|]", " ", texto)
    texto = re.sub(r"\s+", " ", texto).strip()
    return texto


def decodificar_pcm(ruta: Path, sr: int = 24000):
    """Decodifica MP3 o WAV a numpy float32 mono a `sr` Hz para reproducción y lip-sync exacto."""
    import numpy as np

    try:
        if ruta.suffix.lower() == ".wav":
            import wave

            with wave.open(str(ruta), "rb") as wf:
                orig_sr = wf.getframerate()
                ch = wf.getnchannels()
                raw = wf.readframes(wf.getnframes())
            samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
            if ch > 1:
                samples = samples.reshape(-1, ch).mean(axis=1)
            return samples, orig_sr

        if shutil.which("ffmpeg"):
            popen_extra = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)} if platform.system() == "Windows" else {}
            res = subprocess.run(
                [
                    "ffmpeg", "-v", "error", "-i", str(ruta),
                    "-ac", "1", "-ar", str(sr), "-f", "f32le", "-",
                ],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                check=False,
                **popen_extra,
            )
            if res.returncode == 0 and res.stdout:
                return np.frombuffer(res.stdout, dtype=np.float32).copy(), sr

        # Respaldo multiplataforma (Windows sin ffmpeg) usando PyAV
        import av

        resampler = av.audio.resampler.AudioResampler(format="flt", layout="mono", rate=sr)
        chunks = []
        with av.open(str(ruta)) as container:
            for frame in container.decode(audio=0):
                for rf in resampler.resample(frame):
                    chunks.append(rf.to_ndarray().reshape(-1))
        if chunks:
            return np.concatenate(chunks).astype(np.float32), sr
    except Exception:
        pass
    return None, 0


def envolvente_desde_pcm(samples, sr: int, fps: int = 25) -> list[float]:
    """Calcula la envolvente RMS normalizada (0.0 a 1.0) directamente desde el PCM ya decodificado."""
    import numpy as np

    if samples is None or len(samples) == 0 or sr <= 0:
        return []
    paso = max(1, sr // fps)
    n = len(samples) // paso
    if n == 0:
        return []
    bloques = samples[: n * paso].reshape(n, paso)
    rms = np.sqrt(np.mean(bloques**2, axis=1))
    pico = float(np.percentile(rms, 96)) if len(rms) > 4 else float(np.max(rms))
    if pico < 1e-4:
        return [0.0] * n
    norm = np.clip(rms / pico, 0.0, 1.0)
    # Silencio real por debajo de un umbral fino para que el logo cierre limpio en pausas
    norm = np.where(norm < 0.05, 0.0, norm)
    return [round(float(v), 3) for v in norm]


def extraer_envolvente(ruta: Path, fps: int = 25) -> list[float]:
    """Extrae la amplitud real (0.0 a 1.0) del audio a `fps` muestras/s para lip-sync exacto."""
    samples, sr = decodificar_pcm(ruta, sr=16000)
    return envolvente_desde_pcm(samples, sr, fps=fps)


@dataclass(frozen=True)
class _OpcionesSintesis:
    engine: str
    voice: str
    rate: str
    pitch: str
    elevenlabs_voice_id: str
    api_key: str = field(repr=False)
    cliente: object = field(repr=False)


class Voz:
    def __init__(
        self,
        voice: str = "es-MX-JorgeNeural",
        rate: str = "+5%",
        pitch: str = "-3Hz",
        engine: str = "edge",
        on_audio_start=None,
        elevenlabs_voice_id: str = "",
        cliente_elevenlabs=None,
    ):
        eng = engine.strip().lower()
        self.engine = eng if eng in ("edge", "elevenlabs") else "edge"
        self.voice = voice
        self.rate = rate
        self.pitch = pitch
        self.on_audio_start = on_audio_start
        self.elevenlabs_voice_id = elevenlabs_voice_id
        self._api_key = ""
        self._cliente_elevenlabs = cliente_elevenlabs
        self._config_lock = threading.RLock()
        self._sintesis_local = threading.local()
        self._lock = threading.Lock()
        self._proc: subprocess.Popen | None = None
        self._stop_ev = threading.Event()
        self._estado_lock = threading.Lock()
        self._generacion = 0
        self._sintesis_lock = threading.Lock()
        self._player = self._detectar_reproductor()

    def aplicar_configuracion(self, opciones: dict, *, api_key="", cliente_elevenlabs=None) -> None:
        """Replace the current settings atomically; discard audio from the old generation."""
        with self._config_lock:
            changed = any(getattr(self, k, None) != v for k, v in opciones.items()) or self._api_key != api_key
            for key in ("engine", "voice", "rate", "pitch", "elevenlabs_voice_id"):
                if key in opciones:
                    setattr(self, key, opciones[key])
            self._api_key = api_key
            if cliente_elevenlabs is not None:
                self._cliente_elevenlabs = cliente_elevenlabs
            if changed:
                self.detener()

    def _opciones_sintesis(self):
        with self._config_lock:
            return _OpcionesSintesis(self.engine, self.voice, self.rate, self.pitch,
                                     self.elevenlabs_voice_id,
                                     self._api_key, self._cliente_elevenlabs)

    @property
    def es_femenina(self) -> bool:
        return es_voz_femenina(self.voice)

    @property
    def genero(self) -> str:
        return "femenino" if self.es_femenina else "masculino"

    @staticmethod
    def _detectar_reproductor() -> str | None:
        for cmd in ("ffplay", "mpv", "mpg123", "cvlc"):
            if shutil.which(cmd):
                return cmd
        return None

    def detener(self) -> None:
        with self._estado_lock:
            self._generacion += 1
            self._stop_ev.set()
        proc = self._proc
        if proc and proc.poll() is None:
            try:
                proc.terminate()
            except Exception:
                pass

    async def _generar_mp3(self, texto: str, destino: Path) -> None:
        opciones = getattr(self._sintesis_local, "opciones", None) or self._opciones_sintesis()
        communicate = edge_tts.Communicate(
            texto,
            voice=opciones.voice,
            rate=opciones.rate,
            pitch=opciones.pitch,
        )
        await asyncio.wait_for(communicate.save(str(destino)), timeout=20)

    def _reproducir_sounddevice(self, ruta: Path) -> bool:
        """Reproduce PCM directo con sounddevice para sincronización exacta (sin latencia de ffplay)."""
        samples, sr = decodificar_pcm(ruta, sr=24000)
        if self._stop_ev.is_set():
            return True
        if samples is None or len(samples) == 0:
            return False

        import sounddevice as sd

        env = envolvente_desde_pcm(samples, sr, fps=25)
        bloque = max(256, sr // 25)  # 40 ms por bloque

        try:
            with sd.OutputStream(samplerate=sr, channels=1, dtype="float32", blocksize=bloque) as stream:
                if self.on_audio_start:
                    try:
                        self.on_audio_start(env, 25)
                    except Exception:
                        pass
                total = len(samples)
                pos = 0
                while pos < total and not self._stop_ev.is_set():
                    trozo = samples[pos : pos + bloque]
                    stream.write(trozo.reshape(-1, 1))
                    pos += bloque
            return True
        except Exception:
            return False

    def _reproducir_archivo(self, ruta: Path) -> bool:
        if self._stop_ev.is_set():
            return False
        # 1) Preferir sounddevice: arranque instantáneo (<40ms) y sincronía exacta con las bocinas
        if self._reproducir_sounddevice(ruta):
            return not self._stop_ev.is_set()
        if self._stop_ev.is_set():return False

        # 2) Respaldo con reproductor externo si sounddevice fallara
        if self._player == "ffplay":
            cmd = ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", str(ruta)]
        elif self._player == "mpv":
            cmd = ["mpv", "--no-video", "--really-quiet", str(ruta)]
        elif self._player == "mpg123":
            cmd = ["mpg123", "-q", str(ruta)]
        elif self._player == "cvlc":
            cmd = ["cvlc", "--play-and-exit", "--quiet", str(ruta)]
        elif platform.system() == "Windows":
            if ruta.suffix.lower() == ".wav":
                import winsound

                winsound.PlaySound(str(ruta), winsound.SND_FILENAME)
                return True
            ps = (
                "Add-Type -AssemblyName presentationCore; "
                f"$p = New-Object System.Windows.Media.MediaPlayer; "
                f"$p.Open([uri]'{str(ruta)}'); "
                "Start-Sleep -Milliseconds 300; $p.Play(); "
                "while ($p.NaturalDuration.HasTimeSpan -eq $false) { Start-Sleep -Milliseconds 100 }; "
                "Start-Sleep -Milliseconds ([int]$p.NaturalDuration.TimeSpan.TotalMilliseconds + 150); "
                "$p.Close()"
            )
            cmd = ["powershell", "-NoProfile", "-Command", ps]
        elif shutil.which("ffmpeg") and shutil.which("paplay"):
            wav = ruta.with_suffix(".wav")
            subprocess.run(
                ["ffmpeg", "-y", "-i", str(ruta), str(wav)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
            cmd = ["paplay", str(wav)]
        else:
            return False

        env = extraer_envolvente(ruta, fps=25)
        if self._stop_ev.is_set():
            return False
        popen_extra = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)} if platform.system() == "Windows" else {}
        self._proc = subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            **popen_extra,
        )
        if self.on_audio_start:
            try:
                self.on_audio_start(env, 25)
            except Exception:
                pass
        try:
            return self._proc.wait()==0 and not self._stop_ev.is_set()
        finally:
            self._proc = None

    @contextmanager
    def preparar(self, texto: str, vigente=lambda: True):
        """Sintetiza antes de atenuar música; el audio conserva su cancelación original."""
        limpio = limpiar_para_voz(texto)
        with self._config_lock:
            opciones = self._opciones_sintesis()
            with self._estado_lock:
                version = self._generacion
        if not limpio or not vigente():
            yield None
            return
        def valido():
            return version == self._generacion and vigente()
        with tempfile.TemporaryDirectory(prefix="taki_tts_") as tmp:
            destino = None
            tmp_dir = Path(tmp)
            with self._sintesis_lock:
                # Capture once: both ordinary replies and DJ comments use this path.
                # Updates invalidate the generation but never mutate these options.
                self._sintesis_local.opciones = opciones
                try:
                    if opciones.engine == "elevenlabs" and valido():
                        mp3 = tmp_dir / "respuesta.mp3"
                        try:
                            if not opciones.api_key or opciones.cliente is None:
                                raise ValueError("Falta configurar la clave de ElevenLabs.")
                            audio = opciones.cliente.sintetizar(limpio, opciones.elevenlabs_voice_id, opciones.api_key)
                            if audio:
                                mp3.write_bytes(audio)
                                destino = mp3
                        except Exception:
                            print("[Voz] No se pudo sintetizar con ElevenLabs. Revisa la configuración, conexión y créditos.")
                    elif valido():
                        mp3 = tmp_dir / "respuesta.mp3"
                        try:
                            asyncio.run(self._generar_mp3(limpio, mp3))
                            if mp3.exists() and mp3.stat().st_size > 0:
                                destino = mp3
                        except Exception:
                            print("[Voz] No se pudo sintetizar el audio.")
                finally:
                    del self._sintesis_local.opciones
            def reproducir():
                with self._lock:
                    if not valido():return False
                    with self._estado_lock:
                        if version != self._generacion:return False
                        self._stop_ev.clear()
                    # detener() posterior sólo activa el evento: nunca se vuelve a borrar.
                    if not valido() or self._stop_ev.is_set():return False
                    resultado=self._reproducir_archivo(destino)
                    return resultado is not False and not self._stop_ev.is_set()
            yield reproducir if destino is not None and valido() else None

    def hablar(self, texto: str) -> bool:
        with self.preparar(texto) as reproducir:
            return bool(reproducir and reproducir())
