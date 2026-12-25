"""Validación completa de respaldos antes de restaurar sus secciones."""
from __future__ import annotations
from datetime import datetime

SECCIONES = {'memoria','notas','recordatorios','ajustes','historial'}


def validar_respaldo(respaldo: dict) -> None:
    if not isinstance(respaldo, dict) or not SECCIONES.intersection(respaldo):
        raise ValueError('El archivo no contiene datos de Taki.')
    if type(respaldo.get('version', 1)) is not int or respaldo.get('version',1) != 1:
        raise ValueError('Versión de respaldo no compatible.')
    for seccion in SECCIONES.intersection(respaldo):
        valor = respaldo[seccion]
        if seccion == 'ajustes':
            if not isinstance(valor,dict) or any(type(v) is not bool for v in valor.values()):
                raise ValueError('Ajustes inválidos.')
            continue
        if not isinstance(valor,list) or len(valor) > 10000:
            raise ValueError(f'La sección {seccion} debe ser una lista válida.')
        for item in valor:
            if not isinstance(item,dict):
                raise ValueError(f'Elemento inválido en {seccion}.')
            claves = {'memoria':('texto',),'notas':('titulo','contenido'),'recordatorios':('mensaje','cuando'),'historial':('rol','texto')}[seccion]
            if any(not isinstance(item.get(k),str) or not item[k].strip() for k in claves):
                raise ValueError(f'Faltan campos de texto en {seccion}.')
            if seccion == 'memoria' and 'categoria' in item and not isinstance(item['categoria'],str):
                raise ValueError('Categoría de memoria inválida.')
            if seccion == 'historial' and item['rol'] not in ('user','ai'):
                raise ValueError('Rol de conversación inválido.')
            if seccion == 'recordatorios':
                if type(item.get('id')) is not int:
                    raise ValueError('Identificador de recordatorio inválido.')
                cuando = datetime.fromisoformat(item['cuando'])
                if cuando.tzinfo is not None:
                    raise ValueError('Los recordatorios deben usar la hora local sin zona horaria.')
                if type(item.get('intentos',0)) is not int or not 0 <= item.get('intentos',0) <= 6:
                    raise ValueError('Contador de recordatorio inválido.')
                for k in ('avisar_celular','preaviso_habilitado','preavisado','pendiente_confirmacion'):
                    if k in item and type(item[k]) is not bool:
                        raise ValueError(f'Campo inválido: {k}.')
                if item.get('ultimo_aviso'):
                    if not isinstance(item['ultimo_aviso'],str) or datetime.fromisoformat(item['ultimo_aviso']).tzinfo is not None:
                        raise ValueError('Fecha de último aviso inválida.')
