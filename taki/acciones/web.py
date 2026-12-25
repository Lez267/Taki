"""Operaciones de web. La fachada conserva el estado y el contrato público.

Los manejadores usan el contexto recibido en cada llamada; no lo copian ni
importan Herramientas. Las llamadas a otros dominios pasan por su interfaz.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request

WMO_CLIMA_ES = {
    0: "despejado",
    1: "mayormente despejado",
    2: "parcialmente nublado",
    3: "nublado",
    45: "con niebla",
    48: "con niebla escarchada",
    51: "con llovizna ligera",
    53: "con llovizna moderada",
    55: "con llovizna densa",
    61: "con lluvia ligera",
    63: "con lluvia moderada",
    65: "con lluvia fuerte",
    71: "con nieve ligera",
    73: "con nieve moderada",
    75: "con nieve fuerte",
    80: "con chubascos ligeros",
    81: "con chubascos moderados",
    82: "con chubascos fuertes",
    95: "con tormenta eléctrica",
    96: "con tormenta y granizo ligero",
    99: "con tormenta y granizo fuerte",
}


def _get_json(url: str, timeout: int = 6) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "Taki/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def consultar_clima(contexto, ciudad: str = "") -> str:
    try:
        ciudad = ciudad.strip()
        if ciudad:
            geo = _get_json(
                "https://geocoding-api.open-meteo.com/v1/search?name="
                + urllib.parse.quote(ciudad)
                + "&count=1&language=es"
            )
            resultados = geo.get("results") or []
            if not resultados:
                return f"No encontré la ciudad '{ciudad}'."
            r = resultados[0]
            lugar = ", ".join(p for p in (r.get("name"), r.get("admin1"), r.get("country")) if p)
            lat, lon = float(r["latitude"]), float(r["longitude"])
        else:
            if contexto._ubicacion_cache is None:
                loc = _get_json("https://ipwho.is/")
                if not loc.get("success", True):
                    return "No pude detectar tu ubicación automática. Dime el nombre de tu ciudad."
                lugar = ", ".join(p for p in (loc.get("city"), loc.get("region")) if p) or "tu ubicación"
                lat, lon = float(loc["latitude"]), float(loc["longitude"])
                contexto._ubicacion_cache = (lugar, lat, lon)
            else:
                lugar, lat, lon = contexto._ubicacion_cache

        w = _get_json(
            f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
            "&current=temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m"
            "&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max"
            "&timezone=auto&forecast_days=1"
        )
        cur = w.get("current", {})
        daily = w.get("daily", {})
        cond = WMO_CLIMA_ES.get(int(cur.get("weather_code", -1)), "con condiciones variables")
        temp = cur.get("temperature_2m")
        sens = cur.get("apparent_temperature")
        hum = cur.get("relative_humidity_2m")
        viento = cur.get("wind_speed_10m")
        tmax = (daily.get("temperature_2m_max") or [None])[0]
        tmin = (daily.get("temperature_2m_min") or [None])[0]
        lluvia = (daily.get("precipitation_probability_max") or [None])[0]
        callback = getattr(contexto, "on_clima_visual", None)
        if callback:
            try:
                callback(lugar)
            except Exception:
                pass  # Una interfaz cerrada no invalida el resultado de voz/texto.
        return (
            f"Clima en {lugar}: {temp}°C (sensación {sens}°C), {cond}, humedad {hum}%, "
            f"viento {viento} km/h. Hoy mínima {tmin}°C, máxima {tmax}°C, "
            f"probabilidad de lluvia {lluvia}%."
        )
    except Exception as exc:
        return f"No pude consultar el clima ahora mismo ({type(exc).__name__})."


def buscar_en_internet(contexto, consulta: str) -> str:
    from .. import investigacion

    return investigacion.buscar_web(consulta, max_resultados=6)


def leer_enlace(contexto, url: str) -> str:
    from .. import investigacion

    return investigacion.leer_enlace(url)


def investigar_internet(contexto, tema: str) -> str:
    from .. import investigacion

    usar_google = getattr(contexto.cfg, "ai_provider", "gemini") != "ollama"
    return investigacion.investigar_internet(
        tema,
        gemini_api_key=getattr(contexto.cfg, "gemini_api_key", "") or "",
        gemini_model=getattr(contexto.cfg, "gemini_model", "") or "",
        usar_google_gemini=usar_google,
    )
