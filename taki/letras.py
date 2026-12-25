"""Letras opcionales con tiempos reales; consultas acotadas y caché en memoria."""
from __future__ import annotations

from collections import OrderedDict
import copy
import json
import math
from pathlib import Path
import random
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import unicodedata

from .persistencia import escribir_json_atomico

MAX_BYTES = 512 * 1024
MAX_LINEAS = 500
MAX_PALABRAS = 4000
MAX_TEXTO = 64000
_STAMP = r'(\d{1,3}):([0-5]\d)(?:[.:](\d{1,3}))?'
_TAG = re.compile(r'\[' + _STAMP + r'\]')
_WORD = re.compile(r'<' + _STAMP + r'>')


def _seg(match):
    return int(match[1]) * 60 + int(match[2]) + int((match[3] or '0').ljust(3, '0')) / 1000


def _numero(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and 0 <= value <= 86400


_SECCION_RE = re.compile(
    r'^\[(?:coro|chorus|estribillo|pre-?coro|pre-?chorus|puente|bridge|verso\s*\d*|verse\s*\d*|intro|outro|hook|refrain|post-?coro|post-?chorus)\]$',
    re.I,
)


def _inicio_parentesis_final(texto: str) -> int | None:
    """Encuentra el '(' de un coro/segunda voz al final de la línea (coros y segundas voces)."""
    t = texto.rstrip()
    if not t.endswith(')'):
        return None
    depth = 0
    for i in range(len(t) - 1, -1, -1):
        ch = t[i]
        if ch == ')':
            depth += 1
        elif ch == '(':
            depth -= 1
            if depth == 0:
                if i == 0:
                    return None
                # No cortar paréntesis en medio de una palabra como 'espera(ndo)'
                if not t[i - 1].isspace():
                    return None
                return i
    return None


def _extraer_segunda_voz(line: dict) -> dict:
    """Separa coros o segundas voces entre paréntesis al final de la línea para animarlos debajo."""
    if line.get('fondo') or line.get('seccion'):
        return line
    texto = str(line.get('texto') or '')
    if not texto:
        return line
    if _SECCION_RE.fullmatch(texto.strip()):
        line['seccion'] = True
        line['texto'] = texto.strip()[1:-1].strip()
        line['palabras'] = []
        return line
    open_idx = _inicio_parentesis_final(texto)
    if open_idx is None:
        return line
    lead = texto[:open_idx].rstrip()
    backing_raw = texto[open_idx:].strip()
    backing_clean = backing_raw.replace('(', '').replace(')', '').strip()
    if not lead or not any(c.isalnum() for c in backing_clean):
        return line
    palabras = line.get('palabras') or []
    if not palabras:
        line['texto'] = lead
        line['fondo'] = {
            'texto': backing_clean,
            'inicio': line['inicio'],
            'fin': line['fin'],
            'palabras': [],
        }
        return line
    # Buscar la frontera exacta en los tokens de palabras sin inventar tiempos
    pos = 0
    split_idx = None
    for idx, w in enumerate(palabras):
        wt = str(w.get('texto') or '')
        if '(' in wt and pos + wt.find('(') >= open_idx - 2:
            split_idx = idx
            break
        pos += len(wt)
    if split_idx is None or split_idx <= 0:
        return line
    lead_words = list(palabras[:split_idx])
    if lead_words:
        lead_words[-1] = {**lead_words[-1], 'texto': lead_words[-1]['texto'].rstrip()}
    bg_words = []
    for w in palabras[split_idx:]:
        clean_w = str(w.get('texto') or '').replace('(', '').replace(')', '')
        if clean_w.strip():
            bg_words.append({**w, 'texto': clean_w})
    if not bg_words:
        return line
    bg_words[-1] = {**bg_words[-1], 'texto': bg_words[-1]['texto'].rstrip()}
    line['texto'] = lead
    line['palabras'] = lead_words
    line['fondo'] = {
        'texto': ''.join(w['texto'] for w in bg_words).strip() or backing_clean,
        'inicio': bg_words[0]['inicio'],
        'fin': bg_words[-1]['fin'],
        'palabras': bg_words,
    }
    return line


def _aplicar_alineacion_dueto(lines: list[dict], singers: list[str | None], agent_types: dict[str, str] | None = None):
    """Asigna alineación izquierda/derecha en duetos y marca coros grupales."""
    if not singers or not any(singers):
        return
    types = agent_types or {}
    left = True
    last_voice = None
    rightward = 0
    placed = 0
    sides: list[str] = []
    for idx, singer in enumerate(singers):
        if not singer:
            sides.append('inicio')
            continue
        tipo = types.get(singer) or ('group' if singer == 'v1000' else 'other' if singer == 'v2000' else 'person')
        placed += 1
        if tipo == 'group':
            lines[idx]['coro'] = True
            sides.append('inicio')
            continue
        if last_voice is None:
            left = tipo != 'other'
        elif singer != last_voice:
            left = not left
        last_voice = singer
        if not left:
            rightward += 1
        sides.append('inicio' if left else 'fin')
    if placed > 0 and (rightward / placed) >= 0.85:
        sides = ['fin' if s == 'inicio' else 'inicio' for s in sides]
    # Solo aplicar si realmente hay al menos dos lados distintos (dueto real)
    if 'fin' in sides and 'inicio' in sides:
        for line, side in zip(lines, sides):
            if side == 'fin':
                line['alineacion'] = 'fin'


def _cerrar_lineas(lines, duration=None):
    lines.sort(key=lambda line: line['inicio'])
    out = []
    for idx, line in enumerate(lines[:MAX_LINEAS]):
        start = line['inicio']
        if not _numero(start) or (_numero(duration) and start > duration):
            continue
        end = lines[idx+1]['inicio'] if idx+1 < len(lines) else duration
        line['fin'] = line.get('fin') or (end if _numero(end) and end > start else start + 5)
        out.append(_extraer_segunda_voz(line))
    return out


def parsear_lrc(texto: str, duracion=None):
    if not isinstance(texto, str) or len(texto.encode('utf-8')) > MAX_BYTES:
        return []
    off = re.search(r'\[offset:([+-]?\d{1,6})\]', texto, re.I)
    offset = int(off[1]) / 1000 if off else 0
    lines = []
    presupuesto_palabras, presupuesto_texto = MAX_PALABRAS, MAX_TEXTO
    for raw in texto.splitlines()[:1500]:
        if len(lines) >= MAX_LINEAS:
            break
        tags = list(_TAG.finditer(raw))
        if not tags:
            continue
        body = raw[tags[-1].end():].strip()
        words = list(_WORD.finditer(body))[:500]
        plain = _WORD.sub('', body).strip()[:2000]
        # Las líneas vacías son pausas instrumentales y conservan su tiempo.
        for tag in tags[:min(32, MAX_LINEAS-len(lines))]:
            if len(plain) > presupuesto_texto:
                break
            start = max(0, _seg(tag) + offset)
            if _numero(duracion) and start > duracion:
                continue
            parts = []
            shift = _seg(tag) - _seg(tags[0])
            for idx, word in enumerate(words if len(words) <= presupuesto_palabras else []):
                content = body[word.end():words[idx+1].start()] if idx+1 < len(words) else body[word.end():]
                if not content:
                    continue
                ws = _seg(word) + offset + shift
                we = _seg(words[idx+1]) + offset + shift if idx+1 < len(words) else None
                if we is not None and we > ws >= 0:
                    parts.append({'texto': content, 'inicio': ws, 'fin': we})
            # Un final desconocido no se convierte en tiempos de karaoke inventados.
            if ''.join(p['texto'] for p in parts).strip() != plain:
                parts = []
            presupuesto_palabras -= len(parts)
            presupuesto_texto -= len(plain)
            lines.append({'inicio': start, 'texto': plain, 'palabras': parts})
    return _cerrar_lineas(lines, duracion)


def _lyricsfile(raw, duration):
    if not isinstance(raw, str) or len(raw.encode('utf-8')) > MAX_BYTES:
        return []
    import yaml
    # El formato público no necesita alias, anclas ni tags personalizados.
    for token in yaml.scan(raw):
        if isinstance(token, (yaml.tokens.AliasToken, yaml.tokens.AnchorToken, yaml.tokens.TagToken)):
            return []
    doc = yaml.safe_load(raw)
    if not isinstance(doc, dict) or not isinstance(doc.get('lines'), list):
        return []
    lines = []
    for line in doc['lines'][:1000]:
        if not isinstance(line, dict) or not isinstance(line.get('text'), str):
            continue
        start = line.get('start_ms')
        if not _numero(start / 1000 if type(start) is int else None):
            continue
        parts = []
        for word in line.get('words', [])[:500] if isinstance(line.get('words', []), list) else []:
            if not isinstance(word, dict):
                continue
            a, b = word.get('start_ms'), word.get('end_ms')
            txt = word.get('text')
            if type(a) is int and type(b) is int and 0 <= a < b <= 86400000 and isinstance(txt, str):
                parts.append({'texto': txt[:2000], 'inicio': a / 1000, 'fin': b / 1000})
        if ''.join(w['texto'] for w in parts) != line['text'] or any(parts[i]['inicio'] > parts[i+1]['inicio'] for i in range(len(parts)-1)):
            parts = []
        end = line.get('end_ms')
        lines.append({'inicio': start / 1000, 'fin': end / 1000 if type(end) is int and end > start else None,
                      'texto': line['text'][:2000], 'palabras': parts})
    return _cerrar_lineas(lines, duration)


def _parsear_lyricsplus(raw, duration=None):
    """Normaliza respuestas JSON de LyricsPlus v2 (Apple Music / Musixmatch-word / Spotify)."""
    if not isinstance(raw, dict):
        return []
    entries = raw.get('lyrics') if isinstance(raw.get('lyrics'), list) else raw.get('lines')
    if not isinstance(entries, list) or not entries:
        return []
    lines = []
    singers = []
    presupuesto_palabras, presupuesto_texto = MAX_PALABRAS, MAX_TEXTO
    for item in entries[:1500]:
        if len(lines) >= MAX_LINEAS or not isinstance(item, dict):
            break
        start_ms = item.get('time') if item.get('time') is not None else item.get('startTime')
        if not isinstance(start_ms, (int, float)) or isinstance(start_ms, bool) or not math.isfinite(start_ms) or start_ms < 0:
            continue
        start = start_ms / 1000.0
        if not _numero(start) or (_numero(duration) and start > duration):
            continue
        dur_ms = item.get('duration')
        end_ms = item.get('endTime')
        end = None
        if isinstance(end_ms, (int, float)) and not isinstance(end_ms, bool) and end_ms > start_ms:
            end = end_ms / 1000.0
        elif isinstance(dur_ms, (int, float)) and not isinstance(dur_ms, bool) and dur_ms > 0:
            end = (start_ms + dur_ms) / 1000.0
        elem = item.get('element') if isinstance(item.get('element'), dict) else {}
        singer = str(elem.get('singer') or item.get('singer') or '').strip() or None
        is_bg_line = bool(elem.get('isBackground') or item.get('isBackground'))
        raw_words = item.get('syllabus') if isinstance(item.get('syllabus'), list) else item.get('words')
        parts = []
        bg_parts = []
        if isinstance(raw_words, list) and raw_words:
            for idx, w in enumerate(raw_words[:500]):
                if presupuesto_palabras <= 0 or not isinstance(w, dict):
                    break
                w_txt = w.get('text')
                if not isinstance(w_txt, str) or not w_txt:
                    continue
                ws_ms = w.get('time') if w.get('time') is not None else w.get('startTime')
                if not isinstance(ws_ms, (int, float)) or isinstance(ws_ms, bool) or ws_ms < 0:
                    continue
                wd_ms = w.get('duration')
                we_ms = w.get('endTime')
                if isinstance(we_ms, (int, float)) and not isinstance(we_ms, bool) and we_ms > ws_ms:
                    we = we_ms / 1000.0
                elif isinstance(wd_ms, (int, float)) and not isinstance(wd_ms, bool) and wd_ms > 0:
                    we = (ws_ms + wd_ms) / 1000.0
                else:
                    continue
                ws = ws_ms / 1000.0
                if not (_numero(ws) and _numero(we) and we > ws):
                    continue
                is_part = bool(w.get('isPart') or w.get('part'))
                if idx + 1 < len(raw_words) and not is_part and not w_txt.endswith((' ', '\t')):
                    nxt = raw_words[idx + 1]
                    nxt_txt = nxt.get('text', '') if isinstance(nxt, dict) else ''
                    if nxt_txt and not nxt_txt.startswith((' ', ',', '.', '!', '?', ';', ':', ')', ']', "'")):
                        w_txt = w_txt + ' '
                token = {'texto': w_txt[:2000], 'inicio': ws, 'fin': we}
                if w.get('isBackground'):
                    bg_parts.append(token)
                else:
                    parts.append(token)
                presupuesto_palabras -= 1
            if parts and any(parts[i]['inicio'] > parts[i + 1]['inicio'] + 0.05 for i in range(len(parts) - 1)):
                parts = []
            if bg_parts and any(bg_parts[i]['inicio'] > bg_parts[i + 1]['inicio'] + 0.05 for i in range(len(bg_parts) - 1)):
                bg_parts = []
        text = str(item.get('text') or '').strip()[:2000]
        if not text and parts:
            text = ''.join(p['texto'] for p in parts).strip()[:2000]
        if len(text) > presupuesto_texto:
            break
        presupuesto_texto -= len(text)
        # Si el proveedor marca una línea completa como segunda voz, adjuntarla al verso anterior
        if is_bg_line and lines and not lines[-1].get('fondo') and text:
            bg_clean = text.replace('(', '').replace(')', '').strip()
            if bg_clean:
                lines[-1]['fondo'] = {
                    'texto': bg_clean,
                    'inicio': start,
                    'fin': end or (start + 3.0),
                    'palabras': parts,
                }
                continue
        entry = {'inicio': start, 'fin': end, 'texto': text, 'palabras': parts}
        if bg_parts and parts:
            bg_txt = ''.join(p['texto'] for p in bg_parts).replace('(', '').replace(')', '').strip()
            if bg_txt:
                lead_txt = ''.join(p['texto'] for p in parts).strip()
                if lead_txt:
                    entry['texto'] = lead_txt
                entry['fondo'] = {
                    'texto': bg_txt,
                    'inicio': bg_parts[0]['inicio'],
                    'fin': bg_parts[-1]['fin'],
                    'palabras': [{**p, 'texto': p['texto'].replace('(', '').replace(')', '')} for p in bg_parts if p['texto'].replace('(', '').replace(')', '').strip()],
                }
        lines.append(entry)
        singers.append(singer)
    meta = raw.get('metadata') if isinstance(raw.get('metadata'), dict) else {}
    agents_raw = meta.get('agents') if isinstance(meta.get('agents'), dict) else {}
    agent_types = {str(k): str(v.get('type') or '') for k, v in agents_raw.items() if isinstance(v, dict)}
    _aplicar_alineacion_dueto(lines, singers, agent_types)
    return _cerrar_lineas(lines, duration)


def _parsear_duracion_texto(valor):
    """Convierte '3:41.295', '221', o ms (>10000) a segundos."""
    if isinstance(valor, (int, float)) and not isinstance(valor, bool) and math.isfinite(valor) and valor > 0:
        return valor / 1000.0 if valor > 10000 else float(valor)
    if isinstance(valor, str):
        txt = valor.strip()
        m = re.fullmatch(r'(\d{1,3}):([0-5]\d)(?:[.:](\d{1,3}))?', txt)
        if m:
            return int(m[1]) * 60 + int(m[2]) + int((m[3] or '0').ljust(3, '0')) / 1000.0
        try:
            num = float(txt)
            if math.isfinite(num) and num > 0:
                return num / 1000.0 if num > 10000 else num
        except ValueError:
            pass
    return None


def _duracion_proveedor(raw, lines):
    if isinstance(raw, dict):
        for cand in (
            raw.get('duration'),
            (raw.get('metadata') or {}).get('totalDuration') if isinstance(raw.get('metadata'), dict) else None,
            (raw.get('metadata') or {}).get('duration') if isinstance(raw.get('metadata'), dict) else None,
            (raw.get('trackMetadata') or {}).get('duration') if isinstance(raw.get('trackMetadata'), dict) else None,
        ):
            d = _parsear_duracion_texto(cand)
            if _numero(d) and d > 0:
                return round(d, 2), True
    if lines:
        ult = lines[-1].get('fin') or lines[-1].get('inicio')
        if _numero(ult) and ult > 0:
            return round(float(ult), 2), False
    return None, False


def validar_sincronia(raw, lines, duracion_pista):
    """Valida si la duración de la letra coincide con el audio/video en reproducción."""
    dur_letra, explicita = _duracion_proveedor(raw, lines)
    if not lines or not _numero(duracion_pista) or not _numero(dur_letra):
        return {'estado': 'sin_referencia', 'diferencia_seg': None, 'duracion_letra_seg': dur_letra, 'explicita': explicita}
    diff = round(float(duracion_pista) - float(dur_letra), 1)
    adiff = abs(diff)
    if explicita:
        if adiff <= 3.5:
            estado = 'validada'
        elif adiff <= 12.0:
            estado = 'aproximada'
        else:
            estado = 'desfasada'
    else:
        # Sin duración explícita del proveedor (solo fin de última línea): tolera outro instrumental pero no supera una coincidencia explícita
        if -3.5 <= diff <= 12.0:
            estado = 'aproximada'
        else:
            estado = 'desfasada'
    return {'estado': estado, 'diferencia_seg': diff, 'duracion_letra_seg': dur_letra, 'explicita': explicita}


def normalizar_respuesta(raw, duracion=None):
    if not isinstance(raw, dict):
        raise ValueError('Respuesta de letras inválida')
    fuente = str(raw.get('_fuente') or 'LRCLIB')[:64]
    if raw.get('instrumental') is True:
        return {'tipo': 'instrumental', 'lineas': [], 'fuente': fuente, 'validacion': {'estado': 'validada', 'diferencia_seg': 0.0, 'duracion_letra_seg': None}}
    lines = _parsear_lyricsplus(raw, duracion)
    if not lines:
        try:
            lines = _lyricsfile(raw.get('lyricsfile'), duracion)
        except (ValueError, TypeError, RecursionError):
            lines = []
        except Exception as exc:
            # YAML malformado o dependencia opcional ausente: LRC sigue siendo utilizable.
            if exc.__class__.__module__.split('.')[0] != 'yaml' and not isinstance(exc, ImportError):
                raise
            lines = []
    lines = lines or parsear_lrc(raw.get('syncedLyrics'), duracion)
    if lines:
        return {
            'tipo': 'palabra' if any(x['palabras'] for x in lines) else 'linea',
            'lineas': lines,
            'fuente': fuente,
            'validacion': validar_sincronia(raw, lines, duracion),
        }
    plain = raw.get('plainLyrics')
    if isinstance(plain, str) and len(plain.encode('utf-8')) <= MAX_BYTES and plain.strip():
        return {
            'tipo': 'texto',
            'lineas': [{'inicio': None, 'fin': None, 'texto': t[:2000], 'palabras': []} for t in plain.splitlines()[:1000] if t.strip()],
            'fuente': fuente,
            'validacion': {'estado': 'sin_referencia', 'diferencia_seg': None, 'duracion_letra_seg': None},
        }
    return {
        'tipo': 'ninguna',
        'lineas': [],
        'fuente': fuente,
        'validacion': {'estado': 'sin_referencia', 'diferencia_seg': None, 'duracion_letra_seg': None},
    }


class EsperaProveedor(Exception):
    def __init__(self, segundos):
        self.segundos = max(1, min(86400, segundos))


class _SinRedireccion(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _artista_en_segmento(artista_norm: str, segmento: str) -> bool:
    """Devuelve True si el canal/artista forma parte de un segmento multi-artista (ej. 'Rei, Neo Pistea, DUKI' o 'KHEA x DUKI')."""
    if not artista_norm:
        return False
    seg_norm = _norm_cmp(segmento)
    if seg_norm == artista_norm:
        return True
    if len(artista_norm) < 3:
        return False
    partes = re.split(r'\s*(?:,|&|/|;|\+|(?:\bx\b)|(?:\bft\.?\b)|(?:\bfeat\.?\b)|(?:\bfeaturing\b))\s*', segmento, flags=re.I)
    if len(partes) <= 1:
        return False
    return any(_norm_cmp(p) == artista_norm for p in partes if p.strip())


def preparar_consulta(pista):
    query = dict(pista)
    rep = str(pista.get('reproductor', '')).casefold()
    if not any(browser in rep for browser in ('youtube', 'firefox', 'chrome', 'chromium', 'brave', 'edge', 'opera', 'vivaldi', 'zen')):
        return query
    artist = re.sub(r'(?:\s*-\s*Topic|VEVO)$', '', str(pista.get('artista', '')), flags=re.I).strip()
    artist_principal = artist
    title = str(pista.get('titulo', '')).strip()
    # Quitar etiquetas editoriales comunes de YouTube sin tocar versiones reales como (En vivo) o (Remix)
    title = re.sub(
        r'\s*[\[(](?:official\s+(?:music\s+)?(?:video|audio)|video\s+oficial|audio\s+oficial|visualizer|lyrics?\s*/\s*letra|letra\s*/\s*lyrics?|lyrics?|letra|prod\.?\s+[^)\]]+|4k|hd)[\])]\s*',
        ' ',
        title,
        flags=re.I,
    )
    # Quitar sufijo tipo ' || Solo Mira...' sin romper 'KHEA || BZRP Music Sessions #34'
    if '||' in title and 'bzrp' not in title.casefold():
        head = title.split('||', 1)[0].strip()
        if len(head) >= 4:
            title = head
    title = re.sub(r'\s{2,}', ' ', title).strip()
    art_n = _norm_cmp(artist)
    if ' - ' in title:
        left, right = title.split(' - ', 1)
        left, right = left.strip(), right.strip()
        if left and right:
            if _artista_en_segmento(art_n, left):
                artist, title = left, right
            elif _artista_en_segmento(art_n, right):
                title, artist = left, right
    query.update(titulo=title, artista=artist)
    if artist_principal and _norm_cmp(artist_principal) != _norm_cmp(artist):
        query['_artista_principal'] = artist_principal
    return query


_LYRICSPLUS_BASES = (
    'https://lyricsplus.binimum.org/v2/lyrics/get',
    'https://lyricsplus.atomix.one/v2/lyrics/get',
)


def _http_json(url: str, timeout: float = 6.0):
    req = urllib.request.Request(
        url,
        headers={
            'User-Agent': 'Taki/0.1 (local personal assistant; lyrics lookup)',
            'Accept': 'application/json',
        },
    )
    with urllib.request.build_opener(_SinRedireccion).open(req, timeout=timeout) as response:
        if response.headers.get_content_type() != 'application/json':
            raise ValueError('Formato de respuesta inesperado')
        data = response.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise ValueError('Respuesta de letras demasiado grande')
        return json.loads(data)


def _norm_cmp(value: str) -> str:
    return ''.join(c for c in unicodedata.normalize('NFKD', str(value or '').casefold()) if c.isalnum())


def consultar_lyricsplus(pista):
    """Consulta LyricsPlus v2 (Apple Music / Musixmatch-word / Spotify) para letras palabra a palabra."""
    pista = preparar_consulta(pista)
    params = {
        'title': pista['titulo'][:250],
        'artist': pista['artista'][:250],
        'source': 'apple,lyricsplus,musixmatch-word,spotify',
    }
    if pista.get('album'):
        params['album'] = pista['album'][:250]
    duration = pista.get('duracion_seg')
    if _numero(duration) and 1 <= duration <= 3600:
        params['duration'] = str(round(duration))
    qs = urllib.parse.urlencode(params)
    for base in _LYRICSPLUS_BASES:
        try:
            payload = _http_json(f'{base}?{qs}', timeout=5.0)
            if isinstance(payload, dict) and (payload.get('lyrics') or payload.get('lines')):
                src = ''
                if isinstance(payload.get('metadata'), dict):
                    src = str(payload['metadata'].get('source') or '')
                payload['_fuente'] = f'LyricsPlus · {src}' if src else 'LyricsPlus'
                return payload
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return {}
            continue
        except Exception:
            continue
    return {}


def consultar_lrclib(pista):
    pista = preparar_consulta(pista)
    artistas = [pista['artista']]
    if pista.get('_artista_principal') and _norm_cmp(pista['_artista_principal']) != _norm_cmp(pista['artista']):
        artistas.append(pista['_artista_principal'])
    duration = pista.get('duracion_seg')
    for art in artistas:
        params = {'track_name': pista['titulo'][:250], 'artist_name': art[:250]}
        if pista.get('album'):
            params['album_name'] = pista['album'][:250]
        if _numero(duration) and 1 <= duration <= 3600:
            params['duration'] = str(round(duration))
        url = 'https://lrclib.net/api/get?' + urllib.parse.urlencode(params)
        try:
            res = _http_json(url, timeout=6.0)
            if isinstance(res, dict) and (res.get('syncedLyrics') or res.get('lyricsfile') or res.get('plainLyrics') or res.get('instrumental')):
                res['_fuente'] = 'LRCLIB'
                return res
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                continue
            if exc.code in (429, 503):
                try:
                    wait = float(exc.headers.get('Retry-After', '60'))
                except ValueError:
                    wait = 60
                raise EsperaProveedor(wait + random.uniform(0, 5)) from None
            raise
    return {}


def consultar_lrclib_busqueda(pista):
    """Búsqueda difusa en LRCLIB cuando /api/get exacto falla (ej. videos de YouTube con duración distinta)."""
    pista = preparar_consulta(pista)
    titulo_base = re.sub(r'\s+(?:ft\.?|feat\.?|featuring)\s+.*$', '', str(pista.get('titulo', '')), flags=re.I).strip() or str(pista.get('titulo', ''))
    titulo_n = _norm_cmp(titulo_base)
    art_principal = pista.get('_artista_principal') or pista.get('artista', '')
    artista_n = _norm_cmp(pista.get('artista', ''))
    artista_p_n = _norm_cmp(art_principal)
    duracion = pista.get('duracion_seg')
    if not titulo_n:
        return {}
    consultas = [
        {'track_name': titulo_base[:250], 'artist_name': art_principal[:250]},
        {'q': f"{titulo_base} {art_principal}"[:250]},
    ]
    if _norm_cmp(pista.get('artista', '')) != artista_p_n:
        consultas.insert(0, {'track_name': titulo_base[:250], 'artist_name': pista['artista'][:250]})
    # Canales de terceros/letras en YouTube (ej. 'Paulo Londra - Tal Vez' subido por canal 'Love Trip')
    extra_alt = None
    if ' - ' in titulo_base:
        izq, der = [s.strip() for s in titulo_base.split(' - ', 1)]
        if izq and der and len(izq.split()) <= 5 and not re.search(r'\b(?:part|parte|vol\.?|remix|version|versión)\b', der, flags=re.I):
            extra_alt = (_norm_cmp(der), _norm_cmp(izq))
            consultas.append({'track_name': der[:250], 'artist_name': izq[:250]})
    mejor_global = None
    mejor_puntaje_global = -1.0
    for params in consultas:
        url = 'https://lrclib.net/api/search?' + urllib.parse.urlencode(params)
        try:
            items = _http_json(url, timeout=6.0)
        except urllib.error.HTTPError as exc:
            if exc.code in (429, 503):
                raise EsperaProveedor(60.0) from None
            continue
        except Exception:
            continue
        if not isinstance(items, list) or not items:
            continue
        t_objetivo = extra_alt[0] if (extra_alt and params.get('track_name') and _norm_cmp(params['track_name']) == extra_alt[0]) else titulo_n
        a_objetivos = (extra_alt[1],) if (extra_alt and t_objetivo == extra_alt[0]) else (artista_n, artista_p_n)
        for item in items[:15]:
            if not isinstance(item, dict):
                continue
            it_t = _norm_cmp(item.get('trackName', ''))
            it_a = _norm_cmp(item.get('artistName', ''))
            if not it_t:
                continue
            t_match = 1.0 if it_t == t_objetivo else (0.75 if (t_objetivo in it_t or it_t in t_objetivo) else 0.0)
            if t_match == 0.0:
                continue
            a_match = 0.1
            for cand_a in a_objetivos:
                if not cand_a:
                    continue
                if it_a == cand_a:
                    a_match = max(a_match, 1.0)
                elif cand_a in it_a or it_a in cand_a:
                    a_match = max(a_match, 0.75)
            score = t_match * 4.0 + a_match * 3.0
            if item.get('syncedLyrics') or item.get('lyricsfile'):
                score += 4.0
            elif item.get('plainLyrics'):
                score += 1.0
            else:
                continue
            item_dur = item.get('duration')
            if _numero(duracion) and _numero(item_dur):
                diff = abs(float(duracion) - float(item_dur))
                if diff <= 3.0:
                    score += 6.0
                elif diff <= 6.0:
                    score += 3.5
                elif diff <= 12.0:
                    score += 1.5
                elif diff > 20.0:
                    score -= 4.0
            if score > mejor_puntaje_global:
                mejor_puntaje_global = score
                mejor_global = item
        if mejor_global and mejor_puntaje_global >= 15.0:
            break
    if mejor_global and mejor_puntaje_global >= 7.0:
        mejor_global = dict(mejor_global)
        mejor_global['_fuente'] = 'LRCLIB'
        return mejor_global
    return {}


def _fiabilidad_fuente(fuente: str) -> int:
    low = str(fuente or '').casefold()
    if 'lrc.red' in low:
        return 0
    if any(k in low for k in ('apple', 'musixmatch', 'spotify')):
        return 2
    return 1


def consultar_proveedores(pista):
    """Cascada validada: prioriza coincidencia exacta de duración, fiabilidad de fuente y tiempos por palabra."""
    duracion = pista.get('duracion_seg')
    mejor = {}
    mejor_calidad = (-1, -9999, -1, -1)
    orden_tipo = {'ninguna': 0, 'texto': 1, 'instrumental': 2, 'linea': 3, 'palabra': 4}
    orden_val = {'desfasada': 0, 'sin_referencia': 1, 'aproximada': 2, 'validada': 3}
    espera = None

    for fn in (consultar_lyricsplus, consultar_lrclib, consultar_lrclib_busqueda):
        # Si ya tenemos coincidencia exacta explícita (<=2.5s) de fuente confiable, omitir búsqueda difusa
        if fn is consultar_lrclib_busqueda and mejor_calidad >= (orden_val['validada'], -2, 1, orden_tipo['linea']):
            break
        try:
            raw = fn(pista)
        except EsperaProveedor as exc:
            espera = exc
            continue
        except Exception:
            continue
        if not isinstance(raw, dict) or not raw:
            continue
        norm = normalizar_respuesta(raw, duracion)
        tipo = norm.get('tipo', 'ninguna')
        if tipo == 'ninguna':
            continue
        val = norm.get('validacion') or {}
        val_est = val.get('estado', 'sin_referencia')
        diff = val.get('diferencia_seg')
        exactitud = -int(round(abs(diff))) if _numero(diff) else -50
        fiab = _fiabilidad_fuente(norm.get('fuente', ''))
        tier = orden_val.get(val_est, 1) if tipo in ('linea', 'palabra') else 0
        calidad = (tier, exactitud, fiab, orden_tipo.get(tipo, 0))
        if calidad > mejor_calidad:
            mejor = raw
            mejor_calidad = calidad
            if tier == orden_val['validada'] and exactitud >= -2 and fiab >= 2 and tipo == 'palabra':
                return mejor

    if mejor:
        return mejor
    if espera is not None:
        raise espera
    return {}


def _clave_desfase_pista(pista) -> str:
    if not isinstance(pista, dict):
        return ''
    titulo = str(pista.get('titulo') or '').strip()
    artista = str(pista.get('artista') or '').strip()
    if not titulo:
        return ''
    dur = pista.get('duracion_seg')
    dur_r = round(float(dur)) if _numero(dur) else 0
    return json.dumps([titulo, artista, dur_r], ensure_ascii=False)


ESTILOS_LETRAS = ('simple', 'flujo', 'cinetico', 'sencillo')
INTENSIDADES_MOVIMIENTO = ('suave', 'media', 'expresiva')
MODOS_VERSOS_LARGOS = ('bloques', 'desplazar')


def normalizar_clave_reproductor(nombre: str) -> str:
    """Agrupa nombres de reproductores (ej. 'Google Chrome', 'chromium.instance123') en una clave estable."""
    raw = str(nombre or '').strip().lower()
    if not raw:
        return ''
    if 'spotify' in raw:
        return 'spotify'
    if 'firefox' in raw or 'zen' in raw or 'librewolf' in raw:
        return 'firefox'
    if any(k in raw for k in ('chrome', 'chromium', 'brave', 'edge', 'vivaldi', 'opera')):
        return 'chromium'
    if 'vlc' in raw:
        return 'vlc'
    if 'mpv' in raw:
        return 'mpv'
    limpio = re.sub(r'[^a-z0-9_-]+', '', raw.split('.')[0])[:32]
    return limpio


class ServicioLetras:
    def __init__(self, ruta: Path, get_pista, permitido=lambda: True, descargar=consultar_proveedores):
        self.ruta, self.get_pista, self.permitido, self.descargar = ruta, get_pista, permitido, descargar
        self._desfases_ruta = ruta.with_name('letras_desfases.json')
        self._lock = threading.RLock()
        self._opciones = {
            'activo': False,
            'desfase_ms': 0,
            'modo_barra': 'cancion',
            'estilo_letras': 'simple',
            'intensidad_movimiento': 'media',
            'mostrar_contexto': True,
            'versos_largos': 'bloques',
            'ocultar_micro_letra': True,
            'desfases_reproductor': {},
        }
        self._desfases = OrderedDict()
        self._cache = OrderedDict()
        self._hilo = None
        self._cerrado = False
        self._generation = 0
        self._clave = ''
        self._esperar = 0
        try:
            data = json.loads(ruta.read_text(encoding='utf8'))
            self.validar(data);self._opciones.update(data)
        except (OSError, ValueError, TypeError):
            pass
        try:
            raw_df = json.loads(self._desfases_ruta.read_text(encoding='utf8'))
            if isinstance(raw_df, dict):
                for k, v in list(raw_df.items())[-200:]:
                    if isinstance(k, str) and type(v) is int and -180000 <= v <= 180000:
                        self._desfases[k] = v
        except (OSError, ValueError, TypeError):
            pass

    @staticmethod
    def validar(data):
        permitidas = {
            'activo', 'desfase_ms', 'modo_barra', 'estilo_letras',
            'intensidad_movimiento', 'mostrar_contexto', 'versos_largos',
            'ocultar_micro_letra', 'desfases_reproductor', 'desfase_pista_ms',
        }
        if not isinstance(data, dict) or set(data) - permitidas:
            raise ValueError('Opciones de letras desconocidas')
        if 'activo' in data and type(data['activo']) is not bool:
            raise ValueError('Activo requiere un booleano')
        if 'desfase_ms' in data and (type(data['desfase_ms']) is not int or not -20000 <= data['desfase_ms'] <= 20000):
            raise ValueError('Desfase entre -20000 y 20000 ms')
        if 'modo_barra' in data and data['modo_barra'] not in ('cancion', 'letra'):
            raise ValueError('Modo de barra inválido')
        if 'estilo_letras' in data and data['estilo_letras'] not in ESTILOS_LETRAS:
            raise ValueError('Estilo de letras inválido')
        if 'intensidad_movimiento' in data and data['intensidad_movimiento'] not in INTENSIDADES_MOVIMIENTO:
            raise ValueError('Intensidad de movimiento inválida')
        if 'mostrar_contexto' in data and type(data['mostrar_contexto']) is not bool:
            raise ValueError('Mostrar contexto requiere un booleano')
        if 'versos_largos' in data and data['versos_largos'] not in MODOS_VERSOS_LARGOS:
            raise ValueError('Modo de versos largos inválido')
        if 'ocultar_micro_letra' in data and type(data['ocultar_micro_letra']) is not bool:
            raise ValueError('Ocultar micrófono requiere un booleano')
        if 'desfases_reproductor' in data:
            mapa = data['desfases_reproductor']
            if not isinstance(mapa, dict) or len(mapa) > 32:
                raise ValueError('Compensación por reproductor inválida')
            for k, v in mapa.items():
                if not isinstance(k, str) or not normalizar_clave_reproductor(k):
                    raise ValueError('Nombre de reproductor inválido')
                if v is not None and (type(v) is not int or not -20000 <= v <= 20000):
                    raise ValueError('Compensación por reproductor entre -20000 y 20000 ms')
        if 'desfase_pista_ms' in data:
            val = data['desfase_pista_ms']
            if val is not None and (type(val) is not int or not -180000 <= val <= 180000):
                raise ValueError('Desfase por pista entre -180000 y 180000 ms')

    def actualizar(self, data):
        self.validar(data)
        patch = dict(data)
        tiene_pista_ms = 'desfase_pista_ms' in patch
        pista_ms = patch.pop('desfase_pista_ms', None)
        pista = self.get_pista().get('pista') if tiene_pista_ms else None
        with self._lock:
            if patch:
                next_options = copy.deepcopy(self._opciones)
                if 'desfases_reproductor' in patch:
                    mapa_actual = dict(next_options.get('desfases_reproductor') or {})
                    for raw_k, val in patch.pop('desfases_reproductor').items():
                        clave = normalizar_clave_reproductor(raw_k)
                        if not clave:
                            continue
                        if val is None:
                            mapa_actual.pop(clave, None)
                        else:
                            mapa_actual[clave] = int(val)
                    while len(mapa_actual) > 32:
                        mapa_actual.pop(next(iter(mapa_actual)))
                    next_options['desfases_reproductor'] = mapa_actual
                next_options.update(patch)
                escribir_json_atomico(self.ruta, next_options)
                self._opciones = next_options
                self._generation += 1
            if tiene_pista_ms:
                dkey = _clave_desfase_pista(pista)
                if dkey:
                    if pista_ms is None:
                        self._desfases.pop(dkey, None)
                    else:
                        self._desfases[dkey] = pista_ms
                        self._desfases.move_to_end(dkey)
                        while len(self._desfases) > 200:
                            self._desfases.popitem(last=False)
                    escribir_json_atomico(self._desfases_ruta, dict(self._desfases))
        return self.estado()

    def estado(self):
        pista = self.get_pista().get('pista')
        key = json.dumps([pista.get('reproductor', ''), pista.get('titulo', ''), pista.get('artista', ''), pista.get('album', ''), pista.get('duracion_seg')], ensure_ascii=False) if pista else ''
        dkey = _clave_desfase_pista(pista)
        with self._lock:
            if key != self._clave:
                self._clave = key;self._generation += 1
            result = {'opciones': copy.deepcopy(self._opciones), 'clave': key, 'pista': pista,
                      'desfase_pista_ms': self._desfases.get(dkey) if dkey else None,
                      'lineas': [], 'tipo': 'ninguna', 'fuente': 'LRCLIB', 'estado': 'desactivado'}
            if not self._opciones['activo'] or self._cerrado:
                return result
            if not self.permitido():
                result['estado'] = 'sin_internet';return result
            if not pista or not pista.get('titulo') or not pista.get('artista'):
                result['estado'] = 'sin_pista';return result
            cache = self._cache.get(key)
            if cache and cache[0] > time.monotonic():
                result.update(copy.deepcopy(cache[1]));return result
            if time.monotonic() < self._esperar:
                result['estado'] = 'esperando_proveedor';return result
            result['estado'] = 'cargando'
            if not self._hilo or not self._hilo.is_alive():
                generation = self._generation
                self._hilo = threading.Thread(target=self._leer, args=(key, dict(pista), generation), daemon=True, name='taki-letras')
                self._hilo.start()
            return result

    def _leer(self, key, pista, generation):
        ttl = 600
        try:
            data = normalizar_respuesta(self.descargar(pista), pista.get('duracion_seg'))
            data['estado'] = 'lista' if data['tipo'] != 'ninguna' else 'no_encontrada'
            ttl = 3600 if data['tipo'] != 'ninguna' else 600
        except EsperaProveedor as exc:
            with self._lock:
                self._esperar = time.monotonic() + exc.segundos
            return
        except Exception:
            data = {'estado': 'error', 'tipo': 'ninguna', 'lineas': []};ttl = 60
        with self._lock:
            if not self._cerrado and generation == self._generation and key == self._clave and self._opciones['activo']:
                self._cache[key] = (time.monotonic()+ttl, data)
                self._cache.move_to_end(key)
                while len(self._cache) > 32:
                    self._cache.popitem(last=False)
            self._esperar = max(self._esperar, time.monotonic()+0.3)

    def cerrar(self):
        with self._lock:
            self._cerrado = True;self._generation += 1;self._cache.clear()
