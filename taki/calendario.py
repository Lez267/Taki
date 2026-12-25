"""Integración con Google Calendar (OAuth para leer/crear citas + respaldo rápido .ics solo lectura)."""
from __future__ import annotations

import re
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from .config import Config

SCOPES = ["https://www.googleapis.com/auth/calendar"]


def _tz_local():
    return datetime.now().astimezone().tzinfo


class GoogleCalendarClient:
    def __init__(self, cfg: Config):
        self.cfg = cfg

    def tiene_oauth_listo(self) -> bool:
        return self.cfg.google_token_path.exists()

    def tiene_credenciales(self) -> bool:
        return self.cfg.google_credentials_path.exists()

    def esta_configurado(self) -> bool:
        return self.tiene_oauth_listo() or bool(self.cfg.google_calendar_ics_url)

    def _cargar_servicio(self):
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build

        token_path = self.cfg.google_token_path
        if not token_path.exists():
            return None

        creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
            token_path.write_text(creds.to_json(), encoding="utf-8")
        if not creds or not creds.valid:
            return None
        return build("calendar", "v3", credentials=creds, cache_discovery=False)

    def autenticar_interactivo(self) -> str:
        """Ejecuta el flujo OAuth en el navegador una sola vez y guarda datos/google_token.json."""
        from google_auth_oauthlib.flow import InstalledAppFlow

        cred_path = self.cfg.google_credentials_path
        if not cred_path.exists():
            return (
                f"Falta el archivo {cred_path}.\n"
                "Descarga tus credenciales OAuth ('App de escritorio') desde Google Cloud Console "
                "y guárdalo con ese nombre."
            )
        flow = InstalledAppFlow.from_client_secrets_file(str(cred_path), SCOPES)
        creds = flow.run_local_server(port=0)
        self.cfg.google_token_path.parent.mkdir(parents=True, exist_ok=True)
        self.cfg.google_token_path.write_text(creds.to_json(), encoding="utf-8")
        return "Google Calendar conectado correctamente. Ya puedes leer y crear citas desde Taki."

    def listar_eventos(self, dias: int = 3) -> str:
        dias = max(1, min(30, int(dias or 3)))
        ahora = datetime.now().astimezone()
        fin = ahora + timedelta(days=dias)

        if self.tiene_oauth_listo():
            try:
                service = self._cargar_servicio()
                if service is None:
                    return "Tu sesión de Google Calendar expiró. Ejecuta ./conectar_google_calendar.sh para reconectarla."
                res = (
                    service.events()
                    .list(
                        calendarId="primary",
                        timeMin=ahora.isoformat(),
                        timeMax=fin.isoformat(),
                        maxResults=15,
                        singleEvents=True,
                        orderBy="startTime",
                    )
                    .execute()
                )
                items = res.get("items", [])
                if not items:
                    return f"No tienes eventos en Google Calendar en los próximos {dias} día(s)."
                lineas = []
                for ev in items:
                    titulo = ev.get("summary", "(Sin título)")
                    start = ev.get("start", {})
                    raw = start.get("dateTime") or start.get("date") or ""
                    cuando = self._formatear_fecha_iso(raw, ahora)
                    lineas.append(f"- {cuando}: {titulo}")
                return "\n".join(lineas)
            except Exception as exc:
                return f"No pude leer Google Calendar ({type(exc).__name__})."

        if self.cfg.google_calendar_ics_url:
            return self._listar_desde_ics(ahora, fin, dias)

        return (
            "Google Calendar todavía no está conectado. "
            "Puedes conectar tu cuenta ejecutando ./conectar_google_calendar.sh "
            "o pegar tu URL privada .ics en GOOGLE_CALENDAR_ICS_URL dentro de .env."
        )

    def crear_evento(
        self,
        titulo: str,
        fecha: str,
        hora_inicio: str,
        duracion_minutos: int = 60,
        descripcion: str = "",
    ) -> str:
        if not self.tiene_oauth_listo():
            return (
                "Para crear citas en Google Calendar necesitas conectar tu cuenta con OAuth una sola vez "
                "(coloca datos/google_credentials.json y ejecuta ./conectar_google_calendar.sh)."
            )

        tit = titulo.strip()
        if not tit:
            return "Necesito un título para la cita."
        try:
            dt_base = datetime.strptime(f"{fecha.strip()} {hora_inicio.strip()}", "%Y-%m-%d %H:%M")
        except ValueError:
            return "Formato inválido. Usa fecha YYYY-MM-DD y hora 24h HH:MM (por ejemplo 2026-12-23 y 16:30)."

        tz = _tz_local()
        inicio = dt_base.replace(tzinfo=tz)
        dur = max(5, min(720, int(duracion_minutos or 60)))
        fin = inicio + timedelta(minutes=dur)

        try:
            service = self._cargar_servicio()
            if service is None:
                return "Tu sesión de Google Calendar expiró. Ejecuta ./conectar_google_calendar.sh."
            body = {
                "summary": tit,
                "description": descripcion.strip(),
                "start": {"dateTime": inicio.isoformat()},
                "end": {"dateTime": fin.isoformat()},
            }
            service.events().insert(calendarId="primary", body=body).execute()
            return f"Cita creada en Google Calendar: '{tit}' el {inicio:%d/%m/%Y} de {inicio:%H:%M} a {fin:%H:%M}."
        except Exception as exc:
            return f"No pude crear la cita en Google Calendar ({type(exc).__name__})."

    @staticmethod
    def _formatear_fecha_iso(raw: str, ahora: datetime) -> str:
        if not raw:
            return "Sin fecha"
        try:
            if "T" in raw:
                dt = datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone(ahora.tzinfo)
                dia = "hoy" if dt.date() == ahora.date() else (
                    "mañana" if dt.date() == (ahora + timedelta(days=1)).date() else dt.strftime("%d/%m")
                )
                return f"{dia} {dt:%H:%M}"
            dt = datetime.strptime(raw[:10], "%Y-%m-%d")
            dia = "hoy" if dt.date() == ahora.date() else (
                "mañana" if dt.date() == (ahora + timedelta(days=1)).date() else dt.strftime("%d/%m")
            )
            return f"{dia} (todo el día)"
        except Exception:
            return raw

    def _listar_desde_ics(self, ahora: datetime, fin: datetime, dias: int) -> str:
        try:
            req = urllib.request.Request(self.cfg.google_calendar_ics_url, headers={"User-Agent": "Taki/1.0"})
            with urllib.request.urlopen(req, timeout=10) as resp:
                raw_ics = resp.read().decode("utf-8", errors="replace")
        except Exception as exc:
            return f"No pude descargar el calendario .ics ({type(exc).__name__})."

        # Desdoblar líneas continuadas RFC 5545
        raw_ics = re.sub(r"\r?\n[ \t]", "", raw_ics)
        bloques = re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", raw_ics, flags=re.S)
        eventos: list[tuple[datetime, str, bool]] = []
        tz = ahora.tzinfo

        for b in bloques:
            m_sum = re.search(r"^SUMMARY(?:;[^:]*)?:(.*)$", b, flags=re.M)
            m_dt = re.search(r"^DTSTART(?:;[^:]*)?:(\S+)$", b, flags=re.M)
            if not m_sum or not m_dt:
                continue
            titulo = m_sum.group(1).strip().replace("\\,", ",").replace("\\n", " ")
            val = m_dt.group(1).strip()
            dt: Optional[datetime] = None
            todo_dia = False
            try:
                if len(val) == 8 and val.isdigit():
                    dt = datetime.strptime(val, "%Y%m%d").replace(tzinfo=tz)
                    todo_dia = True
                elif val.endswith("Z") and len(val) >= 16:
                    dt = datetime.strptime(val[:15], "%Y%m%dT%H%M%S").replace(tzinfo=timezone.utc).astimezone(tz)
                elif "T" in val and len(val) >= 15:
                    dt = datetime.strptime(val[:15], "%Y%m%dT%H%M%S").replace(tzinfo=tz)
            except ValueError:
                continue
            if dt and (ahora - timedelta(hours=12)) <= dt <= fin:
                eventos.append((dt, titulo, todo_dia))

        if not eventos:
            return f"No encontré eventos en los próximos {dias} día(s)."
        eventos.sort(key=lambda x: x[0])
        lineas = []
        for dt, titulo, todo_dia in eventos[:15]:
            dia = "hoy" if dt.date() == ahora.date() else (
                "mañana" if dt.date() == (ahora + timedelta(days=1)).date() else dt.strftime("%d/%m")
            )
            hora_txt = "(todo el día)" if todo_dia else f"{dt:%H:%M}"
            lineas.append(f"- {dia} {hora_txt}: {titulo}")
        return "\n".join(lineas)
