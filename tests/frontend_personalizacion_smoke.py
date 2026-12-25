"""Bienvenida nativa de tres pasos, guardado local y sin llamadas externas."""
import sys,tempfile,json
from pathlib import Path
from types import SimpleNamespace as N
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from taki.isla import desktop_modules
from taki.personalizacion import preparar_personalizacion,PerfilPersonal
qt=desktop_modules();Core,Gui,Widgets,*_=qt;app=Widgets.QApplication([])
with tempfile.TemporaryDirectory() as tmp,patch('taki.rutas.DATOS_DIR',Path(tmp)),patch('taki.config.cargar_config',return_value=N(user_name='',wake_word='taki')):
 def fill():
  wizard=next(w for w in app.topLevelWidgets() if isinstance(w,Widgets.QWizard))
  wizard.findChild(Widgets.QLineEdit,'profile-user').setText('Alex')
  wizard.findChild(Widgets.QLineEdit,'profile-assistant').setText('Kase')
  wizard.next();wizard.currentPage().findChild(Widgets.QLineEdit).setText('Álvaro Díaz, indie')
  wizard.next();wizard.findChild(Widgets.QLineEdit,'profile-greeting').setText('Qué onda {nombre}, soy {asistente}.')
  wizard.currentPage().findChild(Widgets.QCheckBox).setChecked(False)
  wizard.grab().save(str(Path(tmp)/'taki-bienvenida.png'))
  wizard.button(Widgets.QWizard.WizardButton.FinishButton).click()
 Core.QTimer.singleShot(200,fill);Core.QTimer.singleShot(3000,app.quit)
 assert preparar_personalizacion(qt)
 data=PerfilPersonal(Path(tmp)/'personalizacion.json').serializar()
 assert data['nombre_usuario']=='Alex' and data['nombre_asistente']=='Kase' and not data['saludar_inicio'],data
 assert 'Álvaro' in data['gustos_musicales']
print(json.dumps({'fallos':[]}))
