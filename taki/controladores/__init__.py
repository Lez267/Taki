"""Controladores de aplicación para mutaciones de configuración en vivo.

Cada módulo coordina el servicio de persistencia correspondiente con el estado
en ejecución (configuración en memoria, oído, cerebro, SSE y reconexión de bots)
recibiendo todas sus dependencias de forma explícita.
"""
from .ajustes import aplicar_ajustes
from .apariencia import aplicar_apariencia
from .conexiones import aplicar_conexiones, probar_conexion
from .escritorio import aplicar_escritorio
from .ia import aplicar_configuracion_ia, obtener_estado_ia
from .perfil import aplicar_perfil

__all__ = [
    "aplicar_ajustes",
    "aplicar_apariencia",
    "aplicar_conexiones",
    "aplicar_configuracion_ia",
    "aplicar_escritorio",
    "aplicar_perfil",
    "obtener_estado_ia",
    "probar_conexion",
]
