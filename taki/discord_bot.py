"""Bot bidireccional de Discord para Taki (DM privado: texto, notas de voz y avisos al cel/reloj)."""
from __future__ import annotations

import asyncio
import tempfile
import threading
from pathlib import Path
from typing import Callable, Optional

import numpy as np

from .config import Config
from .telegram_bot import _decodificar_audio_16k, _sintetizar_nota_voz


class DiscordBotListener:
    """Escucha mensajes de texto y notas de voz SOLO del DISCORD_USER_ID autorizado."""

    def __init__(
        self,
        cfg: Config,
        on_mensaje: Callable[[str], str],
        on_silenciar: Callable[[], None],
        transcribir_audio: Callable[[np.ndarray], str],
        get_voz_cfg: Callable[[], tuple[str, str, str]],
        on_log: Optional[Callable[[str], None]] = None,
        on_confirmar_rapido: Optional[Callable[[], Optional[str]]] = None,
    ):
        self.cfg = cfg
        self.on_mensaje = on_mensaje
        self.on_silenciar = on_silenciar
        self.transcribir_audio = transcribir_audio
        self.get_voz_cfg = get_voz_cfg
        self.on_log = on_log
        self.on_confirmar_rapido = on_confirmar_rapido
        self._thread: Optional[threading.Thread] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._client = None

    def activo(self) -> bool:
        return bool(self.cfg.discord_bot_token and self.cfg.discord_user_id)

    def iniciar(self) -> bool:
        if not self.activo():
            return False
        self._thread = threading.Thread(target=self._run_thread, daemon=True)
        self._thread.start()
        return True

    def detener(self) -> None:
        if self._client is not None and self._loop is not None and not self._loop.is_closed():
            try:
                fut = asyncio.run_coroutine_threadsafe(self._client.close(), self._loop)
                fut.result(timeout=2.5)
            except Exception:
                pass
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.5)

    def _run_thread(self) -> None:
        try:
            import discord
        except ImportError:
            if self.on_log:
                self.on_log("Discord: falta instalar discord.py en .venv")
            return

        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._loop = loop

        intents = discord.Intents.default()
        intents.message_content = True
        intents.dm_messages = True
        client = discord.Client(intents=intents)
        self._client = client

        autorizado = str(self.cfg.discord_user_id).strip()
        listener = self

        @client.event
        async def on_ready():
            if listener.on_log:
                listener.on_log(f"Discord conectado como {client.user} (solo responde a tu usuario).")

        @client.event
        async def on_message(message: discord.Message):
            if message.author == client.user:
                return
            # Seguridad estricta: ignorar a cualquier usuario que no sea el dueño
            if str(message.author.id) != autorizado:
                return

            # En servidores solo responder si mencionan al bot; en DM responder siempre
            es_dm = isinstance(message.channel, discord.DMChannel)
            if not es_dm and client.user not in message.mentions:
                return

            texto = (message.content or "").strip()
            if client.user and not es_dm:
                texto = texto.replace(f"<@{client.user.id}>", "").replace(f"<@!{client.user.id}>", "").strip()

            fue_voz = False
            # Detectar nota de voz o archivo de audio adjunto en Discord
            if not texto and message.attachments:
                adj_audio = next(
                    (
                        a for a in message.attachments
                        if (a.content_type and a.content_type.startswith("audio/"))
                        or a.filename.lower().endswith((".ogg", ".oga", ".mp3", ".wav", ".m4a", ".opus"))
                    ),
                    None,
                )
                if adj_audio is not None:
                    fue_voz = True
                    async with message.channel.typing():
                        with tempfile.TemporaryDirectory(prefix="taki_dc_") as td:
                            in_path = Path(td) / adj_audio.filename
                            await adj_audio.save(in_path)
                            audio = await asyncio.to_thread(_decodificar_audio_16k, in_path)
                            if audio is None or len(audio) < 1600:
                                await message.channel.send("No pude leer el audio de tu nota de voz.")
                                return
                            texto = (await asyncio.to_thread(listener.transcribir_audio, audio) or "").strip()
                    if not texto:
                        await message.channel.send("No alcancé a entender tu nota de voz.")
                        return

            if not texto:
                return

            low = texto.lower()
            if low in ("!ayuda", "!help", "/ayuda"):
                await message.channel.send(
                    "**Taki conectado a tu PC.**\n"
                    "Escríbeme o mándame una nota de voz normal, o usa:\n"
                    "`!ok` (confirmar recordatorio) · `!estado` · `!agenda` · `!notas` · `!clima` · `!bajo` · `!normal` · `!silencio`"
                )
                return
            if low in ("!silencio", "/silencio"):
                listener.on_silenciar()
                await message.channel.send("PC silenciada.")
                return
            if listener.on_confirmar_rapido and low in ("!ok", "/ok", "ok", "listo", "confirmado", "ya", "hecho", "si", "sí"):
                msg_ok = listener.on_confirmar_rapido()
                if msg_ok:
                    await message.channel.send(f"✓ {msg_ok}")
                    return
                if low in ("!ok", "/ok"):
                    await message.channel.send("No tienes recordatorios pendientes por confirmar.")
                    return

            mapa_cmd = {
                "!estado": "¿Cómo está mi CPU, RAM, batería y hora?",
                "!agenda": "¿Qué recordatorios tengo pendientes?",
                "!notas": "Muéstrame mis notas",
                "!clima": "¿Cómo está el clima hoy?",
                "!bajo": "Activa el modo bajo consumo solo por Discord y atajo",
                "!normal": "Activa el modo normal para volver a encender el micrófono",
            }
            consulta = mapa_cmd.get(low, texto)

            if listener.on_log:
                listener.on_log(f"Discord{' (voz)' if fue_voz else ''}: {consulta}")

            async with message.channel.typing():
                respuesta = await asyncio.to_thread(listener.on_mensaje, consulta)

            # Discord tiene límite de 2000 caracteres por mensaje
            cuerpo = f"🎙️ *{consulta}*\n\n{respuesta}" if fue_voz else respuesta
            if len(cuerpo) > 1950:
                cuerpo = cuerpo[:1950] + "..."

            if fue_voz:
                voice, rate, pitch = listener.get_voz_cfg()
                with tempfile.TemporaryDirectory(prefix="taki_dc_out_") as td:
                    out_audio = await asyncio.to_thread(_sintetizar_nota_voz, respuesta, voice, rate, pitch, Path(td))
                    if out_audio and out_audio.exists():
                        await message.channel.send(cuerpo, file=discord.File(str(out_audio), filename="taki.ogg" if out_audio.suffix == ".ogg" else "taki.mp3"))
                        return
            await message.channel.send(cuerpo)

        try:
            loop.run_until_complete(client.start(self.cfg.discord_bot_token))
        except Exception as exc:
            if self.on_log:
                self.on_log(f"Discord detenido ({type(exc).__name__}): revisa DISCORD_BOT_TOKEN en .env")
        finally:
            try:
                pending = [t for t in asyncio.all_tasks(loop) if not t.done()]
                for t in pending:
                    t.cancel()
                if pending:
                    loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
                loop.run_until_complete(loop.shutdown_asyncgens())
                loop.close()
            except Exception:
                pass
