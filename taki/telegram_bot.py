"""Bot bidireccional de Telegram para Taki (texto y notas de voz desde celular y Galaxy Watch)."""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Callable, Optional

import numpy as np

from .config import Config


def _decodificar_audio_16k(ruta: Path) -> Optional[np.ndarray]:
    """Convierte un archivo .ogg/.oga/.mp3 de Telegram a float32 mono 16 kHz para Whisper."""
    if shutil.which("ffmpeg"):
        win_extra = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)} if os.name == "nt" else {}
        res = subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(ruta),
                "-ar",
                "16000",
                "-ac",
                "1",
                "-f",
                "f32le",
                "pipe:1",
            ],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=20,
            check=False,
            **win_extra,
        )
        if res.returncode == 0 and res.stdout:
            return np.frombuffer(res.stdout, dtype=np.float32).copy()

    # Respaldo multiplataforma (Windows sin ffmpeg) usando PyAV ya instalado en .venv
    try:
        import av

        resampler = av.audio.resampler.AudioResampler(format="flt", layout="mono", rate=16000)
        chunks = []
        with av.open(str(ruta)) as container:
            for frame in container.decode(audio=0):
                for rf in resampler.resample(frame):
                    chunks.append(rf.to_ndarray().reshape(-1))
        if chunks:
            return np.concatenate(chunks).astype(np.float32)
    except Exception:
        pass
    return None


def _sintetizar_nota_voz(texto: str, voice: str, rate: str, pitch: str, tmp_dir: Path) -> Optional[Path]:
    """Genera una nota de voz OGG/Opus (o MP3 si no hay ffmpeg) con la voz de Taki."""
    try:
        import edge_tts

        mp3_path = tmp_dir / "resp.mp3"

        async def _gen():
            comm = edge_tts.Communicate(texto, voice=voice, rate=rate, pitch=pitch)
            await comm.save(str(mp3_path))

        asyncio.run(_gen())
        if not mp3_path.exists() or mp3_path.stat().st_size == 0:
            return None

        if shutil.which("ffmpeg"):
            ogg_path = tmp_dir / "resp.ogg"
            win_extra = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)} if os.name == "nt" else {}
            res = subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-i",
                    str(mp3_path),
                    "-c:a",
                    "libopus",
                    "-b:a",
                    "32k",
                    "-vbr",
                    "on",
                    str(ogg_path),
                ],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=15,
                check=False,
                **win_extra,
            )
            if res.returncode == 0 and ogg_path.exists() and ogg_path.stat().st_size > 0:
                return ogg_path
        return mp3_path
    except Exception:
        return None


