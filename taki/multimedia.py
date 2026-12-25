"""YouTube y catálogo musical: corrección fonética, verificación oficial y reproducción segura."""
from __future__ import annotations
import difflib
import json
import math
import os
import platform
import re
import shutil
import subprocess
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from typing import Callable


_STOPWORDS_MUSICA = frozenset({
    'de', 'del', 'la', 'el', 'los', 'las', 'un', 'una', 'unos', 'unas',
    'con', 'por', 'para', 'en', 'y', 'e', 'o', 'u', 'a', 'al', 'x', 'vs',
    'ft', 'feat', 'featuring', 'the', 'of', 'and', 'in', 'on', 'to', 'by',
    'cancion', 'tema', 'rolita', 'rola', 'musica', 'video', 'oficial',
    'official', 'audio', 'music', 'hd', '4k', 'hq', 'mv', 'session',
    'pon', 'ponme', 'reproduce', 'quiero', 'escuchar', 'algo', 'esta', 'este',
})

_NO_MUSICAL_RE = re.compile(
    r'\b(?:'
    r'tutorial|curso|documental|resumen|podcast|entrevista|gameplay|walkthrough|'
    r'tr[aá]iler|receta|noticias|clase|review|unboxing|highlights|partido|goles|'
    r'cap[ií]tulo|episodio|pel[ií]cula|conferencia|charla|vlog|stream|directo|'
    r'c[oó]mo\s+hacer|explicaci[oó]n|gu[ií]a|noticias|ted\s+talk|programa\s+completo'
    r')\b',
    re.I,
)

_RELLENO_MUSICAL_RE = re.compile(
    r'^\s*(?:'
    r'(?:pon(?:me)?|reproduce|reproducir|quiero\s+escuchar)\s+|'
    r'(?:la\s+)?(?:canci[oó]n|rola|rolita|pista|sesi[oó]n)\s+(?:de\s+)?|'
    r'el\s+(?:tema|video|v[ií]deo)\s+(?:de\s+)?|'
    r'(?:algo|m[uú]sica|canciones|un\s+tema|una\s+canci[oó]n|una\s+rola)\s+de\s+|'
    r'la\s+(?=(?:bizarrap|bzrp)\b)'
    r')+',
    re.I,
)

_CORRECCIONES_FONETICAS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r'\b(?:visorab|visarrap|bizarap|bisarap|bisarrap|bissarrap|visarap|bizzarrap|bizarra|visar\s*rap|biza\s*rap)\b', re.I), 'Bizarrap'),
    (re.compile(r'\b(?:be\s+zeta\s+erre\s+pe|bzr\s*p|b\s*z\s*r\s*p)\b', re.I), 'BZRP'),
    (re.compile(r'\b(?:albaro|alvaro)\s+d[ií]a[sz]\b', re.I), 'Álvaro Díaz'),
    (re.compile(r'\b(?:rusoski|rusosky|rusovski|rusovsky|ruso\s*ski|ruso\s*sky|rusow?ski)\b', re.I), 'Rusowsky'),
    (re.compile(r'\b(?:lat[ií]n\s+maff?ia|lating\s+mafia)\b', re.I), 'Latin Mafia'),
    (re.compile(r'\b(?:duqui|duky|doogie|dooky)\b', re.I), 'Duki'),
    (re.compile(r'\b(?:quea|kea)\b', re.I), 'Khea'),
    (re.compile(r'\b(?:bad\s+boni|bad\s+bony|bat\s+boni|bad\s+buni|bad\s+bani|bad\s+bany)\b', re.I), 'Bad Bunny'),
    (re.compile(r'\b(?:feiz|fercho|ferxo)\b', re.I), 'Feid'),
    (re.compile(r'\b(?:rau|raw|rauw?)\s+alejandro\b', re.I), 'Rauw Alejandro'),
    (re.compile(r'\b(?:mike|mikel|maik|maikel)\s+t[oa]wers?\b', re.I), 'Myke Towers'),
    (re.compile(r'\b(?:yon|youn|jan|yung)\s+miko\b', re.I), 'Young Miko'),
    (re.compile(r'\b(?:natael|natana[eé]l)\s+cano\b', re.I), 'Natanael Cano'),
    (re.compile(r'\beladio\s+carrion\b', re.I), 'Eladio Carrión'),
    (re.compile(r'\b(?:kevedo|quebedo)\b', re.I), 'Quevedo'),
    (re.compile(r'\bcatriel\b', re.I), 'CA7RIEL'),
    (re.compile(r'\b(?:de\s+wiken|the\s+weekend|de\s+weekend|the\s+wikend)\b', re.I), 'The Weeknd'),
    (re.compile(r'\b(?:bili|billy|billie)\s+(?:eilish|ailish|eyelish|eylish)\b', re.I), 'Billie Eilish'),
    (re.compile(r'\b(?:fran|frank)\s+(?:oushan|oshan)\b', re.I), 'Frank Ocean'),
    (re.compile(r'\b(?:trabis|travis)\s+(?:escot|scot)\b', re.I), 'Travis Scott'),
    (re.compile(r'\b(?:kendrik|kendrick)\s+lamar\b', re.I), 'Kendrick Lamar'),
    (re.compile(r'\b(?:artic|arctic)\s+(?:monkis|monkeis)\b', re.I), 'Arctic Monkeys'),
    (re.compile(r'\b(?:teim|tame)\s+impala\b', re.I), 'Tame Impala'),
    (re.compile(r'\b(?:daf|daft)\s+(?:ponk|pank)\b', re.I), 'Daft Punk'),
    (re.compile(r'\b(?:yunior|junior)\s+hache\b', re.I), 'Junior H'),
    (re.compile(r'\b(?:se\s+tangana|c\s+tangana)\b', re.I), 'C. Tangana'),
)

