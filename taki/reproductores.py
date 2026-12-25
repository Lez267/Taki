"""Metadatos de sesiones multimedia y atenuación por reproductor, sin grabar audio."""
from __future__ import annotations

import asyncio
from contextlib import contextmanager
from dataclasses import asdict, dataclass, replace
import json
import math
import os
import platform
import re
import shutil
import subprocess
import sys
import hashlib
from io import BytesIO
from pathlib import Path
import threading
import time
from urllib.error import HTTPError
from urllib.parse import unquote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener, url2pathname


_MAX_PORTADA = 2 * 1024 * 1024
_HOSTS_PORTADA = frozenset({
    'i.scdn.co', 'mosaic.scdn.co', 'image-cdn-ak.spotifycdn.com',
    'image-cdn-fa.spotifycdn.com', 'i.ytimg.com', 'img.youtube.com',
    'yt3.ggpht.com', 'yt3.googleusercontent.com', 'lh3.googleusercontent.com',
    'is1-ssl.mzstatic.com', 'is2-ssl.mzstatic.com', 'is3-ssl.mzstatic.com',
    'is4-ssl.mzstatic.com', 'is5-ssl.mzstatic.com',
    'cdn-images.dzcdn.net', 'e-cdns-images.dzcdn.net', 'e-cdn-images.dzcdn.net',
})
_HOSTS_MINIATURA_YT = frozenset({'i.ytimg.com', 'img.youtube.com'})


