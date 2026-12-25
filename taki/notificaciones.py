"""Notificaciones gratuitas al celular: WhatsApp (CallMeBot), Telegram Bot y ntfy.sh."""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request

from .config import Config


class NotificadorCelular:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self._discord_dm_channel_id: str | None = None

    def canales_activos(self) -> list[str]:
        canales: list[str] = []
        if self.cfg.discord_bot_token and self.cfg.discord_user_id:
            canales.append("Discord")
        if self.cfg.whatsapp_phone and self.cfg.whatsapp_apikey:
            canales.append("WhatsApp")
        if self.cfg.telegram_bot_token and self.cfg.telegram_chat_id:
            canales.append("Telegram")
        if self.cfg.ntfy_topic:
            canales.append("ntfy")
        return canales

    def esta_configurado(self) -> bool:
        return bool(self.canales_activos())

    def enviar(self, mensaje: str, titulo: str = "Taki") -> tuple[bool, str]:
        """Envía el mensaje a todos los canales configurados en .env.

        Devuelve (alguno_enviado, resumen_texto).
        """
        texto = mensaje.strip()
        if not texto:
            return False, "El mensaje está vacío."

        if not self.esta_configurado():
            return (
                False,
                "Aún no has configurado ningún canal de avisos al celular en el archivo .env "
                "(puedes activar Discord Bot, Telegram Bot, ntfy o WhatsApp).",
            )

        enviados: list[str] = []
        errores: list[str] = []

        # 0) Discord DM privado gratis (oficial, sin número de teléfono)
        if self.cfg.discord_bot_token and self.cfg.discord_user_id:
            ok, err = self._enviar_discord_dm(f"**{titulo}**\n{texto}")
            if ok:
                enviados.append("Discord")
            else:
                errores.append(f"Discord ({err})")

        # 1) WhatsApp gratis vía CallMeBot
        if self.cfg.whatsapp_phone and self.cfg.whatsapp_apikey:
            ok, err = self._enviar_whatsapp(f"*{titulo}*: {texto}")
            if ok:
                enviados.append("WhatsApp")
            else:
                errores.append(f"WhatsApp ({err})")

        # 2) Telegram Bot oficial gratis
        if self.cfg.telegram_bot_token and self.cfg.telegram_chat_id:
            ok, err = self._enviar_telegram(f"{titulo}: {texto}")
            if ok:
                enviados.append("Telegram")
            else:
                errores.append(f"Telegram ({err})")

        # 3) ntfy.sh gratis (sin registro)
        if self.cfg.ntfy_topic:
            ok, err = self._enviar_ntfy(texto, titulo=titulo)
            if ok:
                enviados.append("ntfy")
            else:
                errores.append(f"ntfy ({err})")

        if enviados and not errores:
            return True, f"Aviso enviado a tu celular por {', '.join(enviados)}."
        if enviados and errores:
            return True, f"Enviado por {', '.join(enviados)}, pero falló: {', '.join(errores)}."
        return False, f"No pude enviar el aviso al celular: {', '.join(errores)}."

    def _enviar_discord_dm(self, texto: str) -> tuple[bool, str]:
        headers = {
            "Authorization": f"Bot {self.cfg.discord_bot_token}",
            "Content-Type": "application/json",
            "User-Agent": "TakiBot (https://localhost, 1.0)",
        }
        try:
            if not self._discord_dm_channel_id:
                req_dm = urllib.request.Request(
                    "https://discord.com/api/v10/users/@me/channels",
                    data=json.dumps({"recipient_id": str(self.cfg.discord_user_id)}).encode("utf-8"),
                    headers=headers,
                    method="POST",
                )
                with urllib.request.urlopen(req_dm, timeout=10) as resp:
                    dm_data = json.loads(resp.read().decode("utf-8"))
                    self._discord_dm_channel_id = str(dm_data.get("id", ""))
            if not self._discord_dm_channel_id:
                return False, "No DM channel"

            req_msg = urllib.request.Request(
                f"https://discord.com/api/v10/channels/{self._discord_dm_channel_id}/messages",
                data=json.dumps({"content": texto[:1950]}).encode("utf-8"),
                headers=headers,
                method="POST",
            )
            with urllib.request.urlopen(req_msg, timeout=10) as resp:
                if 200 <= resp.status < 300:
                    return True, ""
                return False, f"HTTP {resp.status}"
        except Exception as exc:
            self._discord_dm_channel_id = None
            return False, type(exc).__name__

    def _enviar_whatsapp(self, texto: str) -> tuple[bool, str]:
        phone = "".join(c for c in self.cfg.whatsapp_phone if c.isdigit() or c == "+")
        params = urllib.parse.urlencode(
            {
                "phone": phone,
                "text": texto,
                "apikey": self.cfg.whatsapp_apikey,
            }
        )
        url = f"https://api.callmebot.com/whatsapp.php?{params}"
        req = urllib.request.Request(url, headers={"User-Agent": "Taki/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                if 200 <= resp.status < 300:
                    return True, ""
                return False, f"HTTP {resp.status}"
        except Exception as exc:
            return False, type(exc).__name__

    def _enviar_telegram(self, texto: str) -> tuple[bool, str]:
        url = f"https://api.telegram.org/bot{self.cfg.telegram_bot_token}/sendMessage"
        payload = json.dumps(
            {
                "chat_id": self.cfg.telegram_chat_id,
                "text": texto,
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                if 200 <= resp.status < 300:
                    return True, ""
                return False, f"HTTP {resp.status}"
        except Exception as exc:
            return False, type(exc).__name__

    def _enviar_ntfy(self, texto: str, titulo: str = "Taki") -> tuple[bool, str]:
        servidor = (self.cfg.ntfy_server or "https://ntfy.sh").rstrip("/")
        topic = urllib.parse.quote(self.cfg.ntfy_topic.strip("/"))
        url = f"{servidor}/{topic}"
        req = urllib.request.Request(
            url,
            data=texto.encode("utf-8"),
            headers={
                "Title": titulo.encode("ascii", "ignore").decode("ascii") or "Taki",
                "Priority": "default",
                "User-Agent": "Taki/1.0",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                if 200 <= resp.status < 300:
                    return True, ""
                return False, f"HTTP {resp.status}"
        except Exception as exc:
            return False, type(exc).__name__