_VARIANTES_CONTROLADAS: dict[str, re.Pattern[str]] = {
    'shorts': re.compile(r'(?:/shorts/|#shorts?\b|\bshorts?\b)', re.I),
    'reaccion': re.compile(r'\b(?:reacci[oó]n|reaccionando|reaction|reacts?\s+to)\b', re.I),
    'karaoke': re.compile(r'\b(?:karaoke|backing\s+track|pista\s+musical)\b', re.I),
    'slowed': re.compile(r'\b(?:slowed|reverb|sped\s+up|speed\s+up|nightcore|8d\s*audio|\b8d\b)\b', re.I),
    'loop': re.compile(r'\b(?:1\s*hour|1\s*hora|10\s*hours?|10\s*horas?|\bloop\b|extended\s+version)\b', re.I),
    'cover': re.compile(r'\b(?:cover|parodia|parody|tiktok|fancam|amv|gmv|chipmunks|alvin|ai\s+cover|ia\s+cover)\b', re.I),
    'instrumental': re.compile(r'\b(?:instrumental|piano\s+tutorial|guitar\s+tutorial|acordes|chords)\b', re.I),
    'en_vivo': re.compile(r'\b(?:en\s+vivo|\blive\b|concierto|concert|festival|tiny\s+desk|unplugged)\b', re.I),
    'acustico': re.compile(r'\b(?:ac[uú]stic[oa]|acoustic)\b', re.I),
    'letra': re.compile(r'\b(?:letra|lyrics?)\b', re.I),
    'remix': re.compile(r'\bremix\b', re.I),
}

_PENALIZACION_VARIANTE: dict[str, float] = {
    'shorts': 65.0,
    'reaccion': 65.0,
    'karaoke': 55.0,
    'slowed': 52.0,
    'loop': 52.0,
    'cover': 45.0,
    'instrumental': 40.0,
    'en_vivo': 16.0,
    'acustico': 12.0,
    'letra': 9.0,
    'remix': 12.0,
}

_OFICIAL_TITULO_RE = re.compile(
    r'\b(?:official\s+(?:music\s+)?video|v[ií]deo\s+oficial|official\s+audio|audio\s+oficial|'
    r'official\s+visualizer|visualizer|bzrp\s+music\s+sessions|music\s+sessions)\b',
    re.I,
)

_BASURA_CATALOGO_RE = re.compile(
    r'\b(?:karaoke|originally\s+perf\w*\s+by|tribute\s+to|backing\s+track|lullaby|'
    r'music\s+box|8-?bit|ringtone|piano\s+cover|cover\s+version|instrumental\s+version)\b',
    re.I,
)


def _norm_sin_acentos(texto: str) -> str:
    nfd = unicodedata.normalize('NFD', texto or '')
    sin = ''.join(ch for ch in nfd if unicodedata.category(ch) != 'Mn')
    return ' '.join(re.sub(r'[^a-z0-9\s]', ' ', sin.lower()).split())


def _tokens_clave(texto: str) -> set[str]:
    return {
        tok for tok in _norm_sin_acentos(texto).split()
        if len(tok) >= 2 and tok not in _STOPWORDS_MUSICA
    }


def _parsear_artistas_favoritos(artistas_favoritos: str) -> list[str]:
    if not artistas_favoritos:
        return []
    partes = re.split(r'[,;\n/|]+', artistas_favoritos)
    limpios: list[str] = []
    vistos: set[str] = set()
    for parte in partes:
        nombre = ' '.join(parte.strip().split())
        clave = _norm_sin_acentos(nombre)
        if len(clave) >= 3 and clave not in vistos:
            vistos.add(clave)
            limpios.append(nombre)
    return limpios


def _es_consulta_no_musical(consulta: str) -> bool:
    return bool(_NO_MUSICAL_RE.search(consulta or ''))


