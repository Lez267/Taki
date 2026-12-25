"""Operaciones de archivos. La fachada conserva el estado y el contrato público.

Los manejadores usan el contexto recibido en cada llamada; no lo copian ni
importan Herramientas. Las llamadas a otros dominios pasan por su interfaz.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import threading
import time
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from .comun import ES_WINDOWS


def buscar_archivos(contexto, nombre: str, carpeta: str = "todas", maximo: int = 8) -> str:
    q = contexto._norm(nombre.strip())
    if not q:
        return "Dime qué nombre o extensión de archivo quieres buscar."
    carpetas = contexto._carpetas_usuario()
    c_clave = contexto._norm(carpeta.strip())
    if c_clave and c_clave != "todas":
        if c_clave not in carpetas:
            return f"No encontré la carpeta '{carpeta}'. Disponibles: {', '.join(carpetas.keys())}."
        raices = [carpetas[c_clave]]
    else:
        raices = list(carpetas.values())

    ignorar = {".git", "node_modules", ".venv", "venv", "__pycache__", ".cache"}
    encontrados: list[tuple[float, Path]] = []
    limite = max(1, min(15, int(maximo or 8)))

    for raiz in raices:
        base_depth = len(raiz.parts)
        for actual, dirs, files in os.walk(raiz):
            p_actual = Path(actual)
            if len(p_actual.parts) - base_depth >= 4:
                dirs[:] = []
            else:
                dirs[:] = [d for d in dirs if d not in ignorar and not d.startswith(".")]
            for item in files + dirs:
                if q in contexto._norm(item):
                    ruta = p_actual / item
                    try:
                        mtime = ruta.stat().st_mtime
                    except OSError:
                        mtime = 0.0
                    encontrados.append((mtime, ruta))
                    if len(encontrados) >= 80:
                        break
            if len(encontrados) >= 80:
                break

    if not encontrados:
        return f"No encontré archivos con '{nombre}'."
    encontrados.sort(key=lambda x: x[0], reverse=True)
    lineas = []
    for _, ruta in encontrados[:limite]:
        tipo = "Carpeta" if ruta.is_dir() else "Archivo"
        lineas.append(f"- [{tipo}] {ruta.name} -> {ruta}")
    return "\n".join(lineas)


def abrir_en_explorador(contexto, ruta_o_nombre: str, mostrar_carpeta: bool = False) -> str:
    raw = ruta_o_nombre.strip()
    if not raw:
        return "Dime qué archivo o carpeta quieres abrir."

    home = Path.home().resolve()
    carpetas = contexto._carpetas_usuario()
    clave = contexto._norm(raw)

    objetivo: Path | None = None
    if clave in carpetas:
        objetivo = carpetas[clave]
    else:
        candidato = Path(os.path.expanduser(raw))
        if candidato.exists():
            objetivo = candidato.resolve()
        else:
            # Buscar coincidencia más reciente en carpetas del usuario
            for raiz in carpetas.values():
                for p in raiz.iterdir():
                    if clave in contexto._norm(p.name):
                        objetivo = p.resolve()
                        break
                if objetivo:
                    break

    if objetivo is None or not objetivo.exists():
        return f"No encontré '{ruta_o_nombre}'. Puedes pedirme primero buscar el archivo."

    # Por seguridad, solo abrir cosas dentro de la carpeta del usuario
    try:
        objetivo.relative_to(home)
    except ValueError:
        return "Por seguridad solo abro archivos y carpetas dentro de tu carpeta de usuario."

    try:
        if ES_WINDOWS:
            if mostrar_carpeta and objetivo.is_file():
                subprocess.Popen(["explorer", f"/select,{objetivo}"])
            else:
                os.startfile(str(objetivo))
        else:
            if mostrar_carpeta and objetivo.is_file():
                if shutil.which("nautilus"):
                    subprocess.Popen(["nautilus", "--select", str(objetivo)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                else:
                    subprocess.Popen(["xdg-open", str(objetivo.parent)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                subprocess.Popen(["xdg-open", str(objetivo)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return f"Abriendo {objetivo.name} en el explorador."
    except Exception as exc:
        return f"No pude abrir {objetivo.name}: {exc}"


def vigilar_descargas(contexto, etiqueta: str = "descarga") -> str:
    carpetas = contexto._carpetas_usuario()
    descargas = carpetas.get("descargas")
    if not descargas:
        return "No encontré tu carpeta de Descargas."

    ext_parciales = (".part", ".crdownload", ".tmp", ".download")

    def _detectar_activa() -> Path | None:
        try:
            entradas = [p for p in descargas.iterdir() if p.is_file()]
        except OSError:
            return None
        parciales = [p for p in entradas if p.suffix.lower() in ext_parciales]
        if parciales:
            return max(parciales, key=lambda p: p.stat().st_mtime)
        ahora = time.time()
        recientes = [p for p in entradas if (ahora - p.stat().st_mtime) < 120]
        if recientes:
            return max(recientes, key=lambda p: p.stat().st_mtime)
        return None

    objetivo_inicial = _detectar_activa()
    nombre_ref = objetivo_inicial.name if objetivo_inicial else etiqueta

    def _monitor():
        sin_cambios = 0
        tam_anterior = -1
        archivo = objetivo_inicial
        inicio = time.monotonic()
        while not contexto._stop_event.wait(3.0):
            if time.monotonic() - inicio > 6 * 3600:
                return
            if archivo is None:
                archivo = _detectar_activa()
                if archivo is None:
                    continue
            parcial = archivo.suffix.lower() in ext_parciales
            if not archivo.exists():
                # En navegadores, el .part/.crdownload desaparece justo al renombrarse al archivo final
                if parcial:
                    msg = f"Ya terminó tu descarga de {etiqueta} ({archivo.stem})."
                    if contexto.notificador.esta_configurado():
                        contexto.notificador.enviar(msg, titulo="Descarga lista")
                    contexto.on_aviso(msg)
                    return
                return
            try:
                tam = archivo.stat().st_size
            except OSError:
                continue
            if tam == tam_anterior and tam > 0 and not parcial:
                sin_cambios += 1
                if sin_cambios >= 4:
                    msg = f"Ya terminó tu descarga: {archivo.name}."
                    if contexto.notificador.esta_configurado():
                        contexto.notificador.enviar(msg, titulo="Descarga lista")
                    contexto.on_aviso(msg)
                    return
            else:
                sin_cambios = 0
                tam_anterior = tam

    threading.Thread(target=_monitor, daemon=True).start()
    extra = " y te mandaré mensaje al celular" if contexto.notificador.esta_configurado() else ""
    return f"Estoy vigilando tus Descargas ({nombre_ref}). Te avisaré por voz{extra} en cuanto termine."


def leer_documento(contexto, archivo: str, max_paginas: int = 8) -> str:
    raw = archivo.strip()
    if not raw:
        return "Dime el nombre o la ruta del documento que quieres que lea."

    home = Path.home().resolve()
    objetivo: Path | None = None
    candidato = Path(os.path.expanduser(raw))
    if candidato.exists() and candidato.is_file():
        objetivo = candidato.resolve()
    else:
        q = contexto._norm(raw)
        carpetas = contexto._carpetas_usuario()
        coincidencias: list[tuple[float, Path]] = []
        ignorar = {".git", "node_modules", ".venv", "__pycache__"}
        for raiz in carpetas.values():
            base_depth = len(raiz.parts)
            for actual, dirs, files in os.walk(raiz):
                p_actual = Path(actual)
                if len(p_actual.parts) - base_depth >= 4:
                    dirs[:] = []
                else:
                    dirs[:] = [d for d in dirs if d not in ignorar and not d.startswith(".")]
                for f in files:
                    if q in contexto._norm(f):
                        p = p_actual / f
                        try:
                            coincidencias.append((p.stat().st_mtime, p.resolve()))
                        except OSError:
                            pass
        if coincidencias:
            coincidencias.sort(key=lambda x: x[0], reverse=True)
            objetivo = coincidencias[0][1]

    if objetivo is None or not objetivo.exists():
        return f"No encontré el documento '{archivo}' en tus carpetas."

    try:
        objetivo.relative_to(home)
    except ValueError:
        return "Por seguridad solo leo documentos dentro de tu carpeta de usuario."

    if objetivo.name == ".env" or objetivo.name.endswith(".env"):
        return "Por seguridad no leo archivos .env que contienen claves privadas."

    ext = objetivo.suffix.lower()
    texto = ""
    try:
        if ext == ".pdf":
            from pypdf import PdfReader

            reader = PdfReader(str(objetivo))
            total = len(reader.pages)
            limite_pags = max(1, min(20, int(max_paginas or 8)))
            partes = []
            for i, page in enumerate(reader.pages[:limite_pags], 1):
                t = (page.extract_text() or "").strip()
                if t:
                    partes.append(f"[Página {i}/{total}]\n{t}")
            texto = "\n\n".join(partes)
        elif ext == ".docx":
            with zipfile.ZipFile(objetivo) as zf:
                xml_bytes = zf.read("word/document.xml")
            root = ET.fromstring(xml_bytes)
            parrafos = []
            for p in root.iter():
                if p.tag.endswith("}p"):
                    trozos = [t.text for t in p.iter() if t.tag.endswith("}t") and t.text]
                    if trozos:
                        parrafos.append("".join(trozos))
            texto = "\n".join(parrafos)
        elif ext in (".txt", ".md", ".csv", ".json", ".py", ".js", ".ts", ".html", ".css", ".log", ".yaml", ".yml", ".xml", ".ini"):
            texto = objetivo.read_text(encoding="utf-8", errors="replace")
        else:
            return f"El formato '{ext}' de {objetivo.name} no es compatible (soporto PDF, DOCX y archivos de texto/código)."
    except Exception as exc:
        return f"No pude leer {objetivo.name}: {exc}"

    limpio = texto.strip()
    if not limpio:
        return f"El archivo {objetivo.name} no tiene texto legible (si es un PDF escaneado como imagen, ábrelo y pídeme mirar tu pantalla)."
    if len(limpio) > 12000:
        limpio = limpio[:12000] + "\n...[documento recortado a 12000 caracteres]"
    return f"Contenido de {objetivo.name}:\n\n{limpio}"
