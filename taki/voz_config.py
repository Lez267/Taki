"""Public voice preference service. JSON holds preferences; OS keyring holds secrets."""
from __future__ import annotations

import json
from pathlib import Path
import re
import tempfile
import threading

from .elevenlabs import ClienteElevenLabs, validar_api_key, validar_voice_id


class ErrorConfiguracionVoz(RuntimeError):
    """Safe settings error suitable for local HTTP responses."""


class AlmacenCredenciales:
    SERVICIO = "TakiDesktop.ElevenLabs"
    SERVICIO_ANTERIOR = "OmakaseDesktop.ElevenLabs"
    CUENTA = "api-key"
    _SEGUROS = ("keyring.backends.Windows", "keyring.backends.macOS", "keyring.backends.SecretService", "keyring.backends.kwallet", "keyring.backends.libsecret")

    def __init__(self, *, backend=None):
        try:
            if backend is None:
                import keyring
                backend = keyring.get_keyring()
            if not type(backend).__module__.startswith(self._SEGUROS):
                raise ValueError
            self._backend = backend
        except Exception:
            raise ErrorConfiguracionVoz("El almacén seguro del sistema no está disponible. No se guardará la clave en archivos.") from None

    def obtener(self):
        try:
            val = self._backend.get_password(self.SERVICIO, self.CUENTA)
            if val is None and self.SERVICIO_ANTERIOR:
                val = self._backend.get_password(self.SERVICIO_ANTERIOR, self.CUENTA)
            return val
        except Exception:
            raise ErrorConfiguracionVoz("No se pudo leer la clave del almacén seguro del sistema.") from None

    def guardar(self, key):
        validar_api_key(key)
        try:
            self._backend.set_password(self.SERVICIO, self.CUENTA, key)
        except Exception:
            raise ErrorConfiguracionVoz("No se pudo guardar la clave en el almacén seguro del sistema.") from None

    def borrar(self):
        try:
            if self._backend.get_password(self.SERVICIO, self.CUENTA) is not None:
                self._backend.delete_password(self.SERVICIO, self.CUENTA)
            if self.SERVICIO_ANTERIOR and self._backend.get_password(self.SERVICIO_ANTERIOR, self.CUENTA) is not None:
                self._backend.delete_password(self.SERVICIO_ANTERIOR, self.CUENTA)
        except Exception:
            raise ErrorConfiguracionVoz("No se pudo borrar la clave del almacén seguro del sistema.") from None