def corregir_fonetica_musical(
    texto: str,
    artistas_favoritos: str = '',
    quitar_relleno: bool = False,
) -> str:
    """Corrige errores fonéticos frecuentes de dictado de voz en artistas y canciones."""
    salida = ' '.join((texto or '').strip().split())
    if not salida:
        return ''

    for patron, reemplazo in _CORRECCIONES_FONETICAS:
        salida = patron.sub(reemplazo, salida)

    # Caso muy frecuente de Whisper en español: "Bizarrap de qué hay" -> "Bizarrap Khea"
    if re.search(r'\b(?:bizarrap|bzrp)\b', salida, re.I):
        salida = re.sub(r'\b(?:de\s+)?qu[eé]\s+hay\b', 'Khea', salida, flags=re.I)

    # Coincidencia difusa segura contra los artistas favoritos del usuario
    favoritos = _parsear_artistas_favoritos(artistas_favoritos)
    if favoritos:
        palabras = salida.split()
        for fav in favoritos:
            fav_norm = _norm_sin_acentos(fav)
            fav_palabras = fav_norm.split()
            n = len(fav_palabras)
            if not (1 <= n <= 3) or len(fav_norm) < 4 or len(palabras) < n:
                continue
            i = 0
            while i <= len(palabras) - n:
                ventana_raw = ' '.join(palabras[i:i + n])
                ventana_norm = _norm_sin_acentos(ventana_raw)
                if not ventana_norm:
                    i += 1
                    continue
                if ventana_norm == fav_norm:
                    palabras[i:i + n] = fav.split()
                    i += len(fav.split())
                    continue
                if n == 1 and (len(ventana_norm) < 4 or ventana_norm in _STOPWORDS_MUSICA):
                    i += 1
                    continue
                ratio = difflib.SequenceMatcher(None, ventana_norm, fav_norm).ratio()
                if ratio >= 0.80:
                    palabras[i:i + n] = fav.split()
                    i += len(fav.split())
                else:
                    i += 1
        salida = ' '.join(palabras)

    if quitar_relleno:
        limpia = _RELLENO_MUSICAL_RE.sub('', salida).strip()
        if limpia:
            salida = limpia

    return ' '.join(salida.split())


