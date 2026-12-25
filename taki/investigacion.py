"""Lectura segura de enlaces web/YouTube e investigación avanzada con Google Search + extracción real."""
from __future__ import annotations

import concurrent.futures
import html
from html.parser import HTMLParser
import ipaddress
import json
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from typing import Any

from .multimedia import id_youtube

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)
MAX_BYTES = 600_000
DEFAULT_TIMEOUT = 8.0
TIMEOUT_GEMINI_MS = 45_000  # La búsqueda con fuentes tarda más que una petición normal.


def _ip_es_privada_o_reservada(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return True
    return bool(
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validar_url_publica(url: str) -> str:
    """Valida que la URL sea http(s) pública y bloquea SSRF hacia red local/loopback."""
    limpia = (url or "").strip().strip("<>\"'()[].,;")
    if not limpia:
        raise ValueError("URL vacía.")
    parsed = urllib.parse.urlsplit(limpia)
    if parsed.scheme not in ("http", "https"):
        raise ValueError("Solo se permiten enlaces http:// o https://.")
    host = (parsed.hostname or "").strip().lower()
    if not host or host in ("localhost", "localhost.localdomain") or host.endswith((".local", ".internal")):
        raise ValueError("Por seguridad no leo direcciones locales ni internas.")
    # Verificar si el host es una IP literal directamente
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        if _ip_es_privada_o_reservada(host):
            raise ValueError("Por seguridad no leo direcciones IP privadas o locales.")
    # Resolver DNS y verificar todas las IPs devueltas
    try:
        infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise ValueError(f"No se pudo resolver el dominio {host}.") from exc
    if not infos:
        raise ValueError(f"No se encontró dirección para {host}.")
    for info in infos:
        ip_str = info[4][0]
        if _ip_es_privada_o_reservada(ip_str):
            raise ValueError("Por seguridad no leo direcciones de red privada.")
    return limpia


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        destino = urllib.parse.urljoin(req.full_url, newurl)
        validar_url_publica(destino)
        return super().redirect_request(req, fp, code, msg, headers, destino)


def _http_get_text(url: str, *, timeout: float = DEFAULT_TIMEOUT, max_bytes: int = MAX_BYTES) -> tuple[str, str]:
    """Descarga texto/HTML de una URL pública validada (con protección anti-SSRF en redirecciones)."""
    segura = validar_url_publica(url)
    opener = urllib.request.build_opener(_SafeRedirectHandler())
    req = urllib.request.Request(
        segura,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/json,text/plain;q=0.9,*/*;q=0.8",
            "Accept-Language": "es-MX,es;q=0.9,en;q=0.8",
        },
    )
    with opener.open(req, timeout=timeout) as resp:
        final_url = resp.geturl()
        ctype = (resp.headers.get("Content-Type") or "").lower()
        raw = resp.read(max_bytes + 1)
        if len(raw) > max_bytes:
            raw = raw[:max_bytes]
        charset = "utf-8"
        m = re.search(r"charset=([a-zA-Z0-9._-]+)", ctype)
        if m:
            charset = m.group(1)
        try:
            text = raw.decode(charset, errors="replace")
        except LookupError:
            text = raw.decode("utf-8", errors="replace")
        return text, final_url


class _ReadableHTMLParser(HTMLParser):
    """Extractor ligero de título, metadatos y texto principal de cualquier página HTML."""

    _SKIP_TAGS = frozenset({"script", "style", "noscript", "svg", "iframe", "template", "nav", "footer", "aside", "form"})
    _BLOCK_TAGS = frozenset({"p", "div", "section", "article", "main", "h1", "h2", "h3", "h4", "li", "br", "tr", "blockquote"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.og_title = ""
        self.description = ""
        self._in_title = False
        self._skip_depth = 0
        self._main_depth = 0
        self._main_chunks: list[str] = []
        self._all_chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in self._SKIP_TAGS:
            self._skip_depth += 1
            return
        if t == "title":
            self._in_title = True
        elif t in ("article", "main"):
            self._main_depth += 1
        elif t == "meta":
            ad = {k.lower(): (v or "") for k, v in attrs}
            name = ad.get("name", "").lower()
            prop = ad.get("property", "").lower()
            content = ad.get("content", "").strip()
            if content:
                if prop == "og:title" and not self.og_title:
                    self.og_title = content
                elif (name == "description" or prop == "og:description") and not self.description:
                    self.description = content
        if self._skip_depth == 0 and t in self._BLOCK_TAGS:
            self._all_chunks.append("\n")
            if self._main_depth > 0:
                self._main_chunks.append("\n")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in self._SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1
            return
        if t == "title":
            self._in_title = False
        elif t in ("article", "main") and self._main_depth > 0:
            self._main_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title += data
            return
        if self._skip_depth > 0:
            return
        clean = " ".join(data.split())
        if not clean:
            return
        self._all_chunks.append(clean + " ")
        if self._main_depth > 0:
            self._main_chunks.append(clean + " ")

    def texto_limpio(self, max_chars: int = 4200) -> str:
        base = "".join(self._main_chunks) if len("".join(self._main_chunks).strip()) >= 220 else "".join(self._all_chunks)
        lineas = [" ".join(ln.split()) for ln in base.splitlines()]
        lineas = [ln for ln in lineas if ln]
        joined = "\n".join(lineas)
        return joined[:max_chars].strip()


def _extraer_json_balanceado(texto: str, marcador: str) -> dict[str, Any] | None:
    idx = texto.find(marcador)
    if idx < 0:
        return None
    brace = texto.find("{", idx + len(marcador))
    if brace < 0:
        return None
    depth = 0
    in_str = False
    esc = False
    for pos in range(brace, min(len(texto), brace + 350_000)):
        ch = texto[pos]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(texto[brace : pos + 1])
                except ValueError:
                    return None
    return None


def _formatear_duracion(segundos: int) -> str:
    if segundos <= 0:
        return ""
    h, rem = divmod(segundos, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _leer_subtitulos_youtube(player_response: dict[str, Any], max_chars: int = 3200) -> str:
    """Extrae subtítulos públicos de YouTube si el video cuenta con ellos (prioriza español, luego inglés)."""
    try:
        tracks = (
            player_response.get("captions", {})
            .get("playerCaptionsTracklistRenderer", {})
            .get("captionTracks", [])
        )
        if not isinstance(tracks, list) or not tracks:
            return ""
        elegido = None
        for pref in ("es", "es-419", "es-MX", "en"):
            for tr in tracks:
                code = str(tr.get("languageCode", "")).lower()
                if code == pref or code.startswith(pref + "-"):
                    elegido = tr
                    break
            if elegido:
                break
        if elegido is None:
            elegido = tracks[0]
        base_url = str(elegido.get("baseUrl") or "").strip()
        if not base_url:
            return ""
        xml_txt, _ = _http_get_text(base_url, timeout=6.0, max_bytes=250_000)
        root = ET.fromstring(xml_txt)
        piezas = []
        for elem in root.iter():
            if elem.tag.endswith(("text", "s")) and elem.text:
                frag = " ".join(html.unescape(elem.text).split())
                if frag:
                    piezas.append(frag)
        completo = " ".join(piezas)
        return completo[:max_chars].strip()
    except Exception:
        return ""


def obtener_info_youtube(url: str) -> dict[str, str]:
    """Obtiene metadatos estructurados de un enlace de YouTube (título, canal, duración, descripción y subtítulos)."""
    vid = id_youtube(url)
    if not vid:
        return {}
    canonical = f"https://www.youtube.com/watch?v={vid}"
    info: dict[str, str] = {"video_id": vid, "url": canonical, "titulo": "", "canal": "", "duracion": "", "descripcion": "", "subtitulos": ""}

    # 1. oEmbed oficial de YouTube (ultra-rápido y fiable para título + artista/canal)
    try:
        oembed_url = "https://www.youtube.com/oembed?" + urllib.parse.urlencode({"url": canonical, "format": "json"})
        raw, _ = _http_get_text(oembed_url, timeout=5.0, max_bytes=40_000)
        data = json.loads(raw)
        if isinstance(data, dict):
            info["titulo"] = str(data.get("title") or "").strip()
            info["canal"] = str(data.get("author_name") or "").strip()
    except Exception:
        pass

    # 2. Página pública del video para descripción, duración y subtítulos (YouTube coloca el JSON ~850 KB dentro)
    try:
        watch_html, _ = _http_get_text(canonical + "&hl=es", timeout=8.0, max_bytes=1_500_000)
        pr = _extraer_json_balanceado(watch_html, "ytInitialPlayerResponse")
        if isinstance(pr, dict):
            vd = pr.get("videoDetails") or {}
            if not info["titulo"] and vd.get("title"):
                info["titulo"] = str(vd["title"]).strip()
            if not info["canal"] and vd.get("author"):
                info["canal"] = str(vd["author"]).strip()
            try:
                secs = int(vd.get("lengthSeconds") or 0)
                info["duracion"] = _formatear_duracion(secs)
            except (TypeError, ValueError):
                pass
            desc = str(vd.get("shortDescription") or "").strip()
            if desc:
                info["descripcion"] = desc[:1200].strip()
            subs = _leer_subtitulos_youtube(pr)
            if subs:
                info["subtitulos"] = subs
    except Exception:
        pass

    return info


def leer_enlace(url: str) -> str:
    """Lee el contenido real de cualquier enlace web o video de YouTube de forma segura."""
    try:
        segura = validar_url_publica(url)
    except ValueError as exc:
        return f"No puedo leer ese enlace: {exc}"

    if id_youtube(segura):
        info = obtener_info_youtube(segura)
        if not info.get("titulo") and not info.get("descripcion"):
            return f"No pude obtener los datos del video de YouTube ({segura})."
        partes = [f"Video de YouTube ({info['url']}):"]
        if info["titulo"]:
            partes.append(f"- Título: {info['titulo']}")
        if info["canal"]:
            partes.append(f"- Canal / Artista: {info['canal']}")
        if info["duracion"]:
            partes.append(f"- Duración: {info['duracion']}")
        if info["descripcion"]:
            partes.append(f"- Descripción: {info['descripcion']}")
        if info["subtitulos"]:
            partes.append(f"- Transcripción / Subtítulos: {info['subtitulos']}")
        return "\n".join(partes)

    try:
        cuerpo, final_url = _http_get_text(segura)
    except Exception as exc:
        return f"No pude abrir el enlace ({type(exc).__name__})."

    # Si es JSON o texto plano, devolverlo limpio directamente
    strip_cuerpo = cuerpo.lstrip()
    if strip_cuerpo.startswith(("{", "[")) and "<html" not in strip_cuerpo[:300].lower():
        return f"Contenido de {final_url}:\n{strip_cuerpo[:4200]}"

    parser = _ReadableHTMLParser()
    try:
        parser.feed(cuerpo)
    except Exception:
        pass
    titulo = " ".join((parser.og_title or parser.title).split()).strip()
    desc = " ".join(parser.description.split()).strip()
    texto = parser.texto_limpio(max_chars=4200)

    partes = [f"Contenido de {final_url}:"]
    if titulo:
        partes.append(f"- Título: {titulo}")
    if desc and desc not in texto[:400]:
        partes.append(f"- Resumen: {desc}")
    if texto:
        partes.append(f"- Texto:\n{texto}")
    else:
        partes.append("- La página no expone texto legible (posible contenido dinámico o bloqueado).")
    return "\n".join(partes)


def buscar_web(consulta: str, max_resultados: int = 6) -> str:
    """Búsqueda web rápida que devuelve títulos, resúmenes y URLs reales."""
    q = (consulta or "").strip()
    if not q:
        return "Necesito una consulta para buscar en internet."
    try:
        from ddgs import DDGS

        resultados = DDGS(timeout=8).text(q, region="mx-es", max_results=max_resultados)
        if not resultados:
            return f"No encontré resultados para '{q}'."
        lineas = []
        for r in resultados:
            if not isinstance(r, dict):
                continue
            titulo = str(r.get("title") or "").strip()
            cuerpo = str(r.get("body") or "").strip()
            href = str(r.get("href") or r.get("url") or "").strip()
            if titulo or cuerpo:
                url_txt = f" ({href})" if href else ""
                lineas.append(f"- {titulo}{url_txt}: {cuerpo[:300]}")
        return "\n".join(lineas) if lineas else "No encontré datos útiles."
    except Exception as exc:
        return f"No pude buscar en internet ({type(exc).__name__})."


def _investigar_con_gemini_google(tema: str, api_key: str, model_name: str) -> str | None:
    """Usa Google Search Grounding nativo de Gemini para investigación en tiempo real con fuentes verificadas."""
    if not api_key:
        return None
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=TIMEOUT_GEMINI_MS))
        try:
            prompt = (
                "Investiga en tiempo real usando Google Search y responde en español con hechos verificados, "
                "precisos y actualizados (fechas, nombres exactos, cifras o contexto clave). "
                "Sé claro y directo, sin relleno.\n\n"
                f"Tema a investigar: {tema}"
            )
            resp = client.models.generate_content(
                model=model_name or "gemini-2.5-flash",
                contents=prompt,
                config=types.GenerateContentConfig(
                    tools=[types.Tool(google_search=types.GoogleSearch())],
                    temperature=0.2,
                ),
            )
            texto = (getattr(resp, "text", None) or "").strip()
            if not texto:
                return None

            fuentes: list[str] = []
            try:
                cands = getattr(resp, "candidates", None) or []
                if cands:
                    gm = getattr(cands[0], "grounding_metadata", None)
                    chunks = getattr(gm, "grounding_chunks", None) or []
                    vistos = set()
                    for ch in chunks:
                        web = getattr(ch, "web", None)
                        uri = getattr(web, "uri", None) if web else None
                        title = getattr(web, "title", None) if web else None
                        if uri and uri not in vistos:
                            vistos.add(uri)
                            fuentes.append(f"- {title or uri}: {uri}")
                            if len(fuentes) >= 4:
                                break
            except Exception:
                pass

            salida = f"Investigación (Google Search):\n{texto}"
            if fuentes:
                salida += "\n\nFuentes consultadas:\n" + "\n".join(fuentes)
            return salida
        finally:
            try:
                client.close()
            except Exception:
                pass
    except Exception:
        return None


def investigar_internet(
    tema: str,
    *,
    gemini_api_key: str = "",
    gemini_model: str = "",
    usar_google_gemini: bool = True,
) -> str:
    """Investigación profunda: Google Search nativo vía Gemini y/o búsqueda + lectura real de páginas."""
    q = (tema or "").strip()
    if not q:
        return "Dime qué tema quieres que investigue."

    # Si el usuario pasó directamente una URL dentro del pedido de investigación, léela primero
    m_url = re.search(r"https?://[^\s<>\"']+", q)
    if m_url:
        return leer_enlace(m_url.group(0))

    # 1. Prioridad: Google Search Grounding nativo de Gemini (resultados de Google en tiempo real + fuentes)
    if usar_google_gemini and gemini_api_key:
        res_google = _investigar_con_gemini_google(q, gemini_api_key, gemini_model)
        if res_google:
            return res_google

    # 2. Respaldo multi-fuente: búsqueda web + noticias + lectura real en paralelo de los 2 enlaces principales
    try:
        from ddgs import DDGS

        ddgs = DDGS(timeout=8)
        web_res = ddgs.text(q, region="mx-es", max_results=5) or []
        news_res = []
        try:
            news_res = ddgs.news(q, region="mx-es", max_results=3) or []
        except Exception:
            news_res = []

        if not web_res and not news_res:
            return f"No encontré fuentes para investigar '{q}'."

        bloques = [f"Resultados de investigación para '{q}':"]
        urls_para_leer: list[str] = []
        for r in web_res:
            if not isinstance(r, dict):
                continue
            tit = str(r.get("title") or "").strip()
            body = str(r.get("body") or "").strip()
            href = str(r.get("href") or "").strip()
            if tit or body:
                bloques.append(f"- {tit} ({href}): {body[:260]}")
            if href and len(urls_para_leer) < 2 and href not in urls_para_leer:
                urls_para_leer.append(href)

        if news_res:
            bloques.append("\nNoticias recientes:")
            for n in news_res:
                if not isinstance(n, dict):
                    continue
                tit = str(n.get("title") or "").strip()
                body = str(n.get("body") or "").strip()
                fecha = str(n.get("date") or "").strip()
                bloques.append(f"- [{fecha}] {tit}: {body[:220]}")

        if urls_para_leer:
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                lecturas = list(pool.map(leer_enlace, urls_para_leer))
            for lec in lecturas:
                if lec and not lec.startswith("No pud") and not lec.startswith("No puedo"):
                    bloques.append("\n" + lec[:2000])

        return "\n".join(bloques)
    except Exception as exc:
        return f"No pude completar la investigación ({type(exc).__name__})."
