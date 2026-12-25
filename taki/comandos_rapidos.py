"""Enrutador local de comandos básicos (baja latencia, sin pasar por el LLM).

Intercepta únicamente órdenes cotidianas inequívocas (control multimedia,
volumen, hora, fecha, canción actual y batería) respetando siempre los
ajustes del usuario y el GestorPermisos. Cualquier frase ambigua, compuesta
o de búsqueda de contenido pasa al cerebro conversacional normal.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import re
from typing import Any, Callable, Optional
import unicodedata


_MODOS_CONFIRMACION = frozenset({"sonido", "voz", "silencio"})

_DIAS_ES = (
    "lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo",
)
_MESES_ES = (
    "", "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
)

# Conectores que indican una orden compuesta o explicación (debe ir a Gemini).
_CONECTORES_COMPUESTOS_RE = re.compile(
    r"\b(?:pero|luego|despues|tambien|ademas|porque|cuando|mientras|aunque|sino|entonces)\b"
)

# Palabras que indican búsqueda de artista/canción/video específico (debe ir a Gemini).
_SENALES_BUSQUEDA_RE = re.compile(
    r"\b(?:youtube|spotify|busca|buscar|buscame|encontrar|encuentra|escuchar\s+a|"
    r"cancion\s+de|rola\s+de|musica\s+de|video\s+de|algo\s+de|disco\s+de|album\s+de|"
    r"la\s+de|el\s+de|uno\s+de|una\s+de|playlist|lista\s+de)\b"
)

# Prefijos de cortesía que pueden preceder a una orden básica.
_PREFIJOS_CORTESIA = (
    "por favor", "porfa", "porfis", "oye", "hey", "ey", "hola", "disculpa",
    "a ver", "hazme el favor de", "serias tan amable de",
    "me podrias", "me puedes", "podrias", "puedes", "quiero que", "necesito que",
    "te pido que", "por favor puedes", "por favor podrias",
)

# Sufijos de cortesía que pueden cerrar una orden básica.
_SUFIJOS_CORTESIA = (
    "por favor", "porfa", "porfis", "gracias", "muchas gracias",
    "porfi", "un poco", "un poquito", "tantito", "un rato",
    "ahorita", "ahora mismo", "ahora", "ya", "porfa ya",
)

# Catálogo amplio de frases exactas tras normalizar y limpiar cortesía.
_FRASES_PAUSAR = frozenset({
    "pausa", "pausar", "pausalo", "pausala", "pausame", "pausar todo",
    "pon pausa", "ponle pausa", "poner pausa", "ponerle pausa",
    "pon en pausa", "ponlo en pausa", "ponla en pausa",
    "poner en pausa", "ponerlo en pausa", "ponerla en pausa",
    "ponle en pausa", "mete pausa", "dale pausa", "dale a pausa", "haz pausa",
    "pausa la musica", "pausar la musica", "pausa musica",
    "pausa la cancion", "pausar la cancion", "pausa esta cancion",
    "pausa la rola", "pausar la rola", "pausa la pista", "pausa el tema",
    "pausa el video", "pausar el video", "pausa este video",
    "pausa el audio", "pausa la reproduccion", "pausar la reproduccion",
    "pausa eso", "pausa esto", "pausame la musica", "pausame la cancion",
    "pausa lo que esta sonando", "pausa lo que estaba sonando",
    "pausa lo que estoy escuchando", "pausa lo que estaba escuchando",
    "pausa lo que esta reproduciendo", "pausa lo que estaba reproduciendo",
    "deten", "detener", "detenlo", "detenla",
    "deten la musica", "detener la musica", "deten la cancion", "detener la cancion",
    "deten el video", "detener el video", "deten el audio", "deten la reproduccion",
    "para", "parar", "paralo", "parala",
    "para la musica", "parar la musica", "para la cancion", "parar la cancion",
    "para la rola", "para el video", "parar el video", "para el audio",
    "para la reproduccion", "stop", "quita la musica", "quitar la musica",
    "quita la cancion", "apaga la musica", "calla la musica",
})

_FRASES_REPRODUCIR = frozenset({
    "play", "reproduce", "reproducir", "reproducelo", "reproducela",
    "reanuda", "reanudar", "reanudalo", "reanudala",
    "continua", "continuar", "sigue", "seguir", "resume", "resumir",
    "despausa", "despausar", "despausalo", "despausala",
    "quita pausa", "quitar pausa", "quita la pausa", "quitar la pausa",
    "pon play", "ponle play", "poner play", "ponerle play",
    "dale play", "darle play", "dale a play", "pon el play", "ponle el play",
    "pon play a la cancion", "ponle play a la cancion", "poner play a la cancion", "ponerle play a la cancion",
    "pon play a la musica", "ponle play a la musica", "poner play a la musica", "ponerle play a la musica",
    "pon play al video", "ponle play al video", "poner play al video", "ponerle play al video",
    "pon play a la rola", "ponle play a la rola", "pon play a la pista", "ponle play a la pista",
    "pon play a eso", "ponle play a eso", "pon play a esto", "ponle play a esto",
    "pon play a lo que estaba reproduciendo", "ponle play a lo que estaba reproduciendo",
    "poner play a lo que estaba reproduciendo", "ponerle play a lo que estaba reproduciendo",
    "pon play a lo que estaba sonando", "ponle play a lo que estaba sonando",
    "ponerle play a lo que estaba sonando",
    "pon play a lo que estaba escuchando", "ponle play a lo que estaba escuchando",
    "ponerle play a lo que estaba escuchando",
    "dale play a la cancion", "dale play a la musica", "dale play al video",
    "dale play a lo que estaba reproduciendo", "dale play a lo que estaba escuchando",
    "reanuda la musica", "reanudar la musica", "reanuda la cancion", "reanudar la cancion",
    "reanuda la rola", "reanuda el video", "reanudar el video", "reanuda el audio",
    "reanuda la reproduccion", "reanudar la reproduccion",
    "reanuda lo que estaba reproduciendo", "reanuda lo que estaba escuchando",
    "continua la musica", "continuar la musica", "continua la cancion", "continuar la cancion",
    "continua el video", "continuar el video", "continua reproduciendo", "continuar reproduciendo",
    "sigue reproduciendo", "seguir reproduciendo", "sigue con la musica", "sigue con la cancion",
    "sigue la musica", "sigue la cancion", "sigue el video",
    "vuelve a poner la musica", "vuelve a poner la cancion", "vuelve a reproducir",
    "pon la musica", "pon otra vez la musica",
})

_FRASES_SIGUIENTE = frozenset({
    "siguiente", "next", "salta", "saltar", "saltala", "saltalo",
    "pasala", "pasalo", "cambia", "cambiar", "cambiala", "cambialo",
    "adelanta", "brinca", "brincala", "brincalo",
    "otra", "otra cancion", "otra rola", "otro tema", "otro video",
    "siguiente cancion", "siguiente pista", "siguiente tema", "siguiente video", "siguiente rola",
    "la siguiente", "la siguiente cancion", "la que sigue", "el que sigue",
    "pon la siguiente", "poner la siguiente", "pon la siguiente cancion", "pon la que sigue",
    "pon otra", "pon otra cancion", "pon otra rola", "pon otro video",
    "cambia la cancion", "cambiar la cancion", "cambia de cancion", "cambiar de cancion",
    "cambia la musica", "cambiar la musica", "cambia de musica", "cambiar de musica",
    "cambia la rola", "cambia de rola", "cambia el tema", "cambia de tema",
    "cambia la pista", "cambia de pista", "cambia el video", "cambia de video",
    "pasa la cancion", "pasar la cancion", "pasa de cancion", "pasar de cancion",
    "pasa la rola", "pasa de rola", "pasa el video", "pasa a la siguiente",
    "pasa a la siguiente cancion", "pasa a la otra", "pasa a la otra cancion",
    "pasa al siguiente", "pasa al siguiente video", "pasa a la que sigue",
    "salta esta", "saltar esta", "salta esta cancion", "saltar esta cancion",
    "salta la cancion", "saltar la cancion", "salta la rola", "salta este video",
    "brinca esta", "brinca esta cancion", "brinca la cancion", "brinca la rola",
    "adelanta a la siguiente", "adelanta la cancion",
})

_FRASES_ANTERIOR = frozenset({
    "anterior", "previa", "previous", "prev", "atras",
    "regresa", "regresar", "regresala", "regresalo", "regresale",
    "devuelve", "devolver", "devuelvela", "devuelvelo",
    "vuelve", "retrocede", "repite", "repetir", "repitela", "repitelo",
    "cancion anterior", "pista anterior", "tema anterior", "video anterior", "rola anterior",
    "la anterior", "la cancion anterior", "la pasada", "la cancion pasada", "la de antes",
    "el video anterior", "el anterior",
    "pon la anterior", "poner la anterior", "pon la cancion anterior",
    "pon la pasada", "pon la rola anterior", "pon el video anterior",
    "vuelve a la anterior", "volver a la anterior", "vuelve a la cancion anterior",
    "regresa la cancion", "regresar la cancion", "regresa a la anterior",
    "regresa a la cancion anterior", "regresa a la pasada", "regresa al video anterior",
    "regresa la rola", "devuelve la cancion", "devolver la cancion",
    "repite la cancion", "repetir la cancion", "repite esta", "repite esta cancion",
    "repite la rola", "repite este video", "ponla otra vez", "ponla de nuevo",
    "pon esta otra vez", "pon otra vez esta cancion",
})

_FRASES_SUBIR_VOL = frozenset({
    "sube volumen", "sube el volumen", "subir volumen", "subir el volumen",
    "subele", "subele mas", "subele al volumen", "subele el volumen",
    "subele a la musica", "subele a la cancion", "subele al audio", "subele al sonido",
    "mas volumen", "mas fuerte", "mas alto", "sube la musica", "subir la musica",
    "sube el audio", "subir el audio", "sube el sonido", "subir el sonido",
    "aumenta el volumen", "aumentar el volumen", "incrementa el volumen",
    "alza el volumen", "alzar el volumen", "ponlo mas fuerte", "ponlo mas alto",
    "ponla mas fuerte", "ponla mas alta", "dale mas volumen",
})

_FRASES_BAJAR_VOL = frozenset({
    "baja volumen", "baja el volumen", "bajar volumen", "bajar el volumen",
    "bajale", "bajale mas", "bajale al volumen", "bajale el volumen",
    "bajale a la musica", "bajale a la cancion", "bajale al audio", "bajale al sonido",
    "menos volumen", "mas bajo", "mas bajito", "mas quedito", "mas suave",
    "baja la musica", "bajar la musica", "baja el audio", "bajar el audio",
    "baja el sonido", "bajar el sonido", "disminuye el volumen", "disminuir el volumen",
    "reduce el volumen", "reducir el volumen", "ponlo mas bajo", "ponlo mas bajito",
    "ponla mas baja", "ponla mas bajita", "quita volumen",
})

_FRASES_SILENCIAR = frozenset({
    "silencia", "silenciar", "silencialo", "silencia todo",
    "silencia el volumen", "silenciar el volumen", "silencia el audio", "silenciar el audio",
    "silencia el sonido", "silenciar el sonido", "silencia la compu", "silencia la computadora",
    "silencia la pc", "silencia el equipo",
    "mute", "mutea", "mutear", "mutealo", "pon mute", "pon en mute", "poner en mute",
    "pon en silencio", "ponlo en silencio", "poner en silencio", "sin sonido",
    "quita el sonido", "quitar el sonido", "quita el audio", "quitar el audio",
    "quita el volumen", "quitar el volumen", "apaga el sonido", "apagar el sonido",
    "apaga el audio", "apagar el audio", "volumen en cero", "volumen a cero", "pon el volumen en cero",
})

_FRASES_ACTIVAR_SONIDO = frozenset({
    "desilencia", "desilenciar", "unmute", "desmutea", "desmutear", "desmutealo",
    "quita silencio", "quita el silencio", "quitar el silencio",
    "quita mute", "quita el mute", "quitar el mute",
    "activa el sonido", "activar el sonido", "activa el audio", "activar el audio",
    "devuelve el sonido", "devolver el sonido", "regresa el sonido", "regresa el audio",
    "pon el sonido", "poner el sonido", "pon el audio", "poner el audio",
    "reactiva el sonido", "reactivar el sonido", "reactiva el audio", "reactivar el audio",
})

_FRASES_HORA = frozenset({
    "hora", "la hora", "hora actual", "que hora es", "que horas son",
    "que hora tienes", "que hora marca", "que hora traes", "a que hora estamos",
    "dime la hora", "dame la hora", "decirme la hora", "darme la hora",
    "cual es la hora", "cual es la hora actual", "tienes la hora",
    "me dices la hora", "me das la hora", "sabes que hora es", "sabes que horas son",
})

_FRASES_FECHA = frozenset({
    "fecha", "la fecha", "fecha de hoy", "fecha actual",
    "que dia es", "que dia es hoy", "que fecha es", "que fecha es hoy",
    "a que dia estamos", "a que fecha estamos", "a cuanto estamos", "a cuanto estamos hoy",
    "cual es la fecha", "cual es la fecha de hoy", "dime la fecha", "dame la fecha",
    "dime que dia es hoy", "dime que fecha es hoy", "que dia estamos",
})

_FRASES_CANCION_ACTUAL = frozenset({
    "que cancion es", "que cancion es esta", "que cancion esta sonando",
    "que cancion suena", "que esta sonando", "que suena",
    "que estoy escuchando", "que estamos escuchando",
    "como se llama esta cancion", "como se llama la cancion",
    "como se llama esta rola", "como se llama la rola",
    "que rola es", "que rola es esta", "que rola esta sonando",
    "que musica es", "que musica esta sonando", "cual es esta cancion",
    "cual cancion esta sonando", "que pista es", "que tema es",
})

_FRASES_BATERIA = frozenset({
    "bateria", "la bateria", "nivel de bateria", "porcentaje de bateria",
    "cuanta bateria tengo", "cuanta bateria queda", "cuanta bateria tiene",
    "cuanta bateria le queda", "cuanta pila tengo", "cuanta pila queda",
    "cuanta pila tiene", "cuanta pila le queda",
    "como esta la bateria", "como va la bateria", "como esta la pila",
    "cuanto de bateria tengo", "cuanto tiene de bateria",
})

_OBJETO_MEDIA = (
    r"(?:la\s+musica|la\s+cancion|esta\s+cancion|la\s+rola|esta\s+rola|"
    r"la\s+pista|esta\s+pista|el\s+tema|este\s+tema|el\s+video|este\s+video|"
    r"el\s+audio|la\s+reproduccion|eso|esto|"
    r"lo\s+que\s+(?:esta|estaba|estoy)\s+(?:sonando|escuchando|reproduciendo))"
)
_RE_PAUSA_COMP = re.compile(
    rf"^(?:(?:pon|ponle|poner|ponerle|mete|dale|darle|haz)\s+(?:en\s+)?pausa\s+(?:a|al)|"
    rf"(?:pausa|pausar|pausame|deten|detener|para|parar|quita|quitar|apaga|calla)\s+){_OBJETO_MEDIA}$"
)
_RE_PAUSA_AL = re.compile(
    r"^(?:pon|ponle|poner|ponerle|mete|dale|darle)\s+(?:en\s+)?pausa\s+al\s+(?:video|audio|tema)$"
)
_RE_PLAY_COMP = re.compile(
    rf"^(?:(?:pon|ponle|poner|ponerle|dale|darle)\s+(?:el\s+)?play\s+(?:a|al)\s+|"
    rf"(?:reanuda|reanudar|continua|continuar|sigue|seguir|despausa|despausar)\s+(?:con\s+)?){_OBJETO_MEDIA}$"
)
_RE_PLAY_AL = re.compile(
    r"^(?:pon|ponle|poner|ponerle|dale|darle)\s+(?:el\s+)?play\s+al\s+(?:video|audio|tema)$"
)
_RE_SIGUIENTE_COMP = re.compile(
    r"^(?:pasa|pasar|salta|saltar|brinca|brincar|cambia|cambiar|adelanta|adelantar|pon|poner)\s+"
    r"(?:a\s+|de\s+)?(?:la\s+|el\s+)?(?:siguiente|otra|otro|que\s+sigue)"
    r"(?:\s+(?:cancion|rola|pista|tema|video|musica))?$"
)
_RE_ANTERIOR_COMP = re.compile(
    r"^(?:regresa|regresar|vuelve|volver|devuelve|devolver|pon|poner|repite|repetir)\s+"
    r"(?:a\s+)?(?:la\s+|el\s+)?(?:anterior|pasada|cancion\s+anterior|rola\s+anterior|pista\s+anterior|tema\s+anterior|video\s+anterior|cancion\s+pasada|de\s+antes)$"
)
_RE_FECHA_COMP = re.compile(
    r"^(?:(?:dime|dame|decirme|darme|sabes|cual\s+es)\s+)?(?:la\s+fecha|que\s+dia\s+es|que\s+fecha\s+es)(?:\s+de\s+hoy|\s+hoy)?$"
)
_RE_HORA_COMP = re.compile(
    r"^(?:(?:dime|dame|decirme|darme|sabes|cual\s+es|tienes)\s+)?(?:la\s+hora|que\s+hora\s+es|que\s+horas\s+son)(?:\s+actual)?$"
)

_RE_SUBIR_PCT = re.compile(
    r"^(?:sube|subir|subele|aumenta|aumentar|incrementa|alza|mas)\s+"
    r"(?:el\s+|al\s+|a\s+la\s+)?(?:volumen|audio|sonido|musica)?\s*"
    r"(?:un\s+)?(\d{1,3})\s*(?:%|por\s*ciento)?$"
)
_RE_BAJAR_PCT = re.compile(
    r"^(?:baja|bajar|bajale|disminuye|disminuir|reduce|reducir|menos)\s+"
    r"(?:el\s+|al\s+|a\s+la\s+)?(?:volumen|audio|sonido|musica)?\s*"
    r"(?:un\s+)?(\d{1,3})\s*(?:%|por\s*ciento)?$"
)
_RE_PONER_VOL_PCT = re.compile(
    r"^(?:(?:pon|poner|ponle|deja|dejar|ajusta|ajustar|fija|fijar|coloca)\s+)?"
    r"(?:el\s+)?(?:volumen|audio|sonido)\s+"
    r"(?:a|al|en)\s+(\d{1,3})\s*(?:%|por\s*ciento)?$"
)
_RE_VOL_PALABRA = re.compile(
    r"^(?:(?:pon|poner|ponle|deja|sube|baja)\s+)?(?:el\s+)?volumen\s+"
    r"(?:al\s+|a\s+la\s+|en\s+)?(maximo|tope|cien|mitad|medio|minimo)$"
)


@dataclass(frozen=True)
class ComandoRapido:
    """Intención local reconocida sin necesidad de consultar el LLM."""

    tipo: str  # 'musica' | 'volumen' | 'hora' | 'fecha' | 'cancion_actual' | 'bateria'
    accion: str
    porcentaje: int = 0
    hablar_siempre: bool = False


@dataclass(frozen=True)
class ResultadoRapido:
    """Resultado de ejecutar un comando rápido respetando ajustes y permisos."""

    texto: str
    hablar_siempre: bool
    es_error: bool = False
    tipo: str = ""
    accion: str = ""


def _normalizar(texto: str) -> str:
    nfkd = unicodedata.normalize("NFKD", (texto or "").lower())
    sin_acentos = "".join(c for c in nfkd if not unicodedata.combining(c))
    limpio = re.sub(r"[^\w\s%]", " ", sin_acentos)
    return re.sub(r"\s+", " ", limpio).strip()


def _limpiar_cortesia(texto_norm: str) -> str:
    s = texto_norm.strip()
    cambiado = True
    while cambiado and s:
        cambiado = False
        for pref in sorted(_PREFIJOS_CORTESIA, key=len, reverse=True):
            if s.startswith(pref + " "):
                s = s[len(pref) + 1:].strip()
                cambiado = True
                break
        for suf in sorted(_SUFIJOS_CORTESIA, key=len, reverse=True):
            if s.endswith(" " + suf):
                s = s[: -(len(suf) + 1)].strip()
                cambiado = True
                break
    return s


def detectar_comando_rapido(mensaje: str) -> Optional[ComandoRapido]:
    """Detecta un comando cotidiano inequívoco o devuelve None para delegar en el LLM."""
    norm = _normalizar(mensaje)
    if not norm:
        return None
    limpio = _limpiar_cortesia(norm)
    if not limpio:
        return None

    # Rechazar órdenes compuestas, demasiado largas o que buscan contenido específico.
    palabras = limpio.split()
    if len(palabras) > 11:
        return None
    if " y " in f" {limpio} " or _CONECTORES_COMPUESTOS_RE.search(limpio):
        return None
    if _SENALES_BUSQUEDA_RE.search(limpio):
        return None

    # 1. Controles multimedia (confirmación rápida configurable: sonido / voz / silencio)
    if limpio in _FRASES_PAUSAR or _RE_PAUSA_COMP.match(limpio) or _RE_PAUSA_AL.match(limpio):
        return ComandoRapido("musica", "pausar", hablar_siempre=False)
    if limpio in _FRASES_REPRODUCIR or _RE_PLAY_COMP.match(limpio) or _RE_PLAY_AL.match(limpio):
        return ComandoRapido("musica", "reproducir", hablar_siempre=False)
    if limpio in _FRASES_SIGUIENTE or _RE_SIGUIENTE_COMP.match(limpio):
        return ComandoRapido("musica", "siguiente", hablar_siempre=False)
    if limpio in _FRASES_ANTERIOR or _RE_ANTERIOR_COMP.match(limpio):
        return ComandoRapido("musica", "anterior", hablar_siempre=False)

    # 2. Volumen (frases exactas y porcentajes)
    if limpio in _FRASES_SILENCIAR:
        return ComandoRapido("volumen", "silenciar", hablar_siempre=False)
    if limpio in _FRASES_ACTIVAR_SONIDO:
        return ComandoRapido("volumen", "activar_sonido", hablar_siempre=False)
    if limpio in _FRASES_SUBIR_VOL:
        return ComandoRapido("volumen", "subir", porcentaje=10, hablar_siempre=False)
    if limpio in _FRASES_BAJAR_VOL:
        return ComandoRapido("volumen", "bajar", porcentaje=10, hablar_siempre=False)

    m = _RE_PONER_VOL_PCT.match(limpio)
    if m:
        pct = max(0, min(100, int(m.group(1))))
        return ComandoRapido("volumen", "poner", porcentaje=pct, hablar_siempre=False)

    m = _RE_VOL_PALABRA.match(limpio)
    if m:
        mapa_pal = {"maximo": 100, "tope": 100, "cien": 100, "mitad": 50, "medio": 50, "minimo": 10}
        return ComandoRapido("volumen", "poner", porcentaje=mapa_pal[m.group(1)], hablar_siempre=False)

    m = _RE_SUBIR_PCT.match(limpio)
    if m:
        pct = max(5, min(50, int(m.group(1))))
        return ComandoRapido("volumen", "subir", porcentaje=pct, hablar_siempre=False)

    m = _RE_BAJAR_PCT.match(limpio)
    if m:
        pct = max(5, min(50, int(m.group(1))))
        return ComandoRapido("volumen", "bajar", porcentaje=pct, hablar_siempre=False)

    # 3. Consultas instantáneas de información (siempre se responden hablando)
    if limpio in _FRASES_HORA or _RE_HORA_COMP.match(limpio):
        return ComandoRapido("hora", "consultar", hablar_siempre=True)
    if limpio in _FRASES_FECHA or _RE_FECHA_COMP.match(limpio):
        return ComandoRapido("fecha", "consultar", hablar_siempre=True)
    if limpio in _FRASES_CANCION_ACTUAL:
        return ComandoRapido("cancion_actual", "estado", hablar_siempre=True)
    if limpio in _FRASES_BATERIA:
        return ComandoRapido("bateria", "consultar", hablar_siempre=True)

    return None


def formatear_hora_natural(ahora: Optional[datetime] = None) -> str:
    """Devuelve la hora actual en español natural y cómodo para leerse en voz alta."""
    dt = ahora or datetime.now()
    h24 = dt.hour
    m = dt.minute
    h12 = h24 % 12 or 12
    if h24 == 0:
        tramo = "de la madrugada"
    elif h24 < 6:
        tramo = "de la madrugada"
    elif h24 < 12:
        tramo = "de la mañana"
    elif h24 < 19:
        tramo = "de la tarde"
    else:
        tramo = "de la noche"
    verbo = "Es la" if h12 == 1 else "Son las"
    hora_txt = "una" if h12 == 1 else str(h12)
    if m == 0:
        return f"{verbo} {hora_txt} en punto {tramo}."
    if m == 15:
        return f"{verbo} {hora_txt} y cuarto {tramo}."
    if m == 30:
        return f"{verbo} {hora_txt} y media {tramo}."
    return f"{verbo} {hora_txt} con {m} {tramo}."


def formatear_fecha_natural(ahora: Optional[datetime] = None) -> str:
    """Devuelve la fecha de hoy en español natural."""
    dt = ahora or datetime.now()
    dia_sem = _DIAS_ES[dt.weekday()]
    mes = _MESES_ES[dt.month]
    return f"Hoy es {dia_sem} {dt.day} de {mes} de {dt.year}."


def _consultar_bateria() -> str:
    try:
        import psutil

        bat = psutil.sensors_battery()
    except Exception:
        bat = None
    if bat is None:
        return "Este equipo está conectado a corriente y no reporta batería."
    pct = int(round(bat.percent))
    estado = "cargando" if bat.power_plugged else "en batería"
    return f"Tienes {pct}% de batería, {estado}."


def _buscar_funcion_envuelta(herramientas: Any, nombre: str) -> Optional[Callable]:
    """Obtiene la función ya envuelta con GestorPermisos desde herramientas.lista_funciones()."""
    if herramientas is None:
        return None
    lista = getattr(herramientas, "lista_funciones", None)
    if callable(lista):
        for fn in lista():
            if getattr(fn, "__name__", "") == nombre:
                return fn
        return None
    fn = getattr(herramientas, nombre, None)
    return fn if callable(fn) else None


def intentar_comando_rapido(
    mensaje: str,
    herramientas: Any,
    *,
    ajustes: Any = None,
    reproductores: Any = None,
    ahora: Optional[datetime] = None,
    on_refrescar_musica: Optional[Callable[[], None]] = None,
) -> Optional[ResultadoRapido]:
    """Ejecuta un comando rápido si coincide; devuelve None para delegar al LLM."""
    cmd = detectar_comando_rapido(mensaje)
    if cmd is None:
        return None

    if cmd.tipo == "hora":
        return ResultadoRapido(
            texto=formatear_hora_natural(ahora),
            hablar_siempre=True,
            tipo=cmd.tipo,
            accion=cmd.accion,
        )

    if cmd.tipo == "fecha":
        return ResultadoRapido(
            texto=formatear_fecha_natural(ahora),
            hablar_siempre=True,
            tipo=cmd.tipo,
            accion=cmd.accion,
        )

    if cmd.tipo == "bateria":
        return ResultadoRapido(
            texto=_consultar_bateria(),
            hablar_siempre=True,
            tipo=cmd.tipo,
            accion=cmd.accion,
        )

    if cmd.tipo == "cancion_actual":
        if reproductores is not None:
            try:
                pista = reproductores.actual(incluir_pausado=True)
            except Exception:
                pista = None
            if pista and pista.titulo:
                extra = f" de {pista.artista}" if pista.artista else ""
                verbo = "Está sonando" if pista.estado == "Playing" else "Está en pausa"
                return ResultadoRapido(
                    texto=f"{verbo} {pista.titulo}{extra}.",
                    hablar_siempre=True,
                    tipo=cmd.tipo,
                    accion=cmd.accion,
                )
        fn_mus = _buscar_funcion_envuelta(herramientas, "controlar_musica")
        if fn_mus is not None:
            out = str(fn_mus("estado"))
            return ResultadoRapido(texto=out, hablar_siempre=True, tipo=cmd.tipo, accion=cmd.accion)
        return ResultadoRapido(
            texto="No hay música reproduciéndose ahora mismo.",
            hablar_siempre=True,
            tipo=cmd.tipo,
            accion=cmd.accion,
        )

    # Acciones de control de PC: deben respetar ajustes['pc_control'] y GestorPermisos.
    if ajustes is not None and not ajustes.activo("pc_control"):
        return ResultadoRapido(
            texto="El control multimedia y de volumen está desactivado en Ajustes.",
            hablar_siempre=True,
            es_error=True,
            tipo=cmd.tipo,
            accion=cmd.accion,
        )

    if cmd.tipo == "musica":
        fn = _buscar_funcion_envuelta(herramientas, "controlar_musica")
        if fn is None:
            return ResultadoRapido(
                texto="El control de música no está disponible ahora mismo.",
                hablar_siempre=True,
                es_error=True,
                tipo=cmd.tipo,
                accion=cmd.accion,
            )
        raw = str(fn(cmd.accion))
        if callable(on_refrescar_musica):
            try:
                on_refrescar_musica()
            except Exception:
                pass
        low = raw.lower()
        es_err = any(
            k in low
            for k in (
                "no hay ningún", "no encontré", "no ejecuté", "siguió en pausa",
                "no reconocida", "denegado", "no permite", "no admite",
            )
        )
        if es_err:
            return ResultadoRapido(texto=raw, hablar_siempre=True, es_error=True, tipo=cmd.tipo, accion=cmd.accion)
        etiquetas = {
            "pausar": "Pausado.",
            "reproducir": "Reproduciendo.",
            "siguiente": "Siguiente canción.",
            "anterior": "Canción anterior.",
        }
        return ResultadoRapido(
            texto=etiquetas.get(cmd.accion, "Listo."),
            hablar_siempre=False,
            es_error=False,
            tipo=cmd.tipo,
            accion=cmd.accion,
        )

    if cmd.tipo == "volumen":
        fn = _buscar_funcion_envuelta(herramientas, "controlar_volumen")
        if fn is None:
            return ResultadoRapido(
                texto="El control de volumen no está disponible ahora mismo.",
                hablar_siempre=True,
                es_error=True,
                tipo=cmd.tipo,
                accion=cmd.accion,
            )
        raw = str(fn(cmd.accion, cmd.porcentaje))
        low = raw.lower()
        es_err = any(k in low for k in ("no encontré", "no ejecuté", "no reconocida", "denegado"))
        return ResultadoRapido(
            texto=raw,
            hablar_siempre=es_err,
            es_error=es_err,
            tipo=cmd.tipo,
            accion=cmd.accion,
        )

    return None


def generar_onda_confirmacion(tipo: str = "ok", sr: int = 24000):
    """Sintetiza un tono corto y suave (fade-in/out sin clics) en memoria con numpy."""
    import numpy as np

    if tipo == "error":
        notas = ((440.0, 0.055), (330.0, 0.075))
    else:
        # Micro-chime cálido ascendente (~95 ms total, estilo confirmación minimalista)
        notas = ((587.33, 0.042), (880.0, 0.058))

    partes = []
    for freq, dur in notas:
        n = max(1, int(sr * dur))
        t = np.arange(n, dtype=np.float32) / float(sr)
        # Fundamental + segundo armónico suave para sonar cálido en bocinas de laptop
        onda = 0.78 * np.sin(2.0 * np.pi * freq * t) + 0.22 * np.sin(2.0 * np.pi * (freq * 2.0) * t)
        # Envolvente de ataque rápido y decaimiento exponencial suave (sin clics)
        ataque = max(1, int(sr * 0.006))
        env = np.exp(-t * (18.0 if tipo == "ok" else 14.0)).astype(np.float32)
        env[:ataque] *= np.linspace(0.0, 1.0, ataque, dtype=np.float32)
        env[-ataque:] *= np.linspace(1.0, 0.0, ataque, dtype=np.float32)
        partes.append((onda * env * 0.20).astype(np.float32))
    return np.concatenate(partes)


def reproducir_tono_confirmacion(tipo: str = "ok") -> bool:
    """Reproduce el tono local de confirmación sin bloquear (Linux/Windows vía sounddevice)."""
    try:
        import sounddevice as sd

        sr = 24000
        onda = generar_onda_confirmacion(tipo=tipo, sr=sr).reshape(-1, 1)
        sd.play(onda, sr, blocking=False)
        return True
    except Exception:
        return False