def _http_get_json(url: str, timeout: float = 3.5) -> dict:
    req = urllib.request.Request(
        url,
        headers={
            'User-Agent': 'Taki/1.0 (MusicCatalog)',
            'Accept': 'application/json',
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read(400_000).decode('utf-8', errors='replace'))


def _buscar_deezer(consulta: str, limite: int = 10, timeout: float = 3.0) -> list[dict]:
    url = 'https://api.deezer.com/search?' + urllib.parse.urlencode({'q': consulta, 'limit': limite})
    datos = _http_get_json(url, timeout=timeout)
    salida: list[dict] = []
    for item in datos.get('data', []) if isinstance(datos, dict) else []:
        if not isinstance(item, dict):
            continue
        titulo = str(item.get('title') or '').strip()
        artista = str((item.get('artist') or {}).get('name') or '').strip()
        album = str((item.get('album') or {}).get('title') or '').strip()
        if not titulo or not artista:
            continue
        salida.append({
            'titulo': titulo,
            'artista': artista,
            'album': album,
            'anio': '',
            'duracion_s': int(item.get('duration') or 0),
            'rank': int(item.get('rank') or 0),
            'fuente': 'deezer',
        })
    return salida


def _buscar_itunes(consulta: str, limite: int = 10, timeout: float = 3.0) -> list[dict]:
    url = 'https://itunes.apple.com/search?' + urllib.parse.urlencode({
        'term': consulta,
        'entity': 'song',
        'limit': limite,
        'country': 'MX',
    })
    datos = _http_get_json(url, timeout=timeout)
    salida: list[dict] = []
    for item in datos.get('results', []) if isinstance(datos, dict) else []:
        if not isinstance(item, dict):
            continue
        titulo = str(item.get('trackName') or '').strip()
        artista = str(item.get('artistName') or '').strip()
        album = str(item.get('collectionName') or '').strip()
        fecha = str(item.get('releaseDate') or '')
        anio = fecha[:4] if len(fecha) >= 4 and fecha[:4].isdigit() else ''
        if not titulo or not artista:
            continue
        salida.append({
            'titulo': titulo,
            'artista': artista,
            'album': album,
            'anio': anio,
            'duracion_s': int((item.get('trackTimeMillis') or 0) // 1000),
            'rank': 0,
            'fuente': 'itunes',
        })
    return salida


def _puntuar_pista_catalogo(pista: dict, consulta: str, favoritos_norm: list[str]) -> float:
    titulo = pista.get('titulo', '')
    artista = pista.get('artista', '')
    combinado = f'{artista} {titulo}'
    q_norm = _norm_sin_acentos(consulta)
    t_norm = _norm_sin_acentos(titulo)
    a_norm = _norm_sin_acentos(artista)

    q_tokens = _tokens_clave(consulta)
    t_tokens = _tokens_clave(titulo)
    a_tokens = _tokens_clave(artista)
    c_tokens = t_tokens | a_tokens

    score = 0.0
    if q_tokens and c_tokens:
        coinc = len(q_tokens & c_tokens)
        cobertura = coinc / len(q_tokens)
        score += cobertura * 45.0
        if q_tokens & t_tokens:
            score += 14.0
        if q_tokens & a_tokens:
            score += 12.0
    if q_norm and t_norm == q_norm:
        score += 24.0
    elif q_norm and (q_norm in t_norm or t_norm in q_norm):
        score += 10.0
    if q_norm and a_norm and (a_norm in q_norm):
        score += 8.0

    # Popularidad de Deezer (ayuda a preferir la canción oficial frente a covers oscuros)
    rank = int(pista.get('rank') or 0)
    if rank > 0:
        score += min(15.0, math.log10(max(rank, 10)) * 2.5)

    # Prioridad a los artistas favoritos configurados por el usuario
    if any(fav == a_norm or fav in a_norm or a_norm in fav for fav in favoritos_norm):
        score += 18.0

    # Penalizar versiones derivadas si el usuario no las pidió
    q_low = (consulta or '').lower()
    for nombre_var in ('karaoke', 'cover', 'slowed', 'instrumental', 'en_vivo', 'acustico', 'remix'):
        patron = _VARIANTES_CONTROLADAS[nombre_var]
        if patron.search(combinado) and not patron.search(q_low):
            if nombre_var in ('karaoke', 'cover', 'slowed', 'instrumental'):
                score -= 45.0
            elif nombre_var == 'remix':
                score -= 5.0
            else:
                score -= 10.0

    if _BASURA_CATALOGO_RE.search(f"{combinado} {pista.get('album', '')}") and not _BASURA_CATALOGO_RE.search(q_low):
        score -= 60.0

    return round(score, 2)


def buscar_catalogo_musical(
    consulta: str,
    artistas_favoritos: str = '',
    limite: int = 5,
) -> list[dict]:
    """Consulta catálogos musicales públicos (Deezer / iTunes) para verificar canción y artista reales."""
    consulta_limpia = corregir_fonetica_musical(consulta, artistas_favoritos=artistas_favoritos, quitar_relleno=True)
    if not consulta_limpia:
        return []

    candidatos: list[dict] = []
    try:
        candidatos.extend(_buscar_deezer(consulta_limpia, limite=max(8, limite * 2)))
    except Exception:
        pass

    if len(candidatos) < 2:
        try:
            candidatos.extend(_buscar_itunes(consulta_limpia, limite=max(8, limite * 2)))
        except Exception:
            pass

    if not candidatos:
        return []

    favoritos_norm = [_norm_sin_acentos(f) for f in _parsear_artistas_favoritos(artistas_favoritos)]
    dedup: dict[tuple[str, str], dict] = {}
    for pista in candidatos:
        score = _puntuar_pista_catalogo(pista, consulta_limpia, favoritos_norm)
        if score < 10.0:
            continue
        pista_con_score = {**pista, 'score': score}
        clave = (_norm_sin_acentos(pista['artista']), _norm_sin_acentos(pista['titulo']))
        prev = dedup.get(clave)
        if prev is None or pista_con_score['score'] > prev['score']:
            dedup[clave] = pista_con_score

    ordenados = sorted(dedup.values(), key=lambda x: x['score'], reverse=True)
    return ordenados[:max(1, limite)]


def formatear_catalogo_musical(
    consulta: str,
    artistas_favoritos: str = '',
    limite: int = 5,
) -> str:
    """Devuelve texto legible con canciones verificadas del catálogo musical."""
    corregida = corregir_fonetica_musical(consulta, artistas_favoritos=artistas_favoritos, quitar_relleno=True)
    pistas = buscar_catalogo_musical(corregida, artistas_favoritos=artistas_favoritos, limite=limite)
    if not pistas:
        return f'No encontré coincidencias exactas en el catálogo musical para "{consulta}".'
    lineas = [f'Coincidencias verificadas en catálogo musical para "{corregida}":']
    for idx, p in enumerate(pistas, 1):
        extras: list[str] = []
        if p.get('album'):
            extras.append(f"Álbum: {p['album']}")
        if p.get('anio'):
            extras.append(p['anio'])
        dur = int(p.get('duracion_s') or 0)
        if dur > 0:
            extras.append(f'{dur // 60}:{dur % 60:02d}')
        suf = f" ({' · '.join(extras)})" if extras else ''
        lineas.append(f"{idx}. {p['artista']} - {p['titulo']}{suf}")
    return '\n'.join(lineas)


def _es_consulta_solo_artista(consulta: str, item_catalogo: dict) -> bool:
    q_tokens = _tokens_clave(consulta)
    a_tokens = _tokens_clave(item_catalogo.get('artista', ''))
    return bool(q_tokens) and q_tokens.issubset(a_tokens)


def _parsear_duracion_segundos(texto: str) -> int:
    if not texto:
        return 0
    partes = [p for p in str(texto).strip().split(':') if p.isdigit()]
    if not partes:
        return 0
    total = 0
    for parte in partes:
        total = total * 60 + int(parte)
    return total


def _parsear_vistas(texto: str) -> int:
    digitos = re.sub(r'[^\d]', '', str(texto or ''))
    return int(digitos) if digitos else 0


def _buscar_videos_ddgs(busqueda: str, max_results: int = 8) -> list[dict]:
    candidatos: list[dict] = []
    try:
        from ddgs import DDGS
        resultados = DDGS(timeout=5).videos(f'{busqueda} site:youtube.com', max_results=max_results)
        for resultado in resultados or []:
            if not isinstance(resultado, dict):
                continue
            url_valida = ''
            identifier = None
            for clave in ('content', 'url', 'href'):
                val = str(resultado.get(clave, ''))
                identifier = id_youtube(val)
                if identifier:
                    url_valida = val
                    break
            if not identifier:
                continue
            stats = resultado.get('statistics') if isinstance(resultado.get('statistics'), dict) else {}
            candidatos.append({
                'id': identifier,
                'url': url_valida,
                'title': str(resultado.get('title') or busqueda).strip(),
                'channel': str(resultado.get('uploader') or resultado.get('publisher') or '').strip(),
                'duration_s': _parsear_duracion_segundos(str(resultado.get('duration') or '')),
                'views': int(stats.get('viewCount') or 0) if str(stats.get('viewCount') or '').isdigit() else 0,
                'verified_artist': False,
                'verified_channel': False,
            })
    except Exception:
        pass
    return candidatos


def _extraer_yt_initial_data(html: str) -> dict | None:
    decoder = json.JSONDecoder()
    for marcador in ('var ytInitialData =', 'window["ytInitialData"] =', 'ytInitialData ='):
        pos = html.find(marcador)
        if pos < 0:
            continue
        brace = html.find('{', pos + len(marcador))
        if brace < 0:
            continue
        try:
            obj, _ = decoder.raw_decode(html, brace)
            if isinstance(obj, dict):
                return obj
        except ValueError:
            continue
    return None


def _buscar_videos_youtube_publico(busqueda: str, max_results: int = 10, timeout: float = 5.0) -> list[dict]:
    """Lee resultados públicos de YouTube (título, canal oficial, insignia de artista, duración y vistas)."""
    url = 'https://www.youtube.com/results?' + urllib.parse.urlencode({'search_query': busqueda})
    req = urllib.request.Request(
        url,
        headers={
            'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36',
            'Accept-Language': 'es-MX,es;q=0.9,en;q=0.8',
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            html = resp.read(2_600_000).decode('utf-8', errors='replace')
    except Exception:
        return []

    datos = _extraer_yt_initial_data(html)
    if not datos:
        return []

    secciones = (
        datos.get('contents', {})
        .get('twoColumnSearchResultsRenderer', {})
        .get('primaryContents', {})
        .get('sectionListRenderer', {})
        .get('contents', [])
    )
    candidatos: list[dict] = []
    vistos: set[str] = set()
    for seccion in secciones:
        items = (seccion.get('itemSectionRenderer') or {}).get('contents') or []
        for item in items:
            vr = item.get('videoRenderer')
            if not isinstance(vr, dict):
                continue
            vid = str(vr.get('videoId') or '')
            if not re.fullmatch(r'[A-Za-z0-9_-]{11}', vid) or vid in vistos:
                continue
            vistos.add(vid)
            titulo = ''.join(r.get('text', '') for r in (vr.get('title') or {}).get('runs', [])).strip()
            canal = ''.join(r.get('text', '') for r in (vr.get('ownerText') or {}).get('runs', [])).strip()
            if not canal:
                canal = ''.join(r.get('text', '') for r in (vr.get('longBylineText') or {}).get('runs', [])).strip()
            dur_txt = str((vr.get('lengthText') or {}).get('simpleText') or '')
            vistas_txt = str((vr.get('viewCountText') or {}).get('simpleText') or '')
            badges = {
                str((b.get('metadataBadgeRenderer') or {}).get('style') or '')
                for b in (vr.get('ownerBadges') or [])
                if isinstance(b, dict)
            }
            candidatos.append({
                'id': vid,
                'url': f'https://www.youtube.com/watch?v={vid}',
                'title': titulo or busqueda,
                'channel': canal,
                'duration_s': _parsear_duracion_segundos(dur_txt),
                'views': _parsear_vistas(vistas_txt),
                'verified_artist': 'BADGE_STYLE_TYPE_VERIFIED_ARTIST' in badges,
                'verified_channel': 'BADGE_STYLE_TYPE_VERIFIED' in badges,
            })
            if len(candidatos) >= max_results:
                return candidatos
    return candidatos


def puntuar_candidato_youtube(
    candidato: dict,
    consulta: str,
    catalogo_top: dict | None = None,
    es_musica: bool = True,
) -> float:
    """Evalúa un video candidato de YouTube priorizando canales oficiales y descartando videos raros."""
    titulo = str(candidato.get('title') or '')
    canal = str(candidato.get('channel') or '')
    url = str(candidato.get('url') or '')
    texto_cand = f'{titulo} {canal}'
    texto_con_url = f'{texto_cand} {url}'

    objetivo = f"{catalogo_top['artista']} {catalogo_top['titulo']}" if catalogo_top else consulta
    q_tokens = _tokens_clave(objetivo) | _tokens_clave(consulta)
    c_tokens = _tokens_clave(texto_cand)

    score = 0.0
    if q_tokens and c_tokens:
        coinc = len(q_tokens & c_tokens)
        score += (coinc / len(q_tokens)) * 36.0
    if _norm_sin_acentos(consulta) and _norm_sin_acentos(consulta) in _norm_sin_acentos(titulo):
        score += 10.0

    # Autoridad del canal / artista oficial
    if es_musica:
        if candidato.get('verified_artist'):
            score += 26.0
        elif candidato.get('verified_channel'):
            score += 5.0
        canal_low = canal.lower()
        if canal_low.endswith(' - topic') or 'vevo' in canal_low:
            score += 18.0
        if catalogo_top:
            art_tokens = _tokens_clave(catalogo_top.get('artista', ''))
            canal_tokens = _tokens_clave(canal)
            if art_tokens and (art_tokens & canal_tokens):
                score += 16.0
        if _OFICIAL_TITULO_RE.search(titulo):
            score += 14.0

    # Popularidad como desempate
    views = int(candidato.get('views') or 0)
    if views > 0:
        score += min(12.0, math.log10(max(views, 1)) * 1.5)

    # Duración lógica para canciones (si el usuario no pidió loop/concierto/mix)
    dur = int(candidato.get('duration_s') or 0)
    q_low = (consulta or '').lower()
    pide_largo = bool(re.search(r'\b(?:1\s*hora|1\s*hour|loop|mix|album|[aá]lbum|completo|full|concierto|set|dj\s+set)\b', q_low))
    if es_musica and dur > 0 and not pide_largo:
        if 75 <= dur <= 480:
            score += 8.0
        elif dur < 50:
            score -= 38.0
        elif dur > 2400:
            score -= 55.0
        elif dur > 900:
            score -= 30.0

    # Penalizar variantes no pedidas (Shorts, reacciones, covers, karaoke, slowed, loops...)
    catalogo_titulo = str((catalogo_top or {}).get('titulo') or '')
    for nombre_var, patron in _VARIANTES_CONTROLADAS.items():
        if not es_musica and nombre_var in ('instrumental', 'en_vivo', 'acustico', 'letra', 'remix'):
            continue
        pide_var = bool(patron.search(consulta))
        tiene_var = bool(patron.search(texto_con_url))
        if pide_var and tiene_var:
            score += 40.0
        elif pide_var and not tiene_var:
            score -= 30.0
        elif tiene_var and not pide_var:
            if nombre_var == 'remix' and patron.search(catalogo_titulo):
                continue
            pen = _PENALIZACION_VARIANTE.get(nombre_var, 20.0)
            if nombre_var == 'letra' and candidato.get('verified_artist'):
                pen = 2.0
            score -= pen

    return round(score, 2)


def limpiar_busqueda(texto: str) -> str:
    texto = texto.strip()
    for _ in range(2):
        if not re.search(r'%[0-9a-fA-F]{2}', texto):
            break
        # '+' solo representa espacio cuando la entrada ya viene codificada.
        texto = urllib.parse.unquote_plus(texto, encoding='utf-8', errors='strict')
    texto = unicodedata.normalize('NFC', ' '.join(texto.split()))
    if not texto or len(texto) > 500 or '\ufffd' in texto:
        raise ValueError('Búsqueda vacía o mal codificada.')
    return texto


def id_youtube(url: str) -> str | None:
    try:
        parsed = urllib.parse.urlsplit(url)
        if parsed.scheme not in ('http', 'https'):
            return None
        host = (parsed.hostname or '').lower()
        if host == 'youtu.be':
            identifier = parsed.path.lstrip('/').split('/')[0]
        elif host in ('youtube.com', 'www.youtube.com', 'm.youtube.com', 'music.youtube.com'):
            if parsed.path == '/watch':
                identifier = urllib.parse.parse_qs(parsed.query).get('v', [''])[0]
            elif parsed.path.startswith(('/shorts/', '/embed/', '/live/')):
                identifier = parsed.path.split('/')[2]
            else:
                return None
        else:
            return None
        return identifier if re.fullmatch(r'[A-Za-z0-9_-]{11}', identifier) else None
    except (ValueError, IndexError):
        return None


def resolver_video_youtube(
    busqueda: str,
    artistas_favoritos: str = '',
    usar_catalogo: bool = True,
) -> tuple[str, str] | None:
    # Solo metadatos de búsqueda pública; no se descargan audio/video ni cookies.
    consulta_corregida = corregir_fonetica_musical(
        busqueda,
        artistas_favoritos=artistas_favoritos,
        quitar_relleno=True,
    ) or busqueda.strip()
    es_musica = not _es_consulta_no_musical(consulta_corregida)

    catalogo_top: dict | None = None
    consulta_busqueda = consulta_corregida
    if usar_catalogo and es_musica:
        try:
            # Quitar modificadores de versión de YouTube (karaoke, en vivo, slowed, letra...) al buscar la obra original en el catálogo
            consulta_catalogo = consulta_corregida
            for nombre_var in ('karaoke', 'cover', 'slowed', 'loop', 'instrumental', 'en_vivo', 'acustico', 'letra', 'shorts'):
                consulta_catalogo = _VARIANTES_CONTROLADAS[nombre_var].sub(' ', consulta_catalogo)
            consulta_catalogo = ' '.join(consulta_catalogo.split()) or consulta_corregida

            pistas = buscar_catalogo_musical(
                consulta_catalogo,
                artistas_favoritos=artistas_favoritos,
                limite=3,
            )
            if pistas and pistas[0]['score'] >= 42.0 and not _es_consulta_solo_artista(consulta_catalogo, pistas[0]):
                catalogo_top = pistas[0]
                artista = catalogo_top['artista']
                titulo = catalogo_top['titulo']
                base = titulo if _norm_sin_acentos(artista) in _norm_sin_acentos(titulo) else f'{artista} {titulo}'
                # Preservar variante explícita pedida por el usuario (ej. karaoke, en vivo, acústico, letra)
                extras = [
                    m.group(0)
                    for nombre_var, pat in _VARIANTES_CONTROLADAS.items()
                    if nombre_var != 'shorts'
                    for m in [pat.search(consulta_corregida)]
                    if m and not pat.search(base)
                ]
                consulta_busqueda = f"{base} {' '.join(extras)}".strip() if extras else base
        except Exception:
            pass

    candidatos = _buscar_videos_ddgs(consulta_busqueda, max_results=8)
    mejor_ddgs = max(
        (puntuar_candidato_youtube(c, consulta_corregida, catalogo_top=catalogo_top, es_musica=es_musica) for c in candidatos),
        default=-999.0,
    )

    if not candidatos or mejor_ddgs < 0.0:
        yt_cands = _buscar_videos_youtube_publico(consulta_busqueda, max_results=10)
        if not yt_cands and consulta_busqueda != consulta_corregida:
            yt_cands = _buscar_videos_youtube_publico(consulta_corregida, max_results=10)
        vistos = {c['id'] for c in candidatos}
        for c in yt_cands:
            if c['id'] not in vistos:
                candidatos.append(c)
                vistos.add(c['id'])

    if not candidatos:
        return None

    mejor = max(
        candidatos,
        key=lambda c: puntuar_candidato_youtube(
            c,
            consulta_corregida,
            catalogo_top=catalogo_top,
            es_musica=es_musica,
        ),
    )
    return mejor['id'], str(mejor.get('title') or busqueda)


def traer_navegador_al_frente(titulo: str = 'YouTube') -> bool:
    """Solicita foco mediante APIs normales; respeta las políticas del escritorio."""
    try:
        if platform.system() == 'Windows':
            import ctypes
            from ctypes import wintypes
            user32 = ctypes.windll.user32
            kernel32 = ctypes.windll.kernel32
            callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
            user32.IsWindowVisible.argtypes = [wintypes.HWND]
            user32.IsIconic.argtypes = [wintypes.HWND]
            user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
            user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
            user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
            user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
            user32.SetForegroundWindow.argtypes = [wintypes.HWND]
            user32.SetForegroundWindow.restype = wintypes.BOOL
            user32.BringWindowToTop.argtypes = [wintypes.HWND]
            user32.GetForegroundWindow.restype = wintypes.HWND
            user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
            user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
            coincidencias = []
            navegadores_win = []
            clases_nav = ('Chrome_WidgetWin_1', 'MozillaWindowClass', 'ApplicationFrameWindow')
            @callback_type
            def examinar(hwnd, _):
                if not user32.IsWindowVisible(hwnd):
                    return True
                longitud = user32.GetWindowTextLengthW(hwnd)
                if longitud <= 0:
                    return True
                nombre = ctypes.create_unicode_buffer(longitud + 1)
                clase = ctypes.create_unicode_buffer(256)
                user32.GetWindowTextW(hwnd, nombre, longitud + 1)
                user32.GetClassNameW(hwnd, clase, 256)
                if clase.value in clases_nav:
                    navegadores_win.append(hwnd)
                    if titulo and titulo.casefold() in nombre.value.casefold():
                        coincidencias.append(hwnd)
                return True
            user32.EnumWindows(callback_type(examinar), 0)
            objetivo = coincidencias[0] if coincidencias else (navegadores_win[0] if navegadores_win else None)
            if objetivo:
                if user32.IsIconic(objetivo):
                    user32.ShowWindow(objetivo, 9)  # SW_RESTORE solo si estaba minimizada
                fg = user32.GetForegroundWindow()
                cur_tid = kernel32.GetCurrentThreadId()
                fg_tid = user32.GetWindowThreadProcessId(fg, None) if fg else 0
                adj = False
                if fg_tid and fg_tid != cur_tid:
                    adj = bool(user32.AttachThreadInput(cur_tid, fg_tid, True))
                try:
                    user32.BringWindowToTop(objetivo)
                    ok = bool(user32.SetForegroundWindow(objetivo))
                    if not ok and hasattr(user32, 'SwitchToThisWindow'):
                        user32.SwitchToThisWindow(objetivo, True)
                        ok = True
                    return ok
                finally:
                    if adj:
                        user32.AttachThreadInput(cur_tid, fg_tid, False)
            return False
        if os.environ.get('XDG_SESSION_TYPE', '').lower() == 'wayland':
            return False
        if not shutil.which('wmctrl'):
            return False
        resultado = subprocess.run(['wmctrl', '-lx'], capture_output=True, text=True, timeout=1, check=False)
        navegadores = ('firefox', 'chrome', 'chromium', 'brave', 'msedge', 'vivaldi', 'opera')
        respaldo = None
        for linea in reversed(resultado.stdout.splitlines()):
            campos = linea.split(None, 4)
            if len(campos) == 5 and any(n in campos[2].lower() for n in navegadores):
                if respaldo is None:
                    respaldo = campos[0]
                if titulo and titulo.casefold() in campos[4].casefold():
                    return subprocess.run(['wmctrl', '-ia', campos[0]], capture_output=True, timeout=1, check=False).returncode == 0
        if respaldo:
            return subprocess.run(['wmctrl', '-ia', respaldo], capture_output=True, timeout=1, check=False).returncode == 0
    except Exception:
        pass
    return False


def abrir_url(url: str, titulo: str = '') -> tuple[bool, bool]:
    abierto = bool(webbrowser.open(url, new=2, autoraise=True))
    if not abierto:
        return False, False
    if platform.system() == 'Windows' or os.environ.get('XDG_SESSION_TYPE', '').lower() != 'wayland':
        time.sleep(0.35)
    frente = traer_navegador_al_frente(titulo)
    return abierto, frente


def confirmar_reproduccion_youtube(identifier: str, cancelado: Callable[[], bool] = lambda: False, espera: float = 2.0) -> bool:
    """Solo controla la sesión MPRIS que corresponde al video solicitado."""
    if platform.system() == 'Windows' or not shutil.which('playerctl'):
        return False
    limite = time.monotonic() + espera
    try:
        while time.monotonic() < limite and not cancelado():
            jugadores = subprocess.run(['playerctl', '-l'], capture_output=True, text=True, timeout=0.5, check=False)
            for jugador in jugadores.stdout.splitlines()[:8]:
                if cancelado() or time.monotonic() >= limite:
                    return False
                base = ['playerctl', '--player', jugador]
                url = subprocess.run([*base, 'metadata', 'xesam:url'], capture_output=True, text=True, timeout=0.5, check=False)
                if id_youtube(url.stdout.strip()) != identifier:
                    continue
                status = subprocess.run([*base, 'status'], capture_output=True, text=True, timeout=0.5, check=False)
                if status.stdout.strip() == 'Playing':
                    return True
                if not cancelado():
                    subprocess.run([*base, 'play'], capture_output=True, timeout=0.5, check=False)
                    status = subprocess.run([*base, 'status'], capture_output=True, text=True, timeout=0.5, check=False)
                    return status.stdout.strip() == 'Playing'
            time.sleep(0.15)
    except (OSError, subprocess.TimeoutExpired):
        pass
    return False


def buscar_youtube(busqueda: str) -> str:
    try:
        consulta = limpiar_busqueda(busqueda)
    except (ValueError, UnicodeError):
        return 'La búsqueda llegó mal codificada. Dime el nombre sin códigos de URL.'
    url = 'https://www.youtube.com/results?' + urllib.parse.urlencode({'search_query': consulta})
    abierto, frente = abrir_url(url, 'YouTube')
    if not abierto:
        return 'No pude abrir el navegador para buscar en YouTube.'
    extra = '' if frente else ' Pedí abrir la pestaña; el escritorio puede mantener el navegador detrás.'
    return f'Busqué {consulta} en YouTube.{extra}'


def reproducir_youtube(
    busqueda: str,
    cancelado: Callable[[], bool] = lambda: False,
    artistas_favoritos: str = '',
) -> str:
    try:
        consulta = limpiar_busqueda(busqueda)
    except (ValueError, UnicodeError):
        return 'La búsqueda llegó mal codificada. Dime el nombre sin códigos de URL.'
    # Si el usuario o la IA pasó directamente un enlace de YouTube, reproducirlo sin buscar en DuckDuckGo.
    direct_id = id_youtube(consulta)
    if not direct_id:
        m_url = re.search(r'https?://[^\s<>"\']+', consulta)
        if m_url:
            direct_id = id_youtube(m_url.group(0))
    if direct_id:
        titulo = 'el video de YouTube'
        try:
            from .investigacion import obtener_info_youtube
            info = obtener_info_youtube(f'https://www.youtube.com/watch?v={direct_id}')
            if info.get('titulo'):
                titulo = info['titulo']
                if info.get('canal') and info['canal'].lower() not in titulo.lower():
                    titulo = f"{titulo} ({info['canal']})"
        except Exception:
            pass
        video = (direct_id, titulo)
    else:
        video = resolver_video_youtube(consulta, artistas_favoritos=artistas_favoritos)
    if cancelado():
        return 'Solicitud cancelada. No abrí el video.'
    if video is None:
        return f'No encontré un video reproducible para {consulta}. ' + buscar_youtube(consulta)
    identifier, titulo = video
    if not re.fullmatch(r'[A-Za-z0-9_-]{11}', identifier):
        return 'No pude verificar el video encontrado. No abrí ninguna dirección.'
    url = 'https://www.youtube.com/watch?' + urllib.parse.urlencode({'v': identifier, 'autoplay': 1})
    abierto, frente = abrir_url(url, 'YouTube')
    if not abierto:
        return 'No pude abrir el navegador para reproducir el video.'
    sonando = confirmar_reproduccion_youtube(identifier, cancelado)
    if cancelado():
        return 'Solicitud cancelada. El video ya se había abierto; no lo volví a iniciar.'
    mensaje = f'Reproduciendo {titulo} en YouTube.' if sonando else f'Abrí {titulo} y solicité reproducción automática, pero no pude confirmar que esté sonando. Si no empieza, pulsa Play en YouTube.'
    if not frente:
        mensaje += ' El escritorio puede mantener el navegador detrás de otras ventanas.'
    return mensaje
