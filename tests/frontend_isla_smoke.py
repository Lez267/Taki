"""Render real y regresiones de la ventana Qt; usa exclusivamente la demo.

Ejemplo Linux sin pantalla:
QT_QPA_PLATFORM=offscreen QTWEBENGINE_CHROMIUM_FLAGS=--disable-gpu \
python -B tests/frontend_isla_smoke.py --output-dir work/preview
"""
import argparse
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from taki.isla import DemoServer,desktop_modules,run_desktop


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--output-dir',type=Path,default=ROOT/'work'/'preview')
    args=parser.parse_args()
    args.output_dir.mkdir(parents=True,exist_ok=True)
    qt=desktop_modules()
    Core,Gui,Widgets,Channel,WebCore,WebWidgets=qt
    app=Widgets.QApplication([])
    failures=[]
    states=[]
    window=[None]

    def check(condition,message):
        if not condition: failures.append(message)

    def find():
        window[0]=next((w for w in app.topLevelWidgets() if w.windowTitle()=='Taki · Isla'),None)
        check(window[0] is not None,'Ventana no creada')

    def js(script,callback=None):
        if window[0]:window[0].page.runJavaScript(script,callback or (lambda _:None))

    def capture(name,expected_width):
        if not window[0]:return
        w=window[0]
        w.grab().save(str(args.output_dir/name))
        check(abs(w.width()-expected_width)<=2,f'{name}: ancho inesperado {w.width()} vs {expected_width}')
        js("JSON.stringify({state:document.getElementById('island').dataset.state,native:document.body.classList.contains('native'),horizontalOverflow:document.documentElement.scrollWidth>innerWidth,visiblePermission:!document.getElementById('permission-prompt').hidden})",lambda value:states.append(json.loads(value)))

    def listen():js("document.getElementById('voice-button').click()")
    def permission():js("(() => {const p=document.getElementById('demo-native-state');if(!p)throw new Error('Falta selector demo nativo');p.value='permiso';p.dispatchEvent(new Event('change'));})()")
    def reject():js("document.getElementById('reject-button').click()")
    def result(value):
        data=json.loads(value)
        check(data['hidden'],'Rechazar no cierra el permiso de demo')
        check('demostración' in data['notice'].lower(),'La decisión no indica que es una demostración')
    def finish():
        js("JSON.stringify({hidden:document.getElementById('permission-prompt').hidden,notice:document.getElementById('notice').textContent})",result)
        Core.QTimer.singleShot(300,app.quit)

    # La ventana es un lienzo transparente fijo de 624 px; lo que cambia de tamaño es la cápsula.
    with DemoServer(ROOT/'assets') as demo:
        Core.QTimer.singleShot(900,find)
        Core.QTimer.singleShot(1400,lambda:capture('taki-isla-nativa-reposo.png',624))
        Core.QTimer.singleShot(1600,listen)
        Core.QTimer.singleShot(2700,lambda:capture('taki-isla-nativa-escucha.png',624))
        Core.QTimer.singleShot(2900,permission)
        Core.QTimer.singleShot(4100,lambda:capture('taki-isla-nativa-permiso.png',624))
        Core.QTimer.singleShot(4300,reject)
        Core.QTimer.singleShot(4900,finish)
        run_desktop(qt,demo.url,0)
    check(len(states)==3,'No se pudieron leer los tres estados')
    check(all(s['native'] and not s['horizontalOverflow'] for s in states),'Hay desbordamiento o falta el modo nativo')
    check([s['state'] for s in states]==['reposo','escuchando','permiso'],'Secuencia de estados inesperada')
    check(bool(states and states[-1]['visiblePermission']),'La solicitud de permiso no se mostró')
    print(json.dumps({'estados':states,'fallos':failures},ensure_ascii=False,indent=2))
    return 1 if failures else 0

if __name__=='__main__':raise SystemExit(main())
