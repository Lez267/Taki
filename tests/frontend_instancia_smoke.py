"""Instancia local real: el segundo lanzamiento solo activa la ventana existente."""
import json,sys,tempfile
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from taki.isla import desktop_modules
from taki.escritorio import InstanciaUnica
from PySide6 import QtNetwork
qt=desktop_modules();Core=qt[0];app=qt[2].QApplication([]);events=[];result=[]
with tempfile.TemporaryDirectory() as tmp,patch('taki.escritorio.DATOS_DIR',Path(tmp)):
    first=InstanciaUnica(Core,QtNetwork,app);assert first.acquire()
    first.on_activate=events.append
    second=InstanciaUnica(Core,QtNetwork,app)
    Core.QTimer.singleShot(50,lambda:result.append(second.acquire('ambos')))
    Core.QTimer.singleShot(700,app.quit)
    app.exec();first.close()
    assert result==[False] and events==[{'vista':'ambos'}],(result,events)
print(json.dumps({'fallos':[],'instancias_motor':1}))