class TelegramBotListener:
    """Atiende texto y notas de voz SOLO del dueño, en su chat privado con el bot.

    TELEGRAM_CHAT_ID también puede ser un grupo o canal, pero entonces solo sirve
    para recibir avisos: allí escribe más gente y el identificador es del chat,
    no de una persona.
    """

    def __init__(
        self,
        cfg: Config,
        on_mensaje: Callable[[str], str],
        on_silenciar: Callable[[], None],
        transcribir_audio: Callable[[np.ndarray], str],
        get_voz_cfg: Callable[[], tuple[str, str, str]],
        on_log: Optional[Callable[[str], None]] = None,
    ):
        self.cfg = cfg
        self.on_mensaje = on_mensaje
        self.on_silenciar = on_silenciar
        self.transcribir_audio = transcribir_audio
        self.get_voz_cfg = get_voz_cfg
        self.on_log = on_log
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._offset = 0

    def activo(self) -> bool:
        return bool(self.cfg.telegram_bot_token and self.cfg.telegram_chat_id)

    def iniciar(self) -> bool:
        if not self.activo():
            return False
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        return True

    def detener(self) -> None:
        self._stop.set()

    def _api(self, metodo: str, payload: dict | None = None, timeout: int = 35) -> dict:
        url = f"https://api.telegram.org/bot{self.cfg.telegram_bot_token}/{metodo}"
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        req = urllib.request.Request(
            url,
            data=data,
            headers={"Content-Type": "application/json"} if data is not None else {},
            method="POST" if data is not None else "GET",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def _enviar_texto(self, chat_id: str, texto: str) -> None:
        try:
            self._api("sendMessage", {"chat_id": chat_id, "text": texto[:4000]}, timeout=12)
        except Exception:
            pass

    def _enviar_accion(self, chat_id: str, accion: str = "typing") -> None:
        try:
            self._api("sendChatAction", {"chat_id": chat_id, "action": accion}, timeout=6)
        except Exception:
            pass

    def _enviar_audio(self, chat_id: str, ruta: Path) -> None:
        """Envía nota de voz (.ogg) o audio (.mp3) mediante multipart/form-data sin dependencias extra."""
        es_voz = ruta.suffix.lower() == ".ogg"
        metodo = "sendVoice" if es_voz else "sendAudio"
        campo = "voice" if es_voz else "audio"
        mime = "audio/ogg" if es_voz else "audio/mpeg"
        boundary = f"----TakiBoundary{uuid.uuid4().hex}"
        archivo_bytes = ruta.read_bytes()

        body = (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="chat_id"\r\n\r\n'
            f"{chat_id}\r\n"
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{campo}"; filename="{ruta.name}"\r\n'
            f"Content-Type: {mime}\r\n\r\n"
        ).encode("utf-8") + archivo_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")

        url = f"https://api.telegram.org/bot{self.cfg.telegram_bot_token}/{metodo}"
        req = urllib.request.Request(
            url,
            data=body,
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=20):
                pass
        except Exception:
            pass

    def _descargar_archivo(self, file_id: str, destino: Path) -> bool:
        try:
            info = self._api("getFile", {"file_id": file_id}, timeout=12)
            fpath = info.get("result", {}).get("file_path")
            if not fpath:
                return False
            dl_url = f"https://api.telegram.org/file/bot{self.cfg.telegram_bot_token}/{fpath}"
            with urllib.request.urlopen(dl_url, timeout=20) as resp:
                destino.write_bytes(resp.read())
            return destino.exists() and destino.stat().st_size > 0
        except Exception:
            return False

    def _descartar_pendientes(self) -> None:
        """Avanza el offset para no procesar mensajes antiguos acumulados antes de encender Taki."""
        try:
            res = self._api("getUpdates", {"timeout": 0, "limit": 50}, timeout=8)
            updates = res.get("result") or []
            if updates:
                self._offset = updates[-1]["update_id"] + 1
        except Exception:
            pass

    def _autorizado(self, msg: dict) -> bool:
        """Comprueba quién escribe, no solo desde qué chat.

        En un chat privado, Telegram usa el mismo identificador para el chat y la
        persona. En grupos y canales no coinciden, así que nunca se autorizan.
        """
        dueno = str(self.cfg.telegram_chat_id or "").strip()
        chat = msg.get("chat")
        autor = msg.get("from")
        if not dueno or not isinstance(chat, dict) or not isinstance(autor, dict):
            return False
        return (
            chat.get("type") == "private"
            and str(chat.get("id", "")).strip() == dueno
            and str(autor.get("id", "")).strip() == dueno
        )

    def _loop(self) -> None:
        self._descartar_pendientes()
        if str(self.cfg.telegram_chat_id).strip().startswith("-") and self.on_log:
            self.on_log("Telegram: el Chat ID es de un grupo o canal. Solo enviaré avisos; "
                        "para dar órdenes usa el ID de tu chat privado.")

        while not self._stop.is_set():
            try:
                res = self._api(
                    "getUpdates",
                    {"offset": self._offset, "timeout": 25, "allowed_updates": ["message"]},
                    timeout=35,
                )
                for upd in res.get("result") or []:
                    self._offset = upd["update_id"] + 1
                    msg = upd.get("message") or {}
                    # Seguridad estricta: ignorar a cualquier persona que no sea el propietario
                    if not self._autorizado(msg):
                        continue
                    self._procesar_update(str(msg["chat"]["id"]).strip(), msg)
            except Exception:
                if self._stop.wait(4.0):
                    break

    def _procesar_update(self, chat_id: str, msg: dict) -> None:
        texto = (msg.get("text") or "").strip()
        fue_voz = False

        # Nota de voz o audio enviado desde celular o Galaxy Watch
        voice_obj = msg.get("voice") or msg.get("audio")
        if not texto and voice_obj and voice_obj.get("file_id"):
            fue_voz = True
            self._enviar_accion(chat_id, "typing")
            with tempfile.TemporaryDirectory(prefix="taki_tg_") as td:
                in_path = Path(td) / "voz.ogg"
                if not self._descargar_archivo(voice_obj["file_id"], in_path):
                    self._enviar_texto(chat_id, "No pude descargar tu nota de voz.")
                    return
                audio = _decodificar_audio_16k(in_path)
                if audio is None or len(audio) < 1600:
                    self._enviar_texto(chat_id, "No pude leer el audio de la nota de voz.")
                    return
                texto = (self.transcribir_audio(audio) or "").strip()
            if not texto:
                self._enviar_texto(chat_id, "No alcancé a entender tu nota de voz.")
                return

        if not texto:
            return

        # Atajos rápidos con barra (cómodos en celular y reloj)
        low = texto.lower()
        if low in ("/start", "/ayuda", "/help"):
            self._enviar_texto(
                chat_id,
                "Taki conectado a tu PC.\n"
                "Escríbeme o mándame una nota de voz normal, o usa:\n"
                "/estado · /agenda · /notas · /clima · /silencio",
            )
            return
        if low == "/silencio":
            self.on_silenciar()
            self._enviar_texto(chat_id, "PC silenciada.")
            return
        mapa_cmd = {
            "/estado": "¿Cómo está mi CPU, RAM, batería y hora?",
            "/agenda": "¿Qué recordatorios tengo pendientes?",
            "/notas": "Muéstrame mis notas",
            "/clima": "¿Cómo está el clima hoy?",
        }
        consulta = mapa_cmd.get(low, texto)

        if self.on_log:
            self.on_log(f"Telegram{' (voz)' if fue_voz else ''}: {consulta}")
        self._enviar_accion(chat_id, "record_voice" if fue_voz else "typing")

        respuesta = self.on_mensaje(consulta)
        if fue_voz:
            self._enviar_texto(chat_id, f"🎙️ {consulta}\n\n{respuesta}")
            voice, rate, pitch = self.get_voz_cfg()
            with tempfile.TemporaryDirectory(prefix="taki_tg_out_") as td:
                out_audio = _sintetizar_nota_voz(respuesta, voice, rate, pitch, Path(td))
                if out_audio:
                    self._enviar_audio(chat_id, out_audio)
        else:
            self._enviar_texto(chat_id, respuesta)
