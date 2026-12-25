"""Small bounded ElevenLabs HTTPS client. Credentials never enter URLs or errors."""
from __future__ import annotations

import json
import re
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener


class ErrorElevenLabs(RuntimeError):
    """Safe, user-facing provider error; contains no upstream response body."""


def validar_voice_id(value: str, permitir_vacio: bool = False) -> str:
    if value == "" and permitir_vacio:
        return value
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", value):
        raise ValueError("El identificador de voz no es válido.")
    return value


def validar_api_key(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[\x21-\x7e]{1,512}", value):
        raise ValueError("La clave API no es válida.")
    return value


class _SinRedirecciones(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class ClienteElevenLabs:
    BASE = "https://api.elevenlabs.io"

    def __init__(self, *, opener=None, timeout: float = 20):
        if not isinstance(timeout, (int, float)) or not 0 < timeout <= 30:
            raise ValueError("El tiempo de espera no es válido.")
        self._opener = opener if opener is not None else build_opener(_SinRedirecciones())
        self._timeout = timeout

    def _solicitar(self, path: str, key: str, *, body=None, audio=False):
        validar_api_key(key)
        data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
        request = Request(self.BASE + path, data=data, headers={
            "xi-api-key": key,
            "Content-Type": "application/json",
            "Accept": "audio/mpeg" if audio else "application/json",
        }, method="POST" if data is not None else "GET")
        maximum = 16 * 1024 * 1024 if audio else 2 * 1024 * 1024
        try:
            with self._opener.open(request, timeout=self._timeout) as response:
                if response.status != 200:
                    raise ErrorElevenLabs("ElevenLabs no pudo completar la solicitud.")
                content_type = response.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
                if audio and content_type not in ("audio/mpeg", "audio/mp3", "application/octet-stream"):
                    raise ErrorElevenLabs("ElevenLabs no devolvió audio MP3 válido.")
                raw = response.read(maximum + 1)
                if not raw or len(raw) > maximum:
                    raise ErrorElevenLabs("La respuesta de ElevenLabs está vacía o supera el límite permitido.")
                return raw if audio else json.loads(raw)
        except HTTPError as exc:
            code = exc.code
            exc.close()
            messages = {
                401: "ElevenLabs rechazó la clave API. Revisa la clave guardada.",
                403: "La clave no tiene permiso para esta operación o voz.",
                402: "ElevenLabs requiere créditos para esta operación.",
                429: "ElevenLabs alcanzó un límite de uso. Revisa tus créditos e inténtalo más tarde.",
            }
            raise ErrorElevenLabs(messages.get(code, "ElevenLabs no pudo completar la solicitud.")) from None
        except ErrorElevenLabs:
            raise
        except Exception:
            raise ErrorElevenLabs("No se pudo conectar con ElevenLabs o su respuesta no es válida.") from None

    def sintetizar(self, texto: str, voice_id: str, api_key: str) -> bytes:
        validar_voice_id(voice_id)
        if not isinstance(texto, str) or not texto.strip() or len(texto) > 10000:
            raise ValueError("La prueba de voz debe contener entre 1 y 10000 caracteres.")
        return self._solicitar(
            "/v1/text-to-speech/" + voice_id + "?output_format=mp3_44100_128",
            api_key, body={"text": texto, "model_id": "eleven_multilingual_v2"}, audio=True,
        )

    def listar_voces(self, api_key: str, *, cursor=None, page_size: int = 100) -> dict:
        if type(page_size) is not int or not 1 <= page_size <= 100:
            raise ValueError("El tamaño de página debe estar entre 1 y 100.")
        if cursor is not None and (not isinstance(cursor, str) or len(cursor) > 2048):
            raise ValueError("El cursor de voces no es válido.")
        query = {"page_size": page_size}
        if cursor:
            query["next_page_token"] = cursor
        payload = self._solicitar("/v2/voices?" + urlencode(query), api_key)
        try:
            voices = payload["voices"]
            if not isinstance(voices, list) or len(voices) > 100:
                raise ValueError
            safe = []
            for voice in voices:
                identifier = validar_voice_id(voice["voice_id"])
                name = voice["name"]
                if not isinstance(name, str) or len(name) > 256:
                    raise ValueError
                safe.append({"voice_id": identifier, "nombre": name})
            token = payload.get("next_page_token")
            if token is not None and (not isinstance(token, str) or len(token) > 2048):
                raise ValueError
            return {"voces": safe, "hay_mas": bool(payload.get("has_more", False)), "siguiente": token}
        except Exception:
            raise ErrorElevenLabs("La lista de voces de ElevenLabs no es válida.") from None