class _SinRedirecciones(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _positivo(valor, *, cero=True):
    try:
        numero = float(valor)
        return numero if math.isfinite(numero) and (numero >= 0 if cero else numero > 0) else None
    except (ValueError, TypeError, OverflowError):
        return None


_NAVEGADORES_MPRIS = ('firefox', 'chrome', 'chromium', 'brave', 'msedge', 'edge', 'opera', 'vivaldi', 'zen')
_PATRON_ANUNCIO = re.compile(
    r'(?:^|\b)(?:anuncio|patrocinado|publicidad|sponsored|advertisement|advert|promocionado|crea ahora|compra ahora|descarga la app)(?:\b|$)'
    r'|(?:www\.|[a-z0-9-]+\.(?:com|mx|net|org|io|app)\b)'
    r'|(?:^|\s)#[a-z0-9_]{4,}',
    re.I,
)


@dataclass(frozen=True)
class Pista:
    titulo: str
    artista: str
    reproductor: str
    estado: str
    album: str = ''
    duracion_seg: float | None = None
    posicion_seg: float | None = None
    observado_en: float | None = None  # UNIX seconds for the published position sample.
    velocidad: float = 1.0

    @property
    def clave(self):
        return (self.reproductor, self.titulo.casefold(), self.artista.casefold())

    @property
    def es_anuncio(self) -> bool:
        tit = (self.titulo or '').strip()
        art = (self.artista or '').strip()
        rep = (self.reproductor or '').casefold()
        if art.casefold() in {'youtube', 'advertisement', 'anuncio', 'patrocinado', 'sponsored', 'google'}:
            return True
        if _PATRON_ANUNCIO.search(tit) or _PATRON_ANUNCIO.search(art):
            return True
        # En navegadores (YouTube), los clips menores a 65 s son anuncios/spots y no canciones
        if any(nav in rep for nav in _NAVEGADORES_MPRIS):
            if self.duracion_seg is not None and 0 < self.duracion_seg < 65:
                return True
        return False

    @property
    def identificada(self):
        return bool(self.titulo.strip() and self.artista.strip() and self.estado == 'Playing')

    def serializar(self):
        return asdict(self)


def _numeros(valor):
    return tuple(valor) if isinstance(valor, (tuple, list)) else (float(valor),)


def _iguales(a, b):
    a, b = _numeros(a), _numeros(b)
    return len(a) == len(b) and all(math.isclose(x, y, abs_tol=0.002) for x, y in zip(a, b))


@contextmanager
def volumen_temporal(controles, proporcion):
    """Restaura solo nuestro cambio; respeta el volumen que el usuario modifique."""
    cambios = []
    confirmados = 0
    try:
        for leer, escribir in controles:
            try:
                original = leer()
                valores = _numeros(original)
                if not all(math.isfinite(v) and v >= 0 for v in valores) or not any(valores):
                    continue
                bajo = tuple(v * proporcion for v in valores)
                bajo = bajo if isinstance(original, (list, tuple)) else bajo[0]
                escribir(bajo)
                cambios.append((leer, escribir, original, bajo))
                if _iguales(leer(), bajo):confirmados += 1
            except Exception:
                continue
        yield bool(confirmados)
    finally:
        for leer, escribir, original, bajo in reversed(cambios):
            try:
                if _iguales(leer(), bajo):
                    escribir(original)
            except Exception:
                pass  # Sesión cerrada: no se toca el volumen de otra aplicación.


class Reproductores:
    def __init__(self, sistema=None, ejecutar=None, permitir_api_portada=None):
        self.sistema = sistema or platform.system()
        self.ejecutar = ejecutar or self._ejecutar
        self._permitir_api_portada = permitir_api_portada
        self.motivo = ''
        self._ultimo_player = ''
        self._media_lock = threading.Lock()
        self._lectura_generacion = 0
        self._portada_clave = None
        self._portada_fuente = ''
        self._portada_pista = None
        self._portada_cache = None
        self._portada_sistema = None  # Imagen que entrega Windows junto con los metadatos.
        self._portada_sistema_video = False
        self._portada_de_api = False
        self._portada_api_cache = {}
        self._portada_thread = None
        self._portada_reintento = 0.0

    @staticmethod
    def _ejecutar(args):
        return subprocess.run(args, capture_output=True, text=True, timeout=2,
                              check=True, encoding='utf-8').stdout.strip()

    @staticmethod
    def _puntaje_musica(pista: Pista, url: str = '') -> int:
        """Prioriza sesiones claramente musicales cuando hay más de una ventana/app sonando."""
        score = 0
        if pista.identificada:
            score += 5
        rep = pista.reproductor.casefold()
        url_l = (url or '').casefold()
        tit = pista.titulo.casefold()
        art = pista.artista.casefold()
        if any(app in rep for app in ('spotify', 'musicbee', 'tidal', 'rhythmbox', 'elisa', 'strawberry', 'lollypop', 'clementine')):
            score += 6
        if 'music.youtube.com' in url_l or 'open.spotify.com' in url_l or 'soundcloud.com' in url_l:
            score += 5
        if pista.album.strip():
            score += 2
        if any(k in art for k in ('vevo', ' - topic', 'records', 'music')) or any(k in tit for k in ('visualizer', 'official video', 'official audio', 'lyric', 'ft.', 'feat.', ' - ')):
            score += 2
        return score

    @classmethod
    def _elegir_pista(cls, candidatas: list[tuple[Pista, str]]) -> Pista | None:
        if not candidatas:
            return None
        if len(candidatas) == 1:
            return candidatas[0][0]
        # Si hay más de una sesión sonando (ej. dos ventanas de YouTube o Spotify + video),
        # elegir la de mayor señal musical y que sí tenga título y artista.
        identificadas = [(p, u) for p, u in candidatas if p.identificada]
        pool = identificadas or candidatas
        mejor = max(pool, key=lambda item: cls._puntaje_musica(item[0], item[1]))
        return mejor[0]

    def actual(self, incluir_pausado: bool = False):
        # Metadata readers (DJ and visual monitor) may overlap. Only the newest
        # invocation may publish cover state; no lock covers subprocess/network I/O.
        with self._media_lock:
            self._lectura_generacion += 1
            generacion = self._lectura_generacion
        fuente = ''
        portada_win = None
        try:
            if self.sistema == 'Windows':
                from winrt.windows.media.control import (
                    GlobalSystemMediaTransportControlsSessionManager as Manager,
                    GlobalSystemMediaTransportControlsSessionPlaybackStatus as Status,
                )
                async def consultar():
                    manager = await Manager.request_async()
                    pista, thumbnail = await self._leer_windows_datos(manager, Status.PLAYING)
                    if pista is None and incluir_pausado:
                        pista, thumbnail = await self._leer_windows_datos(manager, Status.PAUSED)
                        if pista is not None:
                            pista = replace(pista, estado='Paused')
                    imagen = None
                    if thumbnail:
                        try:
                            imagen = await asyncio.wait_for(self._thumbnail_windows(thumbnail), timeout=1)
                        except Exception:
                            pass  # Artwork must never discard otherwise valid metadata.
                    return pista, imagen
                pista, portada_win = asyncio.run(asyncio.wait_for(consultar(), timeout=4))
            elif self.sistema == 'Linux':
                candidatas, pausadas, portadas = [], [], {}
                for player in self.ejecutar(['playerctl', '-l']).splitlines()[:8]:
                    try:
                        base = ['playerctl', '--player', player]
                        estado = self.ejecutar([*base, 'status'])
                        if estado != 'Playing' and not (incluir_pausado and estado == 'Paused'):
                            continue
                        # One playerctl process provides a consistent metadata snapshot;
                        # position/rate remain separate and only for the selected player.
                        campos = ('xesam:title', 'xesam:artist', 'xesam:album',
                                  'mpris:length', 'mpris:artUrl', 'xesam:url')
                        valores = None
                        try:
                            formato = '␟'.join('{{' + campo + '}}' for campo in campos)
                            raw = self.ejecutar([*base, 'metadata', '--format', formato])
                            partes = raw.split('␟')
                            if len(partes) == len(campos):
                                valores = dict(zip(campos, partes))
                        except Exception:
                            pass
                        def dato(campo):
                            if valores is not None:
                                return valores.get(campo, '')[:2048].strip()
                            # Compatibility with old playerctl builds lacking templates.
                            try: return self.ejecutar([*base, 'metadata', campo])[:2048].strip()
                            except Exception: return ''
                        duracion = _positivo(dato('mpris:length'), cero=False)
                        if duracion is not None:
                            duracion /= 1_000_000.0
                        pista_p = Pista(dato('xesam:title')[:250], dato('xesam:artist')[:250],
                                        player, estado, dato('xesam:album')[:250], duracion)
                        # Empty metadata clears the old image, including on this player.
                        portadas[pista_p.clave] = dato('mpris:artUrl')
                        (candidatas if estado == 'Playing' else pausadas).append((pista_p, dato('xesam:url')))
                    except Exception:
                        continue
                pista = self._elegir_pista(candidatas) or (self._elegir_pista(pausadas) if incluir_pausado else None)
                if pista is not None:
                    base = ['playerctl', '--player', pista.reproductor]
                    velocidad = 1.0
                    posicion = None
                    if shutil.which('busctl'):
                        try:
                            raw_rate = self.ejecutar(['busctl', '--user', 'get-property',
                                f'org.mpris.MediaPlayer2.{pista.reproductor}', '/org/mpris/MediaPlayer2',
                                'org.mpris.MediaPlayer2.Player', 'Rate']).split()
                            if len(raw_rate) == 2 and raw_rate[0] == 'd':
                                velocidad = _positivo(raw_rate[1], cero=False) or 1.0
                        except Exception:
                            pass
                        # Leer Position crudo en microsegundos directo por D-Bus (evita desfase/caché de playerctl tras seek en YouTube)
                        try:
                            raw_pos = self.ejecutar(['busctl', '--user', 'get-property',
                                f'org.mpris.MediaPlayer2.{pista.reproductor}', '/org/mpris/MediaPlayer2',
                                'org.mpris.MediaPlayer2.Player', 'Position']).split()
                            if len(raw_pos) == 2 and raw_pos[0] in ('x', 't', 'i', 'u'):
                                us = _positivo(raw_pos[1])
                                if us is not None:
                                    posicion = us / 1_000_000.0
                        except Exception:
                            pass
                    if posicion is None:
                        try: posicion = _positivo(self.ejecutar([*base, 'position']))
                        except Exception: posicion = None
                    observado = time.time() if posicion is not None else None
                    if posicion is not None and pista.duracion_seg is not None:
                        posicion = min(posicion, pista.duracion_seg)
                    pista = replace(pista, posicion_seg=posicion, observado_en=observado, velocidad=velocidad)
                    fuente = portadas.get(pista.clave, '')
            else:
                pista = None
            with self._media_lock:
                if generacion == self._lectura_generacion:
                    self._ultimo_player = pista.reproductor if pista else ''
                    self._seleccionar_portada_locked(pista, fuente, portada_win)
            self.motivo = '' if pista and pista.identificada else 'No hay una sesión sonando con título y artista publicados.'
            return pista
        except ImportError:
            self.motivo = 'Faltan dependencias multimedia opcionales de Windows (requirements-dj-windows.txt).'
        except Exception:
            self.motivo = 'No se pudo consultar el reproductor. En Linux se necesita playerctl y una sesión MPRIS.'
        with self._media_lock:
            if generacion == self._lectura_generacion:
                self._seleccionar_portada_locked(None, '')
        return None

    def _api_portada_activa(self) -> bool:
        try:
            return bool(self._permitir_api_portada and self._permitir_api_portada())
        except Exception:
            return False

    def _seleccionar_portada_locked(self, pista, fuente, imagen=None):
        clave = (pista.clave, fuente) if pista else None
        if clave != self._portada_clave:
            self._portada_clave, self._portada_fuente, self._portada_pista = clave, fuente, pista
            self._portada_cache = None
            self._portada_sistema, self._portada_sistema_video, self._portada_de_api = None, False, False
            self._portada_reintento = 0.0
        if imagen:
            if imagen != self._portada_sistema:
                self._portada_sistema = imagen
                self._portada_sistema_video = self._es_miniatura_de_video(pista, imagen)
            if not (self._portada_sistema_video and self._portada_de_api):
                self._portada_cache = imagen
        puede_buscar_api = bool(pista and pista.identificada and self._api_portada_activa())
        necesita_cargar = bool(fuente or puede_buscar_api)
        # La miniatura del video se muestra mientras tanto, pero no sustituye a la carátula del disco.
        mejorable = puede_buscar_api and self._portada_sistema_video and not self._portada_de_api
        if (necesita_cargar and (not self._portada_cache or mejorable) and time.monotonic() >= self._portada_reintento
                and not (self._portada_thread and self._portada_thread.is_alive())):
            self._portada_thread = threading.Thread(target=self._cargar_portada,
                daemon=True, name='taki-media-portada')
            self._portada_thread.start()

    def _cargar_portada(self):
        # One bounded background worker per reader, even if metadata changes quickly.
        while True:
            with self._media_lock:
                clave, fuente, pista = self._portada_clave, self._portada_fuente, self._portada_pista
                if pista and self._portada_sistema_video:
                    # Firefox se identifica en Windows con un código; el título se limpia igual que en YouTube.
                    pista = replace(pista, reproductor='youtube')
            imagen = None
            es_yt_thumb = bool(fuente and urlsplit(fuente).hostname in _HOSTS_MINIATURA_YT)
            es_icono_nav = bool(fuente and fuente.startswith('file://') and pista and any(b in str(pista.reproductor or '').casefold() for b in _NAVEGADORES_MPRIS))
            usar_api = bool(pista and pista.identificada and self._api_portada_activa())
            # Si viene de navegador (icono de Chrome/miniatura 16:9) o no hay portada, priorizar carátula cuadrada de estudio vía API
            if usar_api and (not fuente or es_yt_thumb or es_icono_nav):
                imagen = self._buscar_portada_api(pista)
            if not imagen and fuente:
                imagen = self._leer_portada_archivo(fuente) if fuente.startswith('file://') else self._descargar_portada(fuente)
            if not imagen and usar_api and fuente and not (es_yt_thumb or es_icono_nav):
                imagen = self._buscar_portada_api(pista)
            with self._media_lock:
                if clave == self._portada_clave:
                    if not self._portada_sistema or self._portada_sistema_video:
                        self._portada_cache = imagen or self._portada_sistema
                        self._portada_de_api = bool(imagen)
                    self._portada_reintento = time.monotonic() + 30
                    self._portada_thread = None
                    return
                if not self._portada_fuente and not (self._portada_pista and self._api_portada_activa()):
                    self._portada_thread = None
                    return

    @staticmethod
    def _es_miniatura_de_video(pista, imagen) -> bool:
        """Distingue el fotograma que publica un navegador de una carátula cuadrada de Spotify y similares."""
        if any(nav in str(pista.reproductor or '').casefold() for nav in _NAVEGADORES_MPRIS):
            return True
        try:
            from PIL import Image
            with Image.open(BytesIO(imagen[0])) as image:
                return image.width > image.height * 1.2
        except Exception:
            return False

    @staticmethod
    def _norm_texto(val: str) -> str:
        import unicodedata
        return ''.join(c for c in unicodedata.normalize('NFKD', str(val or '').casefold()) if c.isalnum())

    @classmethod
    def _coincidencia_portada(cls, cand_titulo: str, cand_artista: str, titulo: str, artistas: list[str]) -> float:
        """Valida que el resultado de iTunes/Deezer sí corresponda a la canción (evita portadas de otra canción del mismo artista)."""
        ct = cls._norm_texto(cand_titulo)
        ca = cls._norm_texto(cand_artista)
        tt = cls._norm_texto(titulo)
        if not ct or not tt:
            return 0.0
        # Quitar sufijos entre paréntesis en el título del candidato para comparar base
        tt_base = cls._norm_texto(re.sub(r'\s*[\[(][^)\]]*[\])]\s*', ' ', titulo))
        ct_base = cls._norm_texto(re.sub(r'\s*[\[(][^)\]]*[\])]\s*', ' ', cand_titulo))
        if ct == tt or (tt_base and ct_base == tt_base):
            t_score = 4.0
        elif tt in ct or ct in tt or (tt_base and len(tt_base) >= 4 and (tt_base in ct_base or ct_base in tt_base)):
            t_score = 3.0
        else:
            # Al menos una palabra significativa (>=3 chars) del título debe coincidir
            palabras_t = {cls._norm_texto(w) for w in re.split(r'\W+', titulo) if len(cls._norm_texto(w)) >= 3}
            palabras_c = {cls._norm_texto(w) for w in re.split(r'\W+', cand_titulo) if len(cls._norm_texto(w)) >= 3}
            comunes = palabras_t & palabras_c
            if not comunes or len(comunes) / max(1, len(palabras_t)) < 0.5:
                return 0.0
            t_score = 2.0
        a_score = 0.0
        for art in artistas:
            an = cls._norm_texto(art)
            if not an:
                continue
            if ca == an:
                a_score = max(a_score, 3.0)
            elif an in ca or ca in an:
                a_score = max(a_score, 2.0)
            else:
                partes = [cls._norm_texto(p) for p in re.split(r'[,&/+]|\bx\b|\bft\.?\b|\bfeat\.?\b', art, flags=re.I)]
                if any(p and len(p) >= 3 and p in ca for p in partes):
                    a_score = max(a_score, 1.8)
        return t_score + a_score if a_score > 0 or not any(artistas) else 0.0

    def _buscar_portada_api(self, pista):
        """Busca portada cuadrada de alta resolución en iTunes Search API y Deezer validando título y artista."""
        from taki.letras import preparar_consulta
        q = preparar_consulta({
            'titulo': str(pista.titulo or ''),
            'artista': str(pista.artista or ''),
            'reproductor': str(pista.reproductor or ''),
        })
        titulo = re.sub(r'\s+(?:ft\.?|feat\.?|featuring)\s+.*$', '', str(q.get('titulo') or ''), flags=re.I).strip() or str(q.get('titulo') or '').strip()
        artista = str(q.get('artista') or '').strip()
        art_principal = str(q.get('_artista_principal') or artista).strip()
        artistas_cmp = [a for a in (artista, art_principal) if a]
        if not titulo:
            return None
        cache_key = (titulo.casefold(), art_principal.casefold())
        with self._media_lock:
            if cache_key in self._portada_api_cache:
                return self._portada_api_cache[cache_key]
        termino = f'{titulo} {art_principal}'.strip()[:180]
        imagen = None
        opener = build_opener(ProxyHandler({}), _SinRedirecciones())
        # 1. Apple iTunes Search API (carátulas cuadradas 600x600 de estudio, sin API key)
        try:
            url = 'https://itunes.apple.com/search?' + urlencode({'term': termino, 'media': 'music', 'entity': 'song', 'limit': 8})
            req = Request(url, headers={'User-Agent': 'Taki/1.0', 'Accept': 'application/json'})
            with opener.open(req, timeout=4) as resp:
                if resp.status == 200:
                    data = json.loads(resp.read(128 * 1024))
                    results = data.get('results') if isinstance(data, dict) else None
                    if isinstance(results, list):
                        scored = []
                        for r in results:
                            if not isinstance(r, dict):
                                continue
                            sc = self._coincidencia_portada(r.get('trackName', ''), r.get('artistName', ''), titulo, artistas_cmp)
                            if sc >= 3.5:
                                scored.append((sc, r))
                        scored.sort(key=lambda x: x[0], reverse=True)
                        for _, r in scored:
                            art = str(r.get('artworkUrl100') or r.get('artworkUrl60') or '').strip()
                            if not art.startswith('https://'):
                                continue
                            hi_res = re.sub(r'/\d+x\d+bb\.', '/600x600bb.', art)
                            imagen = self._descargar_portada(hi_res) or self._descargar_portada(art)
                            if imagen:
                                break
        except Exception:
            pass
        # 2. Fallback: Deezer Search API (cover_big / cover_xl)
        if not imagen:
            try:
                url = 'https://api.deezer.com/search?' + urlencode({'q': termino, 'limit': 8})
                req = Request(url, headers={'User-Agent': 'Taki/1.0', 'Accept': 'application/json'})
                with opener.open(req, timeout=4) as resp:
                    if resp.status == 200:
                        data = json.loads(resp.read(128 * 1024))
                        items = data.get('data') if isinstance(data, dict) else None
                        if isinstance(items, list):
                            scored = []
                            for item in items:
                                if not isinstance(item, dict):
                                    continue
                                a_name = (item.get('artist') or {}).get('name', '') if isinstance(item.get('artist'), dict) else ''
                                sc = self._coincidencia_portada(item.get('title', ''), a_name, titulo, artistas_cmp)
                                if sc >= 3.5:
                                    scored.append((sc, item))
                            scored.sort(key=lambda x: x[0], reverse=True)
                            for _, item in scored:
                                alb = item.get('album') if isinstance(item, dict) else None
                                art = str((alb or {}).get('cover_big') or (alb or {}).get('cover_xl') or '').strip()
                                if art.startswith('https://'):
                                    imagen = self._descargar_portada(art)
                                    if imagen:
                                        break
            except Exception:
                pass
        with self._media_lock:
            if len(self._portada_api_cache) >= 48:
                self._portada_api_cache.pop(next(iter(self._portada_api_cache)))
            self._portada_api_cache[cache_key] = imagen
        return imagen

    def portada_local(self) -> tuple[bytes, str, str] | None:
        """Instant in-memory snapshot; HTTP/UI callers never read files or network."""
        with self._media_lock:
            return self._portada_cache

    def _portada_de_pista(self, pista):
        """Bind monitor revisions to the same track when DJ reads overlap."""
        with self._media_lock:
            if self._portada_clave and self._portada_clave[0] == pista.clave:
                return self._portada_cache
            return None

    @staticmethod
    def _validar_portada(raw):
        if not raw or len(raw) > _MAX_PORTADA:
            return None
        try:
            from PIL import Image
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter('error', Image.DecompressionBombWarning)
                with Image.open(BytesIO(raw)) as image:
                    mime = {'PNG': 'image/png', 'JPEG': 'image/jpeg', 'WEBP': 'image/webp'}.get(image.format)
                    if not mime or image.width * image.height > 16_000_000:
                        return None
                    image.verify()
            return raw, mime, hashlib.sha256(raw).hexdigest()[:24]
        except Exception:
            return None

    @classmethod
    def _leer_portada_archivo(cls, url):
        try:
            partes = urlsplit(url)
            if partes.scheme != 'file' or partes.netloc not in ('', 'localhost'):
                return None
            ruta = Path(url2pathname(partes.path) if os.name == 'nt' else unquote(partes.path))
            # O_NOFOLLOW also closes the final-component symlink race.
            flags = (
                os.O_RDONLY
                | getattr(os, 'O_BINARY', 0)
                | getattr(os, 'O_NOFOLLOW', 0)
                | getattr(os, 'O_NONBLOCK', 0)
            )
            import stat
            with os.fdopen(os.open(ruta, flags), 'rb') as archivo:
                st = os.fstat(archivo.fileno())
                if not stat.S_ISREG(st.st_mode) or not 0 < st.st_size <= _MAX_PORTADA:
                    return None
                return cls._validar_portada(archivo.read(_MAX_PORTADA + 1))
        except (OSError, ValueError):
            return None

    @classmethod
    def _descargar_portada(cls, url):
        try:
            partes = urlsplit(url)
            if (len(url) > 2048 or partes.scheme != 'https' or partes.hostname not in _HOSTS_PORTADA
                    or partes.username is not None or partes.password is not None
                    or partes.port not in (None, 443) or partes.fragment
                    or any(ord(c) < 33 for c in url)):
                return None
            # No environment proxies and no redirects, including trusted CDN -> LAN.
            opener = build_opener(ProxyHandler({}), _SinRedirecciones())
            request = Request(url, headers={'User-Agent': 'Taki/1.0', 'Accept': 'image/*'})
            with opener.open(request, timeout=3) as respuesta:
                if respuesta.status != 200 or respuesta.geturl() != url:
                    return None
                length = respuesta.headers.get('Content-Length')
                if length is not None and (not length.isdigit() or int(length) > _MAX_PORTADA):
                    return None
                raw = respuesta.read(_MAX_PORTADA + 1)
            return cls._validar_portada(raw)
        except HTTPError as error:
            error.close()
            return None
        except Exception:
            return None

    def _mpris_flag(self, player: str, prop: str) -> Optional[bool]:
        """Consulta un booleano MPRIS (CanGoNext, CanGoPrevious, CanSeek) sin bloquear."""
        if not player or not shutil.which('busctl'):
            return None
        try:
            out = self.ejecutar([
                'busctl', '--user', 'get-property',
                f'org.mpris.MediaPlayer2.{player}',
                '/org/mpris/MediaPlayer2',
                'org.mpris.MediaPlayer2.Player',
                prop,
            ]).strip()
            if out == 'b true':
                return True
            if out == 'b false':
                return False
        except Exception:
            pass
        return None

    def controlar_detallado(self, accion: str) -> dict:
        """Ejecuta una acción multimedia ('previous', 'play-pause', 'next') con respaldo de salto ±10s si el navegador bloquea pista."""
        if accion not in ('previous', 'play-pause', 'next'):
            raise ValueError('Acción multimedia no válida.')
        if self.sistema == 'Linux':
            vivos = []
            try:
                vivos = [p.strip() for p in self.ejecutar(['playerctl', '-l']).splitlines() if p.strip()][:8]
            except Exception:
                vivos = []
            candidatos: list[str] = []
            if self._ultimo_player and (not vivos or self._ultimo_player in vivos):
                candidatos.append(self._ultimo_player)
            for p in vivos:
                if p not in candidatos:
                    candidatos.append(p)

            # 1) Intentar cambio de pista nativo cuando el reproductor sí lo soporta
            sin_pista_nav: list[str] = []
            for p in candidatos:
                if accion in ('next', 'previous'):
                    prop = 'CanGoNext' if accion == 'next' else 'CanGoPrevious'
                    puede = self._mpris_flag(p, prop)
                    if puede is False:
                        sin_pista_nav.append(p)
                        continue
                try:
                    self.ejecutar(['playerctl', '--player', p, accion])
                    return {'ok': True, 'modo': 'track'}
                except Exception:
                    continue

            # 2) Si el navegador (ej. Firefox en video suelto sin extensión cargada) reporta CanGoNext/Previous=false,
            # usar salto rápido de ±10 s (CanSeek=true) para que los botones siempre respondan al instante.
            if accion in ('next', 'previous') and sin_pista_nav:
                for p in sin_pista_nav:
                    if self._mpris_flag(p, 'CanSeek') is False:
                        continue
                    despl = '10+' if accion == 'next' else '10-'
                    try:
                        self.ejecutar(['playerctl', '--player', p, 'position', despl])
                        verbo = 'Avanzó 10 s' if accion == 'next' else 'Retrocedió 10 s'
                        es_nav = any(k in p.casefold() for k in ('firefox', 'chrom', 'brave', 'edge'))
                        hint = f'{verbo} · activa la extensión Taki YT para cambiar de video' if es_nav else verbo
                        return {'ok': True, 'modo': 'seek', 'aviso': hint}
                    except Exception:
                        continue

            try:
                self.ejecutar(['playerctl', accion])
                return {'ok': True, 'modo': 'track'}
            except Exception:
                return {'ok': False, 'modo': 'none'}
        if self.sistema == 'Windows':
            try:
                import ctypes
                vk = {'previous': 0xB1, 'play-pause': 0xB3, 'next': 0xB0}[accion]
                ctypes.windll.user32.keybd_event(vk, 0, 0, 0)
                ctypes.windll.user32.keybd_event(vk, 0, 2, 0)
                return {'ok': True, 'modo': 'track'}
            except Exception:
                return {'ok': False, 'modo': 'none'}
        return {'ok': False, 'modo': 'none'}

    def controlar(self, accion: str) -> bool:
        """Ejecuta una acción multimedia básica ('previous', 'play-pause', 'next')."""
        return bool(self.controlar_detallado(accion).get('ok'))

    @classmethod
    async def leer_windows(cls, manager, playing):
        """Public metadata-only API, also usable without thumbnail WinRT modules."""
        pista, _ = await cls._leer_windows_datos(manager, playing)
        return pista

    @classmethod
    async def _leer_windows_datos(cls, manager, playing):
        candidatas, thumbnails = [], {}
        for session in list(manager.get_sessions())[:8]:
            try:
                info = session.get_playback_info()
                if info.playback_status != playing:
                    continue
                props = await session.try_get_media_properties_async()
                estado = 'Paused' if getattr(playing, 'name', '').upper() == 'PAUSED' or playing == 5 else 'Playing'
                duracion, posicion, observado = None, None, None
                velocidad = _positivo(getattr(info, 'playback_rate', None), cero=False) or 1.0
                try:
                    timeline = session.get_timeline_properties()
                    inicio = timeline.start_time.total_seconds()
                    duracion = _positivo(timeline.end_time.total_seconds() - inicio, cero=False)
                    posicion = _positivo(timeline.position.total_seconds() - inicio)
                    if posicion is not None:
                        ahora = time.time()
                        fecha = getattr(timeline, 'last_updated_time', None)
                        try: publicado = _positivo(fecha.timestamp(), cero=False) if fecha else None
                        except Exception: publicado = None
                        if estado == 'Playing' and publicado is not None:
                            posicion += max(0.0, ahora - publicado) * velocidad
                        if duracion is not None: posicion = min(posicion, duracion)
                        observado = ahora
                except Exception:
                    pass  # Some apps publish metadata but have no timeline support.
                pista = Pista(str(props.title or '')[:250], str(props.artist or '')[:250],
                              str(session.source_app_user_model_id), estado, str(props.album_title or '')[:250],
                              duracion, posicion, observado, velocidad)
                candidatas.append((pista, ''))
                thumbnails[pista.clave] = getattr(props, 'thumbnail', None)
            except Exception:
                continue
        pista = cls._elegir_pista(candidatas)
        return pista, thumbnails.get(pista.clave) if pista else None

    @classmethod
    async def _thumbnail_windows(cls, thumbnail):
        # Optional WinRT projection; all stream work stays on the metadata worker.
        try:
            from winrt.windows.storage.streams import DataReader
            stream = await thumbnail.open_read_async()
            reader = None
            try:
                if not 0 < stream.size <= _MAX_PORTADA:
                    return None
                reader = DataReader(stream)
                loaded = await reader.load_async(int(stream.size))
                if loaded != stream.size:
                    return None
                raw = bytearray(loaded)
                reader.read_bytes(raw)
                return cls._validar_portada(bytes(raw))
            finally:
                if reader is not None:
                    reader.close()  # DataReader owns and closes its stream.
                else:
                    stream.close()
        except Exception:
            return None

    @staticmethod
    def proceso_windows(app_id):
        app_id = app_id.casefold()
        for fragmento, proceso in (('spotify', 'spotify.exe'), ('microsoftedge', 'msedge.exe'),
                                  ('msedge', 'msedge.exe'), ('chrome', 'chrome.exe'),
                                  ('firefox', 'firefox.exe'), ('brave', 'brave.exe'),
                                  ('vlc', 'vlc.exe'), ('musicbee', 'musicbee.exe')):
            if fragmento in app_id:return proceso
        return None

    def _controles_pulse(self, pista):
        player = pista.reproductor.casefold().split('.')[0]
        procesos = {
            'spotify': {'spotify'},
            'firefox': {'firefox', 'firefox-bin', 'librewolf', 'zen', 'zen-bin'},
            'chromium': {'chromium', 'chrome', 'google-chrome', 'brave', 'brave-browser', 'vivaldi', 'vivaldi-bin', 'msedge', 'opera'},
            'chrome': {'chrome', 'google-chrome', 'chromium'},
            'brave': {'brave', 'brave-browser'},
            'vivaldi': {'vivaldi', 'vivaldi-bin'},
            'opera': {'opera'},
            'vlc': {'vlc'},
            'msedge': {'msedge', 'microsoft-edge'},
        }
        permitidos = procesos.get(player)
        if permitidos is None:return []
        def entradas():
            return json.loads(self.ejecutar(['pactl', '-f', 'json', 'list', 'sink-inputs']))
        def identidad(props):
            return (
                str(props.get('application.process.binary', '')).casefold(),
                str(props.get('application.process.id', '')),
                str(props.get('object.serial', '')),
            )
        controles = []
        for entrada in entradas():
            props = entrada.get('properties', {})
            if props.get('application.process.binary', '').casefold() not in permitidos:
                continue
            if str(props.get('application.process.id', '')) == str(os.getpid()):continue
            idx = str(entrada['index'])
            canales = tuple(entrada['volume'])
            id_esperado = identidad(props)
            def leer(idx=idx, canales=canales, id_esperado=id_esperado):
                actual = next(item for item in entradas() if str(item['index']) == idx)
                if identidad(actual.get('properties', {})) != id_esperado:raise ValueError('Sesión reemplazada')
                return tuple(actual['volume'][ch]['value'] / 65536 for ch in canales)
            def escribir(valores, idx=idx):
                self.ejecutar(['pactl', 'set-sink-input-volume', idx, *[str(round(v * 65536)) for v in valores]])
            controles.append((leer, escribir))
        return controles

    @contextmanager
    def pausar_temporal(self, pista):
        """Pausa temporalmente el reproductor activo y lo reanuda al terminar (solo si seguía pausado)."""
        if not pista or not getattr(pista, 'reproductor', '') or getattr(pista, 'estado', '') != 'Playing':
            yield False
            return
        if self.sistema == 'Linux':
            pausado = False
            try:
                self.ejecutar(['playerctl', '--player', pista.reproductor, 'pause'])
                pausado = True
            except Exception:
                pausado = False
            if not pausado:
                with self.atenuar(pista, 10) as ok:
                    yield ok
                return
            try:
                yield True
            finally:
                try:
                    st = self.ejecutar(['playerctl', '--player', pista.reproductor, 'status']).strip()
                    if st == 'Paused':
                        self.ejecutar(['playerctl', '--player', pista.reproductor, 'play'])
                except Exception:
                    pass
            return
        # En otros sistemas, respaldo seguro atenuando al 10%
        with self.atenuar(pista, 10) as ok:
            yield ok

    @contextmanager
    def atenuar(self, pista, porcentaje):
        if porcentaje <= 0:
            with self.pausar_temporal(pista) as ok:
                yield ok
            return
        if self.sistema == 'Windows':
            # Core Audio objetos y COM se usan y liberan en este mismo hilo.
            import ctypes
            # comtypes inicializa el hilo que lo importa; debe coincidir con WinRT (MTA).
            if 'comtypes' not in sys.modules:
                sys.coinit_flags = 0
            ole = ctypes.windll.ole32
            result = ole.CoInitializeEx(None, 0)
            inicializado = result in (0, 1)
            try:
                try:
                    from pycaw.pycaw import AudioUtilities
                except ImportError:
                    yield False
                    return
                proceso = self.proceso_windows(pista.reproductor)
                controles = []
                if proceso:
                    for session in AudioUtilities.GetAllSessions():
                        try:
                            if session.Process and session.Process.pid != os.getpid() and session.Process.name().casefold() == proceso:
                                volume = session.SimpleAudioVolume
                                controles.append((volume.GetMasterVolume, lambda v, volume=volume:volume.SetMasterVolume(v, None)))
                        except Exception:
                            continue
                with volumen_temporal(controles, porcentaje / 100) as ok:yield ok
            finally:
                if inicializado:ole.CoUninitialize()
            return
        if self.sistema == 'Linux':
            base = ['playerctl', '--player', pista.reproductor, 'volume']
            controles = []
            try:
                float(self.ejecutar(base))
                controles = [(lambda:float(self.ejecutar(base)), lambda v:self.ejecutar([*base, str(v)]))]
            except Exception:
                pass
            with volumen_temporal(controles, porcentaje / 100) as ok:
                if ok:
                    yield True
                    return
            # Algunos navegadores publican Volume pero rechazan su escritura.
            try:controles = self._controles_pulse(pista)
            except Exception:controles = []
            with volumen_temporal(controles, porcentaje / 100) as ok:yield ok
            return
        yield False


class MonitorMusica:
    """Caché visual bajo demanda; sin IA, audio ni consultas simultáneas."""
    def __init__(self, reproductores):
        import threading
        self.reproductores = reproductores
        self._lock = threading.Lock()
        self._thread = None
        self._cerrado = False
        self._pista = None
        self._proxima = 0.0

    def consultar(self):
        import threading
        import time
        with self._lock:
            if not self._cerrado and time.monotonic() >= self._proxima and not (self._thread and self._thread.is_alive()):
                self._proxima = time.monotonic() + 0.25
                self._thread = threading.Thread(target=self._leer,daemon=True,name='taki-musica-visual')
                self._thread.start()
            return {'pista':dict(self._pista) if self._pista else None}

    def _leer(self):
        try:
            try:
                pista = self.reproductores.actual(incluir_pausado=True)
            except TypeError:
                pista = self.reproductores.actual()
        except Exception:
            pista = None
        if pista and pista.es_anuncio:
            return
        dato = pista.serializar() if pista else None
        if dato is not None:
            if hasattr(self.reproductores, '_portada_de_pista'):
                portada = self.reproductores._portada_de_pista(pista)
            else:
                portada = self.reproductores.portada_local() if hasattr(self.reproductores, 'portada_local') else None
            dato['portada_rev'] = portada[2] if portada else ''
        with self._lock:
            if not self._cerrado:
                self._pista = dato

    def forzar_refresco(self):
        with self._lock:
            self._proxima = 0.0

    def cerrar(self):
        with self._lock:
            self._cerrado = True
            self._pista = None


class MonitorEspectro:
    """Espectro de 12 bandas en tiempo real desde el monitor de salida (0% CPU si no se consulta)."""
    def __init__(self, sistema=None):
        import threading
        self.sistema = sistema or platform.system()
        self._lock = threading.Lock()
        self._thread = None
        self._proc = None
        self._cerrado = False
        self._ultimo_pedido = 0.0
        self._activo = False
        self._bandas = [0.0] * 12
        self._beat = 0.0

    def consultar(self):
        import shutil
        import threading
        import time
        ahora = time.monotonic()
        with self._lock:
            if self._cerrado:
                return {'activo': False, 'bandas': [0.0] * 12, 'beat': 0.0}
            self._ultimo_pedido = ahora
            if (self.sistema == 'Linux' and shutil.which('parec') and shutil.which('pactl')
                    and not (self._thread and self._thread.is_alive())):
                self._thread = threading.Thread(target=self._bucle, daemon=True, name='taki-espectro')
                self._thread.start()
            return {
                'activo': self._activo,
                'bandas': list(self._bandas),
                'beat': round(self._beat, 3),
            }

    def _bucle(self):
        import time
        import numpy as np

        try:
            sink = subprocess.check_output(['pactl', 'get-default-sink'], text=True, timeout=2).strip()
            if not sink:
                return
            device = f'{sink}.monitor'
            proc = subprocess.Popen(
                ['parec', '--device', device, '--format=float32le', '--rate=16000', '--channels=1', '--latency-msec=20'],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
        except Exception:
            return

        with self._lock:
            if self._cerrado:
                try:
                    proc.terminate()
                except Exception:
                    pass
                return
            self._proc = proc
            self._activo = True

        n_samples = 512  # ~32 ms por cuadro (~31 Hz FFT reales, interpolados a 144 fps en UI)
        n_bytes = n_samples * 4
        ventana = np.hanning(n_samples).astype(np.float32)
        freqs = np.fft.rfftfreq(n_samples, 1.0 / 16000.0)
        bordes = np.geomspace(50.0, 7200.0, 13)
        mascaras = [(freqs >= a) & (freqs < b) for a, b in zip(bordes[:-1], bordes[1:])]
        # Compensación suave para agudos + disposición orgánica centrada (graves al centro, agudos a los lados)
        pesos = [1.0, 1.05, 1.15, 1.25, 1.35, 1.45, 1.6, 1.75, 1.9, 2.1, 2.3, 2.5]
        orden = [10, 8, 6, 4, 2, 0, 1, 3, 5, 7, 9, 11]
        suave = [0.0] * 12
        pico_agc = 0.25
        beat_suave = 0.0

        try:
            while True:
                with self._lock:
                    if self._cerrado or (time.monotonic() - self._ultimo_pedido) > 2.5:
                        break
                raw = proc.stdout.read(n_bytes) if proc.stdout else b''
                if not raw or len(raw) < n_bytes:
                    break
                sig = np.frombuffer(raw, dtype=np.float32)
                spec = np.abs(np.fft.rfft(sig * ventana))
                crudas = []
                for idx, m in enumerate(mascaras):
                    val = float(np.mean(spec[m])) if np.any(m) else 0.0
                    crudas.append(math.log1p(val * 1.15) * pesos[idx])
                max_frame = max(crudas) if crudas else 0.0
                pico_agc = max(0.18, pico_agc * 0.965, max_frame)
                norm = [min(1.0, c / pico_agc) if max_frame > 0.025 else 0.0 for c in crudas]
                distribuidas = [norm[i] for i in orden]
                for i in range(12):
                    objetivo = distribuidas[i]
                    factor = 0.62 if objetivo > suave[i] else 0.34
                    suave[i] = suave[i] + (objetivo - suave[i]) * factor
                beat_obj = min(1.0, (norm[0] * 0.55 + norm[1] * 0.45) * 1.15)
                beat_suave = beat_suave + (beat_obj - beat_suave) * (0.65 if beat_obj > beat_suave else 0.28)
                with self._lock:
                    self._bandas = [round(v, 3) for v in suave]
                    self._beat = beat_suave
        except Exception:
            pass
        finally:
            try:
                proc.terminate()
                proc.wait(timeout=1.5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
            with self._lock:
                self._proc = None
                self._activo = False
                self._bandas = [0.0] * 12
                self._beat = 0.0

    def cerrar(self):
        with self._lock:
            self._cerrado = True
            proc = self._proc
            self._proc = None
            self._activo = False
        if proc is not None:
            try:
                proc.terminate()
            except Exception:
                pass