class ServicioVoz:
    CAMPOS = frozenset({"engine", "voice", "rate", "pitch", "elevenlabs_voice_id"})
    TEXTO_PRUEBA = "Hola, soy Taki. Así sonará mi voz cuando conversemos."

    def __init__(self, voz, ruta: Path, *, almacen=None, cliente=None):
        self._voz = voz
        self._ruta = Path(ruta)
        self._lock = threading.RLock()
        self._cliente = cliente if cliente is not None else ClienteElevenLabs()
        self._almacen = almacen
        self._key = ""
        try:
            if self._almacen is None:
                self._almacen = AlmacenCredenciales()
            key = self._almacen.obtener()
            self._key = validar_api_key(key) if key else ""
        except Exception:
            self._almacen = None
        self._opciones = {field: getattr(voz, field, "") for field in self.CAMPOS}
        try:
            loaded = json.loads(self._ruta.read_text(encoding="utf-8"))
            # An on-disk secret or unknown field is never imported.
            if isinstance(loaded, dict):
                candidate = {**self._opciones, **{k: v for k, v in loaded.items() if k in self.CAMPOS}}
                if candidate.get("engine") not in ("edge", "elevenlabs"):
                    candidate["engine"] = "edge"
                self._validar(candidate)
                self._opciones = candidate
        except (OSError, ValueError, TypeError):
            pass
        self._aplicar()

    @staticmethod
    def _validar(options):
        if options["engine"] not in ("edge", "elevenlabs"):
            raise ValueError("Selecciona Edge o ElevenLabs.")
        value = options["voice"]
        if not isinstance(value, str) or len(value) > 128 or any(ord(c) < 32 for c in value):
            raise ValueError("La configuración de voz no es válida.")
        if not isinstance(options["rate"], str) or not re.fullmatch(r"[+-](?:\d{1,2}|100)%", options["rate"]) or not -50 <= int(options["rate"][:-1]) <= 100:
            raise ValueError("La velocidad debe estar entre -50% y +100%.")
        if not isinstance(options["pitch"], str) or not re.fullmatch(r"[+-]\d{1,2}Hz", options["pitch"]) or not -50 <= int(options["pitch"][:-2]) <= 50:
            raise ValueError("El tono debe estar entre -50Hz y +50Hz.")
        validar_voice_id(options["elevenlabs_voice_id"], permitir_vacio=options["engine"] != "elevenlabs")
        if options["engine"] == "edge" and not re.fullmatch(r"[A-Za-z0-9-]{1,128}", options["voice"]):
            raise ValueError("El identificador de voz Edge no es válido.")

    def _aplicar(self):
        self._voz.aplicar_configuracion(self._opciones, api_key=self._key, cliente_elevenlabs=self._cliente)

    def configuracion(self) -> dict:
        with self._lock:
            return {**self._opciones, "api_key_guardada": bool(self._key), "almacen_disponible": self._almacen is not None}

    def _persistir(self, options):
        temporary = None
        try:
            self._ruta.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=self._ruta.parent, prefix=".voz-", delete=False) as file:
                temporary = Path(file.name)
                json.dump(options, file, ensure_ascii=False, indent=2)
                file.write("\n")
            temporary.replace(self._ruta)
        except OSError:
            raise ErrorConfiguracionVoz("No se pudieron guardar las preferencias de voz.") from None
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

    def actualizar(self, cambios: dict) -> dict:
        if not isinstance(cambios, dict) or set(cambios) - self.CAMPOS - {"api_key", "borrar_api_key"}:
            raise ValueError("La configuración contiene campos no admitidos.")
        with self._lock:
            options = {**self._opciones, **{k: v for k, v in cambios.items() if k in self.CAMPOS}}
            self._validar(options)
            delete = cambios.get("borrar_api_key", False)
            if type(delete) is not bool:
                raise ValueError("La opción para borrar la clave no es válida.")
            new_key = cambios.get("api_key")
            if "api_key" in cambios:
                validar_api_key(new_key)
            if delete and new_key:
                raise ValueError("Elige guardar o borrar la clave en una sola operación.")
            key_changed = delete or new_key is not None
            if key_changed and self._almacen is None:
                raise ErrorConfiguracionVoz("El almacén seguro del sistema no está disponible. No se guardará la clave en archivos.")
            previous_key = self._key
            try:
                if delete:
                    self._almacen.borrar()
                elif new_key is not None:
                    self._almacen.guardar(new_key)
                self._persistir(options)
            except Exception as exc:
                if key_changed:
                    try:
                        if previous_key:
                            self._almacen.guardar(previous_key)
                        else:
                            self._almacen.borrar()
                    except Exception:
                        pass
                if isinstance(exc, ErrorConfiguracionVoz):
                    raise
                raise ErrorConfiguracionVoz("No se pudo actualizar la clave en el almacén seguro del sistema.") from None
            self._key = "" if delete else (new_key if new_key is not None else self._key)
            self._opciones = options
            self._aplicar()
            return self.configuracion()

    def listar_voces(self, opciones=None) -> dict:
        options = {} if opciones is None else opciones
        if not isinstance(options, dict) or set(options) - {"cursor", "page_size"}:
            raise ValueError("La solicitud de voces no es válida.")
        with self._lock:
            key = self._key
        if not key:
            raise ErrorConfiguracionVoz("Guarda una clave API de ElevenLabs antes de consultar las voces.")
        return self._cliente.listar_voces(key, cursor=options.get("cursor"), page_size=options.get("page_size", 100))

    def probar(self, opciones=None) -> dict:
        options = {} if opciones is None else opciones
        if not isinstance(options, dict) or set(options) - {"texto"}:
            raise ValueError("La solicitud de prueba no es válida.")
        text = options.get("texto", self.TEXTO_PRUEBA)
        if not isinstance(text, str) or not text.strip() or len(text) > 500:
            raise ValueError("La prueba debe contener entre 1 y 500 caracteres.")
        if self._voz.hablar(text) is False:
            raise ErrorConfiguracionVoz("No se pudo reproducir la prueba. Revisa la configuración, conexión y créditos del proveedor.")
        return {"ok": True}
