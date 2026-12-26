"""Lecturas de hardware en Windows sin permisos de administrador ni procesos adicionales.

Cada función devuelve un valor vacío si Windows no ofrece el dato; nunca lo inventa.
"""
from __future__ import annotations

import ctypes
import os
import struct
from typing import Iterable, Optional

_CLASE_PANTALLA = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
_BUSES = {3: "ATA", 7: "USB", 8: "RAID", 11: "SATA", 12: "SD", 13: "MMC", 17: "NVMe"}
_PDH_DOUBLE = 0x200
_PDH_MAS_DATOS = 0x800007D2


def _registro(ruta: str, *nombres: str) -> dict:
    """Lee valores de HKEY_LOCAL_MACHINE; los que faltan no aparecen."""
    datos = {}
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, ruta) as clave:
            for nombre in nombres:
                try:
                    datos[nombre] = winreg.QueryValueEx(clave, nombre)[0]
                except OSError:
                    continue
    except (ImportError, OSError):
        pass
    return datos


def nombre_cpu() -> str:
    dato = _registro(r"HARDWARE\DESCRIPTION\System\CentralProcessor\0", "ProcessorNameString")
    return str(dato.get("ProcessorNameString") or "")


def _entero(valor) -> int:
    if isinstance(valor, bytes):
        return int.from_bytes(valor[:8], "little")
    return valor if isinstance(valor, int) else 0


def graficas() -> list[dict]:
    """Tarjetas físicas (PCI) con controlador instalado; descarta pantallas virtuales y remotas."""
    halladas = []
    for indice in range(16):
        dato = _registro(
            f"{_CLASE_PANTALLA}\\{indice:04d}",
            "DriverDesc", "MatchingDeviceId", "HardwareInformation.qwMemorySize",
        )
        dispositivo = str(dato.get("MatchingDeviceId") or "").lower()
        nombre = str(dato.get("DriverDesc") or "").strip()
        if not nombre or not dispositivo.startswith("pci\\ven_"):
            continue
        memoria = round(_entero(dato.get("HardwareInformation.qwMemorySize")) / 1024**3, 1)
        nvidia = "ven_10de" in dispositivo
        halladas.append({"nombre": nombre, "dedicada": nvidia or memoria >= 3, "vram_total_gb": memoria or None})
    return halladas


def equipo() -> dict:
    bios = _registro(r"HARDWARE\DESCRIPTION\System\BIOS", "SystemManufacturer", "SystemProductName",
                     "SystemVersion", "BaseBoardManufacturer", "BaseBoardProduct")
    version = _registro(r"SOFTWARE\Microsoft\Windows NT\CurrentVersion", "ProductName", "DisplayVersion", "CurrentBuild")
    sistema = str(version.get("ProductName") or "Windows")
    # Windows 11 sigue anunciándose como «Windows 10» en el registro; lo distingue la compilación.
    if str(version.get("CurrentBuild") or "0").isdigit() and int(version.get("CurrentBuild") or 0) >= 22000:
        sistema = sistema.replace("Windows 10", "Windows 11")
    return {
        "fabricante": str(bios.get("SystemManufacturer") or ""),
        "producto": str(bios.get("SystemProductName") or ""),
        "version": str(bios.get("SystemVersion") or ""),
        "placa": " ".join(str(bios.get(c) or "") for c in ("BaseBoardManufacturer", "BaseBoardProduct")).strip(),
        "sistema": f"{sistema} {version.get('DisplayVersion') or ''}".strip(),
    }


def tabla_smbios() -> bytes:
    """Tabla del firmware con los módulos de RAM, sin la cabecera de 8 bytes que añade Windows."""
    try:
        leer = ctypes.WinDLL("kernel32").GetSystemFirmwareTable
        leer.argtypes = [ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32]
        leer.restype = ctypes.c_uint32
        firma = int.from_bytes(b"RSMB", "big")
        tamano = leer(firma, 0, None, 0)
        if not 8 < tamano < 4 * 1024**2:
            return b""
        bufer = ctypes.create_string_buffer(tamano)
        return bufer.raw[8:] if leer(firma, 0, bufer, tamano) == tamano else b""
    except (AttributeError, OSError):
        return b""


def _consultar_almacenamiento(ruta: str, propiedad: int, tamano: int = 1024) -> bytes:
    """IOCTL_STORAGE_QUERY_PROPERTY con acceso de solo consulta, que no requiere administrador."""
    unidad = os.path.splitdrive(ruta)[0] or ruta[:2]
    if len(unidad) != 2 or unidad[1] != ":":
        return b""
    try:
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        abrir, control, cerrar = kernel.CreateFileW, kernel.DeviceIoControl, kernel.CloseHandle
        abrir.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p,
                          ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]
        abrir.restype = ctypes.c_void_p
        control.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32,
                            ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32), ctypes.c_void_p]
        control.restype = ctypes.c_int
        cerrar.argtypes = [ctypes.c_void_p]
        manejador = abrir(f"\\\\.\\{unidad}", 0, 3, None, 3, 0, None)
        if manejador in (None, ctypes.c_void_p(-1).value):
            return b""
        try:
            consulta = struct.pack("<III", propiedad, 0, 0)
            salida, escritos = ctypes.create_string_buffer(tamano), ctypes.c_uint32()
            correcto = control(manejador, 0x2D1400, consulta, len(consulta), salida, tamano, ctypes.byref(escritos), None)
            return salida.raw[: escritos.value] if correcto else b""
        finally:
            cerrar(manejador)
    except (AttributeError, OSError):
        return b""


