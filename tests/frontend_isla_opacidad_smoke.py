"""Opacidad real del panel de lectura con Qt: sin micrófono ni proveedores.

Comprueba que 100% opaco no deje ver el escritorio al expandirse, manteniendo
el cristal recogido y la personalización cuando se elige una opacidad menor.
"""
import argparse
import json
from pathlib import Path
import re
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from taki.isla import DemoServer, desktop_modules


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output-dir', type=Path, default=Path('/tmp/taki-opacidad'))
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    Core, Gui, Widgets, Channel, WebCore, WebWidgets = desktop_modules()
    app = Widgets.QApplication([])
    view = WebWidgets.QWebEngineView()
    view.resize(640, 760)
    view.page().setBackgroundColor(Gui.QColor('transparent'))
    # Esta prueba mide superficies estables, no fotogramas de las transiciones.
    reduced = WebCore.QWebEngineScript()
    reduced.setInjectionPoint(WebCore.QWebEngineScript.InjectionPoint.DocumentCreation)
    reduced.setWorldId(WebCore.QWebEngineScript.ScriptWorldId.MainWorld)
    reduced.setSourceCode("""(()=>{
      const native=window.matchMedia.bind(window);
      window.matchMedia=query=>query==='(prefers-reduced-motion: reduce)'
        ? {matches:true,media:query,addEventListener(){},removeEventListener(){},addListener(){},removeListener(){}}
        : native(query);
    })()""")
    view.page().scripts().insert(reduced)
    failures, readings = [], []
    cases = [(style, theme) for style in ('apple', 'liquid') for theme in ('dark', 'light')]

    def inspect_case(index):
        style, theme = cases[index]
        script = """JSON.stringify((()=>{
          const el=document.getElementById('island');
          const color=getComputedStyle(el).backgroundColor;
          const token=el.style.getPropertyValue('--it-surface-exp');
          const workspace=document.getElementById('workspace');
          return {color,token,expanded:el.classList.contains('expanded'),style:el.dataset.style,theme:el.dataset.theme,
            chatVisible:!workspace.hidden && !document.getElementById('chat-panel').hidden,
            contentOpacity:getComputedStyle(workspace).opacity};
        })())"""

        def read(raw):
            data = json.loads(raw)
            readings.append(data)
            parts = re.findall(r'[\d.]+', data['color'])
            alpha = float(parts[3]) if len(parts) == 4 else 1.0
            if data['style'] != style or data['theme'] != theme or not data['expanded'] or alpha < .999:
                failures.append(f'{style}/{theme}: 100% debe ser opaco al leer; obtenido {data}')
            if not data['chatVisible'] or float(data['contentOpacity']) < .99:
                failures.append(f'{style}/{theme}: el contenido del chat debe seguir visible')
            if style == 'apple' and theme == 'dark':
                view.grab().save(str(args.output_dir / 'sora-chat-100.png'))
            if index + 1 < len(cases):
                select_case(index + 1)
            else:
                view.page().runJavaScript("document.querySelector('[data-is-opmode=todo]').click()")
                Core.QTimer.singleShot(180, check_whole_opacity)

        view.page().runJavaScript(script, read)

    def check_whole_opacity():
        def read(value):
            if abs(float(value) - 1) > .001:
                failures.append(f'100% en modo Todo debe conservar el texto opaco; obtenido {value}')
            # La opacidad menor sigue siendo una elección efectiva.
            view.page().runJavaScript("document.querySelector('[data-is-opmode=fondo]').click();document.getElementById('is-op-range').value=50;document.getElementById('is-op-range').dispatchEvent(new Event('input'))")
            deadline = time.monotonic() + 2
            Core.QTimer.singleShot(50, lambda: check_custom_opacity(deadline))
        view.page().runJavaScript("getComputedStyle(document.getElementById('island')).opacity", read)

    def check_custom_opacity(deadline):
        def read(raw):
            data = json.loads(raw)
            parts = re.findall(r'[\d.]+', data['color'])
            alpha = float(parts[3]) if len(parts) == 4 else 1.0
            if alpha >= .999 or data['label'] != '50%':
                if time.monotonic() < deadline:
                    Core.QTimer.singleShot(50, lambda: check_custom_opacity(deadline))
                    return
                failures.append(f'Opacidad personalizada no reflejada: {data}')
            app.quit()
        view.page().runJavaScript("JSON.stringify({color:getComputedStyle(document.getElementById('island')).backgroundColor,label:document.getElementById('is-op-lbl').textContent,token:document.getElementById('island').style.getPropertyValue('--it-surface-exp')})", read)

    def select_case(index):
        style, theme = cases[index]
        script = f"""(()=>{{
          const el=document.getElementById('island');
          document.querySelector('[data-is-style="{style}"]').click();
          document.querySelector('[data-is-theme="{theme}"]').click();
          const range=document.getElementById('is-op-range');range.value=100;range.dispatchEvent(new Event('input'));
          if(!el.classList.contains('expanded'))document.getElementById('summary-button').click();
        }})()"""
        view.page().runJavaScript(script)
        Core.QTimer.singleShot(350, lambda: inspect_case(index))

    def start(ok):
        if not ok:
            failures.append('No cargó la demo');app.quit();return
        # Esperar al montaje de controles y al efecto de entrada.
        Core.QTimer.singleShot(700, lambda: select_case(0))

    def timeout():
        failures.append('Tiempo agotado al inspeccionar opacidad');app.quit()

    with DemoServer(ROOT / 'assets') as demo:
        view.loadFinished.connect(start)
        view.load(Core.QUrl(demo.url))
        view.show()
        Core.QTimer.singleShot(12000, timeout)
        app.exec()
    view.close()
    print(json.dumps({'fallos': failures, 'lecturas': readings}, ensure_ascii=False))
    return bool(failures)


if __name__ == '__main__':
    raise SystemExit(main())
