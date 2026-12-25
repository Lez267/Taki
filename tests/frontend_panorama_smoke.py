"""Render de reloj, clima y calendario con datos de demostración, sin servicios externos."""
import argparse,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from taki.isla import DemoServer,desktop_modules,run_desktop

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output-dir',type=Path,default=ROOT/'work'/'preview');args=parser.parse_args();args.output_dir.mkdir(parents=True,exist_ok=True)
    qt=desktop_modules();Core,Gui,Widgets,Channel,WebCore,WebWidgets=qt
    app=Widgets.QApplication([]);window=[None];fail=[]
    def js(s,cb=lambda _:None):
        if window[0]:window[0].page.runJavaScript(s,cb)
    def find():window[0]=next((w for w in app.topLevelWidgets() if w.windowTitle()=='Taki · Isla'),None)
    def check(value,msg):
        if not value:fail.append(msg)
    def select(palette):
        js("(() => {document.getElementById('summary-button').click();document.querySelector('[data-tab=appearance]')?.click();const view=document.getElementById('appearance-view'),color=document.getElementById('appearance-palette');if(!view||!color)return false;view.value='panorama';color.value='"+palette+"';document.getElementById('appearance-form').requestSubmit();document.getElementById('collapse-button').click();return true;})()",lambda v:check(v,'Faltan controles de apariencia'))
    def capture(palette):
        if window[0]:window[0].grab().save(str(args.output_dir/f'taki-panorama-{palette}.png'))
        js("JSON.stringify({vista:document.getElementById('island').dataset.vista,paleta:document.getElementById('island').dataset.paleta,fecha:document.getElementById('clock-date')?.textContent,taki:!!document.querySelector('#avatar-button .taki-star-host svg, #avatar-button .taki-symbol .mark-core') && !document.querySelector('#avatar-button .face'),overflow:document.documentElement.scrollWidth>innerWidth})",lambda raw:read(raw,palette))
    def read(raw,palette):
        d=json.loads(raw);check(d['vista']=='panorama' and d['paleta']==palette,'No cambió la apariencia')
        check(d.get('fecha') and d['taki'] and not d['overflow'],'Falta fecha/Taki o hay desbordamiento')
        if window[0]:
            vis=window[0].mask().boundingRect() if not window[0].mask().isEmpty() else window[0].rect()
            check(abs(vis.width()-420)<=2,'Ancho panorama incorrecto')
    def calendar():js("document.getElementById('summary-button').click();document.querySelector('[data-tab=agenda]').click()")
    def capture_calendar():
        if window[0]:window[0].grab().save(str(args.output_dir/'taki-calendario.png'))
        js("document.querySelectorAll('#agenda-panel .calendar-day').length >=28 && document.querySelectorAll('#agenda-panel .calendar-day.is-today').length===1",lambda v:check(v,'Falta calendario mensual o día actual'))
    def weather():js("document.querySelector('[data-tab=weather]')?.click()")
    def capture_weather():
        if window[0]:window[0].grab().save(str(args.output_dir/'taki-clima.png'))
        js("!!document.getElementById('weather-temperature')?.textContent && !!document.querySelector('#weather-panel .wx-chart-svg') && document.querySelectorAll('#weather-panel .wx-time').length>=6",lambda v:check(v,'Falta tarjeta del clima/pronóstico'))
    def appearance():js("document.querySelector('[data-tab=appearance]')?.click()")
    def finish():
        if window[0]:window[0].grab().save(str(args.output_dir/'taki-diseno.png'))
        app.quit()
    with DemoServer(ROOT/'assets') as demo:
        Core.QTimer.singleShot(700,find)
        t=1200
        for palette in ('noche','aurora','amanecer','ocaso'):
            Core.QTimer.singleShot(t,lambda p=palette:select(p));Core.QTimer.singleShot(t+900,lambda p=palette:capture(p));t+=1300
        for delay,fn in [(t,calendar),(t+900,capture_calendar),(t+1200,weather),(t+2200,capture_weather),(t+2500,appearance),(t+3400,finish)]:Core.QTimer.singleShot(delay,fn)
        run_desktop(qt,demo.url,0)
    print(json.dumps({'fallos':fail},ensure_ascii=False));return bool(fail)
if __name__=='__main__':raise SystemExit(main())