def interpretar_disco(crudo: bytes) -> dict:
    """STORAGE_DEVICE_DESCRIPTOR: marca, modelo y conexión."""
    if len(crudo) < 32:
        return {}

    def texto(posicion: int) -> str:
        inicio = struct.unpack_from("<I", crudo, posicion)[0]
        if not 0 < inicio < len(crudo):
            return ""
        return crudo[inicio:].split(b"\0", 1)[0].decode("ascii", "ignore").strip()

    modelo = " ".join(p for p in (texto(12), texto(16)) if p and p.upper() != "NVME")
    return {"modelo": modelo, "bus": _BUSES.get(struct.unpack_from("<I", crudo, 28)[0], "")}


def interpretar_temperatura_disco(crudo: bytes) -> Optional[float]:
    """STORAGE_TEMPERATURE_DATA_DESCRIPTOR: primer sensor, en grados Celsius."""
    if len(crudo) < 28 or struct.unpack_from("<H", crudo, 12)[0] < 1:
        return None
    grados = struct.unpack_from("<h", crudo, 26)[0]
    return float(grados) if 0 < grados < 110 else None


def disco(ruta: str) -> dict:
    datos = interpretar_disco(_consultar_almacenamiento(ruta, 0))
    if datos and datos["bus"] != "NVMe":
        # StorageDeviceSeekPenaltyProperty: un disco mecánico tarda en posicionar el cabezal.
        busqueda = _consultar_almacenamiento(ruta, 7, 64)
        if len(busqueda) >= 9:
            datos["mecanico"] = bool(busqueda[8])
    return datos


def temperatura_disco(ruta: str) -> Optional[float]:
    return interpretar_temperatura_disco(_consultar_almacenamiento(ruta, 52))


def temperatura_zonas(decimas_kelvin: Iterable[float]) -> Optional[float]:
    """Zona térmica más caliente. Muchos equipos publican un valor fijo de 27,8 °C que no mide nada."""
    grados = [valor / 10 - 273.15 for valor in decimas_kelvin]
    validos = [g for g in grados if 30 < g < 115]
    return round(max(validos), 1) if validos else None


def uso_por_motores(valores: Iterable[tuple[str, float]]) -> Optional[float]:
    """Como el Administrador de tareas: suma los procesos de cada motor y toma el más ocupado."""
    motores: dict[str, float] = {}
    for instancia, valor in valores:
        motor = instancia.split("_luid_", 1)[-1]
        motores[motor] = motores.get(motor, 0.0) + max(0.0, valor)
    return round(min(100.0, max(motores.values())), 1) if motores else None


class _ValorPDH(ctypes.Structure):
    _fields_ = [("nombre", ctypes.c_wchar_p), ("estado", ctypes.c_uint32), ("valor", ctypes.c_double)]


class ContadorRendimiento:
    """Contador de rendimiento de Windows con todas sus instancias. Los de uso necesitan dos lecturas."""

    def __init__(self, ruta: str) -> None:
        self._pdh = None
        self._consulta, self._contador = ctypes.c_void_p(), ctypes.c_void_p()
        try:
            pdh = ctypes.WinDLL("pdh")
            pdh.PdhOpenQueryW.argtypes = [ctypes.c_wchar_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_void_p)]
            pdh.PdhAddEnglishCounterW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_size_t,
                                                  ctypes.POINTER(ctypes.c_void_p)]
            pdh.PdhCollectQueryData.argtypes = [ctypes.c_void_p]
            pdh.PdhGetFormattedCounterArrayW.argtypes = [ctypes.c_void_p, ctypes.c_uint32,
                                                         ctypes.POINTER(ctypes.c_uint32),
                                                         ctypes.POINTER(ctypes.c_uint32), ctypes.c_void_p]
            for funcion in (pdh.PdhOpenQueryW, pdh.PdhAddEnglishCounterW, pdh.PdhCollectQueryData,
                            pdh.PdhGetFormattedCounterArrayW):
                funcion.restype = ctypes.c_uint32
            if pdh.PdhOpenQueryW(None, 0, ctypes.byref(self._consulta)):
                return
            if pdh.PdhAddEnglishCounterW(self._consulta, ruta, 0, ctypes.byref(self._contador)):
                return
            self._pdh = pdh
        except (AttributeError, OSError):
            pass

    def leer(self) -> list[tuple[str, float]]:
        if self._pdh is None or self._pdh.PdhCollectQueryData(self._consulta):
            return []
        tamano, cantidad = ctypes.c_uint32(0), ctypes.c_uint32(0)
        pedir = self._pdh.PdhGetFormattedCounterArrayW
        if pedir(self._contador, _PDH_DOUBLE, ctypes.byref(tamano), ctypes.byref(cantidad), None) != _PDH_MAS_DATOS:
            return []
        bufer = ctypes.create_string_buffer(tamano.value)
        if pedir(self._contador, _PDH_DOUBLE, ctypes.byref(tamano), ctypes.byref(cantidad), bufer):
            return []
        filas = ctypes.cast(bufer, ctypes.POINTER(_ValorPDH))
        return [(filas[i].nombre or "", filas[i].valor) for i in range(cantidad.value) if filas[i].estado in (0, 1)]
