"""Identifica los componentes del equipo (CPU, GPU, RAM, disco y modelo). No cambian: se leen una vez."""
from __future__ import annotations

from pathlib import Path
import platform
import re
import shutil
import struct
import subprocess

import psutil

from . import sistema_windows

_TIPOS_RAM = {0x12: "DDR", 0x13: "DDR2", 0x18: "DDR3", 0x1A: "DDR4", 0x1B: "LPDDR", 0x1C: "LPDDR2",
              0x1D: "LPDDR3", 0x1E: "LPDDR4", 0x22: "DDR5", 0x23: "LPDDR5"}
_SIN_DATO = {"", "unknown", "not specified", "none", "default string", "to be filled by o.e.m.", "system product name",
             "system manufacturer", "system version", "not applicable", "o.e.m."}


def _leer(ruta: Path) -> str:
    try:
        return ruta.read_text(encoding="utf-8", errors="ignore").strip()
    except OSError:
        return ""


def _util(texto: str) -> str:
    """Descarta los textos de relleno que dejan algunos fabricantes."""
    limpio = " ".join(str(texto or "").split())
    return "" if limpio.casefold() in _SIN_DATO else limpio[:120]


def limpiar_cpu(nombre: str) -> str:
    """«13th Gen Intel(R) Core(TM) i5-13450HX» → «Intel Core i5-13450HX»."""
    limpio = re.sub(r"\((?:R|TM|C)\)|®|™", "", nombre, flags=re.I)
    limpio = re.sub(r"\s*@.*$|^\d+th Gen\s+|\s+with Radeon.*$|\s+\d+-Core Processor|\s+(?:CPU|Processor)\b", "", limpio, flags=re.I)
    return _util(limpio)


def interpretar_lspci(salida: str) -> list[dict]:
    halladas = []
    for linea in salida.splitlines():
        if not re.search(r"vga compatible controller|3d controller|display controller", linea, re.I):
            continue
        parte = re.sub(r"\s*\(rev [^)]*\)\s*$", "", linea.split(": ", 1)[-1]).strip()
        marca = ("NVIDIA" if re.search("nvidia", parte, re.I) else "Intel" if re.search("intel", parte, re.I)
                 else "AMD" if re.search(r"\bAMD\b|\bATI\b|Advanced Micro", parte) else "")
        comerciales = [t for t in re.findall(r"\[([^\]]+)\]", parte) if t != "AMD/ATI"]
        modelo = comerciales[-1] if comerciales else re.sub(
            r"^(?:NVIDIA|Intel) Corporation\s+|^Advanced Micro Devices, Inc\.\s*(?:\[AMD/ATI\])?\s*", "", parte)
        nombre = modelo if not marca or marca.casefold() in modelo.casefold() else f"{marca} {modelo}"
        dedicada = marca == "NVIDIA" or bool(re.search(r"\b(?:RX|Arc [AB]\d)", modelo))
        halladas.append({"nombre": _util(nombre), "dedicada": dedicada, "vram_total_gb": None})
    return [g for g in halladas if g["nombre"]]


def interpretar_smbios(tabla: bytes) -> dict:
    """Resume los módulos de memoria (estructuras de tipo 17) de la tabla SMBIOS."""
    modulos, ranuras, posicion = [], 0, 0
    while posicion + 4 <= len(tabla):
        tipo, largo = tabla[posicion], tabla[posicion + 1]
        fin = tabla.find(b"\0\0", posicion + largo)
        if largo < 4 or fin < 0 or tipo == 127:
            break
        cuerpo = tabla[posicion: posicion + largo]
        textos = tabla[posicion + largo: fin].split(b"\0")
        if tipo == 17 and largo >= 0x17:
            ranuras += 1
            tamano = struct.unpack_from("<H", cuerpo, 0x0C)[0]
            if tamano == 0x7FFF and largo >= 0x20:
                tamano = struct.unpack_from("<I", cuerpo, 0x1C)[0] & 0x7FFFFFFF
            elif tamano & 0x8000 and tamano != 0xFFFF:
                tamano = (tamano & 0x7FFF) // 1024
            if tamano not in (0, 0xFFFF):
                velocidad = struct.unpack_from("<H", cuerpo, 0x15)[0]
                if largo >= 0x22:
                    velocidad = struct.unpack_from("<H", cuerpo, 0x20)[0] or velocidad
                marca = cuerpo[0x17] if largo > 0x17 else 0
                fabricante = textos[marca - 1].decode("latin-1") if 0 < marca <= len(textos) else ""
                modulos.append((_TIPOS_RAM.get(cuerpo[0x12], ""), velocidad if velocidad != 0xFFFF else 0, _util(fabricante)))
        posicion = fin + 2
    return _resumir_ram(modulos, ranuras)


def interpretar_udev_ram(texto: str) -> dict:
    """systemd publica los mismos datos del firmware sin pedir permisos de root."""
    datos = dict(re.findall(r"^E:MEMORY_([A-Z0-9_]+)=(.*)$", texto, re.M))
    ranuras = int(datos.get("ARRAY_NUM_DEVICES", "0") or 0)
    modulos = []
    for i in range(min(ranuras, 64)):
        base = f"DEVICE_{i}_"
        if datos.get(base + "PRESENT") == "0" or not datos.get(base + "SIZE"):
            continue
        velocidad = datos.get(base + "CONFIGURED_SPEED_MTS") or datos.get(base + "SPEED_MTS") or "0"
        modulos.append((_util(datos.get(base + "TYPE", "")), int(velocidad) if velocidad.isdigit() else 0,
                        _util(datos.get(base + "MANUFACTURER", ""))))
    return _resumir_ram(modulos, ranuras)


