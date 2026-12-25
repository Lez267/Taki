"""Rutas de recursos y datos: las instalaciones no escriben en sus binarios."""
from pathlib import Path
import os, platform, sys

def rutas_usuario(base: Path, empaquetado: bool, sistema: str, entorno: dict):
    data_dir = entorno.get('TAKI_DATA_DIR') or entorno.get('OMAKASE_DATA_DIR')
    if data_dir:
        perfil=Path(data_dir).expanduser().resolve()
    elif empaquetado:
        if sistema=='Windows':perfil=Path(entorno.get('LOCALAPPDATA') or Path.home()/'AppData/Local')/'Taki'
        else:perfil=Path(entorno.get('XDG_DATA_HOME') or Path.home()/'.local/share')/'taki'
    else:perfil=base
    return base,perfil/'datos',perfil/'.env'

BASE_DIR,DATOS_DIR,ENV_PATH=rutas_usuario(Path(__file__).resolve().parent.parent,bool(getattr(sys,'frozen',False)),platform.system(),os.environ)
PERFIL_DIR=DATOS_DIR.parent
