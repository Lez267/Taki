"""Gestión segura de conexiones remotas (Discord y Telegram).

Los identificadores públicos (user_id / chat_id) se guardan en JSON local y los
tokens secretos se guardan únicamente en el almacén de credenciales del sistema
(keyring), nunca en archivos JSON ni respaldos.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
import threading
import urllib.error
import urllib.request

from .persistencia import escribir_json_atomico
from .voz_config import AlmacenCredenciales, ErrorConfiguracionVoz


def _almacen_token(cuenta: str, *, backend=None) -> AlmacenCredenciales:
    class _Almacen(AlmacenCredenciales):
        SERVICIO = "TakiDesktop.Conexiones"
        SERVICIO_ANTERIOR = "OmakaseDesktop.Conexiones"
        CUENTA = cuenta

    return _Almacen(backend=backend)


def validar_token_bot(valor: str) -> str:
    if not isinstance(valor, str):
        raise ValueError("El token debe ser texto.")
    limpio = valor.strip()
    if not limpio or len(limpio) > 256 or any(c.isspace() or ord(c) < 32 for c in limpio):
        raise ValueError("Token no válido. Pega el token completo sin espacios.")
    return limpio


def validar_id_usuario(valor: str, *, permitir_negativo: bool = False) -> str:
    if not isinstance(valor, str):
        raise ValueError("El ID debe ser texto.")
    limpio = valor.strip()
    if not limpio:
        return ""
    patron = r"-?\d{4,32}" if permitir_negativo else r"\d{5,32}"
    if not re.fullmatch(patron, limpio):
        raise ValueError("El ID debe contener solo dígitos.")
    return limpio


class ServicioConexiones:
    """Almacena y valida conexiones de Discord y Telegram con secretos en keyring."""

    CAMPOS = frozenset({
        "discord_user_id",
        "discord_bot_token",
        "borrar_discord_token",
        "telegram_chat_id",
        "telegram_bot_token",
        "borrar_telegram_token",
    })

    def __init__(self, ruta: Path, *, cfg=None, backend=None):
        self._ruta = Path(ruta)
        self._cfg = cfg
        self._lock = threading.RLock()
        self._almacenes: dict[str, AlmacenCredenciales] = {}
        self._almacen_disponible = False
        try:
            self._almacenes["discord"] = _almacen_token("discord_bot_token", backend=backend)
            self._almacenes["telegram"] = _almacen_token("telegram_bot_token", backend=backend)
            self._almacen_disponible = True
        except Exception:
            self._almacenes.clear()
            self._almacen_disponible = False

        self._ids = {"discord_user_id": "", "telegram_chat_id": ""}
        try:
            raw = json.loads(self._ruta.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                if isinstance(raw.get("discord_user_id"), str):
                    self._ids["discord_user_id"] = validar_id_usuario(raw["discord_user_id"])
                if isinstance(raw.get("telegram_chat_id"), str):
                    self._ids["telegram_chat_id"] = validar_id_usuario(raw["telegram_chat_id"], permitir_negativo=True)
        except (OSError, ValueError, TypeError):
            pass

        self._tokens = {"discord": "", "telegram": ""}
        for canal, alm in self._almacenes.items():
            try:
                tok = alm.obtener()
                if tok:
                    self._tokens[canal] = validar_token_bot(tok)
            except Exception:
                pass

        # Respaldo con valores ya configurados en .env
        if cfg is not None:
            if not self._ids["discord_user_id"] and getattr(cfg, "discord_user_id", ""):
                self._ids["discord_user_id"] = str(cfg.discord_user_id).strip()
            if not self._ids["telegram_chat_id"] and getattr(cfg, "telegram_chat_id", ""):
                self._ids["telegram_chat_id"] = str(cfg.telegram_chat_id).strip()
            self.aplicar_a_config(cfg)

    def _token_efectivo(self, canal: str) -> str:
        if self._tokens.get(canal):
            return self._tokens[canal]
        if self._cfg is not None:
            attr = "discord_bot_token" if canal == "discord" else "telegram_bot_token"
            return str(getattr(self._cfg, attr, "") or "").strip()
        return ""

    def aplicar_a_config(self, cfg) -> None:
        with self._lock:
            if self._tokens["discord"]:
                cfg.discord_bot_token = self._tokens["discord"]
            if self._ids["discord_user_id"]:
                cfg.discord_user_id = self._ids["discord_user_id"]
            if self._tokens["telegram"]:
                cfg.telegram_bot_token = self._tokens["telegram"]
            if self._ids["telegram_chat_id"]:
                cfg.telegram_chat_id = self._ids["telegram_chat_id"]

    @classmethod
    def validar(cls, datos: dict) -> None:
        if not isinstance(datos, dict) or set(datos) - cls.CAMPOS:
            raise ValueError("Datos de conexiones no válidos.")
        if "discord_user_id" in datos:
            validar_id_usuario(datos["discord_user_id"])
        if "telegram_chat_id" in datos:
            validar_id_usuario(datos["telegram_chat_id"], permitir_negativo=True)
        if "discord_bot_token" in datos and datos["discord_bot_token"]:
            validar_token_bot(datos["discord_bot_token"])
        if "telegram_bot_token" in datos and datos["telegram_bot_token"]:
            validar_token_bot(datos["telegram_bot_token"])
        for flag in ("borrar_discord_token", "borrar_telegram_token"):
            if flag in datos and type(datos[flag]) is not bool:
                raise ValueError("Opción de borrado no válida.")

    def estado(self) -> dict:
        with self._lock:
            d_tok = bool(self._token_efectivo("discord"))
            t_tok = bool(self._token_efectivo("telegram"))
            d_id = self._ids["discord_user_id"]
            t_id = self._ids["telegram_chat_id"]
            return {
                "discord_user_id": d_id,
                "discord_token_guardado": d_tok,
                "discord_activo": bool(d_tok and d_id),
                "telegram_chat_id": t_id,
                "telegram_token_guardado": t_tok,
                "telegram_activo": bool(t_tok and t_id),
                "almacen_disponible": self._almacen_disponible,
            }

    def actualizar(self, datos: dict) -> dict:
        self.validar(datos)
        with self._lock:
            nuevos_ids = dict(self._ids)
            if "discord_user_id" in datos:
                nuevos_ids["discord_user_id"] = validar_id_usuario(datos["discord_user_id"])
            if "telegram_chat_id" in datos:
                nuevos_ids["telegram_chat_id"] = validar_id_usuario(datos["telegram_chat_id"], permitir_negativo=True)

            # Operaciones de secreto en keyring antes de persistir IDs
            for canal, tok_key, del_key in (
                ("discord", "discord_bot_token", "borrar_discord_token"),
                ("telegram", "telegram_bot_token", "borrar_telegram_token"),
            ):
                if datos.get(del_key):
                    if canal in self._almacenes:
                        self._almacenes[canal].borrar()
                    self._tokens[canal] = ""
                    if self._cfg is not None:
                        setattr(self._cfg, f"{canal}_bot_token", "")
                elif datos.get(tok_key):
                    tok = validar_token_bot(datos[tok_key])
                    if canal not in self._almacenes:
                        raise ErrorConfiguracionVoz(
                            "El almacén seguro del sistema no está disponible. Configura el token en el archivo .env."
                        )
                    self._almacenes[canal].guardar(tok)
                    self._tokens[canal] = tok

            escribir_json_atomico(self._ruta, nuevos_ids)
            self._ids = nuevos_ids

            if self._cfg is not None:
                self._cfg.discord_user_id = self._ids["discord_user_id"]
                self._cfg.telegram_chat_id = self._ids["telegram_chat_id"]
                if self._tokens["discord"]:
                    self._cfg.discord_bot_token = self._tokens["discord"]
                if self._tokens["telegram"]:
                    self._cfg.telegram_bot_token = self._tokens["telegram"]

            return self.estado()

    def probar(self, canal: str, *, urlopen=urllib.request.urlopen) -> dict:
        if canal not in ("discord", "telegram"):
            raise ValueError("Elige discord o telegram.")
        with self._lock:
            token = self._token_efectivo(canal)
            dest_id = self._ids["discord_user_id"] if canal == "discord" else self._ids["telegram_chat_id"]
        if not token:
            return {"ok": False, "mensaje": f"Primero guarda el Bot Token de {canal.capitalize()}."}

        if canal == "discord":
            headers = {
                "Authorization": f"Bot {token}",
                "Content-Type": "application/json",
                "User-Agent": "TakiBot (https://localhost, 1.0)",
            }
            try:
                req = urllib.request.Request("https://discord.com/api/v10/users/@me", headers=headers)
                with urlopen(req, timeout=6) as resp:
                    bot = json.loads(resp.read(32 * 1024).decode("utf-8"))
                bot_name = str(bot.get("username") or "Bot")
                if not dest_id:
                    return {"ok": True, "mensaje": f"Token válido ({bot_name}). Falta tu ID de usuario para enviar DMs."}
                req_dm = urllib.request.Request(
                    "https://discord.com/api/v10/users/@me/channels",
                    data=json.dumps({"recipient_id": dest_id}).encode("utf-8"),
                    headers=headers,
                    method="POST",
                )
                with urlopen(req_dm, timeout=6) as resp:
                    dm_id = str(json.loads(resp.read(32 * 1024).decode("utf-8")).get("id", ""))
                if not dm_id:
                    return {"ok": False, "mensaje": "Token válido, pero no pude abrir un DM con ese ID."}
                req_msg = urllib.request.Request(
                    f"https://discord.com/api/v10/channels/{dm_id}/messages",
                    data=json.dumps({"content": "Taki conectado por Discord ✓"}).encode("utf-8"),
                    headers=headers,
                    method="POST",
                )
                with urlopen(req_msg, timeout=6):
                    pass
                return {"ok": True, "mensaje": f"Conectado como {bot_name} · mensaje de prueba enviado por DM."}
            except urllib.error.HTTPError as exc:
                if exc.code == 401:
                    return {"ok": False, "mensaje": "Token de Discord rechazado (401). Revísalo."}
                if exc.code == 403:
                    return {"ok": False, "mensaje": "Token válido, pero Discord bloqueó el DM (403). Asegúrate de compartir un servidor con tu bot."}
                return {"ok": False, "mensaje": f"Discord devolvió error HTTP {exc.code}."}
            except Exception as exc:
                return {"ok": False, "mensaje": f"No pude conectar con Discord: {exc}"}

        # Telegram
        try:
            req = urllib.request.Request(f"https://api.telegram.org/bot{token}/getMe")
            with urlopen(req, timeout=6) as resp:
                info = json.loads(resp.read(32 * 1024).decode("utf-8"))
            if not info.get("ok"):
                return {"ok": False, "mensaje": "Token de Telegram no válido."}
            uname = info.get("result", {}).get("username") or "Bot"
            if not dest_id:
                return {"ok": True, "mensaje": f"Bot @{uname} verificado. Falta tu Chat ID para enviar mensajes."}
            req_msg = urllib.request.Request(
                f"https://api.telegram.org/bot{token}/sendMessage",
                data=json.dumps({"chat_id": dest_id, "text": "Taki conectado por Telegram ✓"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urlopen(req_msg, timeout=6) as resp:
                sent = json.loads(resp.read(32 * 1024).decode("utf-8"))
            if not sent.get("ok"):
                return {"ok": False, "mensaje": "Bot válido, pero Telegram no permitió enviar al Chat ID. Mándale /start primero."}
            return {"ok": True, "mensaje": f"Conectado como @{uname} · mensaje de prueba enviado."}
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 404):
                return {"ok": False, "mensaje": "Token de Telegram no válido."}
            if exc.code in (400, 403):
                return {"ok": False, "mensaje": "Bot válido, pero debes enviar /start al bot y revisar tu Chat ID."}
            return {"ok": False, "mensaje": f"Telegram devolvió error HTTP {exc.code}."}
        except Exception as exc:
            return {"ok": False, "mensaje": f"No pude conectar con Telegram: {exc}"}