def _resumir_ram(modulos: list[tuple[str, int, str]], ranuras: int) -> dict:
    if not modulos:
        return {}
    return {
        "tipo": next((m[0] for m in modulos if m[0]), None),
        "velocidad_mts": min((m[1] for m in modulos if m[1]), default=None),
        "fabricante": next((m[2] for m in modulos if m[2]), None),
        "modulos": len(modulos),
        "ranuras": ranuras or None,
    }


def _disco_linux(ruta: str) -> dict:
    origen = next((p.device for p in psutil.disk_partitions() if p.mountpoint == ruta), "")
    bloque = Path("/sys/class/block") / Path(origen).resolve().name
    for _ in range(4):  # Particiones, LUKS y LVM: se sube hasta el disco físico.
        esclavos = sorted((bloque / "slaves").glob("*")) if (bloque / "slaves").is_dir() else []
        if esclavos:
            bloque = Path("/sys/class/block") / esclavos[0].name
        elif (bloque / "partition").exists():
            bloque = bloque.resolve().parent
        else:
            break
    nvme = bloque.resolve().name.startswith("nvme")
    datos = {"modelo": _leer(bloque / "device/model"), "bus": "NVMe" if nvme else ""}
    giratorio = _leer(bloque / "queue/rotational")
    if giratorio and not nvme:
        datos["mecanico"] = giratorio == "1"
    return datos if datos["modelo"] else {}


def _resumir_disco(datos: dict) -> dict:
    if not datos:
        return {}
    mecanico = datos.get("mecanico")
    tipo = "SSD NVMe" if datos.get("bus") == "NVMe" else "Disco duro" if mecanico else "SSD" if mecanico is False else None
    return {"modelo": _util(datos.get("modelo", "")) or None, "tipo": tipo}


def _modelo_equipo(fabricante: str, producto: str, version: str, placa: str) -> str:
    fabricante, producto, version = _util(fabricante), _util(producto), _util(version)
    # Lenovo guarda el nombre comercial en la versión y un código interno en el producto.
    nombre = version if fabricante.casefold() == "lenovo" and version else producto
    if not nombre:
        return _util(placa)
    return nombre if fabricante.casefold() in nombre.casefold() else f"{fabricante} {nombre}"


def _seguro(funcion, vacio):
    try:
        return funcion()
    except Exception:
        return vacio  # Un componente sin identificar no debe ocultar los demás.


def leer_componentes(ruta_disco: str) -> dict:
    """Nombres y características fijas. Lo que el sistema no informa queda vacío."""
    if platform.system() == "Windows":
        cpu = _seguro(sistema_windows.nombre_cpu, "")
        gpus = _seguro(sistema_windows.graficas, [])
        ram = _seguro(lambda: interpretar_smbios(sistema_windows.tabla_smbios()), {})
        disco = _seguro(lambda: sistema_windows.disco(ruta_disco), {})
        pc = _seguro(sistema_windows.equipo, {})
    elif platform.system() == "Linux":
        encontrado = re.search(r"^model name\s*:\s*(.+)$", _leer(Path("/proc/cpuinfo")), re.M)
        cpu = encontrado.group(1) if encontrado else ""
        gpus = _seguro(lambda: interpretar_lspci(subprocess.check_output(
            ["lspci"], text=True, timeout=2, stderr=subprocess.DEVNULL)) if shutil.which("lspci") else [], [])
        ram = _seguro(lambda: interpretar_udev_ram(_leer(Path("/run/udev/data/+dmi:id"))), {})
        disco = _seguro(lambda: _disco_linux(ruta_disco), {})
        dmi = Path("/sys/class/dmi/id")
        pc = {"fabricante": _leer(dmi / "sys_vendor"), "producto": _leer(dmi / "product_name"),
              "version": _leer(dmi / "product_version"),
              "placa": f"{_leer(dmi / 'board_vendor')} {_leer(dmi / 'board_name')}".strip(),
              "sistema": _seguro(lambda: platform.freedesktop_os_release().get("PRETTY_NAME", ""), "")}
    else:
        cpu, gpus, ram, disco, pc = platform.processor(), [], {}, {}, {}
    vistos, unicas = set(), []
    for gpu in sorted(gpus, key=lambda g: not g["dedicada"]):
        if gpu["nombre"] not in vistos:
            vistos.add(gpu["nombre"])
            unicas.append(gpu)
    return {
        "cpu": limpiar_cpu(cpu) or None,
        "gpus": unicas,
        "ram": ram,
        "disco": _resumir_disco(disco),
        "equipo": _modelo_equipo(pc.get("fabricante", ""), pc.get("producto", ""), pc.get("version", ""), pc.get("placa", "")) or None,
        "sistema": _util(pc.get("sistema", "")) or platform.system(),
    }
