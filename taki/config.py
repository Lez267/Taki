"""Configuración central de Taki."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

from .rutas import BASE_DIR, DATOS_DIR, ENV_PATH
DATOS_DIR.mkdir(parents=True, exist_ok=True)

load_dotenv(ENV_PATH)


@dataclass
class Config:
    # Proveedor de IA: "gemini" (gratis en Google AI Studio) o "ollama" (100% local)
    ai_provider: str = os.getenv("AI_PROVIDER", "gemini").strip().lower()
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "").strip()
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()

    # Ollama (solo si AI_PROVIDER=ollama)
    ollama_url: str = os.getenv("OLLAMA_URL", "http://localhost:11434").strip().rstrip("/")
    ollama_model: str = os.getenv("OLLAMA_MODEL", "qwen2.5:7b").strip()

    # Voz: "edge" (Microsoft Neural gratis) o "elevenlabs" (opcional con API key)
    tts_engine: str = os.getenv("TTS_ENGINE", "edge").strip().lower()
    tts_voice: str = os.getenv("TTS_VOICE", "es-MX-JorgeNeural").strip()
    tts_rate: str = os.getenv("TTS_RATE", "+5%").strip()
    tts_pitch: str = os.getenv("TTS_PITCH", "-3Hz").strip()

    nombre_asistente: str = 'Taki'
    trato_usuario: str = 'neutro'
    tono: str = 'natural'
    respuestas_acciones: str = 'completo'
    gustos_musicales: str = ''
    intereses: str = ''
    saludo_inicio: str = 'Taki en línea. Cuando me necesites, solo llámame.'
    saludar_inicio: bool = True

    # Oído (Whisper local)
    wake_word: str = os.getenv("WAKE_WORD", "taki").strip().lower()
    whisper_model: str = os.getenv("WHISPER_MODEL", "base").strip()
    language: str = (os.getenv("TAKI_LANG") or os.getenv("OMAKASE_LANG") or os.getenv("JARVIS_LANG", "es")).strip()
    follow_up_seconds: float = float(os.getenv("FOLLOW_UP_SECONDS", "8.0"))
    silence_threshold: float = float(os.getenv("SILENCE_THRESHOLD", "0.015"))
    silence_duration: float = float(os.getenv("SILENCE_DURATION", "0.95"))

    # Personalidad
    user_name: str = os.getenv("USER_NAME", "").strip()

    # Domótica opcional: Home Assistant
    ha_url: str = os.getenv("HA_URL", "").strip().rstrip("/")
    ha_token: str = os.getenv("HA_TOKEN", "").strip()

    # Avisos al celular (opcionales y gratuitos)
    discord_bot_token: str = os.getenv("DISCORD_BOT_TOKEN", "").strip()
    discord_user_id: str = os.getenv("DISCORD_USER_ID", "").strip()
    whatsapp_phone: str = os.getenv("WHATSAPP_PHONE", "").strip()
    whatsapp_apikey: str = os.getenv("WHATSAPP_APIKEY", "").strip()
    telegram_bot_token: str = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    telegram_chat_id: str = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    ntfy_topic: str = os.getenv("NTFY_TOPIC", "").strip()
    ntfy_server: str = os.getenv("NTFY_SERVER", "https://ntfy.sh").strip().rstrip("/")

    # Google Calendar (opcional: OAuth en datos/google_credentials.json o URL .ics solo lectura)
    google_calendar_ics_url: str = os.getenv("GOOGLE_CALENDAR_ICS_URL", "").strip()

    # Rutas internas
    memoria_path: Path = DATOS_DIR / "memoria.json"
    notas_path: Path = DATOS_DIR / "notas.json"
    recordatorios_path: Path = DATOS_DIR / "recordatorios.json"
    ajustes_path: Path = DATOS_DIR / "ajustes.json"
    historial_path: Path = DATOS_DIR / "historial.json"
    google_credentials_path: Path = DATOS_DIR / "google_credentials.json"
    google_token_path: Path = DATOS_DIR / "google_token.json"


def cargar_config() -> Config:
    load_dotenv(ENV_PATH, override=True)
    from .primer_inicio import leer_proveedor, cargar_clave_gemini
    from .personalizacion import PerfilPersonal
    perfil_path=DATOS_DIR/"personalizacion.json"
    perfil=PerfilPersonal(perfil_path).serializar() if perfil_path.exists() else {}
    personalizado=leer_proveedor()
    return Config(
        ai_provider=personalizado.get("ai_provider", os.getenv("AI_PROVIDER", "gemini").strip().lower()),
        gemini_api_key=cargar_clave_gemini() or os.getenv("GEMINI_API_KEY", "").strip(),
        gemini_model=personalizado.get("gemini_model", os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()),
        ollama_url=personalizado.get("ollama_url", os.getenv("OLLAMA_URL", "http://localhost:11434").strip().rstrip("/")),
        ollama_model=personalizado.get("ollama_model", os.getenv("OLLAMA_MODEL", "qwen2.5:7b").strip()),
        tts_engine=os.getenv("TTS_ENGINE", "edge").strip().lower(),
        tts_voice=os.getenv("TTS_VOICE", "es-MX-JorgeNeural").strip(),
        tts_rate=os.getenv("TTS_RATE", "+5%").strip(),
        tts_pitch=os.getenv("TTS_PITCH", "-3Hz").strip(),
        wake_word=perfil.get("nombre_asistente", os.getenv("WAKE_WORD", "taki")).strip().lower(),
        whisper_model=os.getenv("WHISPER_MODEL", "base").strip(),
        language=(os.getenv("TAKI_LANG") or os.getenv("OMAKASE_LANG") or os.getenv("JARVIS_LANG", "es")).strip(),
        follow_up_seconds=float(os.getenv("FOLLOW_UP_SECONDS", "8.0")),
        silence_threshold=float(os.getenv("SILENCE_THRESHOLD", "0.015")),
        silence_duration=float(os.getenv("SILENCE_DURATION", "0.95")),
        user_name=perfil.get('nombre_usuario',os.getenv("USER_NAME", "").strip()),
        nombre_asistente=perfil.get('nombre_asistente','Taki'),
        trato_usuario=perfil.get('trato_usuario','neutro'),
        tono=perfil.get('tono','natural'),
        respuestas_acciones=perfil.get('respuestas_acciones','completo'),
        gustos_musicales=perfil.get('gustos_musicales',''),
        intereses=perfil.get('intereses',''),
        saludo_inicio=perfil.get('saludo_inicio','Taki en línea. Cuando me necesites, solo llámame.'),
        saludar_inicio=perfil.get('saludar_inicio',True),
        ha_url=os.getenv("HA_URL", "").strip().rstrip("/"),
        ha_token=os.getenv("HA_TOKEN", "").strip(),
        discord_bot_token=os.getenv("DISCORD_BOT_TOKEN", "").strip(),
        discord_user_id=os.getenv("DISCORD_USER_ID", "").strip(),
        whatsapp_phone=os.getenv("WHATSAPP_PHONE", "").strip(),
        whatsapp_apikey=os.getenv("WHATSAPP_APIKEY", "").strip(),
        telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN", "").strip(),
        telegram_chat_id=os.getenv("TELEGRAM_CHAT_ID", "").strip(),
        ntfy_topic=os.getenv("NTFY_TOPIC", "").strip(),
        ntfy_server=os.getenv("NTFY_SERVER", "https://ntfy.sh").strip().rstrip("/"),
        google_calendar_ics_url=os.getenv("GOOGLE_CALENDAR_ICS_URL", "").strip(),
    )
